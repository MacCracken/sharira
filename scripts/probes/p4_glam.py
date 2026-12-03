#!/usr/bin/env python3
"""Probe 4 (port plan §5 step 9; P4): scripts/oracle/glam.py and src/vecmath.cyr bit for bit over 10⁶ seeded inputs
per operation, in both tiers, on three targets.

    python3 -I -B scripts/probes/p4_glam.py --write    # compute every digest (about two minutes on 16 cores)
    python3 -I -B scripts/probes/p4_glam.py --check    # recompute and compare with scripts/probes/p4_glam.expected
    python3 -I -B scripts/probes/p4_glam.py --blocks 2 --print   # the gate's prefix only, to stdout

The golden `vecmath` rows (tests/golden/vecmath.tsv) pin each glam operation on about a thousand chosen inputs. P4 adds
volume: for each operation (`Vec3::cross`, `DQuat::slerp`, …) it draws 10⁶ inputs from a seeded generator that
scripts/probes/p4_glam.cyr reproduces bit for bit, evaluates them, and folds every output's bits into a digest. The
Cyrius side does the same through src/vecmath.cyr and its generated twin; the two must print the same digests on
x86_64 ELF, aarch64 and PE. Nothing here runs Rust (ADR 001).

**The generator.** Each operation's inputs come in 100 blocks of 10⁴, each block seeded from the operation's name and
the block number (FNV-1a 64 of the name, xor the block number + 1 times 0x9E3779B97F4A7C15), so blocks are
independent and the gate's prefix (blocks 0 and 1) is the same stream as the full run's. The stream is rasayan's
xorshift64* (gen.py's Rng). A component takes one draw u, by its top four bits: 1 in 16 a special value of the tier (zeros, ±1, ±½, 2, the
smallest normal and subnormal, ±max, ±inf, three NaNs, by (u >> 32) mod 18); 7 in 16 uniform in [−2, 2); 4 in 16
uniform in [−100, 100); 4 in 16 a random sign, exponent and mantissa over 2^−80 … 2^80 (f32 tier) or 2^−600 … 2^600 (f64
tier), so squares overflow, underflow and go subnormal. The uniform draws are exact binary64 arithmetic on a value in
[1, 2) built from u's low 52 bits; the f32 tier rounds the binary64 value once to nearest. Unit axes and quaternions are
drawn components normalized by the operation under test's own siblings (`Vec3::normalize`, `Quat::normalize`); a
rotation matrix is `Mat3::from_quat` or `Mat4::from_rotation_translation` of one, 3 times in 4, and raw components
otherwise. Each operation's recipe is in OPS, in the order the Cyrius side draws.

**The digest.** FNV-1a over 64-bit words: per output, a binary32 value's 32 bits or a binary64 value's 64, every NaN as
the default quiet NaN (class A matches any NaN, and a NaN's payload and sign are not specified); an integer output
as itself; Rust's None as the word 0x4E4F4E45. Per block, then the 100 block digests folded the same way.

Stdlib, glam.py and mpfr_ref.py (MPFR through ctypes).
"""
import math
import os
import struct
import sys
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "oracle"))
import glam as gl  # noqa: E402
import mpfr_ref  # noqa: E402

EXPECTED = HERE / "p4_glam.expected"
MASK = (1 << 64) - 1
M52 = (1 << 52) - 1
FNV_OFFSET = 0xCBF29CE484222325
FNV_PRIME = 0x100000001B3
GOLDEN = 0x9E3779B97F4A7C15
NONE_WORD = 0x4E4F4E45
BLOCK = 10000
BLOCKS = 100

SPEC32 = [0x00000000, 0x80000000, 0x3F800000, 0xBF800000, 0x3F000000, 0xBF000000, 0x40000000, 0x00800000,
          0x80800000, 0x00000001, 0x80000001, 0x7F7FFFFF, 0xFF7FFFFF, 0x7F800000, 0xFF800000, 0x7FC00000,
          0xFFC00000, 0x7F800001]
