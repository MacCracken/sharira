"""Class F (2): sharira's f64 tier against its f32 tier, on the f32 tier's own rows, measured, never gated (port plan
§3.2, §6.1; ADR 005).

    python3 -I -B scripts/oracle/class_f2.py --report .   # print the comparison
    python3 -I -B scripts/oracle/class_f2.py --write .    # and record it in scripts/oracle/class_f2.expected
    python3 -I -B scripts/oracle/class_f2.py --check .    # the recorded comparison is reproduced (the gate)

The golden corpus (tests/golden/, gen.py --write) gives each tier its own rows, and the f64 tier's draw their own
binary64 inputs, so a row of one tier has no twin in the other on the same inputs. This makes one: every row of the
f32 tier's whose function has an f64 twin in the corpus (`Muscle::force_at` and `Muscle64::force_at`, `Quat::slerp`
and `DQuat::slerp`, `f32::exp` and `f64::exp`) is rewritten under the twin's name with its binary32 inputs widened
exactly to binary64, into build/class_f2/root/tests/golden/. The parity harness (tests/parity.tcyr), built as `cyrius
test` builds it and run there with SHARIRA_PARITY_DUMP set, replays those rows through the f64 tier, the library
itself, and prints what each returned. Each row's f64 outputs are then compared with the f32 tier's outputs from the
corpus (which the f32 tier reproduces at 0 ulp on every target):
- equal: each binary32 output is the f64 tier's output rounded to binary32 (the f32 tier lost nothing more);
- off: a float output is further from it, by how many binary32 ulps at most, and by how much in value;
- a text output different: listed;
- anything else different (a count, a flag, a phase, an error, a None for a Some, a different number of outputs):
  a discrete flip, listed with its golden file and line.
Each flip is given its cause where one of these checks finds it (the record lists every flip with it):
- `range`: an input or either tier's output whose square leaves binary32's normal range (|x| >= 2^64 or a nonzero
  |x| < 2^-63) or that is not finite: f32 overflows or underflows where f64 does not;
- `phase`: a gait row whose time lies within one binary32 ulp (of the cycle count) of a touchdown, a lift-off or a
  cycle boundary for one of its limbs, computed exactly;
- `reach`: an IK solver's verdict (a pose against None) on a goal within 32 binary32 ulps (relative) of the f64 tier's
  own reach threshold, from its own chain geometry; gen.py's IK builder is rerun to recover each row's arguments;
- `threshold`: the zero-moment point at |g + a.y| within 2^-20 (relative) of 1e-8, where each tier reads its own 1e-8;
- `other`: none of these, explained in ADR 005.
JSON and Debug text, the constants, errors and logging are formats, not computations, and are left out; a function
both tiers share (a body plan's limb count) has no twin and is counted apart. Nothing here runs Rust (ADR 001).
"""
import collections
import math
import os
import pathlib
import re
import subprocess
import sys
from fractions import Fraction

sys.dont_write_bytecode = True
_here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_here))
import mpfr_ref  # noqa: E402

EXPECTED = _here / "class_f2.expected"
# The modules whose rows are text formats or precision-free, not computations.
SKIP = {"constants", "error", "logging", "json", "debug"}
# A row of the f64 tier's: a type or module named with 64, glam's D types, the f64 primitives.
F64_TIER = re.compile(r"^D[A-Z]|[A-Za-z]{2,}64(::|>)|^glam::f64::|^const64$|^f64::")
GLAM = re.compile(r"^(Vec[234]|Quat|Mat[34])::")


def twin(fn, names):
    """The f64 tier's row name for an f32-tier row's, if the module has rows under it."""
    cands = []
    if fn.startswith("f32::"):
        cands.append("f64::" + fn[5:])
    if fn.startswith("glam::f32::"):
        cands.append("glam::f64::" + fn[11:])
    if GLAM.match(fn):
        cands.append("D" + fn)
    m = re.match(r"^(\w+)<(\w+)>(.*)$", fn)
    if m:
        cands.append(f"{m.group(1)}<{m.group(2)}64>{m.group(3)}")
    if "::" in fn:
        head, _, last = fn.rpartition("::")
        cands.append(f"{head}64::{last}")
    return next((c for c in cands if c in names), None)


