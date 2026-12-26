#!/usr/bin/env python3
"""Check the klt rule table of spec/io-ring.md against the committed DRC report.

    python3 -I spec/check_klt_coverage.py            # committed files, then negative controls
    python3 -I spec/check_klt_coverage.py --spec F   # check a scratch copy only

The rule table uses one line per row and ends at a blank line or EOF. Each row
must supply all cells. Indentation and optional outer pipes are accepted.
Each rule cell is an em dash or a list of backticked IDs separated by commas
or "and". Deck IDs may carry a DRM or dimension annotation. Unmodeled families
carry a rule count. Other text or markup in a rule list is an error.
Each listed ID must be in the matching list of the report's `coverage`.
In the other direction, every ESD, Dualgate, 5/6 V, guard-ring, tap-distance
and pad rule in those lists must be in the table, as must every unmodeled
COMP, Nwell, poly or LVPWELL rule
(`PL.9` as well as `PL.1_MV`).
Contact, metal and via rules are outside the table. A family such as
`DF.*_MV` (17 rules) stands for unmodeled `*_MV` rules and must count them.
A report with `voltage_domain_warnings` must have them cited by the spec.
The klt version, deck hash and clean status must agree with the report, and
the report's input hash must be that of the committed layout/gf180_io_ring.gds. The
DRM ids in parentheses are not checked: the report does not carry the mapping.
The spec and item 3 must agree on the 5/6 V tap distance and the row's status.
The rail-continuity row must quote the committed `klt erc` report (T1 item 11).
CI runs this through sim/characterization/selftest.py. Needs python3 only.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SPEC = REPO / "spec" / "io-ring.md"
ITEM3 = REPO / "manifests" / "evidence" / "item3.md"
REPORT = ITEM3.with_suffix("") / "io_ring.json"
ERC = REPO / "manifests" / "evidence" / "item11" / "io_ring.json"
GDS = REPO / "layout" / "gf180_io_ring.gds"
RAIL_ROW = "| `DVDD`/`DVSS`/core rail continuity"

COLUMNS = ("Checked, and passed on this layout",
           "In the deck, not applicable to this layout",
           "Not modeled by the deck (**gap**)")
LISTS = ("coverage.rules_checked", "coverage.inapplicable",
         "coverage.unmodeled_rules")
# Rules the table must list: deck ids for the first two, DRM names for the last.
DECK_SCOPE = re.compile(r"^(esd|dualgate|pad)\.|\.mv\.|\.tap_distance\.|guard_ring|latchup")
DRM_SCOPE = re.compile(r"^(ESD|GR|DV|DF|NW|PL|LPW|PAD)\.|_MV$|latchup")
RULE_ID = r"`([a-zA-Z0-9_.-]+)`"
DISTANCE = r"[0-9]+(?:\.[0-9]+)? µm"
DRM_ID = r"[A-Z]+\.[A-Za-z0-9]+(?:_[A-Za-z0-9]+)?"
DECK_NOTE = rf"(?:grid|{DISTANCE}|(?:all )?{DRM_ID}(?:, {DISTANCE})?)"
DECK_ENTRY = re.compile(rf"{RULE_ID}(?: \({DECK_NOTE}\))?")
GAP_ENTRY = re.compile(RULE_ID)
GAP_FAMILY = re.compile(r"`([A-Z]+\.\*_MV)` \(([0-9]+) rules?\)")
# A comma inside a DRM annotation does not introduce a new code span.
ENTRY_SEPARATOR = re.compile(r"(?:,[ \t]*|[ \t]+and[ \t]+)(?=`)")


def split_row(line):
    """Split explicit Markdown cells, allowing indentation and optional outer pipes."""
    if r"\|" in line:
        sys.exit(f"klt coverage: FAIL: escaped pipes are unsupported in the rule table: {line}")
    inner = line.strip(" \t").removeprefix("|").removesuffix("|")
    return [cell.strip() for cell in inner.split("|")]


def table_rows(text):
    """Read the rule table through its blank line or EOF, checking every row."""
    lines = iter(text.split("\n"))
    for line in lines:
        if all(c in line for c in COLUMNS):
            break
    else:
        sys.exit("klt coverage: FAIL: rule table not found")
    header = split_row(line)
    if any(header.count(c) != 1 for c in ("Rule area", *COLUMNS)):
        sys.exit(f"klt coverage: FAIL: malformed table header: {line}")
    separator = split_row(next(lines, ""))
    if len(separator) != len(header) or not all(re.fullmatch(r":?-+:?", c) for c in separator):
        sys.exit("klt coverage: FAIL: malformed rule table separator")
    rows = []
    for line in lines:
        if not line.strip(" \t"):
            break
        row = split_row(line)
        if len(row) != len(header):
            sys.exit(f"klt coverage: FAIL: malformed table row: {line}")
        rows.append(dict(zip(header, row)))
    return rows


def check_source(text, report):
    """The report must support the table's claim that the checks passed."""
    errors = []
    if (report.get("status") != "clean" or report.get("violation_count") != 0
            or "status `clean`" not in text):
        errors.append("DRC status: expected a clean report with zero violations")
    provenance = report["provenance"]
    version = f"`klt` `{provenance['klt_version']}`"
    if version not in text:
        errors.append(f"klt_version: the spec does not say {version}")
    quoted = re.findall(r"deck hash `(sha256:[0-9a-f]+)…`", text)
    deck = provenance["deck"]["content_hash"]
    if len(quoted) != 1 or not deck.startswith(quoted[0]):
        errors.append(f"deck hash: the spec does not quote {deck}")
    return errors