SPEC64 = [0x0000000000000000, 0x8000000000000000, 0x3FF0000000000000, 0xBFF0000000000000, 0x3FE0000000000000,
          0xBFE0000000000000, 0x4000000000000000, 0x0010000000000000, 0x8010000000000000, 0x0000000000000001,
          0x8000000000000001, 0x7FEFFFFFFFFFFFFF, 0xFFEFFFFFFFFFFFFF, 0x7FF0000000000000, 0xFFF0000000000000,
          0x7FF8000000000000, 0xFFF8000000000000, 0x7FF0000000000001]


def f64_of(b):
    return struct.unpack("<d", struct.pack("<Q", b))[0]


def f32_of(b):
    return struct.unpack("<f", struct.pack("<I", b))[0]


def fnv_bytes(data):
    h = FNV_OFFSET
    for c in data:
        h = ((h ^ c) * FNV_PRIME) & MASK
    return h


def seed(label, block):
    s = fnv_bytes(label.encode()) ^ (((block + 1) * GOLDEN) & MASK)
    return s if s else 1


class Gen:
    """One block's inputs for one tier: the generator the Cyrius side reproduces."""

    def __init__(self, width, label, block):
        self.w = width
        self.P = gl.Prec(width)
        self.s = seed(label, block)

    def next(self):
        x = self.s
        x ^= x >> 12
        x ^= (x << 25) & MASK
        x ^= x >> 27
        self.s = x
        return (x * 0x2545F4914F6CDD1D) & MASK

    def comp(self):
        u = self.next()
        k = u >> 60
        if k == 0:
            i = (u >> 32) % len(SPEC32)
            return f32_of(SPEC32[i]) if self.w == 32 else f64_of(SPEC64[i])
        x = f64_of(0x3FF0000000000000 | (u & M52))
        if k <= 7:
            v = (x - 1.5) * 4.0
        elif k <= 11:
            v = (x - 1.5) * 200.0
        else:
            er, emin = (160, -80) if self.w == 32 else (1200, -600)
            e = ((u >> 32) & 0xFFFF) % er + emin
            v = f64_of((((u >> 59) & 1) << 63) | ((e + 1023) << 52) | (u & M52))
        return self.P.r(v)

    def v(self, n):
        return tuple(self.comp() for _ in range(n))

    def axis(self):
        return gl.vec3_normalize(self.P, self.v(3))

    def uq(self):
        return gl.quat_normalize(self.P, self.v(4))

    def q(self):
        return self.uq() if self.next() & 1 else self.v(4)

    def m3(self):
        if self.next() & 3:
            return gl.mat3_from_quat(self.P, self.q())
        return (self.v(3), self.v(3), self.v(3))

    def m4(self):
        if self.next() & 3:
            q = self.uq()
            return gl.mat4_from_rotation_translation(self.P, q, self.v(3))
        return (self.v(4), self.v(4), self.v(4), self.v(4))

    def unit_interval(self):
        u = self.next()
        if u >> 61:
            return self.P.r((f64_of(0x3FF0000000000000 | (u & M52)) - 1.5) * 2.0)
        return self.comp()

    def index(self):
        return ((self.next() >> 1) % 6) - 1


def F(*xs):
    return [("f", x) for x in xs]


def flat(m):
    return [c for col in m for c in col]


