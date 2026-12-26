"""Class F (1): sharira's f32 tier against Rust 1.2.0's own bits on x86_64 Linux, measured, never gated (port
plan §3.1, §6.1; ADR 005).

    python3 -I -B scripts/oracle/class_f.py --report .   # print the comparison
    python3 -I -B scripts/oracle/class_f.py --write .    # and record it in scripts/oracle/class_f.expected
    python3 -I -B scripts/oracle/class_f.py --check .    # the recorded comparison is reproduced (the gate; on a host
                                                         # with another glibc it is not compared)

The golden corpus is the reference: every row is the spec's formula with every operation and transcendental
correctly rounded (ADR 001). Rust 1.2.0 computed the same formulas with these differences on x86_64 Linux, all modelled
without Rust:
- its transcendentals are glibc's (`expf`, `logf`, `sinf`, `cosf`, `acosf`, `atan2f`, `powf`, and in its f64 islands
  and rasayan 1.2's energy model `pow`, `exp`, `log`, `expm1`, …), through `libm_model.py`;
- glam's `Quat`, `Vec4` and `Mat4` take its SSE2 path, through `glam_sse2.py`'s `REPLACES`;
- its JSON is read by serde_json 1.0.154 without `float_roundtrip` (1.2.0's Cargo.lock and its default features), which
  rounds a number more than once (`_read_float_1_2_0`), and which skips a member the type does not have unread
  (`_json_value_1_2_0`). There it passes three things sharira refuses (gen.py's SKIPPED_GAPS, ADR 004): a string or key
  that is not UTF-8, a lone surrogate escape, and a document nested past 512 levels. The reader modelled is
  `from_slice`; `from_str` cannot be given a text that is not UTF-8, and is the same reader for the rest.
One formula differs too: the bone strength, which sharira 2.2.0 took from another source (ADR 002 row 24).

This runs gen.py's own row builders a second time with exactly those substitutions, so 1.2.0's value of a row is
the reference model's formula in the reference model's order, with glibc's functions, glam's SSE2 operations and
serde_json's reader in place of the correctly rounded ones, the scalar path and sharira's reader. It compares each row
1.2.0 has (the f32 tier and its f64 islands; not the f64 tier, which 1.2.0 never had) with the corpus, by its function
and inputs:
- equal: the f32 tier gives 1.2.0's bits on that row;
- a float output different: by how many ulps at most;
- a text output different (Debug of a value computed from floats): listed, with the row;
- anything else different (a count, a flag, a phase, an integer, a None for a Some): a discrete flip, listed.
A row whose inputs the substitution changed (a builder that draws from a computed value) is counted apart.

Nothing here runs Rust (ADR 001). Stdlib, the oracle's modules, and glibc through ctypes (libm_model.py).
"""
import collections
import ctypes
import pathlib
import re
import sys

sys.dont_write_bytecode = True
_here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_here))
import gen  # noqa: E402
import glam as gl  # noqa: E402
import glam_sse2  # noqa: E402
import libm_model  # noqa: E402
import mpfr_ref  # noqa: E402

EXPECTED = _here / "class_f.expected"

# The rows 1.2.0 has no counterpart of: the f64 tier's (a type or module named with 64, glam's D types and f64 path,
# the f64 constants) and its primitives that 1.2.0 never calls in f64 (only `powf` is an f64 island's). The JSON rows of
# glam's D types stay in: 1.2.0 re-exports those types through hisab, and serde_json reads them.
F64_TIER = re.compile(r"^D[A-Z]|[A-Za-z]{2,}64(::|>)|^glam::f64::|^const64$|^f64::(exp|ln|sin|cos|sin_cos|acos|atan2)$")


def _glibc64(name, nargs):
    fn = getattr(libm_model._libm, name)
    fn.argtypes = [ctypes.c_double] * nargs
    fn.restype = ctypes.c_double
    return lambda *a: float(fn(*a))


# The builders' input-drawing helpers (gen.py's, nested ones included): whatever they compute is a row's input, which
# 1.2.0 receives as data, so it keeps the reference's functions. A row's output is computed outside them.
DRAW = {"sk_random", "jt_draws", "pose_draw_quat", "pose_draw", "al_draws", "mo_draw", "fk_tests_skeletons",
        "fk_root_draw", "fk_cases", "ik_skeletons", "ik_chains_of", "ik_two_bone_chains", "ik_two_bone_targets",
        "mu_draw", "fs_draw", "mc_draw", "ga_draw", "gc_draw", "so_draws", "unit3", "unit_quat", "unit", "quat",
        "mat4_rt", "mat4_any", "v3", "comp", "gimbal_quat", "near_pair"}


