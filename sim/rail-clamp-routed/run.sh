#!/usr/bin/env bash
# Repeat the rail-clamp pulses with the routed metal of layout/gf180_io_ring.gds included.
#   sim/rail-clamp-routed/run.sh            three 15-corner requests -> `klt sim` batch fleet; writes records/<UTC stamp>/
#   sim/rail-clamp-routed/run.sh --resume RECORD_DIR   finish an interrupted run; a finished record is left as it is
#   sim/rail-clamp-routed/run.sh --probe    ONE corner (ss, 125 C) per deck, local, printed only. Not evidence.
# origin.txt holds the time, commit and PDK pin the requests were prepared under, and origin.sha256 the digests
# of it and of the prepared inputs. A resume reports those, never its own, and refuses a record without them.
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
if [ "$MODE" = resume ]; then
  OUT="$(cd -- "$2" && pwd)" || exit 1
  # record.txt is written last, so this line marks a finished run.
  if grep -qsx 'result=PASS' "$OUT/record.txt"; then
    echo "rail-clamp-routed: $OUT is complete; nothing to resume, nothing changed"
    exit 0
  fi
  (cd "$OUT" && sha256sum --check --status --strict origin.sha256) 2>/dev/null \
    || fail "$OUT: origin.sha256 is missing or does not match the saved inputs, so the original run cannot be identified; start a new run"
fi
ENVOUT="$("$SIM/check_env.sh")" || { echo "$ENVOUT"; exit 2; }
eval "$(printf '%s\n' "$ENVOUT" | sed "s/^\([A-Z_]*\)=\(.*\)$/\1='\2'/")"

if [ "$MODE" = resume ]; then
  origin() { sed -n "s/^$1=//p" "$OUT/origin.txt"; }
  STAMP="$(origin date_utc)"; COMMIT="$(origin repo_commit)"
  OPEN_PDKS="$(origin open_pdks)"; VARIANT="$(origin variant)"
else
  STAGING="$(mktemp -d)" || exit 1
  trap 'rm -rf -- "$STAGING"' EXIT
  extra=(); [ "$MODE" = probe ] && extra=(--probe)
  "$REPO/layout/rail_resistance.sh" --out "$STAGING/networks.json" > "$STAGING/resistance.txt" || fail "extraction"
  python3 -I "$HERE/gen_requests.py" "$STAGING/requests" "$PDK_MODELDIR" "$REPO/design" "$STAGING/networks.json" \
    "${extra[@]}" > "$STAGING/requests.list" || fail "request generation"
  if [ "$MODE" = probe ]; then
    mkdir "$STAGING/klt" || exit 1
    PRC=0
    while read -r stem; do
      env -u PDK_ROOT klt sim --backend local --format json "$STAGING/requests/$stem.json" > "$STAGING/klt/$stem.json"; rc=$?
      # rc 0 = every row in budget, 3 = a row over it, which is a result here; anything else failed.
      case "$rc" in 0|3) ;; *) echo "rail-clamp-routed: probe: $stem: klt rc=$rc" >&2; PRC=1 ;; esac
    done < "$STAGING/requests.list"
    python3 -I "$HERE/collect.py" --probe "$STAGING" || PRC=1
    exit "$PRC"
  fi
  COMMIT="$(git -C "$REPO" rev-parse --verify HEAD)" || fail "no commit to record for $REPO"
  STAMP="$(date -u +%Y%m%dT%H%M%SZ)" || exit 1
  (cd "$STAGING" &&
    printf '%s\n' "date_utc=$STAMP" "repo_commit=$COMMIT" "open_pdks=$OPEN_PDKS" "variant=$VARIANT" > origin.txt &&
    sha256sum origin.txt requests.list networks.json resistance.txt requests/*.json requests/*.sp > origin.sha256
  ) || fail "saving the origin of the requests"
  OUT="$HERE/records/$STAMP"
  mkdir -p "$HERE/records" && mkdir "$OUT" || exit 1
  mv -- "$STAGING/requests" "$STAGING/requests.list" "$STAGING/networks.json" "$STAGING/resistance.txt" \
    "$STAGING/origin.txt" "$STAGING/origin.sha256" "$OUT/" || exit 1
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

# The clients that submitted the reports, from the reports: a resume may run under another one.
CLIENTS="$(python3 -I -c "
import json, os, sys
out = sys.argv[1]
found = set()
for stem in open(os.path.join(out, 'requests.list')).read().split():
    try:
        env = json.load(open(os.path.join(out, 'klt', stem + '.json')))['environment']['remote']
        found.add('klt ' + str(env['client_klt_version']))
    except (OSError, ValueError, KeyError, TypeError):
        found.add('unavailable')
print(', '.join(sorted(found)))" "$OUT" 2>/dev/null)" || CLIENTS=unavailable
{ echo "- date (UTC): $STAMP"
  echo "- open_pdks revision (pinned, sim/toolchain.json): \`$OPEN_PDKS\`, variant \`$VARIANT\`"
  echo "- klt client: \`$CLIENTS\`; backend: batch"
  echo "- repo commit: \`$COMMIT\`; DUT: \`design/dvdd_pad.spice\`, \`design/dvss_pad.spice\`, \`design/core_pad.spice\` with the metal of \`layout/gf180_io_ring.gds\`"
  python3 -I "$SIM/gpio-corners/staged_models.py" "$OUT"
} > "$OUT/meta.txt"
python3 -I "$HERE/collect.py" "$OUT" "$OUT/meta.txt"; CRC=$?
{ echo "date_utc=$STAMP"; echo "open_pdks=$OPEN_PDKS"; echo "submit_rc=$SUBRC"
  echo "result=$([ "$CRC$SUBRC" = 00 ] && echo PASS || echo FAIL)"; } > "$OUT/record.txt.part" && mv -- "$OUT/record.txt.part" "$OUT/record.txt" || exit 1
echo "record: $OUT"
[ "$CRC$SUBRC" = 00 ] || fail "run incomplete (record kept)"
echo "rail-clamp-routed: PASS (run complete; rows over budget are listed in record.md)"
