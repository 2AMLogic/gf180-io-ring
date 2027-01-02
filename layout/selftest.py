#!/usr/bin/env python3
"""Guard and provenance tests for layout/regen.sh -- no test framework needed.

    python3 -I layout/selftest.py

Exercises layout/regen.sh in a temporary sandbox with a stub `klayout` on PATH
(never running the real generator and writing nothing into the repository). A
stub tests the version guard and envelope logic only; actual GDS reproduction
claims require a real KLayout binary.

Checks:
  1. Write mode at both tolerated-range endpoints (0.28.16 and 0.30.12) on the
     committed stream hash reproduces the committed envelope byte for byte,
     retaining original 0.28.16 provenance and preserving both reproduction
     records, with zero churn across repeated writes.
  2. Write mode at an in-range intermediate version (0.29.0 and 0.30.2, the
     latter guarding against lexicographic version comparison) preserves both
     existing records and appends the running release in numeric version order.
  3. Out-of-range versions (0.28.15, 0.28.9, 0.30.13), a failing `klayout -v`
     probe, and malformed/unreadable probe responses cause plain
     `layout/regen.sh` to exit nonzero before invoking the generator or opening
     `manifests/evidence/item2.json` for writing, with a diagnostic naming the
     detected version or probe failure and the supported range, leaving both
     GDS and envelope untouched.
  4. A geometry change (new GDS SHA-256) drops reproduction records tied to the
     old hash and records only the running release against the new hash.
  5. `--check` mode remains available with an out-of-range version (0.30.13)
     so a new release can be evaluated without touching the envelope.
  6. The envelope binds its producer and reproduction records to the current
     GDS. The original stream retains its producer and both historic records.
  7. A partial envelope write preserves the last complete file and its records
     across a retry.
"""
import errno
import hashlib
import json
import os
import re
import resource
import shutil
import stat
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
REGEN = os.path.join(HERE, "regen.sh")
ITEM2 = "manifests/evidence/item2.json"
GDS = "layout/gf180_io_ring.gds"

MIN_VER = "0.28.16"
MAX_VER = "0.30.12"
HISTORICAL_HASH = (
    "sha256:7e83c8f65378af65201414d4b12395bd2df5feaf63786c36164e44893bef2332"
)

STUB_KLAYOUT = r'''#!/usr/bin/env bash
set -euo pipefail
LOG="${KLAYOUT_STUB_LOG:?}"
if [ "${1:-}" = "-v" ]; then
  echo "version" >> "$LOG"
  if [ -n "${KLAYOUT_STUB_VER_ERR:-}" ]; then
    printf '%s\n' "$KLAYOUT_STUB_VER_ERR" >&2
  fi
  if [ -n "${KLAYOUT_STUB_VER_OUT+x}" ]; then
    printf '%s' "$KLAYOUT_STUB_VER_OUT"
  fi
  exit "${KLAYOUT_STUB_VER_RC:-0}"
fi
echo "gen:$*" >> "$LOG"
if [ -n "${KLAYOUT_STUB_GDS_PAYLOAD:-}" ]; then
  printf '%s' "$KLAYOUT_STUB_GDS_PAYLOAD" > layout/gf180_io_ring.gds
fi
exit 0
'''


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def make_sandbox(tmp: str, gds_bytes: bytes, envelope: dict) -> tuple[str, str, str]:
    root = tempfile.mkdtemp(prefix="layout-selftest-", dir=tmp)
    os.makedirs(os.path.join(root, "layout"))
    os.makedirs(os.path.join(root, "manifests", "evidence"))
    bindir = os.path.join(root, "bin")
    os.makedirs(bindir)

    regen_dst = os.path.join(root, "layout", "regen.sh")
    shutil.copy2(REGEN, regen_dst)
    os.chmod(regen_dst, 0o755)
    shutil.copy2(os.path.join(HERE, "pad_diodes.py"), os.path.join(root, "layout"))

    with open(os.path.join(root, "layout", "gen_ring.py"), "w", encoding="utf-8") as f:
        f.write("# stub placeholder\n")

    with open(os.path.join(root, "layout", "gf180_io_ring.gds"), "wb") as f:
        f.write(gds_bytes)

    with open(
        os.path.join(root, "manifests", "evidence", "item2.json"),
        "w",
        encoding="utf-8",
    ) as f:
        json.dump(envelope, f, indent=2)
        f.write("\n")

    stub_path = os.path.join(bindir, "klayout")
    with open(stub_path, "w", encoding="utf-8") as f:
        f.write(STUB_KLAYOUT)
    os.chmod(stub_path, 0o755)

    log_path = os.path.join(root, "klayout.log")
    return root, bindir, log_path


