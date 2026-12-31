#!/usr/bin/env bash
# Re-run the item-5 GPIO spec suite on the netlist extracted from layout/gf180_io_ring.gds (T1 item 7).
#   sim/gpio-pex/run.sh           cold start: one `klt pex --backend batch` per request; writes records/<UTC stamp>/
#   sim/gpio-pex/run.sh --rail-clamps   both unpowered supply-pad requests; add --probe for one corner per pad
#   sim/gpio-pex/run.sh --probe   local single-corner debug probe of one deck (vol_5v, typical, 25 C)
#   sim/gpio-pex/run.sh --probe-batch   the same single corner on the batch fleet; writes records/<UTC stamp>/
#   sim/gpio-pex/run.sh --resume RECORD_DIR   finish a record whose run stopped on the fleet (a refused launch,
#                                       a failed job): re-submit only the requests without a complete report,
#                                       in that record. A record whose reports are all complete is left as it is.
#   sim/gpio-pex/run.sh --device-only-leg --only STEM [--only STEM ...]   the selected requests with klt's
#                                       parasitic-free third leg: each delta row then also says how much of
#                                       it is device representation and how much is parasitics. Not item-7
#                                       evidence (the reports are not cited); a control the grid record reads.
#                                       A resume of that record keeps the third leg (pex.flags).
# The grid is the item-5 grid (sim/gpio-corners/gen_requests.py, reused, not copied); every request
# is a multi-corner `klt pex` whose legs all go to the Spot fleet. A failed submit fails the run; there
# is no local fallback (only --probe runs locally, one corner).
# A request a resume re-runs has its earlier report, netlist and stderr moved under superseded/, so
# every refusal stays in the record.
# KLT_CLIENT: the fleet runner image is klt 0.10.0 and refuses a client of another major.minor, so the
# default is a throwaway uvx env at 0.10.0. A client older than 0.9.2 writes diode cards ngspice rejects.
# --tie-declared-pins: DVSS and VSS are one extracted net through the shared p-substrate (DR-0004).
# Exit 0 only if every request reports status pass/fail with no errored delta row.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIM="$(dirname "$HERE")"
REPO="$(dirname "$SIM")"
KLT_CLIENT="${KLT_CLIENT:-uvx --from klayout-tools==0.10.0 klt}"
MODE=run
GRID=()
BACKEND="batch"
ONLY=()
PEX_FLAGS=()
usage() {
  echo "usage: run.sh [--rail-clamps] [--probe | --probe-batch | --resume RECORD_DIR | --device-only-leg --only STEM [--only STEM ...]]" >&2
  exit 2
}
while [ $# -gt 0 ]; do
  case "$1" in
    --rail-clamps) GRID=(--rail-clamps) ;;
    --probe) [ "$MODE" = run ] || usage; MODE=probe; BACKEND=local ;;
    --probe-batch) [ "$MODE" = run ] || usage; MODE=probe ;;
    --resume)
      [ "$MODE" = run ] || usage
      [ $# -ge 2 ] && [ -n "$2" ] && [ -d "$2/requests" ] && [ -d "$2/pex" ] && [ -s "$2/requests.list" ] || usage
      MODE=resume; RESUME_DIR="$2"; shift ;;
    --device-only-leg) PEX_FLAGS+=(--device-only-leg) ;;
    --only)
      [ $# -ge 2 ] && [[ "$2" =~ ^[a-z0-9_]+$ ]] || usage
      ONLY+=("$2"); shift ;;
    *) usage ;;
  esac
  shift