def check_stream(provenance, gds_hash):
    """The report must be of the committed layout stream."""
    if (provenance.get("input") or {}).get("content_hash") != gds_hash:
        return [f"input hash: the report is not of {GDS.name} ({gds_hash})"]
    return []


def check_tap_distance(text, item3, coverage):
    """The Dualgate warning gives the MV limit for both tap checks."""
    warnings = "\n".join(w["description"] for w in coverage["voltage_domain_warnings"])
    limits = re.findall(r"MV \((\d+) um\) selector", warnings)
    if len(limits) != 1:
        return ["5/6 V taps: expected one MV distance in the DRC warning"]

    deck = [" | ".join(row.values()) for row in table_rows(text)
            if row["Rule area"] == "Latch-up: tap distance, 5/6 V devices"]
    spacing = re.findall(r"(?m)^\| Tap spacing, 5/6 V devices.*", text)
    evidence = re.findall(r"(?m)^\| 5/6 V latch-up taps \|.*", item3)
    if len(deck) != 1 or len(spacing) != 1 or len(evidence) != 1:
        return ["5/6 V taps: expected one coverage and spacing row in the spec and one in item 3"]

    errors = []
    rules = r"`(comp\.tap_distance\.[^ `]+\.mv\.1)`"
    if set(re.findall(rules, deck[0])) != set(re.findall(rules, evidence[0])):
        errors.append("5/6 V taps: item 3 must list the same tap checks as the spec")
    for source, row in (("spec", deck[0]), ("item 3", evidence[0])):
        if re.findall(r"\b(\d+(?:\.\d+)?)\s*(?:µ|u)m\b", row) != limits:
            errors.append(f"5/6 V taps: {source} must give the deck's {limits[0]} µm limit")

    pending = r"pending: #\d+"
    if re.findall(pending, spacing[0]) != re.findall(pending, evidence[0]):
        errors.append("5/6 V taps: item 3 must match the spec row's pending status")
    return errors


def check_rails(text, erc):
    """The rail-continuity row must quote the committed ERC result."""
    rows = [l for l in text.splitlines() if l.startswith(RAIL_ROW)]
    if len(rows) != 1:
        return ["rail continuity: expected one table row"]
    supplies = {n["name"] for n in erc["nets"]
                if n["matched_islands"] == n["expected_islands"] == 1
                and not n["unlabelled_islands"]}
    if erc["erc_status"] != "clean" or supplies != {"DVDD", "DVSS", "VDD", "VSS"}:
        return ["rail continuity: the ERC report no longer supports the row"]
    quoted = (f"`klt erc` `{erc['provenance']['klt_version']}`",
              "`erc_status` `clean`", "item11/io_ring.json")
    return [f"rail continuity: the row does not say {q}"
            for q in quoted if q not in rows[0]]


