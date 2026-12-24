#!/usr/bin/env bash
# Monte Carlo campaign for the own-design GPIO: input thresholds, hysteresis, pull-up/pull-down,
# VOL/VOH (spec/io-ring.md, GPIO electrical targets) -> `klt yield` evidence for T1 item 6.
#   sim/mc/run.sh                       cold start: 22 `klt sim` Monte Carlo requests (300 samples each)
#                                       on the batch fleet, the seeded known-bad variants, the two
#                                       switch controls, a repeat run, then `klt yield`;
#                                       writes records/<UTC stamp>/
#   sim/mc/run.sh --resume RECORD_DIR   finish an interrupted campaign: resubmit only the requests without a
#                                       report, then collect. A complete record is left as it is
#   sim/mc/run.sh --dry-run             generate, `klt sim --dry-run` each request, check seed determinism
#   sim/mc/run.sh --negative KIND       negative control, KIND: rx | pull | nostat. Exit 1: it failed as it must.
#                                       Exit 0: it did not fail. Exit 2: it could not be judged (collect.py refused it for
#                                       another reason, crashed, or found no pinned model), not counted
# Every request loads the model's `statistical` section with both statistics switches on, so each
# sample draws global (die-to-die) spread and device mismatch (DR-0010). The two switch controls
# (ctl-global, ctl-mismatch) keep one switch on each, on the five decks at 5 V and 25 C.
# origin.txt holds the time, commit and PDK pin the requests were prepared under, and origin.sha256 the digests
# of it and of the prepared inputs. A resume reports those, never its own, and refuses a record without them.
# Two klt installs are needed (see README.md): KLT_SIM must match the fleet runner's klt version
# (the fleet runner is pinned to klt 0.10.9, so it defaults to a throwaway uvx env pinned to it)
# and KLT_YIELD must carry the klt_yield_native extension (defaults to the same release with its
# `yield` extra). The grid is never run by looping ngspice here: every request goes to the Spot
# fleet with `--backend batch`. If a submit fails the run fails and says so; there is no local
# fallback.
# Exit 0: data valid and every row meets its target yield. Exit 3: data valid, a row misses its limit
# (the record says which; the spec is not relaxed). Exit 1: invalid data or a harness failure. Exit 2:
# usage, the environment check, or a negative control that could not be judged.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIM="$(dirname "$HERE")"
REPO="$(dirname "$SIM")"
KLT_SIM="${KLT_SIM:-uvx --from klayout-tools==0.10.9 klt}"; KLT_YIELD="${KLT_YIELD:-uvx --from klayout-tools[yield]==0.10.9 klt}"
# Each is a command line: split it into words once, without the shell's pathname expansion
# (a default carries `[yield]`), and run the arrays quoted from here on.
read -r -a SIM_CMD <<< "$KLT_SIM"; read -r -a YIELD_CMD <<< "$KLT_YIELD"
MODE=run; KIND=""
case "${1:-}" in
  "") ;;
  --dry-run) MODE=dry ;;
  --resume) MODE=resume; RESUME_DIR="${2:-}"
             [ -d "$RESUME_DIR/requests" ] || { echo "mc: usage: --resume needs an existing record dir" >&2; exit 2; } ;;
  --negative) MODE=neg; KIND="${2:-}"
               case "$KIND" in rx|pull|nostat) ;; *) echo "mc: usage: --negative rx|pull|nostat" >&2; exit 2 ;; esac ;;
  *) echo "usage: run.sh [--dry-run | --resume DIR | --negative rx|pull|nostat]" >&2; exit 2 ;;
esac

if [ "$MODE" = resume ]; then
  OUT="$(cd -- "$RESUME_DIR" && pwd)" || exit 1
  # record.txt is written last, so its result line marks a complete campaign: PASS, or ROWS_FAIL,
  # whose every row is measured.
  DONE="$(sed -n 's/^result=//p' "$OUT/record.txt" 2>/dev/null)"
  case "$DONE" in
    PASS|ROWS_FAIL)
      echo "mc: $OUT is complete (result=$DONE); nothing to resume, nothing changed"
      [ "$DONE" = PASS ] && exit 0 || exit 3 ;;
  esac
  (cd "$OUT" && sha256sum --check --status --strict origin.sha256) 2>/dev/null \
    || { echo "mc: FAIL: $OUT: origin.sha256 is missing or does not match the saved inputs, so the original campaign cannot be identified; start a new run" >&2
         exit 1; }
fi

