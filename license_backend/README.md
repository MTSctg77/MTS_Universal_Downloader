# Licensing service

This is a self-hostable licensing API for MTS Universal Downloader. It stores account
records in SQLite, hashes passwords with PBKDF2-HMAC-SHA256, and issues short-lived
opaque login tokens. The desktop app validates its token every minute.

## Run the service

Use Python 3.10 or later:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r license_backend\requirements.txt
# Load a long random token from your hosting provider's secret manager.
$env:MTS_LICENSE_ADMIN_TOKEN = "<secure random secret>"
$env:MTS_LICENSE_DB = "C:\path\to\private\license-data.sqlite3"
python -m uvicorn license_backend.app:app --host 127.0.0.1 --port 8000
```

If `MTS_LICENSE_DB` is omitted, the database is stored under the service user's
local application data directory (Windows) or home directory (other platforms).
For a public deployment, run behind an HTTPS reverse proxy and restrict access to
the database and administrator token. Do not expose the service over plain HTTP.
Back up the SQLite database securely.

Run the backend tests from the project root after installing the development
requirements:

```powershell
python -m pip install -r license_backend\requirements-dev.txt
python -m unittest license_backend.test_app -v
```

## Manage accounts

Set `MTS_LICENSE_API_URL` to the API base URL and `MTS_LICENSE_ADMIN_TOKEN` to the
same secret configured on the server. The administration CLI prompts for account
passwords rather than accepting them as command-line arguments:

```powershell
python -m license_backend.admin create-account user@example.com --plan monthly --devices 1
python -m license_backend.admin update-account user@example.com --set-password
python -m license_backend.admin update-account user@example.com --plan yearly
python -m license_backend.admin update-account user@example.com --plan lifetime
python -m license_backend.admin update-account user@example.com --valid-until 2027-01-01T00:00:00+00:00
python -m license_backend.admin show-account user@example.com
python -m license_backend.admin list-devices user@example.com
python -m license_backend.admin revoke-device user@example.com DEVICE_ID
python -m license_backend.admin activate-device user@example.com DEVICE_ID
```

Monthly and yearly terms begin on the account's first successful login and last 30
and 365 days respectively. Lifetime accounts do not expire. Changing a plan starts
the new term immediately; `--valid-until` can set an explicit UTC expiry. The device
limit defaults to one. Revoking a device frees a slot immediately; reactivating it
later fails if another device is already using the full limit.

The desktop client needs `MTS_LICENSE_API_URL` set to this service's HTTPS base URL.
`http://127.0.0.1` and `http://localhost` are permitted for local development only.
The app validates its 30-minute login session every minute; if the service is
unreachable until the session expires, the app closes and requires another login.

## Automatic update manifest

Automatic updates stay disabled until `MTS_UPDATE_MANIFEST_URL` is configured (or
`update_manifest_url` is set in the app's `settings.ini`). The URL must use HTTPS.
Serve a JSON manifest with this shape:

```json
{
  "version": "1.0.1",
  "installer_url": "https://downloads.example.com/MTS_Universal_Downloader_Setup.exe",
  "sha256": "64-character-hex-sha256-of-the-installer"
}
```

The app downloads only HTTPS installers and verifies the SHA-256 digest before
launching the Inno Setup installer silently. Set `APP_VERSION` in `main_V3.0.py`
and `MyAppVersion` in `setup_script.iss` to the same semantic version for each
release.