def rule_entries(cell, *, unmodeled):
    """Consume the entire rule list so markup cannot hide or invent a claim."""
    if cell == "—":
        return
    if unmodeled:
        single = GAP_ENTRY
        body = cell
    else:
        single = DECK_ENTRY
        body = re.sub(rf", {DISTANCE} in the deck\Z", "", cell)
    for entry in ENTRY_SEPARATOR.split(body):
        if rule := single.fullmatch(entry):
            yield rule[1], None
        elif unmodeled and (family := GAP_FAMILY.fullmatch(entry)):
            yield family[1], int(family[2])
        else:
            raise ValueError(f"unsupported syntax in {cell!r}")


def check(text, coverage):
    """Return the disagreements between the spec text and the report."""
    reported = [set(coverage["rules_checked"]),
                {r["id"] for r in coverage["inapplicable"]},
                set(coverage["unmodeled_rules"])]
    errors = []
    warned = "coverage.voltage_domain_warnings"
    if coverage["voltage_domain_warnings"] and f"`{warned}`" not in text:
        errors.append(f"{warned}: in the report but not cited by the spec")
    rows = table_rows(text)
    for column, heading in enumerate(COLUMNS):
        listed = set()
        entries = []
        for row in rows:
            try:
                entries.extend(rule_entries(row[heading], unmodeled=column == 2))
            except ValueError as error:
                errors.append(f"rule list: {row['Rule area']}, column '{heading}': {error}")
                return errors
        for name, count in entries:
            if count is None:
                listed.add(name)
                if name not in reported[column]:
                    errors.append(f"{name}: in column '{COLUMNS[column]}' but "
                                  f"not in {LISTS[column]}")
                continue
            pattern = re.compile(re.escape(name).replace(r"\*", ".*"))
            family = {r for r in reported[column] if pattern.fullmatch(r)}
            listed |= family
            if count != len(family):
                errors.append(f"{name}: table counts {count}, {LISTS[column]} "
                              f"has {len(family)}")
        scope = DRM_SCOPE if column == 2 else DECK_SCOPE
        for rule in sorted(reported[column] - listed):
            if scope.search(rule):
                errors.append(f"{rule}: in {LISTS[column]} but not in column "
                              f"'{COLUMNS[column]}'")
    return errors


def expect(rule, errors, detail=""):
    # Not `assert`: python3 -O would skip the negative controls.
    if not any(e.startswith(rule + ":") and detail in e for e in errors):
        raise SystemExit(f"klt coverage: FAIL: control {rule}: {errors}")


def test_rule_table():
    """Exercise the table checks against a known pair, independent of live evidence."""
    passed = "pad.ongrid.1"
    inapplicable = "comp.separation.guard_ring_mk.1"
    gaps = ["ESD.6", "GR.3", "GR.11", "DV.6", "PL.9", "NW.2b_LV", "latchup_mk", "PAD.1", "PAD.2"]
    coverage = dict(rules_checked=[passed], inapplicable=[{"id": inapplicable}],
                    unmodeled_rules=gaps + ["DF.1_MV", "DF.2_MV"], voltage_domain_warnings=[])
    gap_cell = ", ".join(f"`{rule}`" for rule in gaps) + ", `DF.*_MV` (2 rules)"
    table = (f"| Rule area | {' | '.join(COLUMNS)} |\n"
             "|---|---|---|---|\n"
             f"| Sample | `{passed}` | `{inapplicable}` | {gap_cell} |\n")
    errors = check(table, coverage)
    if errors:
        raise SystemExit(f"klt coverage: FAIL: matching control: {errors}")
    for rule in (passed, inapplicable):
        expect(rule, check(table.replace(f"`{rule}`", "—"), coverage))
    for rule in gaps:
        expect(rule, check(table.replace(f"`{rule}`, ", ""), coverage))
    expect("DF.*_MV", check(table.replace("(2 rules)", "(1 rule)"), coverage))
    expect("DF.1_MV", check(table.replace(", `DF.*_MV` (2 rules)", ""), coverage))
    expect(inapplicable, check(table.replace(f"`{passed}`", f"`{inapplicable}`"), coverage))

    # A reader sees the plain ID and cannot see the commented-out ID.
    plain = table.replace(f"`{passed}`", f"`{passed}`, PAD.1")
    hidden = table.replace(", `GR.11`", "<!--, `GR.11` -->")
    expect("rule list", check(plain, coverage), "PAD.1")
    expect("rule list", check(hidden, coverage), "GR.11")

    # Both spellings render a final row with PAD.1 in the passed column.
    for row in ("Pad-opening size | `PAD.1` | — | — |",
                "  | Pad-opening size | `PAD.1` | — | — |"):
        expect("PAD.1", check(table + row, coverage))


