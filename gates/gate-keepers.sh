#!/bin/sh
# Tool check gate implementation; the root gate-keepers.sh is a thin wrapper.
set -eu

quiet=""
for argument in "$@"; do
    case "$argument" in
        -q|--quiet) quiet="-q" ;;
        *)
            echo "unknown argument: $argument" >&2
            exit 2
            ;;
    esac
done

missing=0

check_tool() {
    if command -v "$1" >/dev/null 2>&1; then
        if [ -z "$quiet" ]; then
            echo "ok: $1"
        fi
    else
        echo "missing tool: $1"
        missing=1
    fi
}

check_tool git
check_tool python3
check_tool gpg
check_tool ots

if python3 -c "import opentimestamps" >/dev/null 2>&1; then
    if [ -z "$quiet" ]; then
        echo "ok: python opentimestamps"
    fi
else
    echo "missing python package: opentimestamps (pip install opentimestamps-client==0.8.0)"
    missing=1
fi

if [ "$missing" -ne 0 ]; then
    echo "gate-keepers: FAIL"
    exit 1
fi
echo "gate-keepers: PASS"