# Each operation: (name, recipe(g, P) -> output tokens), drawing inputs left to right. The f64 tier's name prefixes D
# (glam's DVec3, DQuat, DMat4) and `glam::f32::` becomes `glam::f64::`.
OPS = [
    ("Vec2::add", lambda g, P: F(*gl.vec2_add(P, g.v(2), g.v(2)))),
    ("Vec2::sub", lambda g, P: F(*gl.vec2_sub(P, g.v(2), g.v(2)))),
    ("Vec2::mul_scalar", lambda g, P: F(*gl.vec2_scale(P, g.v(2), g.comp()))),
    ("Vec2::dot", lambda g, P: F(gl.vec2_dot(P, g.v(2), g.v(2)))),
    ("Vec2::length", lambda g, P: F(gl.vec2_length(P, g.v(2)))),
    ("Vec3::add", lambda g, P: F(*gl.vec3_add(P, g.v(3), g.v(3)))),
    ("Vec3::sub", lambda g, P: F(*gl.vec3_sub(P, g.v(3), g.v(3)))),
    ("Vec3::mul", lambda g, P: F(*gl.vec3_mul(P, g.v(3), g.v(3)))),
    ("Vec3::cross", lambda g, P: F(*gl.vec3_cross(P, g.v(3), g.v(3)))),
    ("Vec3::dot", lambda g, P: F(gl.vec3_dot(P, g.v(3), g.v(3)))),
    ("Vec3::mul_scalar", lambda g, P: F(*gl.vec3_scale(P, g.v(3), g.comp()))),
    ("Vec3::div_scalar", lambda g, P: F(*gl.vec3_div(P, g.v(3), g.comp()))),
    ("Vec3::neg", lambda g, P: F(*gl.vec3_neg(g.v(3)))),
    ("Vec3::length", lambda g, P: F(gl.vec3_length(P, g.v(3)))),
    ("Vec3::length_recip", lambda g, P: F(gl.vec3_length_recip(P, g.v(3)))),
    ("Vec3::normalize", lambda g, P: F(*gl.vec3_normalize(P, g.v(3)))),
    ("Vec3::try_normalize",
     lambda g, P: (lambda n: [("n",)] if n is None else F(*n))(gl.vec3_try_normalize(P, g.v(3)))),
    ("Vec3::normalize_or_zero", lambda g, P: F(*gl.vec3_normalize_or_zero(P, g.v(3)))),
    ("Vec3::is_finite", lambda g, P: [("i", int(gl.vec3_is_finite(g.v(3))))]),
    ("Vec4::add", lambda g, P: F(*gl.vec4_add(P, g.v(4), g.v(4)))),
    ("Vec4::mul_scalar", lambda g, P: F(*gl.vec4_scale(P, g.v(4), g.comp()))),
    ("Vec4::is_finite", lambda g, P: [("i", int(gl.vec4_is_finite(g.v(4))))]),
    ("Vec4::truncate", lambda g, P: F(*gl.vec4_truncate(g.v(4)))),
    ("glam::f32::acos_approx", lambda g, P: F(P.acos_approx(g.unit_interval()))),
    ("Quat::from_rotation_x", lambda g, P: F(*gl.quat_from_rotation_x(P, g.comp()))),
    ("Quat::from_rotation_y", lambda g, P: F(*gl.quat_from_rotation_y(P, g.comp()))),
    ("Quat::from_rotation_z", lambda g, P: F(*gl.quat_from_rotation_z(P, g.comp()))),
    ("Quat::from_axis_angle", lambda g, P: (lambda ax: F(*gl.quat_from_axis_angle(P, ax, g.comp())))(g.axis())),
    ("Quat::from_euler", lambda g, P: (lambda e: F(*gl.quat_from_euler_xyz(P, *e)))(g.v(3))),
    ("Quat::to_euler", lambda g, P: F(*gl.quat_to_euler_xyz(P, g.q()))),
    ("Mat3::from_quat", lambda g, P: F(*flat(gl.mat3_from_quat(P, g.q())))),
    ("Quat::from_mat3", lambda g, P: F(*gl.quat_from_mat3(P, g.m3()))),
    ("Mat3::from_cols", lambda g, P: F(*flat(gl.mat3_from_cols(g.v(3), g.v(3), g.v(3))))),
    ("Quat::inverse", lambda g, P: F(*gl.quat_inverse(g.q()))),
    ("Quat::normalize", lambda g, P: F(*gl.quat_normalize(P, g.q()))),
    ("Quat::is_finite", lambda g, P: [("i", int(gl.quat_is_finite(g.q())))]),
    ("Quat::mul", lambda g, P: (lambda a: F(*gl.quat_mul_quat(P, a, g.q())))(g.q())),
    ("Quat::dot", lambda g, P: (lambda a: F(gl.quat_dot(P, a, g.q())))(g.q())),
    ("Quat::rotate", lambda g, P: (lambda q: F(*gl.quat_mul_vec3(P, q, g.v(3))))(g.q())),
    ("Quat::slerp", lambda g, P: (lambda a: (lambda b: F(*gl.quat_slerp(P, a, b, g.comp())))(g.q()))(g.uq())),
    ("Mat4::from_rotation_translation",
     lambda g, P: (lambda q: F(*flat(gl.mat4_from_rotation_translation(P, q, g.v(3)))))(g.q())),
    ("Mat4::col",
     lambda g, P: (lambda m: (lambda i: F(*gl.mat4_col(m, i)) if 0 <= i <= 3 else [("n",)])(g.index()))(g.m4())),
    ("Mat4::mul", lambda g, P: (lambda a: F(*flat(gl.mat4_mul_mat4(P, a, g.m4()))))(g.m4())),
    ("Mat4::transform_point3", lambda g, P: (lambda m: F(*gl.mat4_transform_point3(P, m, g.v(3))))(g.m4())),
]


