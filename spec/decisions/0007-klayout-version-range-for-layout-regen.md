# DR-0007: Tolerated KLayout version range and write guard for layout regeneration

**Status: Accepted** (operator ruling on #146, 2026-12-02 UTC, attended
`/fleet:decide` round `20261201-r23`, question `r23-io146`, option `a`).
Numbering note: `main` holds DR-0001–DR-0004 and DR-0006 (DR-0005 is reserved by
open PR #50), so the next unused number is 0007.

## Context

`manifests/evidence/item2.json` originally recorded provenance under KLayout
`0.28.16`, and `layout/README.md` pinned that single release. Fleet workers
provision KLayout `0.30.12` (host-wide tooling). Empirically, both KLayout
`0.28.16` (the original item-2 generation and the independent reproduction
reported in PR #192) and KLayout `0.30.12` (reproduced via
`layout/regen.sh --check` and `layout/regen.sh`) emit byte-identical
`layout/gf180_io_ring.gds` (`sha256:7e83c8f65378af65201414d4b12395bd2df5feaf63786c36164e44893bef2332`).

Previously, plain `layout/regen.sh` invoked `klayout -b -r layout/gen_ring.py`
twice before probing `klayout -v`, and then overwrote
`provenance.klayout_version` with the running release. That had two defects:

1. Regenerating on a `0.30.12` host silently overwrote the original `0.28.16`
   provenance rather than preserving append-only evidence.
2. Any unvetted KLayout release (or a failed/unreadable `klayout -v` probe) ran
   the generator and mutated the committed GDS and envelope without refusing.

## Decision

1. **Tolerated write range (policy):** `layout/regen.sh` accepts KLayout
   releases `0.28.16` through `0.30.12` inclusive for writing
   (`provenance.klayout_version_range` in `manifests/evidence/item2.json`). This
   policy range is distinct from the releases with recorded reproductions.
2. **Recorded reproductions (evidence):** Only releases actually observed to
   reproduce a stream are listed under `provenance.regeneration.reproductions`,
   with each entry binding `klayout_version` to its observed `regenerated_hash`.
   For the committed stream
   `sha256:7e83c8f65378af65201414d4b12395bd2df5feaf63786c36164e44893bef2332`, the
   two recorded releases are `0.28.16` (the original producer, retained in
   `provenance.klayout_version`) and `0.30.12`. Intermediate releases between
   `0.28.16` and `0.30.12` have no recorded reproduction unless and until run.
3. **Hash-tied provenance retention:** When write mode reproduces the same GDS
   SHA-256 already recorded in `manifests/evidence/item2.json`,
   `layout/regen.sh` retains `provenance.klayout_version` and every existing
   reproduction entry whose `regenerated_hash` matches that digest, merging in
   the running release in numeric version order. Writing with either endpoint
   (`0.28.16` or `0.30.12`) reproduces the committed stream and leaves the
   envelope byte-identical across repeated runs. If a future geometry change
   produces a different GDS SHA-256, `layout/regen.sh` drops all reproduction
   entries tied to the old hash and records only the running release against the
   new hash, so a changed stream cannot inherit evidence for an older one.
4. **Fail-closed write guard before generation:** Plain `layout/regen.sh`
   probes `klayout -v` and enforces `0.28.16 <= version <= 0.30.12` before the
   first generator invocation and before opening `manifests/evidence/item2.json`
   for writing. An out-of-range release, a failed `klayout -v` execution, or an
   unreadable/malformed version string exits nonzero with a diagnostic naming
   the detected version (or probe failure) and the supported range, leaving both
   `layout/gf180_io_ring.gds` and `manifests/evidence/item2.json` untouched.
5. **Unrestricted check mode:** `layout/regen.sh --check` remains a pure byte
   comparison against the committed GDS and never writes
   `manifests/evidence/item2.json`, so newer KLayout releases can be evaluated
   without relaxing the write guard.

## Alternatives considered

- **Re-pin to `0.30.12` only and overwrite `0.28.16`:** rejected. Replacing the
  original producer discards recorded evidence instead of retaining both
  reproductions.
- **Keep a single-version `0.28.16` pin and change worker provisioning:**
  rejected. The committed GDS is empirically byte-identical across `0.28.16` and
  `0.30.12`, so host-wide provisioning changes are unnecessary.
- **Warn instead of refusing on a version mismatch:** rejected. The operator
  ruling requires `layout/regen.sh` to refuse to write on a mismatch so
  unvetted releases cannot silently alter committed artifacts.

## Consequences

- `manifests/gf180-io-ring.json` pins item 2 by GDS bytes
  (`provenance.input.content_hash`), so enriching `manifests/evidence/item2.json`
  keeps item 2 graded `met` and leaves `manifests/gf180-io-ring.signoff.json`
  byte-identical.
- `layout/selftest.py` (chained from `sim/characterization/selftest.py` so CI
  runs it) tests the version guard, hash-tied provenance preservation/reset, and
  `--check` mode using a stub `klayout`. Stub runs test script logic only;
  actual reproduction claims require a real KLayout binary.
- No spec row, layout geometry, or other T1 item is changed. This record makes
  no ESD claim.
