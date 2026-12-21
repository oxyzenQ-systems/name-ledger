#!/bin/sh
# Thin wrapper; the implementation lives in gates/gate-keepers.sh.
set -eu

REPO_ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
exec "$REPO_ROOT/gates/gate-keepers.sh" "$@"
