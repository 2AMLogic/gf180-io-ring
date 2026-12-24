#!/usr/bin/env bash
# Characterize the foundry gf180mcu_fd_io__bi_t across the spec PVT set (comparison anchor).
#   sim/gpio-bi_t/run.sh                       cold start: 48 requests x 15 corners -> `klt sim`
#                                              batch fleet; writes records/<UTC stamp>/
#   sim/gpio-bi_t/run.sh --resume RECORD_DIR   finish an interrupted or fleet-refused run: resubmit only
#                                              the requests without a report.json, then collect. A finished
#                                              record is left as it is
#   sim/gpio-bi_t/run.sh --dry-run             translate, generate, `klt sim --dry-run` each request
#   sim/gpio-bi_t/run.sh --negative KIND       negative control, one local corner. KIND is one of
#                                              bad-include | bad-model-path | bad-load | bad-measure.
#                                              Exit 1: failed as it must, the failure being the one KIND
#                                              seeds. Exit 3: did not fail (the control failed).
#                                              Exit 2: usage or environment error, or the control is
#                                              void and not counted: klt crashed, left no readable
#                                              report, or failed for another reason (README.md)
# origin.txt holds the time, commit and PDK pin the requests were prepared under, and origin.sha256 the digests
# of it and of the prepared inputs. A resume reports those, never its own, and refuses a record without them.
# The grid is never run by looping ngspice here: it is a `klt sim` request set, which goes to the
# Spot fleet. Only the single-corner negative controls run locally (--backend local). If the batch
# submit fails the run fails and says so; there is no local fallback.
# Exit 0 only if the env check passes, the cell translates and matches the PDK's own spice netlist,
# and every PVT point of every request has every measurement present and finite.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIM="$(dirname "$HERE")"
REPO="$(dirname "$SIM")"
MODE=run; KIND=""
case "${1:-}" in
  "") ;;
  --dry-run) MODE=dry ;;
  --resume) MODE=resume; RESUME_DIR="${2:-}"
            [ -d "$RESUME_DIR/requests" ] || { echo "bi_t: usage: --resume needs an existing record dir" >&2; exit 2; } ;;
  --negative) MODE=neg; KIND="${2:-}" ;;
  *) echo "usage: run.sh [--dry-run | --negative bad-include|bad-model-path|bad-load|bad-measure]" >&2; exit 2 ;;
esac

if [ "$MODE" = resume ]; then
  OUT="$(cd -- "$RESUME_DIR" && pwd)" || exit 1
  # record.txt is written last, so this line marks a finished run.
  if grep -qsx 'result=PASS' "$OUT/record.txt"; then
    echo "bi_t: $OUT is complete; nothing to resume, nothing changed"
    exit 0
  fi
  (cd "$OUT" && sha256sum --check --status --strict origin.sha256) 2>/dev/null \
    || { echo "bi_t: FAIL: $OUT: origin.sha256 is missing or does not match the saved inputs, so the original run cannot be identified; start a new run" >&2
         exit 1; }
fi

ENVOUT="$("$SIM/check_env.sh")" || { echo "$ENVOUT"; exit 2; }
eval "$(printf '%s\n' "$ENVOUT" | sed "s/^\([A-Z_]*\)=\(.*\)$/\1='\2'/")"
REF="$(dirname "$(dirname "$PDK_MODELDIR")")/libs.ref/gf180mcu_fd_io"
CDL="$REF/cdl/gf180mcu_fd_io.cdl"; SPICE="$REF/spice/gf180mcu_fd_io.spice"
for f in "$CDL" "$SPICE"; do [ -f "$f" ] || { echo "bi_t: FAIL: missing $f" >&2; exit 2; }; done

if [ "$MODE" = run ]; then
  COMMIT="$(git -C "$REPO" rev-parse --verify HEAD)" || { echo "bi_t: FAIL: no commit to record for $REPO" >&2; exit 1; }
  STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
  OUT="$HERE/records/$STAMP"; mkdir -p "$OUT"
elif [ "$MODE" = resume ]; then
  origin() { sed -n "s/^$1=//p" "$OUT/origin.txt"; }
  STAMP="$(origin date_utc)"; COMMIT="$(origin repo_commit)"
  OPEN_PDKS="$(origin open_pdks)"; VARIANT="$(origin variant)"
else OUT="$(mktemp -d)"; fi
REQ="$OUT/requests"; KLTOUT="$OUT/klt"; mkdir -p "$REQ" "$KLTOUT"

if [ "$MODE" != resume ]; then
python3 -I "$HERE/cdl2ngspice.py" "$CDL" gf180mcu_fd_io__bi_t --check-against "$SPICE" > "$OUT/bi_t.sp" \
  || { echo "bi_t: FAIL: CDL translation or cross-check failed" >&2; exit 1; }
fi

if [ "$MODE" = neg ]; then
  python3 -I "$HERE/gen_requests.py" "$REQ" "$PDK_MODELDIR" "$OUT/bi_t.sp" --probe "$KIND" >/dev/null \
    || { echo "bi_t: usage: unknown negative-control kind '$KIND'" >&2; exit 2; }
  klt sim --backend local --format json --report-out "$OUT/probe-report.json" "$REQ/probe.json" \
    > "$OUT/probe.stdout" 2> "$OUT/probe.stderr"; RC=$?
  # The control failed as it must only on the one collector status that means its own failure
  # (3). 0 is a probe that passed, and every other status voids it: a crash, a missing or
  # unreadable report, a refusal for another reason, or a crash of collect.py itself.
  python3 -I "$HERE/collect.py" --probe "$KIND" "$OUT" "$RC"; CRC=$?
  case "$CRC" in
    3) echo "bi_t: negative control $KIND failed as it must (klt rc=$RC)" >&2; exit 1 ;;
    0) echo "bi_t: NEGATIVE CONTROL $KIND DID NOT FAIL" >&2; exit 3 ;;
    *) echo "bi_t: FAIL: negative control $KIND is void (klt rc=$RC, collect rc=$CRC); not counted" >&2; exit 2 ;;
  esac