def run_regen(
    root: str,
    bindir: str,
    log_path: str,
    *,
    args: list[str] | None = None,
    ver_out: str | None = None,
    ver_err: str = "",
    ver_rc: int = 0,
    gds_payload: str | None = None,
    preexec_fn: Callable[[], None] | None = None,
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    if os.path.exists(log_path):
        os.unlink(log_path)
    env = os.environ.copy()
    env["PATH"] = bindir + os.pathsep + env.get("PATH", "")
    env["KLAYOUT_STUB_LOG"] = log_path
    env["KLAYOUT_STUB_VER_RC"] = str(ver_rc)
    if ver_out is not None:
        env["KLAYOUT_STUB_VER_OUT"] = ver_out
    else:
        env.pop("KLAYOUT_STUB_VER_OUT", None)
    if ver_err:
        env["KLAYOUT_STUB_VER_ERR"] = ver_err
    else:
        env.pop("KLAYOUT_STUB_VER_ERR", None)
    if gds_payload is not None:
        env["KLAYOUT_STUB_GDS_PAYLOAD"] = gds_payload
    else:
        env.pop("KLAYOUT_STUB_GDS_PAYLOAD", None)

    cmd = [os.path.join(root, "layout", "regen.sh")] + (args or [])
    proc = subprocess.run(
        cmd, env=env, capture_output=True, text=True, check=False,
        preexec_fn=preexec_fn,
    )
    calls: list[str] = []
    if os.path.exists(log_path):
        with open(log_path, encoding="utf-8") as f:
            calls = [line.strip() for line in f if line.strip()]
    return proc, calls


def make_seed_envelope(gds_hash: str) -> dict:
    return {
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
            "klayout_version": MIN_VER,
            "klayout_version_range": {"min": MIN_VER, "max": MAX_VER},
            "pdk": "open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7 (gf180mcuD)",
            "deck": None,
            "input": {
                "path": {"path": "layout/gf180_io_ring.gds", "scope": "repo"},
                "content_hash": gds_hash,
            },
            "regeneration": {
                "generator": "klayout -b -r layout/gen_ring.py",
                "regenerated_hash": gds_hash,
                "reproductions": [
                    {"klayout_version": MIN_VER, "regenerated_hash": gds_hash},
                    {"klayout_version": MAX_VER, "regenerated_hash": gds_hash},
                ],
            },
        },
    }


def gen_calls(calls: list[str]) -> list[str]:
    return [c for c in calls if c.startswith("gen:")]


def check_partial_write(root: str, bindir: str, log_path: str) -> list[str]:
    def limit_file_size():
        resource.setrlimit(resource.RLIMIT_FSIZE, (512, 512))

    envelope = Path(root, ITEM2)
    saved = envelope.read_bytes()
    # Retry at an endpoint so a lost intermediate record cannot be recreated.
    probe = f"KLayout {MAX_VER}\n"
    proc, calls = run_regen(root, bindir, log_path, ver_out=probe, preexec_fn=limit_file_size)
    errors = []
    if proc.returncode == 0 or len(gen_calls(calls)) != 2 or f"[Errno {errno.EFBIG}]" not in proc.stderr:
        errors.append(f"expected a short write after generation, got rc={proc.returncode}, {proc.stderr!r}")
    if envelope.read_bytes() != saved:
        errors.append("partial write damaged the previous envelope")
    if set(envelope.parent.iterdir()) != {envelope}:
        errors.append("partial write left a temporary file in the evidence directory")
    retry, _ = run_regen(root, bindir, log_path, ver_out=probe)
    if retry.returncode or envelope.read_bytes() != saved:
        errors.append(f"retry failed to preserve all three records, rc={retry.returncode}")
    return errors