ENVOUT="$("$SIM/check_env.sh")" || { echo "$ENVOUT"; exit 2; }
eval "$(printf '%s\n' "$ENVOUT" | sed "s/^\([A-Z_]*\)=\(.*\)$/\1='\2'/")"
# These are shell variables, not exported. collect.py is a child process that reads PDK_MODELDIR
# from the environment to hash the pinned model, so each call below passes it explicitly.
# PDK_ROOT is for check_env.sh only: with it set, klt leaves the netlist's design.ngspice include
# for the runner, whose PDK is the image's and not the pinned tree, and every unit dies on
# missing_include (sim/gpio-corners/README.md, "The pinned revision on the worker").
unset PDK_ROOT
GPIO="$REPO/design/gpio.spice"
[ -f "$GPIO" ] || { echo "mc: FAIL: missing $GPIO" >&2; exit 2; }
if [ "$MODE" != dry ]; then
  printf '%s' '{"measurements":[{"name":"x","samples":[1,2,3],"limits":{"min":0,"max":9}}]}' > "${TMPDIR:-/tmp}/mc-probe-$$.json"
  "${YIELD_CMD[@]}" yield "${TMPDIR:-/tmp}/mc-probe-$$.json" --format json >/dev/null 2>&1 \
    || { rm -f "${TMPDIR:-/tmp}/mc-probe-$$.json"; echo "mc: FAIL: KLT_YIELD ('$KLT_YIELD') cannot run klt yield (klt_yield_native missing?)" >&2; exit 2; }
  rm -f "${TMPDIR:-/tmp}/mc-probe-$$.json"
fi

if [ "$MODE" = run ]; then
  COMMIT="$(git -C "$REPO" rev-parse --verify HEAD)" || { echo "mc: FAIL: no commit to record for $REPO" >&2; exit 1; }
  STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
  OUT="$HERE/records/$STAMP"; mkdir -p "$OUT"
elif [ "$MODE" = resume ]; then
  origin() { sed -n "s/^$1=//p" "$OUT/origin.txt"; }
  STAMP="$(origin date_utc)"; COMMIT="$(origin repo_commit)"
  OPEN_PDKS="$(origin open_pdks)"; VARIANT="$(origin variant)"
else OUT="$(mktemp -d)"; fi

gen() {  # gen DIR [generator flags]: write requests, print the stems
  local d="$1"; shift
  python3 -I "$HERE/gen_requests.py" "$d" "$PDK_MODELDIR" "$GPIO" "$@"
}

submit() {  # submit REQDIR STEM REPORT: one request to the fleet, report to REPORT
  local rc art
  art="$OUT/art/$(basename "$1")/$2"
  [ -s "$3" ] && python3 -I -c "import json,sys; json.load(open(sys.argv[1]))" "$3" 2>/dev/null && return 0
  mkdir -p "$(dirname "$3")" "$art"
  # --wait-for-capacity 600: a launch refused at the fleet's capacity cap
  # (batch_no_capacity / batch_concurrency_cap) waits with backoff inside klt; nothing runs locally
  (cd "$1" && "${SIM_CMD[@]}" sim "$2.json" --backend batch --wait-for-capacity 600 --format json -o "$art" > "$3" 2> "${3%.json}.stderr"); rc=$?
  case "$rc" in
    0|3) # klt 0.10 also writes the report into its -o directory. REPORT is the copy the record
         # keeps, so the artifact copy goes when it is the same bytes (the batch receipt stays).
         if cmp -s "$art/report.json" "$3"; then rm -f "$art/report.json"; fi ;;
    *) echo "mc: batch submit of $2 exited $rc (see ${3%.json}.stderr); not falling back to local" >&2; rm -f "$3"; return 1 ;;
  esac
}

