#!/usr/bin/env bash
# Record what the PDK's own KLayout DRC runset reports on io_ring (klt 0.8.0, KLayout 0.30.12).
#   io_ring.json   every rule deck of libs.tech/klayout/tech/drc/gf180mcu.drc, variant gf180mcuD.
# Not cited by the manifest: item3.md says what it shows. PDK_ROOT is the ciel root (default
# ~/.ciel). Exit 3 (violations) is accepted: the report is the result. About 30 s.
set -euo pipefail
cd "$(dirname "$0")/../../../.."
REPO=$PWD
OUT=$REPO/manifests/evidence/item3/pdk/io_ring.json
klayout -v | grep -qx 'KLayout 0.30.12' || { echo "need KLayout 0.30.12 on PATH" >&2; exit 1; }
# From the PDK root, so the report names the runset by its path in the PDK.
cd "${PDK_ROOT:-$HOME/.ciel}"
rc=0
uvx --from "klayout-tools==0.8.0" --with klayout==0.30.12 klt drc "$REPO/layout/gf180_io_ring.gds" \
    --engine klayout --deck-file gf180mcuD/libs.tech/klayout/tech/drc/gf180mcu.drc \
    --pdk gf180mcuD --pdk-root . --top io_ring --deck-var topcell=io_ring \
    --deck-var variant=gf180mcuD --deck-var threads=1 --deck-var workers=1 \
    --format json > "$OUT" || rc=$?
[ $rc -eq 0 ] || [ $rc -eq 3 ] || { echo "klt drc failed ($rc)" >&2; exit 1; }