def _drawing():
    """1 while gen.py is drawing a row's inputs: a frame of a DRAW helper is on the stack, or a builder (`…_rows`) calls
    `ik_geometry` itself (to place targets from a chain's reach; the solvers' own calls are under test)."""
    f = sys._getframe(2)
    while f is not None:
        name = f.f_code.co_name
        if name in DRAW and f.f_code.co_filename.endswith("gen.py"):
            return True
        if name == "ik_geometry" and f.f_back is not None and f.f_back.f_code.co_name.endswith("_rows"):
            return True
        f = f.f_back
    return False


def _dual(ref, alt):
    """alt (1.2.0's) for a row's output, ref (the reference's) while drawing its inputs."""
    return lambda *a: ref(*a) if _drawing() else alt(*a)


def _yield_1_2_0(dn):
    """`bone_density_to_yield_strength` as bridge.rs:183 has it: 0 for ρ <= 0, else 137e6 × (ρ/1000)^1.88."""
    if dn <= 0.0:
        return 0.0
    return gen.br_lit("137.0e6") * mpfr_ref.pow(dn / gen.br_lit("1000.0"), gen.br_lit("1.88"))


# A string or key that serde_json skips but cannot read. It is no str, so every reader of gen.py's refuses it.
UNREADABLE = object()
SURROGATE = re.compile("[\ud800-\udfff]")
NUMBER_PARTS = re.compile(r"(-?)([0-9]+)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?")


def _json_value_1_2_0(doc):
    """gen.json_value as serde_json 1.0.154 reads a document from bytes (`Deserializer::ignore_value`, `ignore_str` and
    `ignore_escape`): a member the type does not have must be well-formed JSON, but its strings are not decoded and its
    nesting has no limit. A string or key that would not decode is UNREADABLE in the tree: refused where a type reads it
    and passed where one skips it. A byte that is not UTF-8 decodes to a lone surrogate here, as a lone surrogate escape
    does; outside a string it is not JSON."""
    import json

    def constant(name):
        raise gen.JsonRefused(name)

    try:
        v = json.loads(doc.decode("utf-8", "surrogateescape"), parse_constant=constant, parse_int=gen.JNum,
                       parse_float=gen.JNum, object_pairs_hook=lambda ps: ("obj", [list(p) for p in ps]))
    except ValueError:
        raise gen.JsonRefused("not JSON")
    root = [v]
    boxes = [root]                      # the tree's lists: an array, or a member's key and value
    while boxes:
        box = boxes.pop()
        for k, x in enumerate(box):
            if isinstance(x, str) and SURROGATE.search(x):
                box[k] = UNREADABLE
            elif isinstance(x, list):
                boxes.append(x)
            elif isinstance(x, tuple):
                boxes.extend(x[1])
    return root[0]


def _read_float_1_2_0(doc, width):
    """gen.json_read_float as serde_json 1.0.154 reads a number without its `float_roundtrip` feature, 1.2.0's own build
    (`Deserializer::parse_integer` to `f64_from_parts`): the digits that fit a u64, as a binary64, times or over a power
    of ten that is one too, each step rounded; then narrowed for an f32. An integer that fits is its exact value,
    rounded once. None where serde_json refuses the text."""
    t = gen.json_number_text(doc)
    if t is None:
        return None
    sign, whole, frac, exp = NUMBER_PARTS.fullmatch(t).groups()
    n = int(whole)
    if frac is None and exp is None and n < 1 << 64 and not (sign and (n == 0 or n > 1 << 63)):
        return gen.rs.decimal_to(t, width)
    sig = scale = 0
    for k, c in enumerate(whole):
        if sig * 10 + int(c) >= 1 << 64:
            scale = len(whole) - k
            break
        sig = sig * 10 + int(c)
    for c in frac or "":
        if sig * 10 + int(c) >= 1 << 64:
            break
        sig, scale = sig * 10 + int(c), scale - 1
    scale, f = scale + int(exp or 0), float(sig)
    while f and scale < -308:
        f, scale = f / 1e308, scale + 308
    if f and scale > 308:
        return None
    if f:
        f = f * float(f"1e{scale}") if scale >= 0 else f / float(f"1e{-scale}")
    if f == float("inf"):
        return None
    f = -f if sign else f
    return f if width == 64 else mpfr_ref.f32(f)


