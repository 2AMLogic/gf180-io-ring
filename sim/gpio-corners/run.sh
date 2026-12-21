#!/usr/bin/env bash
# Verify the drawn GPIO cell (design/gpio.spice) against the ratified spec rows over the PVT set.
#   sim/gpio-corners/run.sh             cold start: 22 requests -> `klt sim` batch fleet; writes records/<UTC stamp>/
#   sim/gpio-corners/run.sh --only STEM  submit just one request (e.g. esd_rail_release) into a new record
#   sim/gpio-corners/run.sh --dry-run   generate and `klt sim --dry-run` each request; no simulation
#   sim/gpio-corners/run.sh --resume RECORD_DIR   resubmit only the requests without a report, then collect
#   sim/gpio-corners/run.sh --probe     local single-corner debug probe of every deck (typical, 25 C);
#                                       writes records/<UTC stamp>/ with result=PROBE. NOT evidence:
#                                       one corner, host ngspice and host klt, and cite.py refuses it.
# The grid is never run by looping ngspice here: each request is a `klt sim` corner matrix that the
# batch backend sends to the Spot fleet, submitted one at a time. If a submit fails the run fails and
# says so; there is no local fallback (only --probe, one corner per deck, runs locally).
# KLT_CLIENT: command that runs a klt the fleet runner accepts. The published runner image is klt
# 0.10.0 (klt sim --backend batch --dry-run reports it as published_runner), so the default is a
# throwaway uvx env pinned to the same version, never the host-wide klt.
# Exit 0 only if the env check passes and every request has every corner and measurement finite.
# A spec row that misses its target does not fail the run: it is the result (see collect.py).
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIM="$(dirname "$HERE")"
REPO="$(dirname "$SIM")"
KLT_CLIENT="${KLT_CLIENT:-uvx --from klayout-tools==0.10.0 klt}"
# PDK_ROOT is read by check_env.sh only. klt rewrites an include that sits under $PDK_ROOT to resolve
# it on the runner, whose PDK is the image's and not the pinned tree, so it is removed from every klt
# call that stages the pinned models; the include is then staged like any other external file.
NO_PDK_ROOT=(env -u PDK_ROOT)
usage() {
  echo "usage: run.sh [--only STEM | --dry-run | --probe | --resume RECORD_DIR]" >&2
  exit 2
}
ONLY=""
case "$#:${1:-}" in
  0:) MODE=run ;;
  1:--dry-run) MODE=dry ;;
  1:--probe) MODE=probe ;;
  2:--only)
    [[ "$2" =~ ^[a-z0-9_]+$ ]] || usage
    MODE=run
    ONLY="$2" ;;
  2:--resume)
    [ -n "$2" ] && [ -d "$2/requests" ] && [ -s "$2/requests.list" ] || usage
    MODE=resume
    RESUME_DIR="$2" ;;
  *) usage ;;
esac

ENVOUT="$("$SIM/check_env.sh")" || { echo "$ENVOUT"; exit 2; }
eval "$(printf '%s\n' "$ENVOUT" | sed "s/^\([A-Z_]*\)=\(.*\)$/\1='\2'/")"

if [ "$MODE" = resume ]; then
  OUT="$(cd -- "$RESUME_DIR" && pwd)" || exit 1
  STAMP="$(sed -n 's/^date_utc=//p' "$OUT/record.txt")"
else
  # Validate the selection before reserving a permanent record. A dry run keeps
  # its scratch directory so the validation logs can be inspected.
  STAGING="$(mktemp -d)" || exit 1
  if [ "$MODE" != dry ]; then trap 'rm -rf -- "$STAGING"' EXIT; fi
  extra=()
  [ "$MODE" = probe ] && extra=(--probe)
  python3 -I "$HERE/gen_requests.py" "$STAGING/requests" "$PDK_MODELDIR" "$REPO/design" "${extra[@]}" > "$STAGING/requests.list" \
    || { echo "gpio-corners: FAIL: request generation" >&2; exit 1; }
  if [ -n "$ONLY" ]; then
    grep -Fxq -- "$ONLY" "$STAGING/requests.list" || { echo "gpio-corners: no request named $ONLY" >&2; exit 2; }
  fi
  OUT="$STAGING"
  if [ "$MODE" != dry ]; then
    STAMP="$(date -u +%Y%m%dT%H%M%SZ)" || exit 1
    OUT="$HERE/records/$STAMP"
    mkdir -p "$HERE/records" && mkdir "$OUT" || exit 1
    if [ -n "$ONLY" ]; then
      # Keep the selected deck and its design includes.
      mkdir "$OUT/requests" &&
        mv -- "$STAGING/requests/$ONLY.json" "$STAGING/requests/$ONLY.sp" "$STAGING/requests/"*.spice "$OUT/requests/" &&
        printf '%s\n' "$ONLY" > "$OUT/requests.list" || exit 1
    else
      mv -- "$STAGING/requests" "$STAGING/requests.list" "$OUT/" || exit 1
    fi
  fi
