#!/usr/bin/env python3
"""Write the model-provenance lines of meta.txt from a record's own saved evidence.

    python3 -I staged_models.py <recorddir>

For each request listed in <recorddir>/requests.list, the model source path is the saved
request's `models.lib` and the staged source digest is the `source_sha256` of the `kind` ==
"library" entry of its klt/<stem>.json envelope (`environment.staged_model_inputs`). A field
the saved evidence does not carry is reported as `unavailable`. Nothing is read from the local
PDK install, so `run.sh --resume` under another PDK_ROOT reports what the fleet was given.
Requests that do not all agree are each listed instead of being collapsed to one value.
"""
import json
import os
import sys

UNAVAILABLE = "unavailable"


def field(obj, key):
    return obj.get(key) if isinstance(obj, dict) else None


def read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def library_digests(envelope):
    staged = field(field(envelope, "environment"), "staged_model_inputs")
    if not isinstance(staged, list):
        return set()
    shas = (field(e, "source_sha256") for e in staged
            if isinstance(e, dict) and field(e, "kind") == "library")
    return {s for s in shas if isinstance(s, str) and s}


def evidence(rec, stem):
    lib = field(field(read_json(os.path.join(rec, "requests", stem + ".json")), "models"), "lib")
    shas = library_digests(read_json(os.path.join(rec, "klt", stem + ".json")))
    return (lib if isinstance(lib, str) and lib else UNAVAILABLE,
            shas.pop() if len(shas) == 1 else UNAVAILABLE)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    rec = sys.argv[1]
    with open(os.path.join(rec, "requests.list")) as f:
        rows = [(stem, *evidence(rec, stem)) for stem in f.read().split()]
    head = "- models staged with each job (`stage_model_inputs`): "
    origin = ("source path from each saved request's `models.lib`, digest from its envelope's "
              "`staged_model_inputs` library entry (`source_sha256`)")
    if len({(lib, sha) for _, lib, sha in rows}) > 1:
        print(f"{head}the {len(rows)} requests of this record differ in source path or digest, so "
              f"each is listed; {origin}:")
        for stem, lib, sha in rows:
            print(f"  - `{stem}`: read from `{lib}` (sha256 `{sha}`)")
    else:
        lib, sha = rows[0][1:] if rows else (UNAVAILABLE, UNAVAILABLE)
        print(f"{head}read from `{lib}` (sha256 `{sha}`), the same in all {len(rows)} "
              f"request{'s' if len(rows) != 1 else ''} of this record; {origin}")


if __name__ == "__main__":
    main()
