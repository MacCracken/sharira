#!/usr/bin/env python3
"""Probe 4, part three (port plan §5 step 9; class F (1), §6.1): how often glam's SSE2 path, which sharira 1.2.0 runs
on x86_64, gives other bits than glam's scalar path, which the port follows (D15), per operation.

    python3 -I -B scripts/probes/p4_sse2.py --write              # the full run, written to p4_sse2.expected
    python3 -I -B scripts/probes/p4_sse2.py --check              # recompute it and compare
    python3 -I -B scripts/probes/p4_sse2.py --check --blocks 2   # the gate's prefix: the b01 lines only

scripts/oracle/glam_sse2.py transcribes the SSE2 functions 1.2.0's calls reach, and says why every other operation is
the same arithmetic on both paths. Here each operation whose SSE2 form differs in text evaluates the same inputs on both
paths. Every input whose outputs differ is counted, with its largest distance in binary32 ulps (any NaN equals any NaN,
as in class A; a NaN against a number is counted apart), and the largest absolute difference between finite outputs (a
component near zero can be thousands of ulps off and still only 2⁻²⁴ away, so the ulp maximum alone overstates it).

Two strata, each 100 blocks of 10⁴ inputs:
- **p4**: P4's own inputs. scripts/probes/p4_glam.py's generator draws them with its seeds, in its order: special
  values, huge and tiny components, raw and unit quaternions, raw and rotation matrices, and slerp's s over the whole
  range. Each run checks that the scalar side's block digests equal p4_glam.expected's: the inputs are P4's.
- **unit**: what 1.2.0's FK, IK and pose blending pass. Unit quaternions, components uniform in [−2, 2),
  rotation-and-translation matrices, and slerp's s uniform in [0, 1], with half its ends within 2⁻⁹ rad of the start
  (near-equal poses, where the branch test decides). Seeded from "unit:" and the name.

`slerp` also reports per branch (the scalar path's: `lerp` above 1 − EPSILON, `sin` below) and how many inputs the two
paths' dots send down different branches.

Measured, never gated (class F, ADR 005): the gate checks only that the model still gives the recorded counts.
Stdlib, glam.py, glam_sse2.py and mpfr_ref.py; nothing runs Rust (ADR 001).
"""
import os
import sys
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "oracle"))
sys.path.insert(0, str(HERE))
import glam as gl  # noqa: E402
import glam_sse2 as s2  # noqa: E402
import mpfr_ref  # noqa: E402
import p4_glam as p4  # noqa: E402

EXPECTED = HERE / "p4_sse2.expected"
INF = float("inf")
# Histogram buckets of an input's largest distance in ulps: each bound is exclusive.
BUCKETS = ((2, "1"), (3, "2"), (4, "3"), (8, "4-7"), (16, "8-15"), (32, "16-31"), (64, "32-63"), (1 << 40, "64+"))
STRATA = ("p4", "unit")


class P4Gen(p4.Gen):
    """P4's generator: slerp's end is `g.q()` and its s a component, as p4_glam.OPS draws them."""

    def end(self, a):
        return self.q()

    def blend(self):
        return self.comp()


class UnitGen(p4.Gen):
    """The unit stratum: components uniform in [−2, 2), unit quaternions, rotation-and-translation matrices, s in
    [0, 1]. Half of slerp's ends are a · from_axis_angle(axis, φ) with φ uniform in [0, 2⁻⁹): near-equal poses, whose
    dot straddles slerp's 1 − EPSILON branch test (cos(φ/2) > 1 − 2⁻²³ below φ ≈ 2⁻¹⁰)."""

    def end(self, a):
        if self.next() & 1:
            return self.uq()
        u = self.next()
        phi = self.P.r((p4.f64_of(0x3FF0000000000000 | (u & p4.M52)) - 1.0) * 2.0 ** -9)
        return gl.quat_mul_quat(self.P, a, gl.quat_from_axis_angle(self.P, self.axis(), phi))

    def comp(self):
        u = self.next()
        return self.P.r((p4.f64_of(0x3FF0000000000000 | (u & p4.M52)) - 1.5) * 4.0)

    def q(self):
        return self.uq()

    def m4(self):
        return gl.mat4_from_rotation_translation(self.P, self.uq(), self.v(3))

    def blend(self):
        u = self.next()
        return self.P.r(p4.f64_of(0x3FF0000000000000 | (u & p4.M52)) - 1.0)


