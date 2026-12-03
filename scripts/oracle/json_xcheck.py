#!/usr/bin/env python3
"""sharira's JSON models against serde_json itself, through the text and decisions its siblings recorded (port-parity
§11).

    python3 -I -B scripts/oracle/json_xcheck.py . [../rasayan] [../selah] [../pravash]

sharira runs no Rust (ADR 001), so tests/golden/json.tsv and the codec rows come from gen.py's model of serde_json
1.0.154 and serde's derive. Three sibling ports recorded what serde_json itself wrote and decided, when they still ran
Rust; this runs sharira's models over every row of the kinds sharira's types hold and requires the same tokens:

- selah 1.0.1's tests/golden/fmtf.tsv (tag 1.0.1): `serde_json::to_string` of 5,418 f32 and 6,612 f64 values
  (`f32::to_json`, `f64::to_json`): the f32 tier's text is 1.x's, byte for byte;
- rasayan 2.0.1's tests/golden/json.tsv: f64, String, u32, usize and `[f64; 5]` both ways, an all-f64 struct
  (`MembranePermeability`) read by serde's derive, through sharira's struct model, and Rust's Display of 9,262 f64s
  (`f64::fmt`, which part 4's Debug writers build on). A read value is the correctly rounded
  one on both sides: where serde_json (without `float_roundtrip`) misreads one, rasayan's rows record the correct
  value and say so;
- pravash's unit-enum rows: serde_json reading its FlowRegime and BoundaryCondition (`"Name"`, `{"Name":null}` and
  refused shapes), through sharira's unit-variant model.

`char`, `i32` and `Option<f64>` rows are skipped: no sharira serde type holds one. A sibling that is not checked out is
reported as unverified (exit 0), as logging_xcheck.py does; any difference exits 1.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen  # noqa: E402
import golden as g  # noqa: E402
import rustsrc as rs  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("-")]
root = pathlib.Path(args[0] if args else ".").resolve()
rasayan = pathlib.Path(args[1] if len(args) > 1 else root.parent / "rasayan").resolve()
selah = pathlib.Path(args[2] if len(args) > 2 else root.parent / "selah").resolve()
pravash = pathlib.Path(args[3] if len(args) > 3 else root.parent / "pravash").resolve()


def rows(text):
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        fn, cls, ins, outs, *_ = line.split("\t")
        yield fn, ins.split(" "), outs.split(" ")


def tok_f(t):
    return g.from_bits(int(t[2:], 16))


def u64_of(n):
    return n + (1 << 64) if n < 0 else n


def same(ours, theirs):
    """Token lists equal; an `f:` NaN matches any NaN."""
    if len(ours) != len(theirs):
        return False
    for a, b in zip(ours, theirs):
        if a != b and not (a.startswith("f:") and b.startswith("f:") and tok_f(a) != tok_f(a) and tok_f(b) != tok_f(b)):
            return False
    return True


def floats_tok(vals):
    return [g.err("Deserialize").wire] if vals is None or None in vals else [g.f(x).wire for x in vals]


def read(fn, doc):
    """sharira's model of serde_json's reader `fn` on doc: the wire tokens."""
    if fn == "serde_json::from_slice<f64>":
        x = gen.json_read_float(doc, 64)
        return floats_tok(None if x is None else [x])
    if fn == "serde_json::from_slice<String>":
        s = gen.json_read_string(doc)
        return [g.err("Deserialize").wire if s is None else g.sb(s).wire]
    if fn in ("serde_json::from_slice<u32>", "serde_json::from_slice<usize>"):
        v = gen.json_read_uint(doc, 32 if fn.endswith("<u32>") else 64)
        return [g.err("Deserialize").wire if v is None else g.i(v - (1 << 64) if v >= 1 << 63 else v).wire]
    if fn not in ("serde_json::from_slice<[f64; 5]>", "serde_json::from_slice<MembranePermeability>"):
        return None
    try:
        v = gen.json_value(doc)
    except gen.JsonRefused:
        return floats_tok(None)
    if fn == "serde_json::from_slice<[f64; 5]>":
        if not isinstance(v, list) or len(v) != 5:
            return floats_tok(None)
        return floats_tok([gen.json_node_float(e, 64) for e in v])
    if fn == "serde_json::from_slice<MembranePermeability>":
        nodes = gen.serde_struct(v, ["p_na", "p_k", "p_cl"])
        return floats_tok(None if nodes is None else [gen.json_node_float(e, 64) for e in nodes])
    return None


WRITERS = {
    "serde_json::to_string<f64>": lambda ins: rs.json_float(tok_f(ins[0]), 64),
    "serde_json::to_string<String>": lambda ins: gen.json_str(g.unpct(ins[0][2:]).decode("utf-8")),
    "serde_json::to_string<u32>": lambda ins: str(int(ins[0][2:])),
    "serde_json::to_string<usize>": lambda ins: str(u64_of(int(ins[0][2:]))),
    "serde_json::to_string<[f64; 5]>": lambda ins: "[" + ",".join(rs.json_float(tok_f(t), 64) for t in ins) + "]",
    "f64::fmt": lambda ins: rs.display_float(tok_f(ins[0]), 64),
}
SKIPPED = ("<char>", "<i32>", "<Option<f64>>")

bad = 0
unverified = []
mapped = {}


def mapped_gap(doc, outs):
    """The BAYAN_GAPS reason a document serde_json read is refused for, or None."""
    if outs and outs[0].startswith("E:"):
        return None
    try:
        gen.json_value(doc)
    except gen.JsonRefused as e:
        return str(e) if str(e) in gen.BAYAN_GAPS else None
    return None


def report(label, per, diffs):
    global bad
    bad += diffs
    for fn in sorted(per):
        print(f"  {fn:<48} {per[fn]:>6} rows")
    print(f"json_xcheck: {sum(per.values())} of {label} against sharira's model: {diffs} difference(s)")


# selah: serde_json's float text.
if (selah / ".git").exists():
    text = subprocess.run(["git", "-C", str(selah), "show", "1.0.1:tests/golden/fmtf.tsv"], capture_output=True,
                          text=True, check=True).stdout
    per, diffs = {}, 0
    for fn, ins, outs in rows(text):
        if not fn.endswith("::to_json"):
            continue
        width = 32 if fn.startswith("f32") else 64
        b = int(ins[0][2:], 16)
        x = g.from_bits32(b) if width == 32 else g.from_bits(b)
        got = g.s(rs.json_float(x, width)).wire
        per[fn] = per.get(fn, 0) + 1
        if got != outs[0]:
            diffs += 1
            if diffs <= 10:
                print(f"DIFFERS  {fn}({ins[0]}): serde_json {outs[0]}, sharira's model {got}")
    report("selah 1.0.1's serde_json float rows", per, diffs)
else:
    unverified.append(f"{selah} (selah's float text)")

# rasayan: serde_json's writers and readers.
theirs = rasayan / "tests/golden/json.tsv"
if theirs.exists():
    per, diffs, skipped = {}, 0, 0
    for fn, ins, outs in rows(theirs.read_text()):
        if any(fn.endswith(s) for s in SKIPPED):
            skipped += 1
            continue
        if fn in WRITERS:
            want = [g.s(WRITERS[fn](ins)).wire]
        else:
            want = read(fn, g.unpct(ins[0][2:]))
            if want is None:
                diffs += 1
                print(f"NO MODEL  {fn}")
                continue
        per[fn] = per.get(fn, 0) + 1
        if not same(want, outs):
            gap = mapped_gap(g.unpct(ins[0][2:]), outs)
            if gap:
                mapped[gap] = mapped.get(gap, 0) + 1
                continue
            diffs += 1
            if diffs <= 20:
                print(f"DIFFERS  {fn}({ins[0][:70]}): serde_json {outs[:4]}, sharira's model {want[:4]}")
    report(f"rasayan's serde_json rows ({skipped} char, i32 and Option rows skipped)", per, diffs)
    for gap in sorted(mapped):
        print(f"json_xcheck: mapped (port-parity.md §11: bayan refuses, serde_json reads, in a member serde skips): "
              f"{mapped[gap]} row(s), {gap}")
else:
    unverified.append(f"{theirs} (rasayan's serde_json rows)")

# pravash: serde's unit variants.
UNIT_ENUMS = {"FlowRegime": ["Laminar", "Transitional", "Turbulent"],
              "BoundaryCondition": ["NoSlip", "FreeSlip", "Periodic"]}
if (pravash / "tests/golden").is_dir():
    per, diffs = {}, 0
    for path in sorted((pravash / "tests/golden").glob("*.tsv")):
        for fn, ins, outs in rows(path.read_text()):
            ty = fn.split("::")[0]
            if ty not in UNIT_ENUMS or fn != f"{ty}::from_json":
                continue
            names = UNIT_ENUMS[ty]
            try:
                k = gen.serde_unit(gen.json_value(g.unpct(ins[0][2:])), names)
            except gen.JsonRefused:
                k = None
            want = "E:Deserialize" if k is None else f"e:{ty}.{names[k]}"
            per[fn] = per.get(fn, 0) + 1
            if want != outs[0]:
                diffs += 1
                print(f"DIFFERS  {fn}({ins[0][:60]}): serde_json {outs}, sharira's model {want}")
    report("pravash's unit-variant rows", per, diffs)
else:
    unverified.append(f"{pravash}/tests/golden (pravash's unit-variant rows)")

for u in unverified:
    print(f"json_xcheck: unverified: {u} not found")
sys.exit(1 if bad else 0)