def label(name, width):
    if width == 32:
        return name
    return name.replace("glam::f32::", "glam::f64::") if name.startswith("glam::") else "D" + name


def mix(h, w):
    return ((h ^ (w & MASK)) * FNV_PRIME) & MASK


def word(tok, width):
    if tok[0] == "i":
        return tok[1]
    if tok[0] == "n":
        return NONE_WORD
    x = tok[1]
    if width == 32:
        return 0x7FC00000 if x != x else struct.unpack("<I", struct.pack("<f", x))[0]
    return 0x7FF8000000000000 if x != x else struct.unpack("<Q", struct.pack("<d", x))[0]


def block_digest(job):
    k, width, block = job
    name, recipe = OPS[k]
    g = Gen(width, label(name, width), block)
    h = FNV_OFFSET
    for _ in range(BLOCK):
        for tok in recipe(g, g.P):
            h = mix(h, word(tok, width))
    return h


def digests(blocks):
    """{label: [block digests]} for every operation in both tiers, blocks 0 … blocks − 1."""
    jobs = [(k, w, b) for w in (32, 64) for k in range(len(OPS)) for b in range(blocks)]
    with Pool(os.cpu_count()) as pool:
        out = pool.map(block_digest, jobs, chunksize=4)
    res = {}
    for (k, w, b), h in zip(jobs, out):
        res.setdefault(label(OPS[k][0], w), []).append(h)
    return res


def render(res, full):
    """The lines the Cyrius side prints: each operation's block 0 and 1 digests, and with the full run all 100
    folded."""
    lines = []
    for w in (32, 64):
        for name, _ in OPS:
            lab = label(name, w)
            ds = res[lab]
            lines.append(f"{lab} b0 {ds[0]:016x}")
            lines.append(f"{lab} b1 {ds[1]:016x}")
            if full:
                h = FNV_OFFSET
                for d in ds:
                    h = mix(h, d)
                lines.append(f"{lab} all {h:016x}")
    return lines


def main(argv):
    mpfr_ref.self_checks()
    if "--print" in argv:
        blocks = int(argv[argv.index("--blocks") + 1]) if "--blocks" in argv else 2
        print("\n".join(render(digests(blocks), blocks == BLOCKS)))
        return 0
    if "--write" in argv or "--check" in argv:
        text = "\n".join(render(digests(BLOCKS), True)) + "\n"
        if "--write" in argv:
            EXPECTED.write_text(text)
            print(f"p4_glam: wrote {EXPECTED.relative_to(ROOT)} ({text.count(chr(10))} lines, "
                  f"{2 * len(OPS)} operations × {BLOCKS * BLOCK} inputs)")
            return 0
        want = EXPECTED.read_text() if EXPECTED.exists() else ""
        bad = [(a, b) for a, b in zip(text.splitlines(), want.splitlines()) if a != b]
        if bad or text != want:
            print(f"p4_glam --check: {len(bad)} lines differ from {EXPECTED.relative_to(ROOT)}")
            for a, b in bad[:10]:
                print(f"  model    {a}\n  expected {b}")
            return 1
        print(f"p4_glam --check: {text.count(chr(10))} lines agree ({2 * len(OPS)} operations × {BLOCKS * BLOCK})")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