def _flat(m):
    return tuple(c for col in m for c in col)


# (name as in p4_glam.OPS, draw(g) in p4_glam's order, the scalar path, the SSE2 path); each path returns a tuple.
OPS = [
    ("Quat::inverse", lambda g: (g.q(),), lambda P, q: gl.quat_inverse(q), lambda P, q: s2.quat_inverse(q)),
    ("Quat::normalize", lambda g: (g.q(),), gl.quat_normalize, s2.quat_normalize),
    ("Quat::mul", lambda g: (g.q(), g.q()), gl.quat_mul_quat, s2.quat_mul_quat),
    ("Quat::dot", lambda g: (g.q(), g.q()), lambda P, a, b: (gl.quat_dot(P, a, b),),
     lambda P, a, b: (s2.quat_dot(P, a, b),)),
    ("Quat::rotate", lambda g: (g.q(), g.v(3)), gl.quat_mul_vec3, s2.quat_mul_vec3),
    ("Quat::slerp", lambda g: (lambda a: (a, g.end(a), g.blend()))(g.uq()), gl.quat_slerp, s2.quat_slerp),
    ("Mat4::mul", lambda g: (g.m4(), g.m4()), lambda P, a, b: _flat(gl.mat4_mul_mat4(P, a, b)),
     lambda P, a, b: _flat(s2.mat4_mul_mat4(P, a, b))),
    ("Mat4::transform_point3", lambda g: (g.m4(), g.v(3)), gl.mat4_transform_point3, s2.mat4_transform_point3),
]


def _ord(x):
    b = mpfr_ref.f32_bits(x)
    return -(b & 0x7FFFFFFF) if b & 0x80000000 else b


def _compare(a, b):
    """(differs, NaN against a number, the largest ulp distance, the largest absolute difference of two finite
    components) for two output tuples."""
    nan, dist, gap = False, 0, 0.0
    for x, y in zip(a, b):
        if x != x or y != y:
            nan = nan or (x != x) != (y != y)
            continue
        dist = max(dist, abs(_ord(x) - _ord(y)))
        if abs(x) != INF and abs(y) != INF:
            gap = max(gap, abs(x - y))
    return nan or dist > 0, nan, dist, gap


def block_stats(job):
    k, stratum, block = job
    name, draw, scalar, sse2 = OPS[k]
    gen = P4Gen if stratum == "p4" else UnitGen
    g = gen(32, name if stratum == "p4" else "unit:" + name, block)
    P = g.P
    st = {"n": 0, "differ": 0, "nan": 0, "max": 0, "abs": 0.0, "hist": [0] * len(BUCKETS), "digest": p4.FNV_OFFSET,
          "lerp": [0, 0], "sin": [0, 0], "flips": 0}
    for _ in range(p4.BLOCK):
        args = draw(g)
        a = scalar(P, *args)
        b = sse2(P, *args)
        for x in a:
            st["digest"] = p4.mix(st["digest"], p4.word(("f", x), 32))
        differ, nan, dist, gap = _compare(a, b)
        st["n"] += 1
        if name == "Quat::slerp":
            br = s2.slerp_branch(P, args[0], args[1], gl.quat_dot)
            st[br][0] += 1
            st[br][1] += differ
            st["flips"] += br != s2.slerp_branch(P, args[0], args[1], s2.quat_dot)
        if not differ:
            continue
        st["differ"] += 1
        st["nan"] += nan
        st["abs"] = max(st["abs"], gap)
        if dist:
            st["max"] = max(st["max"], dist)
            st["hist"][_bucket(dist)] += 1
    return st


def _bucket(d):
    return next(i for i, (top, _) in enumerate(BUCKETS) if d < top)


def _bucket_check():
    for d, want in ((1, "1"), (2, "2"), (3, "3"), (4, "4-7"), (7, "4-7"), (8, "8-15"), (63, "32-63"), (64, "64+"),
                    (10 ** 9, "64+")):
        got = BUCKETS[_bucket(d)][1]
        assert got == want, (d, got, want)