fi
REQ="$OUT/requests"; KLTOUT="$OUT/klt"; mkdir -p "$KLTOUT" || exit 1

if [ "$MODE" = dry ]; then
  STATUS=0
  while read -r stem; do
    "${NO_PDK_ROOT[@]}" klt sim --dry-run "$REQ/$stem.json" > "$OUT/dry-$stem.log" 2>&1 \
      || { echo "gpio-corners: FAIL: dry-run $stem (see $OUT/dry-$stem.log)" >&2; STATUS=1; }
  done < "$OUT/requests.list"
  [ "$STATUS" = 0 ] && echo "gpio-corners: dry-run OK: $(wc -l < "$OUT/requests.list") requests valid ($OUT)"
  exit $STATUS
fi

if [ "$MODE" = probe ]; then
  # One local corner per deck, then the same collect/record pair a run writes -- so the probe
  # leaves a whole, reproducible record rather than a temp dir. The record is marked
  # result=PROBE and cite.py refuses it: one corner on the host's own ngspice and klt is not
  # evidence for any spec row.
  PRC=0
  while read -r stem; do
    klt sim --backend local --format json "$REQ/$stem.json" > "$KLTOUT/$stem.json" 2> "$OUT/$stem.stderr"
    RC=$?
    echo "gpio-corners: probe $stem: klt rc=$RC"
    # rc 0 pass, 4 = a unit failed or errored; the envelope is on stdout either way.
    case "$RC" in 0|3|4) ;; *) PRC=1; echo "gpio-corners: probe $stem: klt rc=$RC (see $OUT/$stem.stderr)" >&2 ;; esac
  done < "$OUT/requests.list"
  { echo "- date (UTC): $STAMP"
    echo "- **probe: one corner (typical, 25 C), run locally. NOT the PVT result and not citable evidence.**"
    echo "- probe=true"
    echo "- open_pdks revision (pinned, sim/toolchain.json): \`$OPEN_PDKS\`, variant \`$VARIANT\`"
    echo "- ngspice on this host: \`$NGSPICE_VERSION\`; a batch record is made with the published runner image's engine (per request in its Requests table), not necessarily this one"
    echo "- klt client: \`$(klt --version 2>&1 | tail -1)\` (the host klt, NOT the \`$KLT_CLIENT\` the fleet runner matches); backend: local"
    echo "- repo commit: \`$(git -C "$REPO" rev-parse HEAD 2>/dev/null)\`; DUT: \`design/gpio.spice\`, \`design/dvdd_pad.spice\`, \`design/core_pad.spice\`"
    echo "- models: read from the host PDK install, NOT staged per job (\`stage_model_inputs\` is a batch-backend step). Compare each envelope's own \`provenance.pdk\` and \`provenance.deck.content_hash\` against a batch record's before reading any number here as comparable."
  } > "$OUT/meta.txt"
  python3 -I "$HERE/collect.py" --probe "$OUT" "$REPO/spec/io-ring.md" "$OUT/meta.txt"; CRC=$?
  { echo "date_utc=$STAMP"; echo "open_pdks=$OPEN_PDKS"; echo "variant=$VARIANT"
    echo "ngspice=$NGSPICE_VERSION"; echo "probe_rc=$PRC"; echo "collect_rc=$CRC"
    echo "result=PROBE"; } > "$OUT/record.txt"
  # A probe never fails the pass: it is a debug aid, and a deck that errs locally is itself the
  # thing being debugged. record.txt carries both rcs so the record says so rather than looking
  # clean, and record.md is absent if collect refused the reports.
  [ "$CRC" = 0 ] || echo "gpio-corners: probe: collect exited $CRC, so this record has no record.md (see record.txt)" >&2
  [ "$PRC" = 0 ] || echo "gpio-corners: probe: at least one deck errored locally (see record.txt)" >&2
  echo "record: $OUT"; echo "gpio-corners: PROBE (one corner, local; not evidence)"; exit 0