def widen(tok):
    """A binary32 token as the binary64 token of the same value (a NaN keeps its sign and payload, quieted, as a
    conversion does); any other token as it is."""
    if not tok.startswith("g:"):
        return tok
    b = int(tok[2:], 16)
    if (b & 0x7FFFFFFF) > 0x7F800000:
        out = ((b >> 31) << 63) | 0x7FF8000000000000 | ((b & 0x3FFFFF) << 29)
    else:
        out = mpfr_ref.bits(mpfr_ref.from_bits32(b))
    return f"f:{out:016x}"


def rows(path):
    """[(line number, fn, class, inputs, outputs, note)] of a golden file."""
    out = []
    for k, line in enumerate(path.read_text().splitlines(), 1):
        if line.startswith("#") or not line.strip():
            continue
        parts = line.split("\t")
        out.append((k, parts[0], parts[1], parts[2], parts[3], parts[4] if len(parts) > 4 else ""))
    return out


def cross_corpus(root, out):
    """Writes the cross corpus under out/tests/golden/; returns [(module, line, f32 fn, twin, f32 outputs)] in the
    order the harness replays them, and {module: {f32 fn without a twin: rows}}."""
    golden = pathlib.Path(root) / "tests" / "golden"
    dest = out / "tests" / "golden"
    dest.mkdir(parents=True, exist_ok=True)
    for f in dest.iterdir():
        f.unlink()
    modules = [ln.strip() for ln in (golden / "modules.txt").read_text().splitlines()
               if ln.strip() and not ln.startswith("#")]
    plan, alone, used = [], collections.OrderedDict(), []
    for mod in modules:
        if mod in SKIP:
            continue
        rs = rows(golden / f"{mod}.tsv")
        names = {r[1] for r in rs}
        lines = []
        for k, fn, cls, ins, outs, note in rs:
            if F64_TIER.search(fn):
                continue
            tw = twin(fn, names)
            if tw is None:
                alone.setdefault(mod, collections.Counter())[fn] += 1
                continue
            wide_ins = " ".join(widen(t) for t in ins.split(" ")) if ins != "-" else ins
            wide_outs = " ".join(widen(t) for t in outs.split(" ")) if outs != "-" else outs
            lines.append(f"{tw}\t{cls}\t{wide_ins}\t{wide_outs}\t{note}")
            plan.append((mod, k, fn, tw, outs))
        if lines:
            (dest / f"{mod}.tsv").write_text("\n".join(lines) + "\n")
            used.append(mod)
    (dest / "modules.txt").write_text("# class F (2)'s cross corpus (scripts/oracle/class_f2.py)\n"
                                      + "".join(f"{m}\n" for m in used))
    return plan, alone


