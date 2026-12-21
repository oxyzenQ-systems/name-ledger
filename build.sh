#!/bin/sh
# Build and check entry point for the name-ledger repository.
set -eu

REPO_ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
cd "$REPO_ROOT"

usage() {
    echo "usage: build.sh check-all [-q]"
    echo "       build.sh help"
}

command=${1:-help}
if [ "$#" -gt 0 ]; then
    shift
fi

quiet=""
for argument in "$@"; do
    case "$argument" in
        -q|--quiet) quiet="-q" ;;
        *)
            echo "unknown argument: $argument" >&2
            usage >&2
            exit 2
            ;;
    esac
done

case "$command" in
    check-all)
        ./gate-keepers.sh $quiet
        PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests
        python3 scripts/mutation-tests $quiet
        python3 scripts/markdown-lint $quiet
        python3 scripts/AXP1-guard verify $quiet
        echo "build.sh check-all: all gates passed"
        ;;
    help)
        usage
        ;;
    *)
        echo "unknown command: $command" >&2
        usage >&2
        exit 2
        ;;
esac