submit_group() {  # submit_group GROUP REPORTDIR: every request in $OUT/GROUP, reports to REPORTDIR
  local f rc=0
  [ -d "$OUT/$1" ] || return 0
  for f in "$OUT/$1"/*.json; do
    [ -e "$f" ] || continue
    submit "$OUT/$1" "$(basename "$f" .json)" "$2/$(basename "$f")" || rc=1
  done
  return $rc
}

if [ "$MODE" = dry ]; then
  STATUS=0
  gen "$OUT/requests" > "$OUT/requests.list" || exit 1
  gen "$OUT/neg-rx" --negative rx > /dev/null; gen "$OUT/neg-pull" --negative pull > /dev/null
  gen "$OUT/ctl-global" --control global > /dev/null; gen "$OUT/ctl-mismatch" --control mismatch > /dev/null
  gen "$OUT/nostat" --no-stat > /dev/null; gen "$OUT/again" > /dev/null
  for d in requests neg-rx neg-pull ctl-global ctl-mismatch nostat; do
    for f in "$OUT/$d"/*.json; do
      (cd "$OUT/$d" && "${SIM_CMD[@]}" sim --dry-run "$(basename "$f")") > "$OUT/dry-$d-$(basename "$f" .json).log" 2>&1 \
        || { echo "mc: FAIL: dry-run $d/$(basename "$f")" >&2; STATUS=1; }
    done
  done
  # same seed, same request -> identical derived per-sample seeds: on a regeneration, and in the
  # known-bad variants and the switch controls, which share the nominal request's seed
  s() { grep -h "rndseed=" "$1" | sed 's/^ *//'; }
  (cd "$OUT/again" && "${SIM_CMD[@]}" sim --dry-run xfer_5v_25C.json) > "$OUT/dry-again.log" 2>&1
  for other in dry-again.log dry-neg-rx-xfer_5v_25C.log dry-ctl-global-xfer_5v_25C.log dry-ctl-mismatch-xfer_5v_25C.log; do
    cmp -s <(s "$OUT/dry-requests-xfer_5v_25C.log") <(s "$OUT/$other") \
      || { echo "mc: FAIL: seeds differ between the nominal request and $other" >&2; STATUS=1; }
  done
  [ "$STATUS" = 0 ] && echo "mc: dry-run OK: $(wc -l < "$OUT/requests.list") requests valid, seeds reproducible ($OUT)"
  exit $STATUS
fi

if [ "$MODE" = neg ]; then
  mkdir -p "$OUT/klt"
  case "$KIND" in nostat) gen "$OUT/requests" --no-stat > "$OUT/requests.list" ;; *) gen "$OUT/requests" --negative "$KIND" > "$OUT/requests.list" ;; esac
  while read -r stem; do submit "$OUT/requests" "$stem" "$OUT/klt/$stem.json" || exit 1; done < "$OUT/requests.list"
  # The control failed as it must only on the one collector status that means its own failure:
  # 3 for rx and pull (a known-bad row misses its limit, the status of a nominal ROWS_FAIL), 1 for
  # nostat (refused). Every other status voids it: for rx and pull 1 is a refusal for another reason
  # (a bad request, report or deck, a yield failure, a control not detected) or a crash, and 2 is no
  # pinned model to check the decks against.
  PDK_MODELDIR="$PDK_MODELDIR" python3 -I "$HERE/collect.py" "$OUT" --yield-cmd "$KLT_YIELD" --negative "$KIND"; RC=$?
  WANT=3; [ "$KIND" = nostat ] && WANT=1
  case "$RC" in
    "$WANT") echo "mc: negative control $KIND failed as it must (collect rc=$RC)" >&2; exit 1 ;;
    0) echo "mc: NEGATIVE CONTROL $KIND DID NOT FAIL" >&2; exit 0 ;;
    1) echo "mc: FAIL: negative control $KIND is void: collect.py exited 1, a refusal for another reason or a crash (see above); not counted" >&2; exit 2 ;;
    *) echo "mc: FAIL: negative control $KIND is void: collect.py exited $RC, which is neither the failure it must show nor a pass; not counted" >&2; exit 2 ;;
  esac
fi

