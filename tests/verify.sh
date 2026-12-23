#!/bin/sh
set -eu
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 -m pip install --no-index --no-deps --no-build-isolation --target "$work/pkg" .
export PYTHONPATH="$work/pkg${STRUCTURE_LIB:+:$STRUCTURE_LIB}"
python3 -m unittest discover -s tests -v
cd "$work"
export HOME="$work"
mkdir example
printf 'sample\n' > example/readme.txt
cli="$work/pkg/bin/sentinelcode"
"$cli" init
"$cli" project create sample example --authorized
"$cli" index sample
"$cli" require sample DOC1
"$cli" review sample DOC1 1 inconclusive
"$cli" status sample
"$cli" doctor
if [ -n "${STRUCTURE_LIB:-}" ]; then
    printf 'class Example: pass\n' > example/main.py
    "$cli" index sample --structure
    "$cli" graph sample 2
fi