def _struct_1_2_0(ref):
    """ref (gen.serde_struct_opt), refusing an object with an UNREADABLE key: serde's derive reads each key of a struct
    to tell a field from an unknown member."""
    return lambda v, names, optional: (None if isinstance(v, tuple) and any(k is UNREADABLE for k, _ in v[1])
                                       else ref(v, names, optional))


def as_1_2_0():
    """Swaps the reference's correctly rounded functions for glibc's, glam's scalar path for its SSE2 order, and the
    bone strength and the JSON reader for 1.2.0's, in place, for every computation but the drawing of inputs: every model
    built after this computes 1.2.0's x86_64 bits."""
    gen.br_yield = _yield_1_2_0
    gen.json_value = _json_value_1_2_0
    gen.json_read_float = _read_float_1_2_0
    gen.serde_struct_opt = _struct_1_2_0(gen.serde_struct_opt)
    G = libm_model.glibc
    T = gen.T32
    for attr, name in (("exp", "expf"), ("log", "logf"), ("sin", "sinf"), ("cos", "cosf"), ("acos", "acosf"),
                       ("atan2", "atan2f")):
        setattr(T, attr, _dual(getattr(T, attr), G[name]))
    for name in ("expf", "logf", "sinf", "cosf", "acosf", "atan2f", "powf"):
        setattr(mpfr_ref, name, _dual(getattr(mpfr_ref, name), G[name]))
    mpfr_ref.pow = _dual(mpfr_ref.pow, G["pow"])
    for name, n in (("exp", 1), ("log", 1), ("expm1", 1), ("sin", 1), ("cos", 1), ("acos", 1), ("atan2", 2)):
        setattr(mpfr_ref, name, _dual(getattr(mpfr_ref, name), _glibc64(name, n)))
    for name, sse in glam_sse2.REPLACES.items():
        orig = getattr(gl, name)

        def route(*args, _sse=sse, _orig=orig):
            if getattr(args[0], "width", None) == 32 and not _drawing():
                return _sse(*args)
            return _orig(*args)
        setattr(gl, name, route)


def _rows(lines):
    """[(module row's fn, its inputs, its outputs, its line number)] of a golden file's text, in order."""
    out = []
    for k, line in enumerate(lines, 1):
        if line.startswith("#") or not line.strip():
            continue
        fn, _cls, ins, outs = line.split("\t")[:4]
        out.append((fn, ins, outs, k))
    return out


def _float(tok):
    if tok.startswith("g:"):
        return int(tok[2:], 16), 32
    if tok.startswith("f:"):
        return int(tok[2:], 16), 64
    return None


def _nan(b, w):
    return (b & 0x7FFFFFFF) > 0x7F800000 if w == 32 else (b & 0x7FFFFFFFFFFFFFFF) > 0x7FF0000000000000


def _ordered(b, w):
    """The bits as an integer that orders like the floats (for a distance in ulps)."""
    sign = 1 << (w - 1)
    return -(b & (sign - 1)) if b & sign else b


def _value(b, w):
    return mpfr_ref.from_bits32(b) if w == 32 else mpfr_ref.from_bits(b)


def compare(ref_outs, got_outs):
    """(None) when equal; ('ulp', n, d) when only float outputs differ, n the largest distance in ulps and d in value;
    ('flip', how) else."""
    a, b = ref_outs.split(), got_outs.split()
    if len(a) != len(b):
        return ("flip", f"{len(a)} outputs against {len(b)}")
    worst = 0
    absd = 0.0
    for x, y in zip(a, b):
        if x == y:
            continue
        fx, fy = _float(x), _float(y)
        if x.startswith("s:") and y.startswith("s:"):
            return ("text", "a text that prints floats differs")
        if fx is None or fy is None or fx[1] != fy[1]:
            return ("flip", f"{x} against {y}")
        if _nan(*fx) and _nan(*fy):
            continue
        if _nan(*fx) or _nan(*fy):
            return ("flip", f"{x} against {y}")
        worst = max(worst, abs(_ordered(*fx) - _ordered(*fy)))
        vx, vy = _value(*fx), _value(*fy)
        if vx != vy and abs(vx) != float("inf") and abs(vy) != float("inf"):
            absd = max(absd, abs(vx - vy))
    return None if worst == 0 else ("ulp", worst, absd)