def test_source():
    """Exercise provenance checks independently of the committed citation."""
    report = {
        "status": "clean",
        "violation_count": 0,
        "provenance": {
            "klt_version": "1.2.3",
            "deck": {"content_hash": "sha256:" + "0123456789abcdef" * 4},
        },
    }

    def citation(prefix):
        return f"`klt` `1.2.3`, deck hash `sha256:{prefix}…`, status `clean`."

    for prefix in ("01234567", "0123456789ab"):
        errors = check_source(citation(prefix), report)
        if errors:
            raise SystemExit(f"klt coverage: FAIL: matching source control: {errors}")
    text = citation("01234567")
    expect("deck hash", check_source(citation("ffffffff"), report))
    expect("klt_version", check_source(text.replace("1.2.3", "1.2.2"), report))
    expect("DRC status", check_source(text, dict(report, status="violations")))
    expect("DRC status", check_source(text, dict(report, violation_count=1)))


def selftest(text, item3, report, erc, gds_hash):
    """Check the rule table controls and the evidence cited alongside it."""
    test_rule_table()
    test_source()
    coverage, provenance = report["coverage"], report["provenance"]

    def refused(old, new, rule):
        if text.count(old) != 1:
            raise SystemExit(f"klt coverage: FAIL: control text not unique: {old}")
        mutated = text.replace(old, new)
        errors = check(mutated, coverage) + check_rails(mutated, erc)
        expect(rule, errors)

    # The report's voltage-domain warning dropped from the spec.
    refused("`coverage.voltage_domain_warnings`", "the report",
            "coverage.voltage_domain_warnings")
    # A layout stream that changed after the DRC run, or a report naming none.
    expect("input hash", check_stream(provenance, "sha256:" + "0" * 64))
    expect("input hash", check_stream(dict(provenance, input=None), gds_hash))
    # Reintroduce the old 5/6 V stand-in in the evidence summary.
    stale = item3.replace("15 µm", "20 um")
    expect("5/6 V taps", check_tap_distance(text, stale, coverage))
    stale = item3.replace("comp.tap_distance.psub.mv.1", "comp.tap_distance.psub.lv.1")
    expect("5/6 V taps", check_tap_distance(text, stale, coverage))
    stale = item3.replace("| 5/6 V latch-up taps |", "| 5/6 V latch-up taps | `pending: #0`")
    expect("5/6 V taps", check_tap_distance(text, stale, coverage))
    # A rail row that drops the ERC result, or outlives it.
    refused("`erc_status` `clean`, and", "to be confirmed, and", "rail continuity")
    expect("rail continuity",
           check_rails(text, dict(erc, erc_status="violations")))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", type=Path, default=SPEC)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    text = args.spec.read_text(encoding="utf-8")
    item3 = ITEM3.read_text(encoding="utf-8")
    report = json.loads(args.report.read_text(encoding="utf-8"))
    coverage, provenance = report["coverage"], report["provenance"]
    erc = json.loads(ERC.read_text(encoding="utf-8"))
    gds_hash = "sha256:" + hashlib.sha256(GDS.read_bytes()).hexdigest()
    errors = (check(text, coverage) + check_source(text, report)
              + check_tap_distance(text, item3, coverage)
              + check_stream(provenance, gds_hash) + check_rails(text, erc))
    for error in errors:
        print(f"klt coverage: FAIL: {error}", file=sys.stderr)
    if errors:
        return 1
    print("klt coverage: the spec table agrees with the DRC report")
    if args.spec == SPEC and args.report == REPORT:
        selftest(text, item3, report, erc, gds_hash)
        print("klt coverage: negative controls refused as expected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
