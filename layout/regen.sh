#!/usr/bin/env bash
# Regenerate the ring GDS and the item-2 envelope, and prove reproducibility.
#   layout/regen.sh           # check KLayout version in 0.28.16..0.30.12,
#                             # regenerate twice, write manifests/evidence/item2.json
#   layout/regen.sh --check   # regenerate to a scratch copy; fail if it differs
set -euo pipefail
cd "$(dirname "$0")/.."

GDS=layout/gf180_io_ring.gds
ENVELOPE=manifests/evidence/item2.json
MIN_KLAYOUT_VERSION=0.28.16
MAX_KLAYOUT_VERSION=0.30.12

if [ $# -gt 1 ] || { [ $# -eq 1 ] && [ "$1" != "--check" ]; }; then
  echo "usage: layout/regen.sh [--check]" >&2
  exit 2
fi

if [ "${1:-}" = "--check" ]; then
  want=$(sha256sum "$GDS" | cut -d' ' -f1)
  # gen_ring.py reads ../design and writes the GDS beside its own source.
  scratch=$(mktemp -d)
  trap 'rm -rf -- "$scratch"' EXIT
  mkdir "$scratch/layout"
  cp layout/gen_ring.py "$scratch/layout/gen_ring.py"
  cp layout/pad_diodes.py "$scratch/layout/pad_diodes.py"
  ln -s "$PWD/design" "$scratch/design"
  (cd "$scratch" && klayout -b -r layout/gen_ring.py >/dev/null)
  got=$(sha256sum "$scratch/$GDS" | cut -d' ' -f1)
  [ "$want" = "$got" ] || { echo "layout is stale: committed $want, regenerated $got" >&2; exit 1; }
  echo "reproducible: sha256:$got"
  exit 0
fi

klayout_ver=$(python3 -I - "$MIN_KLAYOUT_VERSION" "$MAX_KLAYOUT_VERSION" "$ENVELOPE" <<'PY'
import re, subprocess, sys

min_s, max_s, env_path = sys.argv[1], sys.argv[2], sys.argv[3]
parse = lambda s: tuple(int(p) for p in s.split("."))
min_v, max_v = parse(min_s), parse(max_s)
range_desc = f"{min_s} through {max_s} (inclusive)"

def unreadable(detail):
    sys.exit(
        f"refusing to write: unreadable KLayout version probe output {detail}; "
        f"supported write range is {range_desc}. Use --check to compare bytes without writing."
    )

try:
    proc = subprocess.run(["klayout", "-v"], capture_output=True, encoding="utf-8", check=False)
except UnicodeDecodeError as exc:
    unreadable(str(exc))
except OSError as exc:
    print(
        f"refusing to write: failed to probe KLayout version ('klayout -v': {exc}); "
        f"supported write range is {range_desc}. Use --check to compare bytes without writing.",
        file=sys.stderr,
    )
    sys.exit(1)

if proc.returncode != 0:
    detail = (proc.stderr or proc.stdout).strip()
    suffix = f": {detail}" if detail else ""
    print(
        f"refusing to write: KLayout version probe failed ('klayout -v' exited {proc.returncode}{suffix}); "
        f"supported write range is {range_desc}. Use --check to compare bytes without writing.",
        file=sys.stderr,
    )
    sys.exit(1)

lines = proc.stdout.splitlines()
first_line = lines[0].strip() if lines else ""
m = re.match(r"^KLayout[ \t]+(\d+)\.(\d+)\.(\d+)$", first_line)
if not m:
    unreadable(repr(first_line) if first_line else "<empty>")

ver_s = ".".join(m.groups())
try:
    ver = parse(ver_s)
except ValueError as exc:
    unreadable(str(exc))
if not (min_v <= ver <= max_v):
    print(
        f"refusing to write: detected KLayout {ver_s} is outside the supported write range "
        f"{range_desc}. Use --check to compare bytes without updating {env_path}.",
        file=sys.stderr,
    )
    sys.exit(1)

print(ver_s)
PY
)

klayout -b -r layout/gen_ring.py >/dev/null
first=$(sha256sum "$GDS" | cut -d' ' -f1)
klayout -b -r layout/gen_ring.py >/dev/null
second=$(sha256sum "$GDS" | cut -d' ' -f1)
[ "$first" = "$second" ] || { echo "generator is not byte-stable" >&2; exit 1; }

python3 -I - "$second" "$klayout_ver" "$MIN_KLAYOUT_VERSION" "$MAX_KLAYOUT_VERSION" "$ENVELOPE" <<'PY'
import json, os, re, stat, sys, tempfile
from pathlib import Path

h = "sha256:" + sys.argv[1]
ver, min_s, max_s, env_path = sys.argv[2:6]
ver_re = re.compile(r"^\d+\.\d+\.\d+$")
parse = lambda s: tuple(int(p) for p in s.split("."))

repro_by_ver = {}
primary_kv = None

if os.path.exists(env_path):
    with open(env_path, encoding="utf-8") as f:
        existing = json.load(f)
        envelope_mode = stat.S_IMODE(os.fstat(f.fileno()).st_mode)
    old_prov = existing.get("provenance") or {}
    old_regen = old_prov.get("regeneration") or {}
    old_hash = old_regen.get("regenerated_hash")
    old_kv = old_prov.get("klayout_version")
    for entry in old_regen.get("reproductions") or []:
        if (
            isinstance(entry, dict)
            and isinstance(entry.get("klayout_version"), str)
            and ver_re.match(entry["klayout_version"])
            and entry.get("regenerated_hash") == h
        ):
            repro_by_ver[entry["klayout_version"]] = h
    if isinstance(old_kv, str) and ver_re.match(old_kv) and old_hash == h:
        repro_by_ver[old_kv] = h
    if isinstance(old_kv, str) and old_kv in repro_by_ver:
        primary_kv = old_kv
else:
    mask = os.umask(0)
    os.umask(mask)
    envelope_mode = 0o666 & ~mask

repro_by_ver[ver] = h
if primary_kv is None:
    primary_kv = ver

reproductions = [
    {"klayout_version": v, "regenerated_hash": repro_by_ver[v]}
    for v in sorted(repro_by_ver, key=parse)
]

env = {
    "schema_version": 1,
    "kind": "generic",
    "status": "pass",
    "t1_item": 2,
    "summary": (
        "T1 item 2 (Layout): committed ring GDS generated by "
        "layout/gen_ring.py; regenerated twice, byte-identical"
    ),
    "source": "layout/gf180_io_ring.gds",
    "provenance": {
        "klt_version": "0.8.0",
        "klayout_version": primary_kv,
        "klayout_version_range": {"min": min_s, "max": max_s},
        "pdk": "open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7 (gf180mcuD)",
        "deck": None,
        "input": {
            "path": {"path": "layout/gf180_io_ring.gds", "scope": "repo"},
            "content_hash": h,
        },
        "regeneration": {
            "generator": "klayout -b -r layout/gen_ring.py",
            "regenerated_hash": h,
            "reproductions": reproductions,
        },
    },
}

# The next run reads this history. Publish only after the buffered write closes.
staged = tempfile.NamedTemporaryFile(
    mode="w", encoding="utf-8", dir=os.path.dirname(env_path), delete=False
)
try:
    with staged:
        staged.write(json.dumps(env, indent=2) + "\n")
        os.fchmod(staged.fileno(), envelope_mode)
    os.replace(staged.name, env_path)
finally:
    Path(staged.name).unlink(missing_ok=True)
print("item2 envelope:", h)
PY