def replay(root, out):
    """Builds the parity harness as `cyrius test` would (with the test stdlib) and runs it over the cross corpus with
    its dump on; returns [(handled, got outputs)] in replay order."""
    wrap = out / "wrap.cyr"
    wrap.write_text('include "lib/assert.cyr"\ninclude "lib/overflow.cyr"\ninclude "tests/parity.tcyr"\n')
    binary = out / "parity"
    res = subprocess.run(["cyrius", "build", str(wrap.relative_to(root)), str(binary.relative_to(root))], cwd=root,
                         capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit("class_f2: the parity harness does not build:\n" + (res.stdout + res.stderr)[-2000:])
    env = dict(os.environ, SHARIRA_PARITY_DUMP="1")
    res = subprocess.run([str(binary.resolve())], cwd=out / "root", env=env, capture_output=True, text=True)
    got = []
    for line in res.stdout.splitlines():
        if line.startswith("D\t"):
            _, handled, outs = line.split("\t", 2)
            got.append((int(handled), outs))
    return got


def _float(tok):
    if tok.startswith("g:"):
        return int(tok[2:], 16), 32
    if tok.startswith("f:"):
        return int(tok[2:], 16), 64
    return None


def _nan(b, w):
    return (b & 0x7FFFFFFF) > 0x7F800000 if w == 32 else (b & 0x7FFFFFFFFFFFFFFF) > 0x7FF0000000000000


def _ordered(b, w):
    sign = 1 << (w - 1)
    return -(b & (sign - 1)) if b & sign else b


def _value(b, w):
    return mpfr_ref.from_bits32(b) if w == 32 else mpfr_ref.from_bits(b)


def _show(tok):
    f = _float(tok)
    if f is None:
        return tok
    if _nan(*f):
        return "NaN"
    v = _value(*f)
    return repr(v) if f[1] == 64 else f"{v:.9g}"


def compare(want, got):
    """None when every binary32 output is the f64 one rounded (and every other output equal); ('ulp', ulps, value)
    when only floats are further apart; ('text', how) or ('flip', how) else."""
    a, b = want.split(), got.split()
    if want == "-":
        a = []
    if got == "-":
        b = []
    if len(a) != len(b):
        return ("flip", f"{len(a)} outputs against {len(b)}")
    worst, absd, text = 0, 0.0, None
    for j, (x, y) in enumerate(zip(a, b)):
        fx, fy = _float(x), _float(y)
        if fx is None or fy is None:
            if x == y:
                continue
            if x.startswith("s:") and y.startswith("s:"):
                text = text or f"output {j}, a text, differs"
                continue
            return ("flip", f"output {j}: {_show(x)} against {_show(y)}")
        if _nan(*fx) and _nan(*fy):
            continue
        if _nan(*fx) or _nan(*fy):
            return ("flip", f"output {j}: {_show(x)} against {_show(y)}")
        vx, vy = _value(*fx), _value(*fy)
        if fx[1] == 32:
            near = mpfr_ref.f32(vy)
            nb = mpfr_ref.f32_bits(near)
            d = abs(_ordered(fx[0], 32) - _ordered(nb, 32))
        else:
            d = abs(_ordered(fx[0], 64) - _ordered(fy[0], 64))
        if d:
            worst = max(worst, d)
            if abs(vx) != float("inf") and abs(vy) != float("inf"):
                absd = max(absd, abs(vx - vy))
            else:
                absd = float("inf")
    if text:
        return ("text", text)
    return None if worst == 0 else ("ulp", worst, absd)


def _values(toks):
    out = []
    for t in toks.split():
        f = _float(t)
        if f is not None:
            out.append(float("nan") if _nan(*f) else _value(*f))
    return out


def _out_of_range(vals):
    """A value whose square leaves binary32's normal range, or one that is not finite."""
    return any(not math.isfinite(x) or abs(x) >= 2.0 ** 64 or (x != 0 and abs(x) < 2.0 ** -63) for x in vals)


def _at_phase_edge(fn, ins):
    """A gait row's time within one binary32 ulp (of the cycle count) of a limb's touchdown, lift-off or cycle
    boundary, exactly: the cycle position (t / duration − offset) mod 1 against 0, 1 and the duty factor."""
    toks = ins.split()
    dur, duty = _values(toks[5])[0], _values(toks[6])[0]
    n = int(toks[8][2:])
    offs = [_values(t)[0] for t in toks[9:9 + n]]
    rest = toks[9 + n:]
    if fn == "Gait::limb_phase":
        limbs, t = [int(rest[0][2:])], _values(rest[1])[0]
    else:
        limbs, t = list(range(n)), _values(rest[0])[0]
    if not (math.isfinite(t) and math.isfinite(dur) and math.isfinite(duty)) or dur <= 0:
        return False
    for limb in limbs:
        if 0 <= limb < n and math.isfinite(offs[limb]):
            cycles = Fraction(t) / Fraction(dur)
            pos = (cycles - Fraction(offs[limb])) % 1
            gap = min(abs(pos - b) for b in (Fraction(0), Fraction(1), Fraction(duty)))
            if gap <= Fraction(1, 1 << 23) * max(abs(cycles), Fraction(1)):
                return True
    return False


def _zmp_at_threshold(ins):
    """zero_moment_point's inputs (com, acceleration, g) with |g + a.y| within 2^-20 (relative) of 1e-8."""
    v = _values(ins)
    denom = abs(Fraction(v[6]) + Fraction(v[4])) if all(math.isfinite(x) for x in v) else None
    return denom is not None and abs(denom - Fraction(1, 10 ** 8)) <= Fraction(1, 10 ** 8) / (1 << 20)


def ik_margins():
    """{(f32 fn, k): the k-th row's goal distance from the f64 tier's reach threshold, relative, in binary32 ulps}:
    gen.py's IK builder rerun with its two solvers wrapped, each f32-tier call's arguments recovered in row order, and
    the f64 tier's chain geometry and threshold computed from them as ik.rs does (solve_two_bone: the segments' sum
    less 1e-6; solve_fabrik: the reach plus max(tolerance, 1e-6), toward the orientation's goal)."""
    saved, sys.argv = sys.argv, sys.argv[:1]
    try:
        import gen
    finally:
        sys.argv = saved
    import glam as gl
    import rustsrc as rs
    calls = {"ik::solve_two_bone": [], "ik::solve_fabrik": []}
    two, fab = gen.ik_solve_two_bone, gen.ik_solve_fabrik

    def two_w(T, P, *a, **k):
        if T.width == 32:
            calls["ik::solve_two_bone"].append(a)
        return two(T, P, *a, **k)

    def fab_w(T, P, *a, **k):
        if T.width == 32:
            calls["ik::solve_fabrik"].append(a)
        return fab(T, P, *a, **k)
    gen.ik_solve_two_bone, gen.ik_solve_fabrik = two_w, fab_w
    try:
        gen.ik_rows()
    finally:
        gen.ik_solve_two_bone, gen.ik_solve_fabrik = two, fab
    P, T = gl.Prec(64), gen.T64
    eps = rs.decimal_to("0.000001", 64)
    out = {}
    for fn, rows_ in calls.items():
        for k, a in enumerate(rows_):
            bones, ids, _joints, target = a[:4]
            root_pos, root_rot = a[5], a[6]
            geom = gen.ik_geometry(T, P, bones, ids, root_pos, root_rot)
            if geom is None:
                continue
            if fn == "ik::solve_two_bone":
                if len(ids) != 2:
                    continue
                thr = (geom[1][0] + geom[1][1]) - eps
                goal = target
            else:
                n, orientation, tol = len(ids), a[4], a[8]
                goal, seg = target, n
                if orientation is not None and gl.quat_is_finite(orientation):
                    ori = gl.quat_normalize(P, orientation)
                    tip = gl.quat_mul_vec3(P, ori, gl.vec3_scale(P, geom[2][n - 1], geom[1][n - 1]))
                    goal, seg = gl.vec3_sub(P, target, tip), n - 1
                reach = -0.0
                for length in geom[1][:seg]:
                    reach = reach + length
                thr = reach + max(tol, eps)
            dist = gl.vec3_length(P, gl.vec3_sub(P, goal, geom[0][0]))
            if math.isfinite(dist) and math.isfinite(thr) and thr != 0:
                out[(fn, k)] = abs(dist - thr) / abs(thr) * (1 << 23)
    return out


def cause(fn, ins, want, got, margin):
    """The flip's cause tag (see the module docstring)."""
    if _out_of_range(_values(ins) + _values(want) + _values(got)):
        return "range"
    if fn in ("Gait::limb_phase", "Gait::foot_placements") and _at_phase_edge(fn, ins):
        return "phase"
    if margin is not None and margin <= 32:
        return "reach"
    if fn == "biomechanics::zero_moment_point" and _zmp_at_threshold(ins):
        return "threshold"
    return "other"


def measure(root):
    """{fn: [rows, equal, off by 1 / 2 / 3–16 / more ulps, the largest ulps, the largest difference in value, texts,
    flips, unreplayed, [every flip with its cause, every text, every unreplayed row]]}, the functions without a twin,
    and the flips by cause."""
    root = pathlib.Path(root).resolve()
    out = root / "build" / "class_f2"
    (out / "root").mkdir(parents=True, exist_ok=True)
    plan, alone = cross_corpus(root, out / "root")
    got = replay(root, out)
    if len(got) != len(plan):
        raise SystemExit(f"class_f2: the harness replayed {len(got)} rows of the {len(plan)} written")
    margins = ik_margins()
    inputs = {}
    seen = collections.Counter()
    causes = collections.Counter()
    stats = collections.OrderedDict()
    for (mod, line, fn, _tw, want), (handled, outs) in zip(plan, got):
        st = stats.setdefault(fn, [0, 0, [0, 0, 0, 0], 0, 0.0, 0, 0, 0, []])
        st[0] += 1
        k = seen[fn]
        seen[fn] += 1
        where = f"tests/golden/{mod}.tsv:{line}"
        if handled != 1:
            st[7] += 1
            st[8].append(f"{where}: not replayed in the f64 tier (handled {handled})")
            continue
        d = compare(want, outs)
        if d is None:
            st[1] += 1
        elif d[0] == "ulp":
            st[2][0 if d[1] == 1 else 1 if d[1] == 2 else 2 if d[1] <= 16 else 3] += 1
            st[3] = max(st[3], d[1])
            st[4] = max(st[4], d[2])
        elif d[0] == "text":
            st[5] += 1
            st[8].append(f"{where}: {d[1]}")
        else:
            st[6] += 1
            if mod not in inputs:
                inputs[mod] = {r[0]: r[3] for r in rows(root / "tests" / "golden" / f"{mod}.tsv")}
            why = cause(fn, inputs[mod][line], want, outs, margins.get((fn, k)))
            causes[why] += 1
            st[8].append(f"{where}: {why}: {d[1]} (f32 against f64)")
    return stats, alone, causes


def render(stats, alone, causes):
    """The recorded comparison: a line per function, the totals, the flips by cause, then every flip, text and
    unreplayed row."""
    shared = sum(sum(c.values()) for c in alone.values())
    lines = ["# class F (2): sharira's f64 tier against its f32 tier on the f32 tier's rows of the golden corpus, inputs",
             "# widened exactly; an output is equal when the f32 tier's is the f64 tier's rounded to binary32, and off by",
             "# its distance from that in binary32 ulps (1, 2, 3-16, more). Regenerate:",
             "# python3 -I -B scripts/oracle/class_f2.py --write .",
             f"# {shared} rows of functions both tiers share (no f64 twin) are not compared.",
             "# fn\trows\tequal\toff_1\toff_2\toff_3_16\toff_more\tmax_ulps\tmax_abs\ttexts\tflips\tunreplayed"]
    tot = [0] * 9
    for fn, st in stats.items():
        n, eq, off, mx, absd, texts, flips, unrep, _ = st
        tot = [a + b for a, b in zip(tot, [n, eq] + off + [texts, flips, unrep])]
        lines.append(f"{fn}\t{n}\t{eq}\t" + "\t".join(str(x) for x in off)
                     + f"\t{mx}\t{absd:.3g}\t{texts}\t{flips}\t{unrep}")
    lines.append("# total\t" + "\t".join(str(x) for x in tot[:6]) + "\t-\t-\t" + "\t".join(str(x) for x in tot[6:]))
    lines.append("# flips by cause: " + ", ".join(f"{k} {causes[k]}" for k in
                                                  ("range", "phase", "reach", "threshold", "other")))
    for fn, st in stats.items():
        for ex in st[8]:
            lines.append(f"# {fn}: {ex}")
    return "\n".join(lines) + "\n"


def main(argv):
    if len(argv) < 2 or argv[1] not in ("--report", "--write", "--check"):
        print(__doc__)
        return 2
    root = argv[2] if len(argv) > 2 else "."
    stats, alone, causes = measure(root)
    text = render(stats, alone, causes)
    if argv[1] == "--report":
        print(text, end="")
        return 0
    if argv[1] == "--write":
        EXPECTED.write_text(text)
        print(f"class_f2: wrote {EXPECTED.relative_to(pathlib.Path(root).resolve())}")
        return 0
    want = EXPECTED.read_text() if EXPECTED.exists() else ""
    ok = want == text
    total = [ln for ln in text.splitlines() if ln.startswith("# total")][0].split("\t")
    off = sum(int(x) for x in total[3:7])
    print(f"class_f2 --check: {'reproduced' if ok else 'differs from'} scripts/oracle/class_f2.expected ({total[1]} "
          f"rows of the f32 tier's: {total[2]} equal, {off} off in float bits, {total[9]} texts, {total[10]} flips, "
          f"{total[11]} unreplayed)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