def check_committed_envelope(root: str) -> list[str]:
    errors: list[str] = []
    with open(os.path.join(root, GDS), "rb") as f:
        actual_gds_hash = sha256_bytes(f.read())
    with open(os.path.join(root, ITEM2), encoding="utf-8") as f:
        env = json.load(f)
    prov = env.get("provenance") or {}
    producer = prov.get("klayout_version")
    expected_range = {"min": MIN_VER, "max": MAX_VER}
    if prov.get("klayout_version_range") != expected_range:
        errors.append(
            f"committed item2.json provenance.klayout_version_range={prov.get('klayout_version_range')!r}, expected {expected_range!r}"
        )
    regen = prov.get("regeneration") or {}
    if regen.get("regenerated_hash") != actual_gds_hash:
        errors.append("committed item2.json regenerated_hash does not match GDS")
    if (prov.get("input") or {}).get("content_hash") != actual_gds_hash:
        errors.append("committed item2.json input.content_hash does not match GDS")
    versions = set()
    records = regen.get("reproductions")
    if not isinstance(records, list):
        return errors + ["committed item2.json is missing its reproduction list"]
    for record in records:
        if not isinstance(record, dict) or record.get("regenerated_hash") != actual_gds_hash:
            errors.append(f"reproduction does not match the current GDS: {record!r}")
            continue
        version = record.get("klayout_version")
        if isinstance(version, str) and re.fullmatch(r"\d+\.\d+\.\d+", version):
            versions.add(version)
        else:
            errors.append(f"invalid KLayout reproduction version: {version!r}")
    if not isinstance(producer, str) or producer not in versions:
        errors.append(f"no reproduction for producer {producer!r} on the current GDS")
    if actual_gds_hash == HISTORICAL_HASH:
        if producer != MIN_VER or not {MIN_VER, MAX_VER}.issubset(versions):
            errors.append(
                f"historical GDS requires producer {MIN_VER} and reproductions from {MIN_VER} and {MAX_VER}"
            )
    return errors


