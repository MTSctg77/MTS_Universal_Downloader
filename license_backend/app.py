import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

Plan = Literal["monthly", "yearly", "lifetime"]
PLAN_DURATIONS = {"monthly": 30 * 24 * 60 * 60, "yearly": 365 * 24 * 60 * 60}
TOKEN_LIFETIME = 30 * 60
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PASSWORD_ITERATIONS = 310_000


class LicenseError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def timestamp_to_iso(value):
    if value is None:
        return None
    return datetime.fromtimestamp(value, timezone.utc).isoformat()


def datetime_to_timestamp(value):
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise LicenseError(422, "valid_until must include a timezone.")
    return value.timestamp()


class LicenseStore:
    def __init__(self, database_path, clock=time.time, initialize=True):
        self.database_path = str(database_path)
        self.clock = clock
        if initialize:
            self.initialize()

    @contextmanager
    def connection(self):
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self):
        with self.connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    email TEXT PRIMARY KEY,
                    password_salt BLOB NOT NULL,
                    password_hash BLOB NOT NULL,
                    plan TEXT NOT NULL CHECK (plan IN ('monthly', 'yearly', 'lifetime')),
                    created_at REAL NOT NULL,
                    activated_at REAL,
                    expires_at REAL,
                    device_limit INTEGER NOT NULL CHECK (device_limit > 0),
                    enabled INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS devices (
                    email TEXT NOT NULL REFERENCES accounts(email) ON DELETE CASCADE,
                    device_id TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL,
                    last_seen_at REAL NOT NULL,
                    PRIMARY KEY (email, device_id)
                );
                CREATE TABLE IF NOT EXISTS tokens (
                    token_hash BLOB PRIMARY KEY,
                    email TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    expires_at REAL NOT NULL,
                    FOREIGN KEY (email, device_id)
                        REFERENCES devices(email, device_id) ON DELETE CASCADE
                );
                """
            )

    @staticmethod
    def normalize_email(email):
        normalized = email.strip().lower()
        if len(normalized) > 254 or not EMAIL_PATTERN.fullmatch(normalized):
            raise LicenseError(422, "Enter a valid email address.")
        return normalized

    @staticmethod
    def hash_password(password, salt=None):
        if len(password) < 8:
            raise LicenseError(422, "Password must be at least 8 characters.")
        salt = salt or secrets.token_bytes(16)
        password_hash = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS
        )
        return salt, password_hash

    @staticmethod
    def hash_token(token):
        return hashlib.sha256(token.encode("utf-8")).digest()

    @staticmethod
    def account_summary(row):
        return {
            "email": row["email"],
            "plan": row["plan"],
            "enabled": bool(row["enabled"]),
            "device_limit": row["device_limit"],
            "created_at": timestamp_to_iso(row["created_at"]),
            "activated_at": timestamp_to_iso(row["activated_at"]),
            "valid_until": timestamp_to_iso(row["expires_at"]),
        }

    def create_account(
        self, email, password, plan="monthly", device_limit=1, valid_until=None, enabled=True
    ):
        email = self.normalize_email(email)
        if plan not in PLAN_DURATIONS and plan != "lifetime":
            raise LicenseError(422, "Plan must be monthly, yearly, or lifetime.")
        if not 1 <= device_limit <= 100:
            raise LicenseError(422, "Device limit must be between 1 and 100.")
        expires_at = datetime_to_timestamp(valid_until)
        if plan == "lifetime" and expires_at is not None:
            raise LicenseError(422, "Lifetime accounts cannot have an expiry date.")
        salt, password_hash = self.hash_password(password)
        now = self.clock()
        try:
            with self.connection() as connection:
                connection.execute(
                    """
                    INSERT INTO accounts (
                        email, password_salt, password_hash, plan, created_at,
                        activated_at, expires_at, device_limit, enabled
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        email, salt, password_hash, plan, now,
                        now if expires_at is not None else None,
                        expires_at, device_limit, int(enabled),
                    ),
                )
                row = connection.execute(
                    "SELECT * FROM accounts WHERE email = ?", (email,)
                ).fetchone()
                return self.account_summary(row)
        except sqlite3.IntegrityError as exc:
            raise LicenseError(409, "An account with this email already exists.") from exc

    def get_account(self, email):
        email = self.normalize_email(email)
        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM accounts WHERE email = ?", (email,)
            ).fetchone()
            if not row:
                raise LicenseError(404, "Account not found.")
            return self.account_summary(row)

    def update_account(self, email, changes):
        email = self.normalize_email(email)
        allowed = {"password", "plan", "device_limit", "enabled", "valid_until"}
        if not changes or not set(changes).issubset(allowed):
            raise LicenseError(422, "Provide valid account fields to update.")
        if any(
            changes.get(field) is None
            for field in ("password", "plan", "device_limit", "enabled")
            if field in changes
        ):
            raise LicenseError(422, "Account fields cannot be set to null.")
        if "device_limit" in changes and changes["device_limit"] is not None:
            if not 1 <= changes["device_limit"] <= 100:
                raise LicenseError(422, "Device limit must be between 1 and 100.")
        if "plan" in changes and changes["plan"] not in PLAN_DURATIONS and changes["plan"] != "lifetime":
            raise LicenseError(422, "Plan must be monthly, yearly, or lifetime.")

        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM accounts WHERE email = ?", (email,)
            ).fetchone()
            if not row:
                raise LicenseError(404, "Account not found.")

            now = self.clock()
            plan = changes.get("plan", row["plan"])
            expires_at = row["expires_at"]
            activated_at = row["activated_at"]
            if "valid_until" in changes:
                expires_at = datetime_to_timestamp(changes["valid_until"])
                activated_at = now if expires_at is not None else None
            elif "plan" in changes:
                if plan == "lifetime":
                    expires_at = None
                    activated_at = now
                else:
                    activated_at = now
                    expires_at = now + PLAN_DURATIONS[plan]

            if plan == "lifetime" and expires_at is not None:
                raise LicenseError(422, "Lifetime accounts cannot have an expiry date.")

            fields = {
                "plan": plan,
                "expires_at": expires_at,
                "activated_at": activated_at,
                "device_limit": changes.get("device_limit", row["device_limit"]),
                "enabled": int(changes.get("enabled", bool(row["enabled"]))),
            }
            if "password" in changes:
                salt, password_hash = self.hash_password(changes["password"])
                fields["password_salt"] = salt
                fields["password_hash"] = password_hash

            assignments = ", ".join(f"{key} = ?" for key in fields)
            connection.execute(
                f"UPDATE accounts SET {assignments} WHERE email = ?",
                (*fields.values(), email),
            )
            if "password" in changes or changes.get("enabled") is False:
                connection.execute("DELETE FROM tokens WHERE email = ?", (email,))
            updated = connection.execute(
                "SELECT * FROM accounts WHERE email = ?", (email,)
            ).fetchone()
            return self.account_summary(updated)

    def authenticate(self, email, password, device_id):
        email = self.normalize_email(email)
        if not device_id or len(device_id) > 128:
            raise LicenseError(422, "Invalid device identifier.")
        now = self.clock()
        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM accounts WHERE email = ?", (email,)
            ).fetchone()
            candidate_hash = hashlib.pbkdf2_hmac(
                "sha256",
                password.encode("utf-8"),
                row["password_salt"] if row else b"\0" * 16,
                PASSWORD_ITERATIONS,
            )
            if not row or not hmac.compare_digest(candidate_hash, row["password_hash"]):
                raise LicenseError(401, "Email or password is incorrect.")
            if not row["enabled"]:
                raise LicenseError(403, "This account has been disabled.")
            if row["expires_at"] is not None and row["expires_at"] <= now:
                raise LicenseError(403, "This subscription has expired.")

            device = connection.execute(
                "SELECT active FROM devices WHERE email = ? AND device_id = ?",
                (email, device_id),
            ).fetchone()
            if device and not device["active"]:
                raise LicenseError(403, "This device has been deactivated by the administrator.")
            if not device:
                active_devices = connection.execute(
                    "SELECT COUNT(*) FROM devices WHERE email = ? AND active = 1",
                    (email,),
                ).fetchone()[0]
                if active_devices >= row["device_limit"]:
                    raise LicenseError(
                        403,
                        "The device limit has been reached. Ask the administrator to release a device.",
                    )
                connection.execute(
                    """
                    INSERT INTO devices (email, device_id, active, created_at, last_seen_at)
                    VALUES (?, ?, 1, ?, ?)
                    """,
                    (email, device_id, now, now),
                )
            else:
                connection.execute(
                    "UPDATE devices SET last_seen_at = ? WHERE email = ? AND device_id = ?",
                    (now, email, device_id),
                )

            if row["expires_at"] is None and row["plan"] != "lifetime":
                expires_at = now + PLAN_DURATIONS[row["plan"]]
                connection.execute(
                    "UPDATE accounts SET activated_at = ?, expires_at = ? WHERE email = ?",
                    (now, expires_at, email),
                )
            else:
                expires_at = row["expires_at"]

            access_token = secrets.token_urlsafe(32)
            token_expires_at = now + TOKEN_LIFETIME
            connection.execute("DELETE FROM tokens WHERE expires_at <= ?", (now,))
            connection.execute(
                "DELETE FROM tokens WHERE email = ? AND device_id = ?",
                (email, device_id),
            )
            connection.execute(
                "INSERT INTO tokens (token_hash, email, device_id, expires_at) VALUES (?, ?, ?, ?)",
                (self.hash_token(access_token), email, device_id, token_expires_at),
            )
            account = connection.execute(
                "SELECT * FROM accounts WHERE email = ?", (email,)
            ).fetchone()
            return {
                "access_token": access_token,
                "token_expires_at": timestamp_to_iso(token_expires_at),
                "account": self.account_summary(account),
            }

    def validate_token(self, access_token):
        if not access_token:
            raise LicenseError(401, "A login token is required.")
        now = self.clock()
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT t.email, t.device_id, t.expires_at AS token_expires_at,
                       a.enabled, a.expires_at AS account_expires_at,
                       d.active AS device_active
                FROM tokens t
                JOIN accounts a ON a.email = t.email
                JOIN devices d ON d.email = t.email AND d.device_id = t.device_id
                WHERE t.token_hash = ?
                """,
                (self.hash_token(access_token),),
            ).fetchone()
            if not row or row["token_expires_at"] <= now:
                raise LicenseError(401, "The login session has expired.")
            if not row["enabled"]:
                raise LicenseError(403, "This account has been disabled.")
            if row["account_expires_at"] is not None and row["account_expires_at"] <= now:
                raise LicenseError(403, "This subscription has expired.")
            if not row["device_active"]:
                raise LicenseError(403, "This device has been deactivated by the administrator.")

            expires_at = now + TOKEN_LIFETIME
            connection.execute(
                "UPDATE tokens SET expires_at = ? WHERE token_hash = ?",
                (expires_at, self.hash_token(access_token)),
            )
            connection.execute(
                "UPDATE devices SET last_seen_at = ? WHERE email = ? AND device_id = ?",
                (now, row["email"], row["device_id"]),
            )
            return {"valid": True, "token_expires_at": timestamp_to_iso(expires_at)}

    def list_devices(self, email):
        email = self.normalize_email(email)
        with self.connection() as connection:
            if not connection.execute(
                "SELECT 1 FROM accounts WHERE email = ?", (email,)
            ).fetchone():
                raise LicenseError(404, "Account not found.")
            rows = connection.execute(
                """
                SELECT device_id, active, created_at, last_seen_at
                FROM devices WHERE email = ? ORDER BY created_at
                """,
                (email,),
            ).fetchall()
            return [
                {
                    "device_id": row["device_id"],
                    "active": bool(row["active"]),
                    "created_at": timestamp_to_iso(row["created_at"]),
                    "last_seen_at": timestamp_to_iso(row["last_seen_at"]),
                }
                for row in rows
            ]

    def deactivate_device(self, email, device_id):
        email = self.normalize_email(email)
        with self.connection() as connection:
            cursor = connection.execute(
                "UPDATE devices SET active = 0 WHERE email = ? AND device_id = ?",
                (email, device_id),
            )
            if cursor.rowcount == 0:
                raise LicenseError(404, "Device not found for this account.")
            connection.execute(
                "DELETE FROM tokens WHERE email = ? AND device_id = ?",
                (email, device_id),
            )

    def activate_device(self, email, device_id):
        email = self.normalize_email(email)
        with self.connection() as connection:
            account = connection.execute(
                "SELECT device_limit FROM accounts WHERE email = ?", (email,)
            ).fetchone()
            if not account:
                raise LicenseError(404, "Account not found.")
            device = connection.execute(
                "SELECT active FROM devices WHERE email = ? AND device_id = ?",
                (email, device_id),
            ).fetchone()
            if not device:
                raise LicenseError(404, "Device not found for this account.")
            if device["active"]:
                return
            active_devices = connection.execute(
                "SELECT COUNT(*) FROM devices WHERE email = ? AND active = 1",
                (email,),
            ).fetchone()[0]
            if active_devices >= account["device_limit"]:
                raise LicenseError(409, "The account's active device limit has been reached.")
            connection.execute(
                """
                UPDATE devices SET active = 1, last_seen_at = ?
                WHERE email = ? AND device_id = ?
                """,
                (self.clock(), email, device_id),
            )


default_data_dir = Path(
    os.environ.get("LOCALAPPDATA") or Path.home()
) / "MTS Universal Downloader Licensing"
database_path = os.environ.get(
    "MTS_LICENSE_DB", str(default_data_dir / "license_data.sqlite3")
)
store = LicenseStore(database_path, initialize=False)


@asynccontextmanager
async def lifespan(_app):
    store.initialize()
    yield


app = FastAPI(
    title="MTS Universal Downloader Licensing API",
    version="1.0.0",
    lifespan=lifespan,
)


def require_admin(x_admin_token: str = Header(default="")):
    expected = os.environ.get("MTS_LICENSE_ADMIN_TOKEN", "")
    if not expected:
        raise HTTPException(503, "MTS_LICENSE_ADMIN_TOKEN is not configured.")
    if not hmac.compare_digest(x_admin_token, expected):
        raise HTTPException(401, "Invalid administrator token.")


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=1, max_length=1024)
    device_id: str = Field(min_length=16, max_length=128)


class AccountCreate(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=1024)
    plan: Plan = "monthly"
    device_limit: int = Field(default=1, ge=1, le=100)
    valid_until: datetime | None = None
    enabled: bool = True


class AccountUpdate(BaseModel):
    password: str | None = Field(default=None, min_length=8, max_length=1024)
    plan: Plan | None = None
    device_limit: int | None = Field(default=None, ge=1, le=100)
    valid_until: datetime | None = None
    enabled: bool | None = None


def raise_api_error(error):
    raise HTTPException(error.status_code, error.detail) from error


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/v1/login")
def login(request: LoginRequest):
    try:
        return store.authenticate(request.email, request.password, request.device_id)
    except LicenseError as error:
        raise_api_error(error)


@app.post("/v1/validate")
def validate(authorization: str = Header(default="")):
    scheme, _, access_token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not access_token:
        raise HTTPException(401, "A bearer login token is required.")
    try:
        return store.validate_token(access_token)
    except LicenseError as error:
        raise_api_error(error)


@app.post("/admin/accounts", dependencies=[Depends(require_admin)])
def create_account(request: AccountCreate):
    try:
        return store.create_account(
            request.email,
            request.password,
            request.plan,
            request.device_limit,
            request.valid_until,
            request.enabled,
        )
    except LicenseError as error:
        raise_api_error(error)


@app.get("/admin/accounts/{email}", dependencies=[Depends(require_admin)])
def get_account(email: str):
    try:
        return store.get_account(email)
    except LicenseError as error:
        raise_api_error(error)


@app.patch("/admin/accounts/{email}", dependencies=[Depends(require_admin)])
def update_account(email: str, request: AccountUpdate):
    try:
        return store.update_account(
            email, request.model_dump(exclude_unset=True)
        )
    except LicenseError as error:
        raise_api_error(error)


@app.get("/admin/accounts/{email}/devices", dependencies=[Depends(require_admin)])
def list_devices(email: str):
    try:
        return {"devices": store.list_devices(email)}
    except LicenseError as error:
        raise_api_error(error)


@app.delete(
    "/admin/accounts/{email}/devices/{device_id}",
    dependencies=[Depends(require_admin)],
)
def deactivate_device(email: str, device_id: str):
    try:
        store.deactivate_device(email, device_id)
        return {"deactivated": True}
    except LicenseError as error:
        raise_api_error(error)


@app.post(
    "/admin/accounts/{email}/devices/{device_id}/activate",
    dependencies=[Depends(require_admin)],
)
def activate_device(email: str, device_id: str):
    try:
        store.activate_device(email, device_id)
        return {"active": True}
    except LicenseError as error:
        raise_api_error(error)
