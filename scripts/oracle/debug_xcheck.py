#!/usr/bin/env python3
"""sharira's Debug models against rustc's own output, through the text its siblings recorded (port-parity.md §12).

    python3 -I -B scripts/oracle/debug_xcheck.py . [../pravash] [../selah]

sharira runs no Rust (ADR 001), so tests/golden/debug.tsv comes from rustsrc.py's models of core::fmt: debug_float for
an f32's or an f64's `{:?}`, debug_render for the derived layout. Two sibling ports recorded rustc's own text when they
still ran Rust, and this runs sharira's models over it:

- pravash 2.0.0's tests/golden/debug.tsv (frozen): `{:?}` of 2,565 f32s and 6,871 f64s; its types' derived Debug in
  both forms, `{:?}` and `{:#?}`: every all-f64 or all-integer struct row (its name and field names read from the
  recorded text),
  and FluidParticle, whose fields nest a tuple struct (glam's `DVec3(..)`), an integer and an array;
- selah 1.0.1's tests/golden/fmtf.tsv (tag 1.0.1): Rust's Display of 5,418 f32s and 6,612 f64s. Display and Debug
  take the same shortest digits with the same tie rule (an exact tie rounds up), so these check debug_float's digits
  over more values; the layouts differ only in their fixed rules.

A sibling that is not checked out is reported as unverified (exit 0); any difference exits 1. Reads no Rust and runs
none.
"""
import pathlib
import re
import struct
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import golden as g  # noqa: E402
import rustsrc as rs  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("-")]
root = pathlib.Path(args[0] if args else ".").resolve()
pravash = pathlib.Path(args[1] if len(args) > 1 else root.parent / "pravash").resolve()
selah = pathlib.Path(args[2] if len(args) > 2 else root.parent / "selah").resolve()


def tok_f(t):
    return struct.unpack("<d", struct.pack("<Q", int(t[2:], 16)))[0]


def tok_s(t):
    return g.unpct(t[2:]).decode("utf-8")


def rows(text):
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        fn, cls, ins, outs, *_ = line.split("\t")
        yield fn, ins.split(" "), outs.split(" ")


bad = 0
unverified = []


def fail(msg):
    global bad
    bad += 1
    if bad <= 20:
        print(msg)


debug_tsv = pravash / "tests/golden/debug.tsv"
if debug_tsv.exists():
    n32 = n64 = n_struct = n_particle = 0
    for fn, ins, outs in rows(debug_tsv.read_text()):
        if fn in ("f32::debug", "f64::debug"):
            width = 32 if fn == "f32::debug" else 64
            x = tok_f(ins[0])
            want, got = tok_s(outs[0]), rs.debug_float(x, width)
            if width == 32:
                n32 += 1
            else:
                n64 += 1
            if got != want:
                fail(f"{fn}({x!r}): rustc {want!r}, sharira's model {got!r}")
            continue
        if not fn.endswith("::debug") or len(outs) != 2 or not all(t.startswith("s:") for t in outs):
            continue
        plain, pretty = tok_s(outs[0]), tok_s(outs[1])
        if fn == "FluidParticle::debug" and len(ins) == 18:
            xs = [tok_f(t) if t.startswith("f:") else int(t[2:]) for t in ins]

            def vec3(o):
                return ("tuple", "DVec3", [("f64", xs[o]), ("f64", xs[o + 1]), ("f64", xs[o + 2])])

            v = ("struct", "FluidParticle", [
                ("position", vec3(0)), ("velocity", vec3(3)), ("acceleration", vec3(6)), ("density", ("f64", xs[9])),
                ("pressure", ("f64", xs[10])), ("mass", ("f64", xs[11])), ("phase", ("int", xs[12])),
                ("conformation", ("list", [("f64", xs[13]), ("f64", xs[14]), ("f64", xs[15])])),
                ("temperature", ("f64", xs[16])), ("fuel", ("f64", xs[17]))])
            n_particle += 1
        elif all(t.startswith("f:") for t in ins) or all(t.startswith("i:") for t in ins):
            m = re.fullmatch(r"(\w+) \{ (.*) \}", plain)
            if m is None:
                continue
            keys = re.findall(r"(?:^|, )(\w+): ", m.group(2))
            if len(keys) != len(ins) or "(" in m.group(2) or "[" in m.group(2):
                continue
            vals = [("f64", tok_f(t)) if t.startswith("f:") else ("int", int(t[2:])) for t in ins]
            v = ("struct", m.group(1), list(zip(keys, vals)))
            n_struct += 1
        else:
            continue
        if rs.debug_render(v, False) != plain:
            fail(f"{fn} {{:?}}: rustc {plain[:80]!r}, sharira's model {rs.debug_render(v, False)[:80]!r}")
        if rs.debug_render(v, True) != pretty:
            fail(f"{fn} {{:#?}}: rustc {pretty[:80]!r}, sharira's model {rs.debug_render(v, True)[:80]!r}")
    print(f"debug_xcheck: rustc's Debug, recorded by pravash: {n32} f32s, {n64} f64s, {n_struct} all-f64 or all-integer struct rows "
          f"and {n_particle} FluidParticle rows, each struct in {{:?}} and {{:#?}}: {bad} difference(s)")
else:
    unverified.append(f"{debug_tsv} (pravash's recorded Debug)")

if (selah / ".git").exists():
    before = bad
    text = subprocess.run(["git", "-C", str(selah), "show", "1.0.1:tests/golden/fmtf.tsv"], capture_output=True,
                          text=True, check=True).stdout
    per = {}
    for fn, ins, outs in rows(text):
        if not fn.endswith("::fmt"):
            continue
        width = 32 if fn.startswith("f32") else 64
        b = int(ins[0][2:], 16)
        x = struct.unpack("<f", struct.pack("<I", b))[0] if width == 32 else tok_f(ins[0])
        want, got = tok_s(outs[0]), rs.display_float(x, width)
        per[fn] = per.get(fn, 0) + 1
        if got != want:
            fail(f"{fn}({x!r}): rustc {want!r}, sharira's model {got!r}")
    print(f"debug_xcheck: Rust's Display, recorded by selah 1.0.1: {per.get('f32::fmt', 0)} f32s and "
          f"{per.get('f64::fmt', 0)} f64s: {bad - before} difference(s)")
else:
    unverified.append(f"{selah} (selah's recorded Display)")

for u in unverified:
    print(f"debug_xcheck: unverified: {u} not found")
sys.exit(1 if bad else 0)