def main() -> int:
    failures: list[str] = []

    # 1. Check committed envelope structure
    errs = check_committed_envelope(REPO)
    if errs:
        failures.append("committed-envelope: " + "; ".join(errs))
    else:
        print("ok [committed-envelope]: producer and reproduction records match the current GDS")

    seed_gds = b"dummy-gds-bytes-v1\n"
    seed_hash = sha256_bytes(seed_gds)
    seed_env = make_seed_envelope(seed_hash)
    seed_env_bytes = (json.dumps(seed_env, indent=2) + "\n").encode("utf-8")

    with tempfile.TemporaryDirectory() as tmp:
        # 2. Both endpoints preserve both records and are byte-stable across repeats
        for endpoint in (MIN_VER, MAX_VER):
            root, bindir, log_path = make_sandbox(tmp, seed_gds, seed_env)
            endpoint_ok = True
            for run_idx in (1, 2):
                proc, calls = run_regen(
                    root, bindir, log_path, ver_out=f"KLayout {endpoint}\n"
                )
                if proc.returncode != 0:
                    failures.append(
                        f"endpoint-{endpoint}-run{run_idx}: rc={proc.returncode}, stderr={proc.stderr.strip()!r}"
                    )
                    endpoint_ok = False
                    continue
                if len(gen_calls(calls)) != 2:
                    failures.append(
                        f"endpoint-{endpoint}-run{run_idx}: expected 2 generator calls, got {calls!r}"
                    )
                    endpoint_ok = False
                with open(
                    os.path.join(root, "manifests", "evidence", "item2.json"), "rb"
                ) as f:
                    got_bytes = f.read()
                if got_bytes != seed_env_bytes:
                    failures.append(
                        f"endpoint-{endpoint}-run{run_idx}: envelope drifted from expected bytes"
                    )
                    endpoint_ok = False
            if endpoint_ok:
                print(f"ok [endpoint-{endpoint}]: write x2 reproduces envelope byte-identically")

        # 3. Intermediate in-range versions (including 0.30.2 vs 0.30.12 numeric check)
        with open(os.path.join(REPO, GDS), "rb") as f:
            current_gds = f.read()
        current_hash = sha256_bytes(current_gds)
        for mid in ("0.29.0", "0.30.2"):
            root, bindir, log_path = make_sandbox(tmp, current_gds, make_seed_envelope(current_hash))
            proc, calls = run_regen(
                root, bindir, log_path, ver_out=f"KLayout {mid}\n"
            )
            if proc.returncode != 0:
                failures.append(
                    f"in-range-{mid}: rc={proc.returncode}, stderr={proc.stderr.strip()!r}"
                )
                continue
            with open(
                os.path.join(root, "manifests", "evidence", "item2.json"),
                encoding="utf-8",
            ) as f:
                got = json.load(f)
            prov = got.get("provenance") or {}
            regen = prov.get("regeneration") or {}
            if prov.get("klayout_version") != MIN_VER:
                failures.append(
                    f"in-range-{mid}: original producer overwritten to {prov.get('klayout_version')!r}"
                )
                continue
            repros = regen.get("reproductions") or []
            want_vers = [MIN_VER, mid, MAX_VER]
            got_vers = [r.get("klayout_version") for r in repros if isinstance(r, dict)]
            if got_vers != want_vers or any(
                r.get("regenerated_hash") != current_hash for r in repros
            ):
                failures.append(
                    f"in-range-{mid}: unexpected reproductions {repros!r}"
                )
            elif errors := check_committed_envelope(root):
                failures.append(f"in-range-{mid}: CI rejected updated envelope: {errors}")
            else:
                print(f"ok [in-range-{mid}]: preserved endpoints and recorded {mid} in version order")
                if errors := check_partial_write(root, bindir, log_path):
                    failures.append(f"partial-write-{mid}: " + "; ".join(errors))
                else:
                    print(f"ok [partial-write-{mid}]: short write and retry preserved all three records")

        # 4. Rejected writes: out-of-range, failed probe, malformed responses
        rejected_cases = [
            ("below-range-0.28.15", {"ver_out": "KLayout 0.28.15\n"}, ["0.28.15", MIN_VER, MAX_VER]),
            ("below-range-0.28.9", {"ver_out": "KLayout 0.28.9\n"}, ["0.28.9", MIN_VER, MAX_VER]),
            ("above-range-0.30.13", {"ver_out": "KLayout 0.30.13\n"}, ["0.30.13", MIN_VER, MAX_VER]),
            ("probe-failed", {"ver_out": "", "ver_err": "boom", "ver_rc": 1}, [MIN_VER, MAX_VER]),
            ("probe-empty", {"ver_out": ""}, [MIN_VER, MAX_VER]),
            ("probe-non-text", {"ver_out": os.fsdecode(b"\xff")}, ["unreadable", MIN_VER, MAX_VER]),
            ("probe-oversized-number", {"ver_out": "KLayout 0.30." + "9" * 5000}, [MIN_VER, MAX_VER]),
            ("probe-malformed-word", {"ver_out": "KLayout dev\n"}, ["KLayout dev", MIN_VER, MAX_VER]),
            ("probe-malformed-short", {"ver_out": "KLayout 0.30\n"}, ["KLayout 0.30", MIN_VER, MAX_VER]),
            ("probe-malformed-suffix", {"ver_out": "KLayout 0.30.12-rc1\n"}, ["0.30.12-rc1", MIN_VER, MAX_VER]),
            ("probe-missing-prefix", {"ver_out": "0.30.12\n"}, ["0.30.12", MIN_VER, MAX_VER]),
        ]
        for label, kwargs, needles in rejected_cases:
            root, bindir, log_path = make_sandbox(tmp, seed_gds, seed_env)
            gds_path = os.path.join(root, "layout", "gf180_io_ring.gds")
            env_path = os.path.join(root, "manifests", "evidence", "item2.json")
            # Make envelope read-only so any write-open fails visibly and check bytes + mtime
            os.chmod(env_path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
            env_mtime_before = os.stat(env_path).st_mtime_ns
            gds_mtime_before = os.stat(gds_path).st_mtime_ns
            try:
                proc, calls = run_regen(
                    root, bindir, log_path, gds_payload="MUTATED", **kwargs
                )
            finally:
                os.chmod(env_path, 0o644)

            case_errs: list[str] = []
            if proc.returncode == 0:
                case_errs.append("exited 0 instead of nonzero")
            if gen_calls(calls):
                case_errs.append(f"generator was invoked: {gen_calls(calls)!r}")
            diag = proc.stdout + proc.stderr
            for needle in needles:
                if needle not in diag:
                    case_errs.append(f"diagnostic missing {needle!r} (got {diag!r})")
            with open(gds_path, "rb") as f:
                if f.read() != seed_gds:
                    case_errs.append("GDS bytes changed")
            with open(env_path, "rb") as f:
                if f.read() != seed_env_bytes:
                    case_errs.append("item2.json bytes changed")
            if os.stat(gds_path).st_mtime_ns != gds_mtime_before:
                case_errs.append("GDS mtime changed")
            if os.stat(env_path).st_mtime_ns != env_mtime_before:
                case_errs.append("item2.json mtime changed")

            if case_errs:
                failures.append(f"{label}: " + "; ".join(case_errs))
            else:
                print(f"ok [{label}]: rc={proc.returncode}, 0 generator calls, files untouched")

        # 4b. Missing klayout binary on PATH
        root, _bindir, log_path = make_sandbox(tmp, seed_gds, seed_env)
        no_kl_bin = os.path.join(root, "no-klayout-bin")
        os.makedirs(no_kl_bin)
        for tool in ("env", "bash", "python3", "sha256sum", "cut", "cp", "mv", "dirname"):
            found = shutil.which(tool)
            if found:
                os.symlink(found, os.path.join(no_kl_bin, tool))
        gds_path = os.path.join(root, "layout", "gf180_io_ring.gds")
        env_path = os.path.join(root, "manifests", "evidence", "item2.json")
        os.chmod(env_path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        env_mtime_before = os.stat(env_path).st_mtime_ns
        gds_mtime_before = os.stat(gds_path).st_mtime_ns
        try:
            env = os.environ.copy()
            env["PATH"] = no_kl_bin
            proc = subprocess.run(
                [os.path.join(root, "layout", "regen.sh")],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
        finally:
            os.chmod(env_path, 0o644)
        diag = proc.stdout + proc.stderr
        if (
            proc.returncode == 0
            or MIN_VER not in diag
            or MAX_VER not in diag
            or os.stat(gds_path).st_mtime_ns != gds_mtime_before
            or os.stat(env_path).st_mtime_ns != env_mtime_before
        ):
            failures.append(
                f"probe-missing-binary: rc={proc.returncode}, diag={diag!r}"
            )
        else:
            print(f"ok [probe-missing-binary]: rc={proc.returncode}, files untouched")

        # 5. Geometry change drops stale reproduction claims from old hash
        new_payload = "dummy-gds-bytes-v2-changed-geometry\n"
        new_hash = sha256_bytes(new_payload.encode("utf-8"))
        root, bindir, log_path = make_sandbox(tmp, seed_gds, seed_env)
        proc, calls = run_regen(
            root,
            bindir,
            log_path,
            ver_out=f"KLayout {MAX_VER}\n",
            gds_payload=new_payload,
        )
        if proc.returncode != 0:
            failures.append(
                f"geometry-change: rc={proc.returncode}, stderr={proc.stderr.strip()!r}"
            )
        else:
            with open(
                os.path.join(root, "manifests", "evidence", "item2.json"),
                encoding="utf-8",
            ) as f:
                got = json.load(f)
            expected_new_repros = [
                {"klayout_version": MAX_VER, "regenerated_hash": new_hash}
            ]
            prov = got.get("provenance") or {}
            regen = prov.get("regeneration") or {}
            if prov.get("klayout_version") != MAX_VER:
                failures.append(
                    f"geometry-change: expected klayout_version={MAX_VER!r}, got {prov.get('klayout_version')!r}"
                )
            elif regen.get("reproductions") != expected_new_repros:
                failures.append(
                    f"geometry-change: old reproductions leaked: {regen.get('reproductions')!r}"
                )
            elif errors := check_committed_envelope(root):
                failures.append(f"geometry-change: CI rejected updated envelope: {errors}")
            else:
                print("ok [geometry-change]: new GDS hash drops old 0.28.16 evidence and records only running 0.30.12")

        # 6. --check mode allows out-of-range version without touching envelope
        root, bindir, log_path = make_sandbox(tmp, seed_gds, seed_env)
        env_path = os.path.join(root, "manifests", "evidence", "item2.json")
        os.chmod(env_path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        try:
            proc, calls = run_regen(
                root,
                bindir,
                log_path,
                args=["--check"],
                ver_out="KLayout 0.30.13\n",
                gds_payload=seed_gds.decode("utf-8"),
            )
        finally:
            os.chmod(env_path, 0o644)
        if proc.returncode != 0:
            failures.append(
                f"check-out-of-range: rc={proc.returncode}, stderr={proc.stderr.strip()!r}"
            )
        elif len(gen_calls(calls)) != 1:
            failures.append(
                f"check-out-of-range: expected 1 generator call, got {calls!r}"
            )
        else:
            with open(env_path, "rb") as f:
                if f.read() != seed_env_bytes:
                    failures.append("check-out-of-range: item2.json modified")
                else:
                    print("ok [check-out-of-range]: --check evaluates 0.30.13 without touching item2.json")

        # A failed copy may already have written a partial destination.
        root, bindir, log_path = make_sandbox(tmp, seed_gds, seed_env)
        copy_stub = os.path.join(bindir, "cp")
        with open(copy_stub, "w", encoding="utf-8") as f:
            f.write('#!/usr/bin/env bash\nprintf partial > "${!#}"\nexit 27\n')
        os.chmod(copy_stub, 0o755)
        proc, calls = run_regen(root, bindir, log_path, args=["--check"])
        with open(os.path.join(root, GDS), "rb") as f:
            if proc.returncode != 27 or calls or f.read() != seed_gds:
                failures.append("check-copy-failure: expected an early failure with intact GDS bytes")
            else:
                print("ok [check-copy-failure]: original GDS survived a partial copy")

    if failures:
        for msg in failures:
            print(f"FAIL: {msg}", file=sys.stderr)
        return 1
    print("selftest: all layout regen guard and provenance cases pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
