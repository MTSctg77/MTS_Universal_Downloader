#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

build_deps="$PWD/.build-deps"
wheelhouse="$build_deps/wheelhouse"
simple_index="$build_deps/simple/pyaes"

mkdir -p "$wheelhouse" "$simple_index"
python3 -m pip wheel --no-deps --wheel-dir "$wheelhouse" "pyaes==1.6.1"

wheel="$(basename "$wheelhouse"/pyaes-1.6.1-*.whl)"
if [[ ! -f "$wheelhouse/$wheel" ]]; then
    echo "Could not find the locally built pyaes wheel." >&2
    exit 1
fi

printf '<a href="../../wheelhouse/%s">%s</a>\n' "$wheel" "$wheel" \
    > "$simple_index/index.html"
export PIP_EXTRA_INDEX_URL="file://$build_deps/simple"

if [[ -n "${http_proxy:-}" ]]; then
    proxy_host="${http_proxy#*://}"
    proxy_host="${proxy_host%%:*}"
    proxy_port="${http_proxy##*:}"
    export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:-} -Dhttp.proxyHost=$proxy_host -Dhttp.proxyPort=$proxy_port -Dhttps.proxyHost=$proxy_host -Dhttps.proxyPort=$proxy_port"
fi

buildozer android debug