fi

if [ "$MODE" != resume ]; then
python3 -I "$HERE/gen_requests.py" "$REQ" "$PDK_MODELDIR" "$OUT/bi_t.sp" > "$OUT/requests.list" \
  || { echo "bi_t: FAIL: request generation" >&2; exit 1; }
  if [ "$MODE" = run ]; then
    (cd "$OUT" &&
      printf '%s\n' "date_utc=$STAMP" "repo_commit=$COMMIT" "open_pdks=$OPEN_PDKS" "variant=$VARIANT" > origin.txt &&
      sha256sum origin.txt bi_t.sp requests.list requests/* > origin.sha256
    ) || { echo "bi_t: FAIL: saving the origin of the requests" >&2; exit 1; }
  fi
fi

if [ "$MODE" = dry ]; then
  STATUS=0
  while read -r stem; do
    klt sim --dry-run "$REQ/$stem.json" > "$OUT/dry-$stem.log" 2>&1 \
      || { echo "bi_t: FAIL: dry-run $stem (see $OUT/dry-$stem.log)" >&2; STATUS=1; }
  done < "$OUT/requests.list"
  [ "$STATUS" = 0 ] && echo "bi_t: dry-run OK: $(wc -l < "$OUT/requests.list") requests valid ($OUT)"
  exit $STATUS
fi

mapfile -t FILES < <(sed "s|^|$REQ/|; s|\$|.json|" "$OUT/requests.list")
if [ "$MODE" = resume ]; then
  TODO=(); for f in "${FILES[@]}"; do stem="$(basename "$f" .json)"
    [ -f "$KLTOUT/$stem/report.json" ] || TODO+=("$f"); done
  FILES=("${TODO[@]}"); echo "bi_t: resuming ${#FILES[@]} request(s) without a report"
fi
# --batch-set is batch-only by construction: a refused or failed submit is an error entry, never a
# local re-run. Exit 3/4 (measure failed / request errored) is reported by collect.py below.
# Capacity policy: --capacity-retries 3 (per-member re-submits with doubling backoff) is this bench's
# deliberate capacity policy, not --wait-for-capacity 600: at the pinned klt 0.8.0 --batch-set cannot
# be combined with --wait-for-capacity (klt refuses the combination; the unpinned host klt 0.9.2.dev
# accepts it — not a licence to add the flag here).
SUFFIX=""; [ "$MODE" = resume ] && SUFFIX=".resume-$(date -u +%H%M%S)"
SETRC=0
if [ "${#FILES[@]}" -gt 0 ]; then
klt sim --batch-set "${FILES[@]}" --max-in-flight 4 --capacity-retries 3 \
  -o "$KLTOUT" --format json > "$OUT/set-report$SUFFIX.json" 2> "$OUT/klt-sim$SUFFIX.stderr"
SETRC=$?
fi
if [ "$SETRC" -ne 0 ]; then
  echo "bi_t: batch set exited $SETRC (see $OUT/klt-sim.stderr, $OUT/set-report.json); not falling back to local" >&2
fi

{ echo "- date (UTC): $STAMP$([ "$MODE" = resume ] && echo " (completed by --resume: requests refused for fleet capacity were resubmitted; see set-report.resume-*.json)")"
  echo "- open_pdks revision (pinned, sim/toolchain.json): \`$OPEN_PDKS\`, variant \`$VARIANT\`"
  echo "- ngspice on the submitting host: \`$NGSPICE_VERSION\` (the fleet's own is per job below)"
  echo "- klt: \`$(klt --version 2>&1 | head -1)\`; backend: batch (\`klt sim --batch-set\`)"
  echo "- repo commit: \`$COMMIT\`"
  echo "- cell netlist: \`bi_t.sp\`, translated from the pinned CDL by cdl2ngspice.py and cross-checked"
  echo "  device by device against the PDK's own spice netlist"
  echo "- models staged with each job (\`stage_model_inputs\`): the pinned revision's sm141064.ngspice"
} > "$OUT/meta.txt"

python3 -I "$HERE/collect.py" "$OUT" "$KLTOUT" "$REPO/spec/io-ring.md" "$OUT/meta.txt"; CRC=$?
{ echo "date_utc=$STAMP"; echo "open_pdks=$OPEN_PDKS"; echo "variant=$VARIANT"
  echo "ngspice=$NGSPICE_VERSION"; echo "batch_set_rc=$SETRC"
  echo "result=$([ "$CRC" = 0 ] && [ "$SETRC" = 0 ] && echo PASS || echo FAIL)"; } > "$OUT/record.txt.part" \
  && mv -- "$OUT/record.txt.part" "$OUT/record.txt" || exit 1
if [ "$CRC" -ne 0 ] || [ "$SETRC" -ne 0 ]; then echo "bi_t: FAIL (record kept: $OUT)" >&2; exit 1; fi
echo "record: $OUT"; echo "bi_t: PASS"