fi

SUBRC=0
while read -r stem; do
  report="$KLTOUT/$stem.json"
  stderr="$OUT/klt-sim-$stem.stderr"
  [ -s "$report" ] && python3 -I -c "import json,sys; json.load(open(sys.argv[1]))" "$report" 2>/dev/null && continue
  if [ -e "$stderr" ] || [ -e "$report" ]; then
    mkdir -p "$OUT/superseded" || exit 1
    archive="$(mktemp -d "$OUT/superseded/$stem.XXXXXXXX")" || exit 1
    for prior in "$stderr" "$report" "$OUT/record.txt"; do
      [ ! -f "$prior" ] || cp -- "$prior" "$archive/" || exit 1
    done
  fi
  # rc 0 pass, 4 = the corner matrix has a failing or errored unit; the envelope is on stdout either way.
  # --wait-for-capacity 600: a launch refused at the fleet's capacity cap waits with backoff inside klt.
  "${NO_PDK_ROOT[@]}" $KLT_CLIENT sim --backend batch --wait-for-capacity 600 --format json "$REQ/$stem.json" > "$report" 2> "$stderr"
  RC=$?
  echo "gpio-corners: $stem: klt rc=$RC"
  case "$RC" in 0|3|4) ;; *) SUBRC=1; echo "gpio-corners: submit failed for $stem (see $OUT/klt-sim-$stem.stderr); not falling back to local" >&2 ;; esac
done < "$OUT/requests.list"

# DUT list from the requests this record actually holds (a --resume keeps the original requests.list):
# esd_core_rail -> core_pad, esd_rail* -> dvdd_pad, every other deck -> gpio.
DUTS=""
grep -qvE '^esd_(core_)?rail' "$OUT/requests.list" && DUTS="\`design/gpio.spice\`"
grep -qE '^esd_rail' "$OUT/requests.list" && DUTS="${DUTS:+$DUTS, }\`design/dvdd_pad.spice\`"
grep -qE '^esd_core_rail' "$OUT/requests.list" && DUTS="${DUTS:+$DUTS, }\`design/core_pad.spice\`"
{ echo "- date (UTC): $STAMP"
  echo "- open_pdks revision (pinned, sim/toolchain.json): \`$OPEN_PDKS\`, variant \`$VARIANT\`"
  echo "- ngspice on the submitting host: \`$NGSPICE_VERSION\` (the fleet's own is per request below)"
  echo "- klt client: \`$($KLT_CLIENT --version 2>&1 | tail -1)\`; backend: batch (one \`klt sim\` request at a time)"
  echo "- repo commit: \`$(git -C "$REPO" rev-parse HEAD 2>/dev/null)\`; DUT: $DUTS"
  echo "- models staged with each job (\`stage_model_inputs\`): the pinned revision's sm141064.ngspice, read from \`$PDK_MODELDIR\` (sha256 \`$(sha256sum "$PDK_MODELDIR/sm141064.ngspice" | cut -d' ' -f1)\`)"
} > "$OUT/meta.txt"

python3 -I "$HERE/collect.py" "$OUT" "$REPO/spec/io-ring.md" "$OUT/meta.txt"; CRC=$?
{ echo "date_utc=$STAMP"; echo "open_pdks=$OPEN_PDKS"; echo "variant=$VARIANT"
  echo "ngspice=$NGSPICE_VERSION"; echo "submit_rc=$SUBRC"
  echo "result=$([ "$CRC" = 0 ] && [ "$SUBRC" = 0 ] && echo PASS || echo FAIL)"; } > "$OUT/record.txt"
if [ "$CRC" -ne 0 ] || [ "$SUBRC" -ne 0 ]; then echo "gpio-corners: FAIL (record kept: $OUT)" >&2; exit 1; fi
echo "record: $OUT"; echo "gpio-corners: PASS (run complete; rows that miss their target are listed in record.md)"