done
if [ ${#GRID[@]} -gt 0 ]; then
  [ ${#ONLY[@]} -eq 0 ] && [ ${#PEX_FLAGS[@]} -eq 0 ] || usage
fi
# One mode per invocation: --resume finishes a record as it was started, and --probe is one local corner.
case "$MODE" in
  probe) [ ${#ONLY[@]} -eq 0 ] && [ ${#PEX_FLAGS[@]} -eq 0 ] || usage ;;
  resume) [ ${#GRID[@]} -eq 0 ] && [ ${#ONLY[@]} -eq 0 ] && [ ${#PEX_FLAGS[@]} -eq 0 ] || usage ;;
esac
# A launch refused at the fleet's capacity cap waits with backoff inside klt.
WAIT=(); [ "$BACKEND" = batch ] && WAIT=(--wait-for-capacity 600)

ENVOUT="$("$SIM/check_env.sh")" || { echo "$ENVOUT"; exit 2; }
eval "$(printf '%s\n' "$ENVOUT" | sed "s/^\([A-Z_]*\)=\(.*\)$/\1='\2'/")"
# PDK_ROOT is for check_env.sh only: with it set, klt can leave a model path for the runner to resolve
# in its own PDK instead of staging the pinned file (../gpio-corners/run.sh has the measured case).
unset PDK_ROOT

if [ "$MODE" = resume ]; then
  OUT="$(cd -- "$RESUME_DIR" && pwd)" || exit 1
  REQ="$OUT/requests"
  # Finish the record as it was started: the extra klt flags of its cold start are saved beside the reports.
  PEX_FLAGS=()
  while read -r flag; do [ -z "$flag" ] || PEX_FLAGS+=("$flag"); done < "$OUT/pex.flags"
else
  STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
  if [ "$BACKEND" = batch ]; then OUT="$HERE/records/$STAMP"; mkdir -p "$OUT"; else OUT="$(mktemp -d)"; fi
  REQ="$OUT/requests"; mkdir -p "$REQ" "$OUT/pex"
  printf '%s\n' "${PEX_FLAGS[@]}" > "$OUT/pex.flags"
  # What the cold start ran under; a resume reports this, never its own commit.
  printf 'date_utc=%s\nrepo_commit=%s\n' "$STAMP" \
    "$(git -C "$REPO" rev-parse --verify HEAD 2>/dev/null || echo unknown)" > "$OUT/origin.txt"
  EXTRA=""; [ "$MODE" = probe ] && EXTRA="--probe"
  python3 -I "$HERE/gen_requests.py" "$REQ" "$PDK_MODELDIR" "$REPO/design" $EXTRA "${GRID[@]}" > "$OUT/requests.list" \
    || { echo "gpio-pex: FAIL: request generation" >&2; exit 1; }
fi
if [ "$MODE" = probe ] && [ ${#GRID[@]} -eq 0 ]; then
  sed -i '/^vol_5v$/!d' "$OUT/requests.list"
fi
if [ ${#ONLY[@]} -gt 0 ]; then
  # Keep the selected requests; the design includes stay for the record.
  : > "$OUT/requests.selected"
  while read -r stem; do
    for pick in "${ONLY[@]}"; do
      if [ "$stem" = "$pick" ]; then
        echo "$stem" >> "$OUT/requests.selected"; continue 2
      fi
    done
    rm -f -- "$REQ/$stem.json" "$REQ/$stem.sp"
  done < "$OUT/requests.list"
  [ "$(wc -l < "$OUT/requests.selected")" -eq ${#ONLY[@]} ] \
    || { echo "gpio-pex: --only must name ${#ONLY[@]} different requests of the grid, once each: ${ONLY[*]}" >&2
         exit 2; }
  mv -- "$OUT/requests.selected" "$OUT/requests.list"
fi

# check report|complete: read the report of $stem. `report` prints the summary line and exits 1 on an
# errored row or a PDK other than the pinned variant. `complete` exits 0 only for a report whose legs
# all ran to the end on the fleet: a pass or a fail against the limits is a result, an error is not.
# With the third leg, a report is complete only when every row also carries its device-only value.
check() {
  python3 -I - "$OUT/pex/$stem.json" "$stem" "$VARIANT" "$1" "${PEX_FLAGS[*]:-}" <<'PY'
import json, sys
path, stem, variant, mode, flags = sys.argv[1:6]
try:
    d = json.load(open(path))
except (OSError, ValueError):
    d = {}
d = d if isinstance(d, dict) else {}
rows = d.get("delta") or []
bad = [r for r in rows if r.get("status") == "error"]
pdk = ((d.get("provenance") or {}).get("pdk") or {}).get("name")
if mode == "complete":
    legs = [(t.get("sides") or {}) for t in (d.get("testbenches") or [])]
    jobs = [(((side or {}).get("environment") or {}).get("remote") or {}).get("job_id")
            for sides in legs for side in sides.values()]
    ok = (d.get("status") in ("pass", "fail") and rows and d.get("errored") == 0 and d.get("unfinished") == []
          and pdk == variant and legs and all(jobs)
          and all("schematic" in sides and "extracted" in sides for sides in legs)
          and all(d.get(k) is None for k in ("backend_failure", "pin_count_mismatch", "pin_order_mismatch", "flat_dut_mismatch")))
    if "--device-only-leg" in flags.split():
        ok = ok and all(isinstance(r.get("device_only_value"), (int, float)) for r in rows)
    sys.exit(0 if ok else 1)
third = sum(1 for r in rows if not isinstance(r.get("device_only_value"), (int, float))) \
    if "--device-only-leg" in flags.split() else 0
if pdk != variant:
    print('gpio-pex: %s: FAIL: provenance.pdk.name %r != pinned variant %r' % (stem, pdk, variant))
    sys.exit(1)
if third:
    print('gpio-pex: %s: FAIL: the device-only leg produced no value on %d row(s); klt names no cause for a '
          'third leg that did not run (see the stderr of its job)' % (stem, third))
    sys.exit(1)
print('gpio-pex: %s: pdk %s; %d rows, %d errored; body_bias %s' % (stem, pdk, len(rows), len(bad), (d.get("body_bias") or {}).get("status")))
sys.exit(1 if bad else 0)
PY
}

STATUS=0
while read -r stem; do
  if [ "$MODE" = resume ]; then
    if check complete; then echo "gpio-pex: $stem: report complete; kept"; continue; fi
    if [ -e "$OUT/pex/$stem.stderr" ] || [ -e "$OUT/pex/$stem.json" ] || [ -e "$OUT/pex/$stem.spice" ] || [ -d "$OUT/pex/$stem" ]; then
      mkdir -p "$OUT/superseded" || exit 1
      archive="$(mktemp -d "$OUT/superseded/$stem.XXXXXXXX")" || exit 1
      for prior in "$OUT/pex/$stem.stderr" "$OUT/pex/$stem.json" "$OUT/pex/$stem.spice" "$OUT/pex/$stem"; do
        [ ! -e "$prior" ] || mv -- "$prior" "$archive/" || exit 1
      done
    fi
  fi
  # rc 0 pass, 4 = a failing or errored unit; the envelope is on stdout either way.
  target=$(python3 -I "$HERE/gen_requests.py" --target "$REQ/$stem.sp") || exit 1
  read -r cell PINS <<< "$target"
  $KLT_CLIENT pex --deck gf180mcu --top "$cell" --pins "$PINS" --tie-declared-pins \
    --pdk "$VARIANT" --pdk-root "$(dirname "$(dirname "$(dirname "$PDK_MODELDIR")")")" \
    -o "$OUT/pex/$stem.spice" --outdir "$OUT/pex/$stem" --backend "$BACKEND" "${WAIT[@]}" "${PEX_FLAGS[@]}" \
    --format json "$REPO/layout/gf180_io_ring.gds" "$REQ/$stem.json" > "$OUT/pex/$stem.json" 2> "$OUT/pex/$stem.stderr"
  RC=$?
  echo "gpio-pex: $stem: klt rc=$RC"
  case "$RC" in 0|4) ;; *) STATUS=1; echo "gpio-pex: pex failed for $stem (see $OUT/pex/$stem.stderr); not falling back to local" >&2 ;; esac
  check report || STATUS=1
done < "$OUT/requests.list"
echo "gpio-pex: output in $OUT"
exit $STATUS
