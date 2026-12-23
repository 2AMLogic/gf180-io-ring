#!/usr/bin/env bash
# Repeat the rail-clamp pulses with the routed metal of layout/gf180_io_ring.gds included.
#   sim/rail-clamp-routed/run.sh            three 15-corner requests -> `klt sim` batch fleet; writes records/<UTC stamp>/
#   sim/rail-clamp-routed/run.sh --resume RECORD_DIR   resubmit only the requests without a report, then collect
#   sim/rail-clamp-routed/run.sh --probe    ONE corner (ss, 125 C) per deck, local, printed only. Not evidence.
# A failed submit fails the run; there is no local fallback for the grid. A row over its budget does not
# fail the run: it is the result. KLT_CLIENT overrides the client, which matches the fleet runner (see
# sim/gpio-corners/run.sh, whose handling of PDK_ROOT is repeated here for the same reason).
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIM="$(dirname "$HERE")"
REPO="$(dirname "$SIM")"
KLT_CLIENT="${KLT_CLIENT:-uvx --from klayout-tools==0.10.0 klt}"
usage() { echo "usage: run.sh [--probe | --resume RECORD_DIR]" >&2; exit 2; }
fail() { echo "rail-clamp-routed: FAIL: $*" >&2; exit 1; }
case "$#:${1:-}" in
  0:) MODE=run ;;
  1:--probe) MODE=probe ;;
  2:--resume) MODE=resume; [ -s "$2/requests.list" ] || usage ;;
  *) usage ;;
esac
ENVOUT="$("$SIM/check_env.sh")" || { echo "$ENVOUT"; exit 2; }
eval "$(printf '%s\n' "$ENVOUT" | sed "s/^\([A-Z_]*\)=\(.*\)$/\1='\2'/")"

if [ "$MODE" = resume ]; then
  OUT="$(cd -- "$2" && pwd)" || exit 1
  STAMP="$(sed -n 's/^date_utc=//p' "$OUT/record.txt")"
else
  STAGING="$(mktemp -d)" || exit 1
  trap 'rm -rf -- "$STAGING"' EXIT
  extra=(); [ "$MODE" = probe ] && extra=(--probe)
  "$REPO/layout/rail_resistance.sh" --out "$STAGING/networks.json" > "$STAGING/resistance.txt" || fail "extraction"
  python3 -I "$HERE/gen_requests.py" "$STAGING/requests" "$PDK_MODELDIR" "$REPO/design" "$STAGING/networks.json" \
    "${extra[@]}" > "$STAGING/requests.list" || fail "request generation"
  if [ "$MODE" = probe ]; then
    while read -r stem; do
      env -u PDK_ROOT klt sim --backend local --format json "$STAGING/requests/$stem.json" > "$STAGING/$stem.json" || true
      python3 -I -c "
import json, sys
c = json.load(open(sys.argv[1]))['corners'][0]
print(sys.argv[2], c['corner_id'], {m['name']: m.get('value') for m in c['measurements']})" "$STAGING/$stem.json" "$stem"
    done < "$STAGING/requests.list"
    exit 0
  fi
  STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
  OUT="$HERE/records/$STAMP"
  mkdir -p "$HERE/records" && mkdir "$OUT" || exit 1
  mv -- "$STAGING/requests" "$STAGING/requests.list" "$STAGING/networks.json" "$OUT/" || exit 1
fi
mkdir -p "$OUT/klt"

submit() {  # submit <stem>: rc 0/3/4 = the envelope is on stdout, whatever the rows say. One output directory each: klt locks it.
  local stem="$1" report="$OUT/klt/$1.json" err="$OUT/klt-sim-$1.stderr" old rc
  python3 -I -c "import json,sys; json.load(open(sys.argv[1]))['corners']" "$report" 2>/dev/null && return 0
  if [ -e "$err" ]; then
    mkdir -p "$OUT/superseded" && old="$(mktemp -d "$OUT/superseded/$stem.XXXXXXXX")" || return 1
    mv -- "$err" "$old/"; [ ! -e "$report" ] || mv -- "$report" "$old/"
  fi
  env -u PDK_ROOT $KLT_CLIENT sim --backend batch --wait-for-capacity 600 -o "$OUT/requests/.klt/$stem" --format json "$OUT/requests/$stem.json" > "$report" 2> "$err"
  rc=$?
  echo "rail-clamp-routed: $stem: klt rc=$rc"
  case "$rc" in 0|3|4) return 0 ;; *) echo "rail-clamp-routed: submit failed for $stem (see $err)" >&2; return 1 ;; esac
}
SUBRC=0; PIDS=()
while read -r stem; do submit "$stem" & PIDS+=($!); done < "$OUT/requests.list"
for p in "${PIDS[@]}"; do wait "$p" || SUBRC=1; done

{ echo "- date (UTC): $STAMP"
  echo "- open_pdks revision (pinned, sim/toolchain.json): \`$OPEN_PDKS\`, variant \`$VARIANT\`"
  echo "- klt client: \`$($KLT_CLIENT --version 2>&1 | tail -1)\`; backend: batch"
  echo "- repo commit: \`$(git -C "$REPO" rev-parse HEAD)\`; DUT: \`design/dvdd_pad.spice\`, \`design/dvss_pad.spice\`, \`design/core_pad.spice\` with the metal of \`layout/gf180_io_ring.gds\`"
  python3 -I "$SIM/gpio-corners/staged_models.py" "$OUT"
} > "$OUT/meta.txt"
python3 -I "$HERE/collect.py" "$OUT" "$OUT/meta.txt"; CRC=$?
{ echo "date_utc=$STAMP"; echo "open_pdks=$OPEN_PDKS"; echo "submit_rc=$SUBRC"
  echo "result=$([ "$CRC$SUBRC" = 00 ] && echo PASS || echo FAIL)"; } > "$OUT/record.txt"
echo "record: $OUT"
[ "$CRC$SUBRC" = 00 ] || fail "run incomplete (record kept)"
echo "rail-clamp-routed: PASS (run complete; rows over budget are listed in record.md)"