mkdir -p "$OUT/klt" "$OUT/art" "$OUT/repeat"
if [ "$MODE" = run ]; then
  gen "$OUT/requests" > "$OUT/requests.list" || { echo "mc: FAIL: request generation" >&2; exit 1; }
  cp "$GPIO" "$OUT/gpio.spice.nominal"
  gen "$OUT/neg-rx" --negative rx > /dev/null; gen "$OUT/neg-pull" --negative pull > /dev/null
  gen "$OUT/ctl-global" --control global > /dev/null; gen "$OUT/ctl-mismatch" --control mismatch > /dev/null
  (cd "$OUT" &&
    printf '%s\n' "date_utc=$STAMP" "repo_commit=$COMMIT" "open_pdks=$OPEN_PDKS" "variant=$VARIANT" > origin.txt &&
    sha256sum origin.txt requests.list gpio.spice.nominal requests/* neg-rx/* neg-pull/* ctl-global/* ctl-mismatch/* > origin.sha256
  ) || { echo "mc: FAIL: saving the origin of the campaign" >&2; exit 1; }
fi
SUBMITRC=0
while read -r stem; do submit "$OUT/requests" "$stem" "$OUT/klt/$stem.json" || SUBMITRC=1; done < "$OUT/requests.list"
for k in rx pull; do submit_group "neg-$k" "$OUT/negative" || SUBMITRC=1; done
for k in global mismatch; do submit_group "ctl-$k" "$OUT/control/$k" || SUBMITRC=1; done
# repeat run: the same request, resubmitted, must give identical samples (same seed, same engine build)
submit "$OUT/requests" pulldown_5v_25C "$OUT/repeat/pulldown_5v_25C.json" || SUBMITRC=1
REPRO=$(python3 -I - "$OUT/klt/pulldown_5v_25C.json" "$OUT/repeat/pulldown_5v_25C.json" <<'PY'
import json, sys
v = lambda p: [(c["corner_id"], [m["value"] for m in c["measurements"]]) for c in json.load(open(p))["corners"]]
try:
    a, b = v(sys.argv[1]), v(sys.argv[2])
    print("identical" if a == b and a else "DIFFERENT")
except Exception as e:
    print("unreadable")
PY
)
echo "mc: repeat run of pulldown_5v_25C: $REPRO"

# The record header names the section, the switches and the Monte Carlo settings that each group
# of requests actually carries, read from the generated requests: controls and known-bad variants
# included, never written out as fixed text.
if ! SHAPE="$(python3 -I - "$OUT" <<'PY'
import glob, json, os, re, sys
out = sys.argv[1]
for group in ("requests", "neg-rx", "neg-pull", "ctl-global", "ctl-mismatch"):
    reqs = sorted(glob.glob(os.path.join(out, group, "*.json")))
    if not reqs:
        continue
    shapes = set()
    for p in reqs:
        req = json.load(open(p))
        mc = req["monte_carlo"]
        sw = re.search(r"sw_stat_global=(\d+)\s+sw_stat_mismatch=(\d+)", open(p[:-5] + ".sp").read())
        shapes.add((tuple(s for e in req["corners"]["process"] for s in e["sections"]),
                    sw and (sw.group(1), sw.group(2)), mc["n"], mc["seed"], mc["vary"]))
    if len(shapes) != 1:
        sys.exit("requests in %s do not share one shape: %r" % (group, sorted(shapes)))
    sections, sw, n, seed, vary = shapes.pop()
    print("- %s (%d requests): sections `%s`; sw_stat_global=%s sw_stat_mismatch=%s; n=%s, seed=%s, vary=%s"
          % (group, len(reqs), "`, `".join(sections), sw[0], sw[1], n, seed, vary))
PY
)"; then echo "mc: FAIL: cannot describe the requests for the record header: $SHAPE" >&2; SUBMITRC=1; SHAPE="- (request shape not read: $SHAPE)"; fi
{ echo "- date (UTC): $STAMP"
  echo "- open_pdks revision (pinned, sim/toolchain.json): \`$OPEN_PDKS\`, variant \`$VARIANT\`"
  echo "- ngspice on the submitting host: \`$NGSPICE_VERSION\`"
  echo "- klt sim client: \`$("${SIM_CMD[@]}" --version 2>&1 | head -1)\` (batch fleet); klt yield: \`$("${YIELD_CMD[@]}" --version 2>&1 | head -1)\`"
  echo "- repo commit: \`$COMMIT\`; netlist: \`design/gpio.spice\` (copied per request as gpio.spice)"
  printf '%s\n' "$SHAPE"
  echo "- repeat run of \`pulldown_5v_25C\` (same request, resubmitted): $REPRO"; } > "$OUT/meta.txt"

PDK_MODELDIR="$PDK_MODELDIR" python3 -I "$HERE/collect.py" "$OUT" --yield-cmd "$KLT_YIELD"; CRC=$?
RESULT=INVALID; RC=1
if [ "$SUBMITRC" = 0 ] && [ "$REPRO" = identical ]; then
  case "$CRC" in 0) RESULT=PASS; RC=0 ;; 3) RESULT=ROWS_FAIL; RC=3 ;; esac
fi
{ echo "date_utc=$STAMP"; echo "open_pdks=$OPEN_PDKS"; echo "variant=$VARIANT"; echo "submit_rc=$SUBMITRC"; echo "repeat=$REPRO"
  echo "result=$RESULT"; } > "$OUT/record.txt.part" && mv -- "$OUT/record.txt.part" "$OUT/record.txt" || exit 1
case "$RESULT" in
  PASS) echo "record: $OUT"; echo "mc: PASS" ;;
  ROWS_FAIL) echo "record: $OUT"; echo "mc: data valid, some rows miss their target yield" ;;
  *) echo "mc: INVALID (record kept: $OUT)" >&2 ;;
esac
exit "$RC"