def run(blocks):
    jobs = [(k, s, b) for s in STRATA for k in range(len(OPS)) for b in range(blocks)]
    with Pool(os.cpu_count()) as pool:
        out = pool.map(block_stats, jobs, chunksize=2)
    res = {}
    for (k, s, b), st in zip(jobs, out):
        res.setdefault((OPS[k][0], s), []).append(st)
    return res


def _sum(sts):
    t = {"n": 0, "differ": 0, "nan": 0, "max": 0, "abs": 0.0, "hist": [0] * len(BUCKETS), "lerp": [0, 0],
         "sin": [0, 0], "flips": 0}
    for st in sts:
        for key in ("n", "differ", "nan", "flips"):
            t[key] += st[key]
        t["max"] = max(t["max"], st["max"])
        t["abs"] = max(t["abs"], st["abs"])
        for i, h in enumerate(st["hist"]):
            t["hist"][i] += h
        for br in ("lerp", "sin"):
            t[br][0] += st[br][0]
            t[br][1] += st[br][1]
    return t


def _line(name, stratum, tag, t):
    hist = " ".join(f"{lab}:{h}" for (_, lab), h in zip(BUCKETS, t["hist"]))
    line = (f"{name} {stratum} {tag} n {t['n']} differ {t['differ']} ({100.0 * t['differ'] / t['n']:.4f}%) "
            f"nan {t['nan']} max {t['max']} ulps abs {t['abs']:.6g} | {hist}")
    if name == "Quat::slerp":
        line += (f" | lerp {t['lerp'][1]}/{t['lerp'][0]} sin {t['sin'][1]}/{t['sin'][0]} flips {t['flips']}")
    return line


def render(res, blocks):
    lines = []
    for s in STRATA:
        for name, *_ in OPS:
            sts = res[(name, s)]
            lines.append(_line(name, s, "b01", _sum(sts[:2])))
            if blocks == p4.BLOCKS:
                lines.append(_line(name, s, "all", _sum(sts)))
    return lines


def same_inputs(res):
    """The p4 stratum's scalar outputs fold to p4_glam.expected's block digests: the inputs are P4's."""
    want = {}
    for ln in p4.EXPECTED.read_text().splitlines():
        lab, tag, h = ln.split()
        want[(lab, tag)] = int(h, 16)
    bad = []
    for name, *_ in OPS:
        sts = res[(name, "p4")]
        for b, tag in ((0, "b0"), (1, "b1")):
            if b < len(sts) and sts[b]["digest"] != want[(name, tag)]:
                bad.append(f"{name} {tag}")
    return bad


def main(argv):
    mpfr_ref.self_checks()
    s2.self_checks()
    _bucket_check()
    blocks = int(argv[argv.index("--blocks") + 1]) if "--blocks" in argv else p4.BLOCKS
    if not ("--write" in argv or "--check" in argv or "--print" in argv):
        print(__doc__)
        return 2
    res = run(blocks)
    bad = same_inputs(res)
    if bad:
        print("p4_sse2: the p4 stratum's inputs are not P4's (scalar digests differ from p4_glam.expected): "
              + ", ".join(bad))
        return 1
    lines = render(res, blocks)
    if "--print" in argv:
        print("\n".join(lines))
        return 0
    if "--write" in argv:
        if blocks != p4.BLOCKS:
            print("p4_sse2 --write: the full run only")
            return 2
        EXPECTED.write_text("\n".join(lines) + "\n")
        print(f"p4_sse2: wrote {EXPECTED.relative_to(ROOT)} ({len(lines)} lines, {len(OPS)} operations × "
              f"{len(STRATA)} strata × {p4.BLOCKS * p4.BLOCK} inputs)")
        return 0
    want = [ln for ln in EXPECTED.read_text().splitlines() if blocks == p4.BLOCKS or " b01 " in ln]
    diff = [(a, b) for a, b in zip(lines, want) if a != b]
    if diff or len(lines) != len(want):
        print(f"p4_sse2 --check: {len(diff)} lines differ from {EXPECTED.relative_to(ROOT)}")
        for a, b in diff[:6]:
            print(f"  model    {a}\n  expected {b}")
        return 1
    print(f"p4_sse2 --check: {len(lines)} lines agree ({len(OPS)} operations × {len(STRATA)} strata × "
          f"{blocks * p4.BLOCK} inputs; the p4 stratum's inputs are P4's)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