def measure(root):
    """{fn: [rows compared, rows equal, rows off by ulps, the largest ulps, flips, inputs changed, [examples and every
    flip and text], the largest difference in value, texts]} over every module, each row of 1.2.0's against the corpus
    at root."""
    golden = pathlib.Path(root) / "tests" / "golden"
    as_1_2_0()
    stats = collections.OrderedDict()
    for name, build in gen.MODULES:
        ref = collections.defaultdict(list)
        for fn, ins, outs, line in _rows((golden / f"{name}.tsv").read_text().splitlines()):
            ref[(fn, ins)].append((outs, line))
        seen = collections.Counter()
        text = build().render(gen.MPFR, gen.REGENERATE)
        for fn, ins, outs, _line in _rows(text.splitlines()):
            if F64_TIER.search(fn):
                continue
            st = stats.setdefault(fn, [0, 0, 0, 0, 0, 0, [], 0.0, 0])
            k = seen[(fn, ins)]
            seen[(fn, ins)] += 1
            refs = ref.get((fn, ins), [])
            if k >= len(refs):
                st[5] += 1
                continue
            st[0] += 1
            d = compare(refs[k][0], outs)
            where = f"tests/golden/{name}.tsv:{refs[k][1]}"
            if d is None:
                st[1] += 1
            elif d[0] == "ulp":
                st[2] += 1
                st[3] = max(st[3], d[1])
                st[7] = max(st[7], d[2])
                if len(st[6]) < 2:
                    st[6].append(f"{where}: {d[1]} ulp, {d[2]:.3g}")
            elif d[0] == "text":
                st[8] += 1
                st[6].append(f"{where}: {d[1]}")
            else:
                st[4] += 1
                st[6].append(f"{where}: flip, the reference's {d[1]}")
        print(f"class_f: {name} done", file=sys.stderr, flush=True)
    return stats


def render(stats):
    """The recorded comparison: a line per function with any row that differs, then the totals."""
    lines = ["# class F (1): sharira's f32 tier against Rust 1.2.0's x86_64 bits (glibc "
             f"{libm_model.GLIBC}, glam's SSE2 order), each row of 1.2.0's in the golden corpus.",
             "# Regenerate: python3 -I -B scripts/oracle/class_f.py --write .",
             "# fn\trows\tequal\toff_by_ulps\tmax_ulps\tmax_abs\ttexts\tflips\tinputs_changed"]
    tot = [0, 0, 0, 0, 0, 0]
    for fn, st in stats.items():
        n, eq, ulp, mx, flips, changed, _, absd, texts = st
        tot = [tot[0] + n, tot[1] + eq, tot[2] + ulp, tot[3] + texts, tot[4] + flips, tot[5] + changed]
        if ulp or flips or changed or texts:
            lines.append(f"{fn}\t{n}\t{eq}\t{ulp}\t{mx}\t{absd:.3g}\t{texts}\t{flips}\t{changed}")
    lines.append(f"# total\t{tot[0]}\t{tot[1]}\t{tot[2]}\t-\t-\t{tot[3]}\t{tot[4]}\t{tot[5]}")
    for fn, st in stats.items():
        for ex in st[6]:
            if ": flip," in ex or ": a text" in ex:
                lines.append(f"# {fn}: {ex}")
    return "\n".join(lines) + "\n"


def main(argv):
    if len(argv) < 2 or argv[1] not in ("--report", "--write", "--check"):
        print(__doc__)
        return 2
    root = argv[2] if len(argv) > 2 else "."
    stats = measure(root)
    text = render(stats)
    if argv[1] == "--report":
        print(text, end="")
        for fn, st in stats.items():
            if st[6]:
                print(f"  {fn}:")
                for ex in st[6]:
                    print(f"      {ex}")
        return 0
    if argv[1] == "--write":
        EXPECTED.write_text(text)
        print(f"class_f: wrote {EXPECTED.relative_to(pathlib.Path(root).resolve())}")
        return 0
    want = EXPECTED.read_text() if EXPECTED.exists() else ""
    recorded = want.split("(glibc ", 1)[1].split(",", 1)[0] if "(glibc " in want else None
    if recorded is not None and recorded != libm_model.GLIBC:
        print(f"class_f --check: recorded with glibc {recorded}; this host has glibc {libm_model.GLIBC}, whose "
              "misroundings may differ: not compared (measured, never gated)")
        return 0
    ok = want == text
    total = [ln for ln in text.splitlines() if ln.startswith("# total")][0].split("\t")
    print(f"class_f --check: {'reproduced' if ok else 'differs from'} scripts/oracle/class_f.expected ({total[1]} "
          f"rows of 1.2.0's: {total[2]} equal, {total[3]} off in float bits, {total[6]} texts, {total[7]} flips)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
