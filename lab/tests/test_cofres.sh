#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
engine=${CONTAINER_ENGINE:-podman}
apps=("$@")
if (( ${#apps[@]} == 0 )); then
    apps=(pirata tubee)
fi
for app in "${apps[@]}"; do
    case "$app" in
        pirata)
            image=localhost/radiox:latest; workdir=/app
            if [[ ${engine##*/} == docker ]]; then image=radiox:latest; fi ;;
        tubee) image=localhost/tubee:latest; workdir=/srv ;;
        *) printf 'Uso: %s [pirata|tubee]\n' "$0" >&2; exit 2 ;;
    esac
    "$engine" run --rm --network none --pull=never --security-opt label=disable \
        -e "PYTHONPATH=$workdir" -e "REDE_OFF_TEST_APP=$app" \
        -v "$root/$app/app:$workdir/app:ro" \
        -v "$root/lab/tests/integration/test_assets.py:/tmp/test_assets.py:ro" \
        "$image" python3 -B /tmp/test_assets.py
done
