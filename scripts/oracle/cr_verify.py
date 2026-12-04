"""Verify sharira's vendored correctly rounded primitives against MPFR (ADR 003), bit for bit, on every target.

    python3 -I -B scripts/oracle/cr_verify.py --quick                # routine: a fixed 1/10 sample, ELF + aarch64
    python3 -I -B scripts/oracle/cr_verify.py                        # the full run, for the record: ELF, aarch64, PE
    python3 -I -B scripts/oracle/cr_verify.py --only ln,atan2f       # a subset of the fifteen functions
    python3 -I -B scripts/oracle/cr_verify.py --targets elf          # of elf, aarch64 (qemu), pe (wine)
    python3 -I -B scripts/oracle/cr_verify.py --work DIR             # driver source, binaries and job files in DIR
                                                                     # (default build/cr-verify, gitignored)
    python3 -I -B scripts/oracle/cr_verify.py --quick --tamper ln    # self-test: must report mismatches and exit 1

The functions: exp, ln, pow, sin, cos, sincos, acos, atan2 (binary64); expf, logf, sinf, cosf, sincosf, acosf, atan2f
(binary32). Exit status 1 on any mismatch, fast/full disagreement, midpoint-test disagreement or cross-target
difference; 2 on a build or run failure.

mastishk's scripts/oracle/cr_verify.py (rasayan 2.0.1's, ushma's and kimiya's before it), adapted to sharira's two
tiers (port plan §8.1, D1):
- binary64: `_shar_km_cr_exp`, `_ln`, `_pow`, `_sin`, `_cos`, `_sincos`, `_acos` and `_atan2`, which
  scripts/vendor_crmath.py vendors from kimiya 2.0.1 into src/crmath.cyr, each with its `_fast` and `_acc` paths;
- binary32: src/crf32.cyr's `_shar_cr_expf`, `_logf`, `_sinf`, `_cosf`, `_sincosf`, `_acosf`, `_atan2f` and `_powf`,
  which
  narrow those results and settle a binary32 midpoint with the accurate path (pow is binary64 only: the f64 islands').
Changes from mastishk's:
- sin, sincos, acos and atan2 join exp, ln, pow and cos, with kimiya 2.0.1's argument families (its
  scripts/oracle/cr_verify.py): `args_sc` for sin (seed 1007) and cos (1008), `args_acos` (1010) and `args_atan2`
  (1009, kimiya's bond and dihedral angles included), unchanged but for π, which comes from Machin's formula as in
  mastishk's cos. sincos is compared with MPFR's sin and cos on sin's arguments, as kimiya checks it, and its fast
  pair with its full pair;
- sharira's own families replace mastishk's (seeds 7001 … 7010; rust-old/src/*.rs read as text): muscle.rs's
  force-length exp(−(r − 1)²/0.45), passive exp(4·(r − 1)/ε_pe) and tendon exp(k·ε); fatigue.rs's endurance
  ln((MF∞ − MF0)/(MF∞ − MF_fail)), with ratios near 1 and over decades; allometry.rs's coeff·mass^exp and
  bridge.rs's Kleiber, Du Bois and Keller powers; glam's quaternion half-angles θ/2 and the pennation cos; the IK's
  and joint violation's acos of dot products and |w|; glam's Euler extraction atan2 over rotation-matrix entries,
  with signed zeros and quotients below 2^-59;
- the binary32 functions are new. Each gets about 200,000 binary32 arguments (seeds 7101 … 7110): binade-uniform over
  its domain, the regions where the binary64 code changes path (kimiya's families scaled to binary32, atan2's
  subnormal and exact quotients with the midpoints (2K + 1)·2^-150 among them), the call-site families above in
  binary32 arithmetic, about 2,000 arguments whose binary64 result lies within 2^16 binary64 ulps of a binary32
  midpoint (one-argument functions; screened from a seeded pool of 8·10^6 with the host libm, a heuristic for
  nearness, not an enumeration; --quick shrinks the pool tenfold instead of sampling the section), and the arguments
  known to land exactly on a midpoint (jantu's P3 over all 2^32 inputs, for the same correctly rounded sin and cos).
  Each result is compared with MPFR at 24 bits, the binary64 result it narrows with MPFR at 53, and the driver's
  midpoint test (`_shar_f32_is_mid`) with this script's. They have no fast or accurate entry points;
- the exp overflow and underflow thresholds of both formats are found here, with mpfr_ref.py;
- the driver includes src/crmath_data.cyr, src/crmath.cyr and src/crf32.cyr, and its records hold every output (two
  for sincos and sincosf).

Everything else is mastishk's method, unchanged. For each primitive it generates seeded arguments (deterministic:
random.Random with fixed seeds), runs a Cyrius driver that calls the function on every argument on each target, and
compares every result bit for bit with the correctly rounded MPFR value (scripts/oracle/mpfr_ref.py: MPFR at 53 or 24
bits with the format's exponent range, subnormalized). Each binary64 primitive gets:
- about 10^6 arguments: binade-uniform over the domain plus the dense regions where the code changes path or the
  rounding is delicate, every special and exact case, and the known hard-to-round arguments;
- the accurate path forced (the `_acc` entry point) on 100,000 of them plus the special/hard and corpus sections;
- the fast path (`_fast`) checked against the full result wherever its rounding test passes;
- the same bits, and the same fast-path flags, on every target.
Every function also gets the golden corpus's class-C rows (tests/golden/math.tsv: write it first with gen.py).

The driver is built into --work (build/cr-verify) with the project's cyrius.cyml, and any compiler warning fails the
build. Job and result files are written there too, never to /tmp, and deleted after each run. Targets run one at a
time, and a run counts only if its result file has exactly the expected size (one retry, reported). Every target
must give the same bits and the same flags as the first. No Rust anywhere (ADR 001).
"""
import array
import importlib.util
import math
import os
import random
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True   # no __pycache__ in scripts/oracle/
_here = Path(__file__).resolve().parent


def _load(name):
    """A sibling script by path (`-I` keeps the script's directory off sys.path)."""
    spec = importlib.util.spec_from_file_location(name, _here / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mpfr_ref = _load("mpfr_ref")
M = mpfr_ref

# (id, name, full entry, accurate entry (None: binary32), MPFR references (one per output), glibc names, golden fn).
# Ids are kimiya's for binary64 (10: its probe-only sincos id), 20 + kimiya's for binary32.
FUNCS = [
    (0, "exp", "_shar_km_cr_exp", "_shar_km_cr_exp_acc", (M.exp,), ("exp",), "f64::exp"),
    (3, "ln", "_shar_km_cr_ln", "_shar_km_cr_ln_acc", (M.log,), ("log",), "f64::ln"),
    (5, "pow", "_shar_km_cr_pow", "_shar_km_cr_pow_acc", (M.pow,), ("pow",), "f64::powf"),
    (6, "sin", "_shar_km_cr_sin", "_shar_km_cr_sin_acc", (M.sin,), ("sin",), "f64::sin"),
    (7, "cos", "_shar_km_cr_cos", "_shar_km_cr_cos_acc", (M.cos,), ("cos",), "f64::cos"),
    (10, "sincos", "_shar_km_cr_sincos", "_shar_km_cr_sincos_acc", (M.sin, M.cos), ("sin", "cos"), "f64::sin_cos"),
    (9, "acos", "_shar_km_cr_acos", "_shar_km_cr_acos_acc", (M.acos,), ("acos",), "f64::acos"),
    (8, "atan2", "_shar_km_cr_atan2", "_shar_km_cr_atan2_acc", (M.atan2,), ("atan2",), "f64::atan2"),
    (20, "expf", "_shar_cr_expf", None, (M.expf,), ("expf",), "f32::exp"),
    (23, "logf", "_shar_cr_logf", None, (M.logf,), ("logf",), "f32::ln"),
    (26, "sinf", "_shar_cr_sinf", None, (M.sinf,), ("sinf",), "f32::sin"),
    (27, "cosf", "_shar_cr_cosf", None, (M.cosf,), ("cosf",), "f32::cos"),
    (30, "sincosf", "_shar_cr_sincosf", None, (M.sinf, M.cosf), ("sinf", "cosf"), "f32::sin_cos"),
    (29, "acosf", "_shar_cr_acosf", None, (M.acosf,), ("acosf",), "f32::acos"),
    (28, "atan2f", "_shar_cr_atan2f", None, (M.atan2f,), ("atan2f",), "f32::atan2"),
    (25, "powf", "_shar_cr_powf", None, (M.powf,), ("powf",), "f32::powf"),
]
REF64 = {20: (M.exp,), 23: (M.log,), 26: (M.sin,), 27: (M.cos,), 30: (M.sin, M.cos), 29: (M.acos,),
         28: (M.atan2,), 25: (M.pow,)}   # the binary64 result each binary32 function narrows
ARITY = {5: 2, 8: 2, 25: 2, 28: 2}   # argument words; 1 elsewhere
NOUT = {10: 2, 30: 2}         # outputs per argument (sin, cos); 1 elsewhere
N_UNIFORM = 700_000
N_ACC = 100_000
QUICK_DIV = 10          # --quick keeps 1 argument in QUICK_DIV of every sampled section
QUICK_ACC = 10_000
FORCED = ("special+hard", "golden corpus (class C)")   # sections run whole in --quick, and all forced accurate
NEAR_MID = "near binary32 midpoints (screened)"        # run whole: --quick shrinks its pool instead
POOL = 8_000_000        # the screen's pool of binary32 arguments (--quick: POOL / QUICK_DIV)
MID_W = 1 << 16         # the screen's window, in binary64 ulps either side of a binary32 midpoint
RUN_TIMEOUT = 1800      # seconds for one driver run on any target: a backstop for a hung runner, not a speed gate

fb = mpfr_ref.from_bits
bits = mpfr_ref.bits
f32 = mpfr_ref.f32
f32_bits = mpfr_ref.f32_bits
fb32 = mpfr_ref.from_bits32
INF = float("inf")
NAN = float("nan")


def ulps(x, k):
    """x moved k ulps along the ordered bit line (k may be negative), staying finite."""
    b = bits(x)
    o = b if b < (1 << 63) else -(b & ((1 << 63) - 1))
    o += k
    nb = o if o >= 0 else ((-o) | (1 << 63))
    y = fb(nb)
    return y if math.isfinite(y) else x


def binade_uniform(rng, n, emin, emax, signs=(1, -1)):
    """n doubles with a uniformly random binade 2^e (emin <= e <= emax; the subnormal binades too) and a
    uniformly random significand in it."""
    out = []
    for _ in range(n):
        e = rng.randint(emin, emax)
        if e < -1022:   # a subnormal binade: the leading bit at 2^e
            k = e + 1074
            x = fb((1 << k) | rng.randrange(0, 1 << k))
        else:
            x = fb(((e + 1023) << 52) | rng.randrange(0, 1 << 52))
        out.append(rng.choice(signs) * x)
    return out


def around(x, k, rng=None, n=None):
    """x and k ulps either side (all of them), or n random offsets within +-k."""
    if n is None:
        return [ulps(x, d) for d in range(-k, k + 1)]
    return [ulps(x, rng.randint(-k, k)) for _ in range(n)]


SPECIALS = [0.0, -0.0, INF, -INF, NAN, fb(1), -fb(1), fb(0x0010000000000000), -fb(0x0010000000000000),
            fb(0x7FEFFFFFFFFFFFFF), -fb(0x7FEFFFFFFFFFFFFF), 1.0, -1.0, 2.0, 0.5, 10.0, 0.1, -0.1,
            fb(0x000FFFFFFFFFFFFF), 2.0 ** -54, -2.0 ** -54, 2.0 ** -53, -2.0 ** -53, 2.0 ** -30, -2.0 ** -30,
            2.0 ** -6, -2.0 ** -6, 708.0, -708.0, 307.0, -307.0]


def _b2f(mant, e, neg=False):
    ip, fp = mant.split(".")
    from fractions import Fraction
    v = Fraction(int(ip + fp, 2), 2 ** len(fp)) * Fraction(2) ** e
    x = float(v)
    return -x if neg else x


# Lefèvre–Muller 2003 worst-case database (Tables 4 and 5): exp and ln hardest-to-round arguments.
HARD_EXP = [
    _b2f("1.1110110100110001100011101111101101100010011111101010", -27, True),
    _b2f("1.0100000000000000000000000000000000000000000000110010", -46, True),
    _b2f("1.0000000000000000000000000000000000000000000000000001", -51, True),
    _b2f("1.1111111111111111111111111111111111111111111111111111", -53),
    _b2f("1.1111111111111111111111111111111111111111111110000000", -46),
    _b2f("1.0001111111111111111111111111111111111111111110101111", -45),
    _b2f("110.00001111010100101111001101111010111011001111110100", 0),
]
HARD_LN = [
    _b2f("1.1110101001110001110110000101110011101110000000100000", -509),
    _b2f("1.1001010001110110111000110000010011001101011111000111", -384),
    _b2f("1.0010011011101001110001001101001100100111100101100000", -232),
    _b2f("1.0110000100111001010101011101110010000000001011111000", -35),
    _b2f("1.0110001010101000100001100001001101100010100110110110", 678),
]
LN2 = 0.6931471805599453
LN10 = 2.302585092994046


def args_exp(rng, lim):
    ovf, unf = lim["EXP_OVF"], lim["EXP_UNF"]
    red = []
    for _ in range(30_000):  # reduction boundaries: (K + 1/2)·ln2/512 (K's rounding flips), K·ln2/512 (r ≈ 0)
        k = rng.randint(-550_000, 524_000)
        red.append(ulps((k + 0.5) * LN2 / 512, rng.randint(-3, 3)))
        red.append(ulps(k * LN2 / 512, rng.randint(-3, 3)))
    return [
        ("special+hard", list(SPECIALS) + HARD_EXP + [-h for h in HARD_EXP]),
        ("binade-uniform", binade_uniform(rng, N_UNIFORM, -1074, 9)),
        ("typical [-700,700]", [rng.uniform(-700.0, 700.0) for _ in range(50_000)]),
        ("[-1,1]", [rng.uniform(-1.0, 1.0) for _ in range(50_000)]),
        ("subnormal results", [rng.uniform(unf - 0.01, -708.0) for _ in range(120_000)]),
        ("overflow end", [rng.uniform(700.0, ovf + 0.01) for _ in range(40_000)]),
        ("thresholds+-ulps", around(ovf, 2000) + around(unf, 2000) + around(708.0, 500) + around(-708.0, 500)
         + around(-708.3964185322641, 2000)),                               # the last: results near DBL_MIN
        ("tiny |x|", [math.copysign(2.0 ** rng.uniform(-60, -25), rng.random() - 0.5) for _ in range(60_000)]
         + around(2.0 ** -54, 300) + around(-2.0 ** -54, 300) + around(2.0 ** -30, 300) + around(-2.0 ** -30, 300)),
        ("reduction edges", red),
    ]


# ── sin and cos: kimiya 2.0.1's families (args_sc, seeds 1007 and 1008), with π from Machin's formula ──

def _pi_scaled(bits_):
    """floor(π · 2^bits_), from Machin's formula π = 16·atan(1/5) − 4·atan(1/239) in exact integer arithmetic."""
    def atan_inv(n, scale):
        total, term, k, sign, n2 = 0, scale // n, 1, 1, n * n
        while term:
            total += sign * (term // k)
            term //= n2
            k += 2
            sign = -sign
        return total
    guard = 64
    s = 1 << (bits_ + guard)
    return (16 * atan_inv(5, s) - 4 * atan_inv(239, s)) >> guard


_PI_BITS = 1600
_PI_INT = _pi_scaled(_PI_BITS)


def _kpio2(k):
    """RN(k·π/2) as a double: Python's float(Fraction) rounds correctly."""
    from fractions import Fraction
    return float(Fraction(k * _PI_INT, 1 << (_PI_BITS + 1)))


def _twopi_int():
    """2/π to 1,344 bits as an integer T (2/π ≈ T/2^1344), kimiya's precision."""
    nb = 1344
    return (1 << (nb + 1 + _PI_BITS)) // _PI_INT, nb


# Lefèvre–Muller 2003 worst cases (kimiya's HARD_SIN, HARD_COS, HARD_ASIN, HARD_ACOS, HARD_ATAN) and the
# huge-argument cases of Hanrot, Lefèvre, Stehlé and Zimmermann (kimiya's HARD_SC_BIG), checked there with 400-bit
# MPFR.
HARD_SIN = [float.fromhex(h) for h in (
    "0x1.e0000000001c2p-20", "0x1.598bae9e632f6p-7", "0x1.fe767739d0f6dp-2", "0x1.921fb54442d18p+0",
    "0x1.6756745770a51p+1")]
HARD_ASIN = [float.fromhex(h) for h in ("0x1.dfffffffff02ep-20", "0x1.dffffffffc0b8p-19", "0x1.e9950730c4696p-2")]
HARD_COS = [float.fromhex(h) for h in (
    "0x1.8000000000009p-23", "0x1.8000000000024p-22", "0x1.2000000000f30p-18", "0x1.06b505550e6b2p-9",
    "0x1.97ccd3d2c438fp-6", "0x1.6b8a6273d7c21p+0")]
HARD_ACOS = [float.fromhex("0x1.fd737be914578p-11")]
HARD_ATAN = [float.fromhex(h) for h in (
    "0x1.e000000000546p-21", "0x1.22e8d75e2bc7fp-11", "0x1.a933fe176b375p-3", "0x1.7ba49f739829fp-1",
    "0x1.06b8e2c3cc000p+52")]
HARD_SC_BIG = [4621478864517314 * 2.0 ** 971, 5501214608935005 * 2.0 ** 971, 6381956970095103 * 2.0 ** 797]
PI = math.pi


def closest_to_pio2_multiples(p=53, emax=1023):
    """In every binade [2^e, 2^(e+1)), e = 0 ... emax, the p-bit floats m·2^(e−p+1) closest to a multiple of π/2
    (kimiya's continued-fraction construction: unchanged for p = 53; p = 24, emax = 127 for binary32)."""
    t, nb = _twopi_int()
    out = []
    for e in range(0, emax + 1):
        if nb - (e - (p - 1)) < 0:
            break
        num, den = t, 1 << (nb - (e - (p - 1)))
        p0, q0, p1, q1 = 0, 1, 1, 0
        a, b = num, den
        conv = []
        while b and q1 < (1 << p):
            c = a // b
            a, b = b, a - c * b
            p0, q0, p1, q1 = p1, q1, c * p1 + p0, c * q1 + q0
            conv.append(q1)
        for q in conv:
            if q < (1 << (p - 13)) or q >= (1 << p):
                continue
            tlo = -(-(1 << (p - 1)) // q)
            for tt in range(tlo, tlo + 4):
                m = tt * q
                if (1 << (p - 1)) <= m < (1 << p):
                    out.append(math.ldexp(float(m), e - (p - 1)))
    return out


def args_sc(rng, lim):
    tiny_edges = [2.0 ** -26, 2.0 ** -27, 2.0 ** -25]
    sp = list(SPECIALS) + [ulps(v, d) for v in tiny_edges for d in range(-3, 4)] + \
        [k * PI / 2 for k in range(-40, 41)] + [ulps(k * PI / 2, d) for k in range(1, 9) for d in (-2, -1, 1, 2)] + \
        [2 * PI, -2 * PI, PI, -PI, 2.0 ** 20, ulps(2.0 ** 20, -1), 2.0 ** 1023, fb(0x7FEFFFFFFFFFFFFF)]
    hard = HARD_SIN + HARD_COS + HARD_SC_BIG + [ulps(h, d) for h in HARD_SC_BIG for d in (-2, -1, 1, 2)]
    hard += [-h for h in hard]
    near = []
    for _ in range(25_000):                        # RN(k π/2) ± ulps, k < 2^40
        k = rng.choice([rng.randint(1, 64), rng.randint(1, 1 << 12), rng.randint(1, 1 << 20), rng.randint(1, 1 << 40)])
        x = _kpio2(k)
        for d in (rng.randint(-40, 40), rng.randint(-3, 3), 0, rng.randint(-2000, 2000)):
            near.append(math.copysign(ulps(x, d), rng.random() - 0.5))
    closest = closest_to_pio2_multiples()
    closest = [ulps(x, d) for x in closest for d in (-1, 0, 1)]
    closest += [-x for x in closest]
    fft = [-(2.0 * PI) / (1 << k) for k in range(1, 21)] + [-(2.0 * PI) / n for n in range(2, 4097)] + \
        [-(2.0 * PI) / rng.randint(2, 1 << 20) for _ in range(40_000)]
    edges = []
    for _ in range(15_000):                        # r near (i + 1/2)/256: the table index's rounding
        i = rng.randint(-201, 201)
        k = rng.choice([0, 0, 1, 2, 3, rng.randint(1, 1 << 19)])
        x0 = k * PI / 2 + (i + 0.5) / 256
        edges += [ulps(x0, rng.randint(-3, 3)), ulps(k * PI / 2 + i / 256, rng.randint(-3, 3))]
    return [
        ("special+hard", sp + hard),
        ("binade-uniform", binade_uniform(rng, 470_000, -1074, 1023)),
        ("PR range [-2.2, 3.2]", [rng.uniform(-2.2, 3.2) for _ in range(100_000)]),
        ("[-8, 8]", [rng.uniform(-8.0, 8.0) for _ in range(40_000)]),
        ("near k*pi/2 (k < 2^40)", near),
        ("closest to k*pi/2 per binade", closest),
        ("FFT angles -2pi/n", fft),
        ("huge [2^20, 2^1024)", binade_uniform(rng, 90_000, 20, 1023)),
        ("[0, 2^20] and the 2^20 edge", [rng.uniform(-2.0 ** 20, 2.0 ** 20) for _ in range(40_000)]
         + around(2.0 ** 20, 2000) + around(-2.0 ** 20, 2000)),
        ("tiny |x|", [math.copysign(2.0 ** rng.uniform(-60, -18), rng.random() - 0.5) for _ in range(40_000)]
         + [ulps(v, d) for v in tiny_edges for d in range(-500, 501)]),
        ("table edges (i + 1/2)/256", edges),
    ]


# ── atan2 and acos: kimiya 2.0.1's families (args_atan2, seed 1009; args_acos, seed 1010), unchanged ──

def atan2_specials():
    vals = [0.0, -0.0, fb(1), -fb(1), 1.0, -1.0, 2.0, -0.5, fb(0x7FEFFFFFFFFFFFFF), -fb(0x7FEFFFFFFFFFFFFF),
            INF, -INF, NAN, 3.0, -3.0, 2.0 ** -1022, -(2.0 ** -1022), 1e300, -1e-300]
    return [(y, x) for y in vals for x in vals]


def _vec(rng, scale):
    return [rng.uniform(-1.0, 1.0) * scale for _ in range(3)]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def bond_and_dihedral(rng, n):
    """kimiya's potential::bond_angle atan2(|ba x bc|, ba.bc) and dihedral_angle atan2(|b2| b1.n2, n1.n2), in doubles,
    at Angstrom (1) and metre (1e-10) scales, with near-collinear and perpendicular geometries."""
    bond, dih = [], []
    for _ in range(n):
        sc = rng.choice([1.0, 1e-10, 1.5, 1e-9, 3.7e-11])
        ba = _vec(rng, sc)
        bc = _vec(rng, sc)
        shape = rng.random()
        if shape < 0.25:                         # near-collinear (angle near 0 or pi)
            eps = 2.0 ** rng.uniform(-50, -5)
            sgn = rng.choice([1.0, -1.0])
            bc = [sgn * v * rng.uniform(0.5, 2.0) + eps * sc * rng.uniform(-1, 1) for v in ba]
        elif shape < 0.4:                        # near-perpendicular
            c = _cross(ba, _vec(rng, sc))
            nn = math.sqrt(_dot(c, c)) or 1.0
            bc = [v / nn * sc + 2.0 ** rng.uniform(-50, -5) * sc * rng.uniform(-1, 1) for v in c]
        cr = _cross(ba, bc)
        bond.append((math.sqrt(_dot(cr, cr)), _dot(ba, bc)))
        b1, b2, b3 = _vec(rng, sc), _vec(rng, sc), _vec(rng, sc)
        if shape < 0.2:
            b3 = [v + 2.0 ** rng.uniform(-40, -5) * sc * rng.uniform(-1, 1) for v in b1]
        n1 = _cross(b1, b2)
        n2 = _cross(b2, b3)
        dih.append((math.sqrt(_dot(b2, b2)) * _dot(b1, n2), _dot(n1, n2)))
    return bond, dih


def args_atan2(rng, lim):
    sgn = lambda: rng.choice((1.0, -1.0))   # noqa: E731
    quad = [(sgn() * binade_uniform(rng, 1, -1074, 1023, signs=(1,))[0],
             sgn() * binade_uniform(rng, 1, -1074, 1023, signs=(1,))[0]) for _ in range(300_000)]
    diffs = []
    for _ in range(200_000):                     # every exponent difference, -2097 ... 2097
        d = rng.randint(-2097, 2097)
        lo, hi = max(-1074, -1074 - d), min(1023, 1023 - d)
        e = rng.randint(lo, hi)
        y = binade_uniform(rng, 1, e + d, e + d, signs=(1,))[0]
        x = binade_uniform(rng, 1, e, e, signs=(1,))[0]
        diffs.append((sgn() * y, sgn() * x))
    near_pi = [(sgn() * x * 2.0 ** -rng.uniform(0, 80), -x) for x in
               (binade_uniform(rng, 1, -900, 900, signs=(1,))[0] for _ in range(60_000))]
    near_pio2 = [(sgn() * y, sgn() * y * 2.0 ** -rng.uniform(0, 80)) for y in
                 (binade_uniform(rng, 1, -900, 900, signs=(1,))[0] for _ in range(60_000))]
    sub = []
    for _ in range(60_000):                      # quotients from 2^-1100 to 2^-1015 (x > 0): subnormal, and below
        eq = rng.randint(-1100, -1015)
        ex = rng.randint(-1074 - eq, 1023)
        x = binade_uniform(rng, 1, ex, ex, signs=(1,))[0]
        y = binade_uniform(rng, 1, eq + ex, eq + ex, signs=(1,))[0]
        sub.append((sgn() * y, x))
    for _ in range(20_000):                      # exact quotients, midpoints (2K+1)*2^-1075 among them
        k = rng.randint(1, 1 << rng.randint(1, 52)) | 1
        b = rng.randint(1, 1021)
        a = rng.choice([-1075, -1075, -1076, -1074, -1060, rng.randint(-1100, -1000)])
        y = math.ldexp(float(k), a + b)
        if y != 0.0 and math.isfinite(y):
            sub.append((sgn() * y, math.ldexp(1.0, b)))
            sub.append((sgn() * y * 3.0, math.ldexp(3.0, b)))
    sub += [(3 * 2.0 ** -60, 2.0 ** 1015), (-3 * 2.0 ** -60, 2.0 ** 1015), (5 * 2.0 ** -61, 2.0 ** 1015),
            (2.0 ** -1074, 1.5), (2.0 ** -1074, 2.0 ** 1023), (fb(3), 2.0)]
    jpts = []
    for _ in range(30_000):                      # |y/x| near (j + 1/2)/256, near j/256, near 1
        j = rng.randint(0, 255)
        x = sgn() * binade_uniform(rng, 1, -500, 500, signs=(1,))[0]
        for z in ((j + 0.5) / 256, j / 256 + 2.0 ** -rng.uniform(20, 52), 1.0 - 2.0 ** -rng.uniform(1, 53)):
            jpts.append((sgn() * abs(x) * z, x))
    jpts += [(v, v) for v in binade_uniform(rng, 2000, -1074, 1023)] + \
        [(v, -v) for v in binade_uniform(rng, 2000, -1074, 1023)]
    bond, dih = bond_and_dihedral(rng, 100_000)
    hard = [(h, 1.0) for h in HARD_ATAN] + [(-h, 1.0) for h in HARD_ATAN] + \
        [(h * 2.0 ** k, 2.0 ** k) for h in HARD_ATAN for k in (-1000, -60, -1, 1, 60, 900)] + \
        [(1.0, h) for h in HARD_ATAN] + [(-1.0, -h) for h in HARD_ATAN]
    return [
        ("special+hard", atan2_specials() + hard),
        ("quadrants, binade-uniform", quad),
        ("every exponent difference", diffs),
        ("near +-pi (|y| << |x|, x < 0)", near_pi),
        ("near +-pi/2 (|x| << |y|)", near_pio2),
        ("subnormal and exact quotients", sub),
        ("|y/x| near j/256 and 1, |y| = |x|", jpts),
        ("bond angles", bond),
        ("dihedral angles", dih),
    ]


def args_acos(rng, lim):
    sp = list(SPECIALS) + [ulps(2.0 ** -56, d) for d in range(-3, 4)] + [-ulps(2.0 ** -56, d) for d in range(-3, 4)] + \
        [1.0000000000000002, -1.0000000000000002, 2.0, -2.0] + HARD_ACOS + [-h for h in HARD_ACOS] + \
        [math.sin(h) for h in HARD_ASIN] + [ulps(h, d) for h in HARD_ACOS for d in range(-5, 6)]
    near1 = [1.0 - 2.0 ** -rng.uniform(1, 53) for _ in range(100_000)] + \
        [-1.0 + 2.0 ** -rng.uniform(1, 53) for _ in range(80_000)] + around(1.0, 3000) + around(-1.0, 3000)
    near1 = [v for v in near1 if abs(v) <= 1.0]
    branch = []
    for v in (0.5, 0.7071067811865476, 0.7071067811865475, 0.25, 0.1):
        branch += around(v, 2000) + around(-v, 2000)
    return [
        ("special+hard", sp),
        ("[-1, 1]", [rng.uniform(-1.0, 1.0) for _ in range(330_000)]),
        ("near +-1", near1),
        ("near 0", [math.copysign(2.0 ** -rng.uniform(1, 60), rng.random() - 0.5) for _ in range(150_000)]),
        ("binade-uniform |x| < 1", [v for v in binade_uniform(rng, 220_000, -1074, -1)]),
        ("branch points +-1/2, +-1/sqrt2, ...", branch),
        ("PR-like (-q/2)/sqrt(-p^3/27)", [math.copysign(min(1.0, rng.uniform(0, 1) ** 0.25), rng.random() - 0.5)
                                         for _ in range(100_000)]),
    ]


def args_log(rng, lim):
    edges = []
    for _ in range(40_000):     # interval edges of the 512-entry table, in random binades
        j = rng.randrange(0, 512)
        e = rng.randint(-1021, 1022)
        b = 0x3FE7FC0000000000 + j * (1 << 43) + rng.randint(-4, 4)
        b = (b & 0x000FFFFFFFFFFFFF) | (((b >> 52) + e) << 52)
        if 0 < b < 0x7FF0000000000000:
            edges.append(fb(b))
    return [
        ("special+hard", list(SPECIALS) + HARD_LN + [-1.0, -INF, -2.5]),
        ("powers of 10", [10.0 ** k for k in range(-30, 31)]
         + [ulps(10.0 ** k, d) for k in range(-25, 26) for d in range(-50, 51) if d]),
        ("binade-uniform", binade_uniform(rng, N_UNIFORM, -1074, 1023, signs=(1,))),
        ("negative", binade_uniform(rng, 20_000, -1074, 1023, signs=(-1,))),
        ("near 1", [rng.uniform(1 - 2.0 ** -6, 1 + 2.0 ** -6) for _ in range(150_000)] + around(1.0, 3000)),
        ("[0.5,2]", [rng.uniform(0.5, 2.0) for _ in range(50_000)]),
        ("subnormal x", [fb(rng.randrange(1, 1 << 52)) for _ in range(30_000)]),
        ("table edges", edges),
    ]


# Published hard pow cases (Hubrecht, Jeannerod and Zimmermann, "Towards a correctly-rounded and fast power
# function in binary64 arithmetic", ARITH 2023, slides 2, 5 and 6): libraries that misrounded them.
HARD_POW = [
    (float.fromhex("0x1.0fbcd29b56829p-1"), float.fromhex("0x1.57347b643eac2p-1")),
    (float.fromhex("0x1.30b3e414e3d3bp-1"), float.fromhex("0x1.a6c0a38da8066p-1")),
    (float.fromhex("0x1.470574d68e0afp+1"), float.fromhex("0x1.02e0706205c0ep+1")),
    (float.fromhex("0x1.f80b060553772p-1"), float.fromhex("0x1.99cp+13")),      # 49 identical bits
    (float.fromhex("0x1.524ebae943097p+1"), float.fromhex("0x1.ep-2")),         # 64 identical bits
]


def pow_specials():
    """Every C99 Annex F special pair, over the special values of x and y."""
    xs = [0.0, -0.0, 1.0, -1.0, INF, -INF, NAN, 0.5, -0.5, 2.0, -2.0, fb(1), -fb(1), 1.5, -1.5,
          fb(0x7FEFFFFFFFFFFFFF), -fb(0x7FEFFFFFFFFFFFFF), 10.0, -10.0]
    ys = [0.0, -0.0, 1.0, -1.0, 2.0, -2.0, 3.0, -3.0, 0.5, -0.5, 2.5, -2.5, INF, -INF, NAN,
          fb(0x7FEFFFFFFFFFFFFF), -fb(0x7FEFFFFFFFFFFFFF), 2.0 ** 53, 2.0 ** 53 + 2, 2.0 ** 53 - 1,
          -(2.0 ** 53 - 1), 2.0 ** 64, 2.0 ** 63 + 2 ** 11, fb(1), -fb(1), 1e-300, 1075.0, -1075.0]
    return [(x, y) for x in xs for y in ys]


def args_pow(rng, lim):
    """(x, y) pairs over the regions that matter, by section."""
    def t_over(lo, hi, n, xgen):
        out = []
        for _ in range(n):
            x = xgen()
            l = math.log(x)
            if l == 0.0:
                continue
            out.append((x, rng.uniform(lo, hi) / l))
        return out
    pos = lambda: binade_uniform(rng, 1, -1074, 1023, signs=(1,))[0]                  # noqa: E731
    near1 = lambda: 1.0 + math.copysign(2.0 ** rng.uniform(-52, -1), rng.random() - 0.5)   # noqa: E731
    exact = []
    for m in (1, 3, 5, 7, 9, 11, 13, 15, 17, 21, 25, 27, 49, 81, 125, 243, 625, 2187, 3**10, 3**20, 3**33, 5**22,
              7**18):
        for e in range(-1100, 1050, 37):
            x = math.ldexp(float(m), e) if -1200 < e + m.bit_length() < 1024 else 0.0
            if not (0 < x < INF) or x != x:
                continue
            for n in range(1, 41):
                exact.append((x, float(n)))
                exact.append((x, -float(n)))
    for a in (1, 3, 5, 7, 9, 11, 13, 15, 27, 31, 101, 1001, 3**6, 65535, 2**26 - 1):
        for e in range(-540, 520, 23):
            for k, root in ((1, 2), (2, 4), (3, 8), (1, 2)):
                if a ** root >= 2 ** 53 or not (-1074 < root * e + (a ** root).bit_length() < 1024):
                    continue
                x = math.ldexp(float(a ** root), root * e)
                if not (0 < x < INF):
                    continue
                for n in range(1, 36, 2):
                    exact.append((x, n / 2 ** k))
                    exact.append((x, -n / 2 ** k))
    for e in range(-1080, 1024):                       # powers of two: exact, the tie 2^-1075, out of range
        for y in (0.5, 1.5, 2.0, 3.0, -0.5, -1.0, 0.25, 1.25):
            exact.append((math.ldexp(1.0, max(e, -1074)), y))
    exact += [(3 * 2.0 ** -215, 5.0), (9 * 2.0 ** -430, 2.5), (0.5, 1075.0), (0.5, 1074.0), (2.0, -1075.0),
              (4.0, -537.5), (0.25, 537.5), (10.0, 23.0), (10.0, 22.0), (27.0, float.fromhex("0x1.5555555555555p-2"))]
    sq = []                                            # perfect squares and cubes with y = 0.5, 1.5, 2.5, 1/3
    for _ in range(20_000):
        a = rng.randrange(1, 1 << 26)
        e = rng.randint(-330, 330)
        xs = math.ldexp(float(a * a), 2 * e)
        xc = math.ldexp(float(a ** 3), 3 * e) if a < (1 << 17) else xs
        for y in (0.5, 1.5, 2.5, -0.5, float.fromhex("0x1.5555555555555p-2")):
            sq.append((xs, y))
            sq.append((xc, y))
    negint = []
    for _ in range(60_000):
        x = -binade_uniform(rng, 1, -60, 60, signs=(1,))[0]
        n = rng.choice([rng.randint(-300, 300), rng.randint(-40, 40), 2 ** 53 + 2 * rng.randint(0, 99),
                        2 ** 53 - 1 - 2 * rng.randint(0, 99), rng.randint(-2000, 2000)])
        negint.append((x, float(n)))
    return [
        ("special+hard", pow_specials() + HARD_POW),
        ("x binade-uniform, y in [-1100,1100]", [(pos(), rng.uniform(-1100.0, 1100.0)) for _ in range(250_000)]),
        ("x binade-uniform, |y ln x| <= 745", t_over(-745.0, 709.0, 200_000, pos)),
        ("typical x in (0,100], y in [-10,10]",
         [(rng.uniform(1e-3, 100.0), rng.uniform(-10.0, 10.0)) for _ in range(50_000)]),
        ("subnormal results", t_over(-745.2, -708.3, 80_000, pos)),
        ("overflow end", t_over(700.0, 709.8, 60_000, pos)),
        ("x near 1, huge y", t_over(-745.0, 709.0, 120_000, near1)),
        ("x subnormal", [(fb(rng.randrange(1, 1 << 52)), rng.uniform(-1.5, 1.5)) for _ in range(30_000)]),
        ("negative x, integer y", negint),
        ("exact and midpoint families", exact),
        ("squares/cubes, y = 1/2, 3/2, 5/2, 1/3", sq),
        ("tiny |y|", [(pos(), math.copysign(2.0 ** rng.uniform(-80, -20), rng.random() - 0.5)) for _ in range(30_000)]),
        ("y = 2.5 (x^2.5)", [(binade_uniform(rng, 1, -500, 409, signs=(1,))[0], 2.5) for _ in range(40_000)]),
    ]


# ── sharira's own families: its call sites over their ranges (port plan §8.1; rust-old/src/*.rs read as text) ──
#
# Each takes the format's width w and a count scale sc. At w = 64 the arithmetic is binary64 (the f64 tier, 2.1.0);
# at w = 32 every operation is rounded to binary32, in the spec's order (the f32 tier, 2.0.0).

ALLOMETRIC_EXPS = (0.33, 0.36, 1.09, 0.67, 0.38, -0.17, -0.25, 0.75,     # AllometricParams::mammalian()
                   0.34, 1.07, 0.35, -0.20, -0.23, 0.72)                  # ::avian() (0.33 and 0.67 shared)


def _rnd(w):
    return f32 if w == 32 else float


def _around_w(x, k, w):
    return around32(x, k) if w == 32 else around(x, k)


def shar_exp(rng, w=64, sc=1.0):
    """muscle.rs: active_force_length's exp(−(r − 1)²/0.45), r the length ratio in [0, 2] (and its ulps around 1);
    passive_force_length's exp(k_pe·(r − 1)/ε_pe), k_pe = 4, r in (1, 2.5], ε_pe 0.6 or [0.05, 1], and its normaliser
    exp(4); tendon_force's exp(k·ε), k the stiffness (35, or [5, 100]), ε = (L − s)/s up to EPS0 = 0.033, and
    exp(k·EPS0)."""
    R = _rnd(w)
    c45, kpe, eps0 = R(0.45), R(4.0), R(0.033)
    fl = []
    for _ in range(int(100_000 * sc)):
        d = R(R(rng.uniform(0.0, 2.0)) - 1.0)
        fl.append(R(-R(d * d) / c45))
    for r in _around_w(1.0, 2000, w):              # r − 1 exact (Sterbenz)
        fl.append(R(-R((r - 1.0) * (r - 1.0)) / c45))
    pe = [kpe]
    for _ in range(int(60_000 * sc)):
        r = R(rng.uniform(1.0, 2.5))
        ps = R(0.6) if rng.random() < 0.5 else R(rng.uniform(0.05, 1.0))
        pe.append(R(kpe * R(R(r - 1.0) / ps)))
    td = []
    for _ in range(int(60_000 * sc)):
        k = R(35.0) if rng.random() < 0.5 else R(rng.uniform(5.0, 100.0))
        s = R(rng.uniform(0.005, 0.5))                       # tendon slack length (m)
        ln = R(s * (1.0 + rng.uniform(0.0, 0.034)))          # tendon length (m)
        strain = R(R(ln - s) / s)
        td.append(R(k * (strain if 0.0 < strain <= eps0 else eps0)))
    return [
        ("sharira: force-length -(r-1)^2/0.45, r in [0, 2]", fl),
        ("sharira: passive 4*(r-1)/strain, r in (1, 2.5]", pe),
        ("sharira: tendon k*strain, strain <= 0.033", td),
    ]


def fatigue_ratios(rng, n, w):
    """fatigue.rs time_to_exhaustion's (MF∞ − MF0)/(MF∞ − MF_fail): F in [1e-4, 0.3] (default 0.009), R in [1e-5, 0.1]
    (default 0.002), the target load TL and MF0 in [0, 1], MF_fail = 1 − TL, MF∞ = F·TL/R, where MF0 < MF_fail <
    MF∞ (the other cases return before the ln)."""
    R = _rnd(w)
    out = []
    while len(out) < n:
        f = R(10.0 ** rng.uniform(-4.0, -0.5))
        r = R(10.0 ** rng.uniform(-5.0, -1.0))
        tl = R(rng.uniform(0.0, 1.0))
        mf0 = R(rng.uniform(0.0, 1.0))
        mf_fail = R(1.0 - tl)
        if not mf0 < mf_fail:
            continue
        mf_inf = R(R(f * tl) / r)
        if not mf_inf > mf_fail:
            continue
        out.append(R(R(mf_inf - mf0) / R(mf_inf - mf_fail)))
    return out


def shar_ln(rng, w=64, sc=1.0):
    """fatigue.rs: the endurance time's ln of the ratio above, ratios just above 1 (1 + 10^-15 ... 2, binary32 from
    1 + 10^-7.5) and over decades (1 ... 1e12)."""
    R = _rnd(w)
    lo = -15.0 if w == 64 else -7.5
    return [
        ("sharira: fatigue endurance ratio", fatigue_ratios(rng, int(100_000 * sc), w)),
        ("sharira: ratios near 1", [R(1.0 + 10.0 ** rng.uniform(lo, 0.0)) for _ in range(int(50_000 * sc))]),
        ("sharira: ratios over decades 1 ... 1e12",
         [R(10.0 ** rng.uniform(0.0, 12.0)) for _ in range(int(50_000 * sc))]),
    ]


def shar_pow(rng):
    """allometry.rs scale()'s coeff·mass^exp: masses 1e-3 ... 1e4 kg with the mammalian and avian exponents; bridge.rs:
    Kleiber's (mass as f64)^0.75, Du Bois's mass^0.425 and (height·100 cm)^0.725, Keller's (density/1000)^1.88, the
    f32 quantities widened as Rust's `as f64`; allometry.rs's limb offset mass_f.powf(0.33) (binary32 in 1.2.0) on
    the same binary32 masses."""
    allo = [(10.0 ** rng.uniform(-3.0, 4.0), rng.choice(ALLOMETRIC_EXPS)) for _ in range(120_000)]
    m32 = lambda: f32(10.0 ** rng.uniform(-3.0, 4.0))   # noqa: E731
    br = [(m32(), 0.75) for _ in range(20_000)] + [(m32(), 0.425) for _ in range(20_000)]
    br += [(f32(rng.uniform(0.05, 3.0)) * 100.0, 0.725) for _ in range(20_000)]
    br += [(f32(rng.uniform(50.0, 3000.0)) / 1000.0, 1.88) for _ in range(20_000)]
    br += [(m32(), 0.33) for _ in range(10_000)]
    return [
        ("sharira: allometry coeff*mass^exp", allo),
        ("sharira: bridges (Kleiber, Du Bois, Keller), limb offset", br),
    ]


def shar_sc(rng, w=64, sc=1.0):
    """glam's Quat::from_axis_angle / from_euler sin_cos(θ·0.5), θ in [−2π, 2π] and whole degrees to ±360 through
    to_radians (x·(π/180), the format's folded constant); muscle.rs's pennation cos, angles in [0, π/2]."""
    R = _rnd(w)
    rpd = R(R(PI) / 180.0)
    half = [R(R(rng.uniform(-2 * PI, 2 * PI)) * 0.5) for _ in range(int(100_000 * sc))]
    half += [R(R(float(d) * rpd) * 0.5) for d in range(-360, 361)]
    pen = [R(rng.uniform(0.0, PI / 2)) for _ in range(int(40_000 * sc))]
    pen += [v for v in _around_w(R(PI / 2), 1000, w) if v <= PI / 2] + [0.0]
    return [
        ("sharira: quaternion half-angles theta/2, |theta| <= 2pi", half),
        ("sharira: pennation angles [0, pi/2]", pen),
    ]


def _unit(rng, R, v=None):
    """A random (or the given) 3-vector normalised as glam's Vec3::normalize: v·(1/√((x² + y²) + z²))."""
    if v is None:
        v = [R(rng.gauss(0.0, 1.0)) for _ in range(3)]
    ln = R(math.sqrt(R(R(R(v[0] * v[0]) + R(v[1] * v[1])) + R(v[2] * v[2]))))
    rec = R(1.0 / ln)
    return [R(c * rec) for c in v]


def shar_acos(rng, w=64, sc=1.0):
    """ik.rs rotation_between's acos of from·to clamped to [−1, 1] (unit vectors in glam's order: random, nearly
    parallel and nearly antiparallel); joint.rs violation's acos(min(|w|, 1)) for rotations from 2^-20·π to π; and
    the bands near ±1 (1 − 2^-k, all k) and near 0."""
    R = _rnd(w)
    p = 53 if w == 64 else 24
    dots = []
    for _ in range(int(60_000 * sc)):
        a = _unit(rng, R)
        if rng.random() < 0.5:
            b = _unit(rng, R)
        else:
            e = _unit(rng, R)
            eps = 2.0 ** rng.uniform(-p - 5, -2)
            sg = rng.choice((1.0, -1.0))
            b = _unit(rng, R, [R(sg * a[i] + R(eps * e[i])) for i in range(3)])
        d = R(R(R(a[0] * b[0]) + R(a[1] * b[1])) + R(a[2] * b[2]))
        dots.append(min(max(d, -1.0), 1.0))
    viol = [min(abs(R(math.cos(R(PI * 2.0 ** -rng.uniform(0.0, 20.0)) * 0.5))), 1.0)
            for _ in range(int(30_000 * sc))]
    edge = [s * R(1.0 - 2.0 ** -k) for k in range(1, p) for s in (1.0, -1.0)]
    edge += [R(s * (1.0 - 2.0 ** -rng.uniform(1, p))) for s in (1.0, -1.0) for _ in range(int(20_000 * sc))]
    edge += [R(math.copysign(2.0 ** -rng.uniform(1, 60), rng.random() - 0.5)) for _ in range(int(20_000 * sc))]
    return [
        ("sharira: IK dot products, clamped to [-1, 1]", dots),
        ("sharira: joint violation min(|w|, 1)", viol),
        ("sharira: near +-1 (1 - 2^-k) and near 0", edge),
    ]


def euler_pairs(rng, n, w):
    """glam's Mat3::to_euler(XYZ) atan2 arguments for n rotations (random, small, and near gimbal lock), their
    matrices built as Mat3::from_quat: (m21, m22), (−m20, cy), (m10, m00) and the gimbal branch's (−m12, m11)."""
    R = _rnd(w)
    out = []
    for _ in range(n):
        u = rng.random()
        if u < 0.6:
            ang = [rng.uniform(-PI, PI) for _ in range(3)]
        elif u < 0.8:
            ang = [math.copysign(2.0 ** -rng.uniform(1, 40), rng.random() - 0.5) for _ in range(3)]
        else:
            ang = [rng.uniform(-PI, PI), math.copysign(PI / 2 - 2.0 ** -rng.uniform(2, 40), rng.random() - 0.5),
                   rng.uniform(-PI, PI)]
        q = (0.0, 0.0, 0.0, 1.0)
        for axis, a in enumerate(ang):             # q = qx·qy·qz (x, y, z, w)
            s, c = math.sin(a / 2), math.cos(a / 2)
            b = [0.0, 0.0, 0.0, c]
            b[axis] = s
            x1, y1, z1, w1 = q
            x2, y2, z2, w2 = b
            q = (w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                 w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2)
        x, y, z, qw = (R(v) for v in q)
        x2, y2, z2 = R(x + x), R(y + y), R(z + z)
        xx, xy, xz = R(x * x2), R(x * y2), R(x * z2)
        yy, yz, zz = R(y * y2), R(y * z2), R(z * z2)
        wx, wy, wz = R(qw * x2), R(qw * y2), R(qw * z2)
        m00, m10 = R(1.0 - R(yy + zz)), R(xy - wz)
        m11, m12 = R(1.0 - R(xx + zz)), R(yz + wx)
        m20, m21, m22 = R(xz + wy), R(yz - wx), R(1.0 - R(xx + yy))
        cy = R(math.sqrt(R(R(m00 * m00) + R(m10 * m10))))
        out += [(m21, m22), (-m20, cy), (m10, m00), (-m12, m11)]
    return out


def shar_atan2(rng, w=64, sc=1.0):
    """glam's Euler extraction (to_euler, joint.rs's clamp_rotation and limits) over rotation-matrix entries; signed
    zeros against entries; quotients |y/x| below 2^-59 (to the format's subnormal end) and around the 2^-59 edge."""
    R = _rnd(w)
    bu = (lambda e0, e1: binade_uniform32(rng, 1, e0, e1, signs=(1,))[0]) if w == 32 else \
        (lambda e0, e1: binade_uniform(rng, 1, e0, e1, signs=(1,))[0])
    ent = [R(rng.uniform(-1.0, 1.0)) for _ in range(500)] + [1.0, -1.0, 0.5, -0.5, R(2.0 ** -100)]
    zs = [(z, e) for z in (0.0, -0.0) for e in ent] + [(e, z) for z in (0.0, -0.0) for e in ent]
    zs += [(a, b) for a in (0.0, -0.0) for b in (0.0, -0.0)]
    deep = 140 if w == 32 else 1080
    tq = []
    for _ in range(int(40_000 * sc)):
        x = R(math.copysign(rng.uniform(2.0 ** -10, 1.0), rng.random() - 0.5))
        y = R(math.copysign(abs(x) * 2.0 ** -rng.uniform(59.0, deep), rng.random() - 0.5))
        if y != 0.0:
            tq.append((y, x))
    for _ in range(int(20_000 * sc)):              # exponent differences −58 … −62 (the tiny path from −60)
        ex = rng.randint(-10, 0)
        x = rng.choice((1.0, -1.0)) * bu(ex, ex)
        ey = ex + rng.randint(-62, -58)
        tq.append((rng.choice((1.0, -1.0)) * bu(ey, ey), x))
    return [
        ("sharira: Euler XYZ matrix entries", euler_pairs(rng, int(25_000 * sc), w)),
        ("sharira: signed zeros", zs),
        ("sharira: tiny quotients |y/x| < 2^-59 and the edge", tq),
    ]


# ── binary32: the arguments of src/crf32.cyr's functions ──

F32_MAX = fb32(0x7F7FFFFF)
F32_MIN = 2.0 ** -126
F32_SUB = fb32(1)
SPECIALS32 = [0.0, -0.0, INF, -INF, NAN, F32_SUB, -F32_SUB, F32_MIN, -F32_MIN, F32_MAX, -F32_MAX, 1.0, -1.0, 2.0,
              0.5, 10.0, f32(0.1), -f32(0.1), fb32(0x007FFFFF), 2.0 ** -24, -2.0 ** -24, 2.0 ** -25, -2.0 ** -25,
              2.0 ** -12, -2.0 ** -12, 2.0 ** -6, -2.0 ** -6, 88.0, -88.0, 100.0, -100.0]
# The binary32 arguments whose correctly rounded binary64 sin or cos is exactly a binary32 midpoint: jantu's P3 over
# all 2^32 inputs (jantu scripts/oracle/f32_midpoints.tsv), on kimiya 2.0.1's sin and cos. A correctly rounded result
# is unique, so they are sharira's midpoints too. (Its exp scan found none.)
SIN_MID32 = [0x46199998, 0x73243F06, 0xC6199998, 0xF3243F06]
COS_MID32 = [0x59443C0A, 0x5F18B878, 0x6115CB11, 0x7A4B1A27, 0xD9443C0A, 0xDF18B878, 0xE115CB11, 0xFA4B1A27]


def ulps32(x, k):
    """The binary32 x moved k ulps along the ordered bit line, staying finite."""
    b = f32_bits(x)
    o = b if b < 0x80000000 else -(b & 0x7FFFFFFF)
    o += k
    y = fb32(o if o >= 0 else ((-o) | 0x80000000))
    return y if math.isfinite(y) else x


def around32(x, k):
    return [ulps32(x, d) for d in range(-k, k + 1)]


def binade_uniform32(rng, n, emin, emax, signs=(1, -1)):
    """n binary32 values with a uniformly random binade 2^e (emin <= e <= emax, the subnormal binades too) and a
    uniformly random significand in it."""
    out = []
    for _ in range(n):
        e = rng.randint(emin, emax)
        if e < -126:
            k = e + 149
            b = (1 << k) | rng.randrange(0, 1 << k)
        else:
            b = ((e + 127) << 23) | rng.randrange(0, 1 << 23)
        out.append(rng.choice(signs) * fb32(b))
    return out


def f32_mid(b):
    """1 if the binary64 bits b are a binary32 midpoint (halfway between adjacent binary32 values, subnormal ones and
    f32::MAX / 2^128 included), as src/crf32.cyr's `_shar_f32_is_mid` decides; else 0."""
    eb = (b >> 52) & 0x7FF
    e = eb - 1023
    if eb == 0 or eb == 0x7FF or e >= 128 or e < -150:
        return 0
    m = (b & 0xFFFFFFFFFFFFF) | (1 << 52)
    s = 28 if e >= -126 else -e - 98            # the midpoint grid is 2^(e−24), or 2^-150 below 2^-126
    return int(m & ((2 << s) - 1) == 1 << s)


def near_mid32(rng, fns, emin, emax, signs, quick):
    """Binary32 arguments, binade-uniform with |x| in [2^emin, 2^(emax+1)), whose binary64 result under one of fns
    (the host libm's, within an ulp of the correctly rounded one) lies within MID_W binary64 ulps of a binary32
    midpoint, from a pool of POOL (normal binary32 results; the screen reads the low 29 significand bits)."""
    n = POOL // QUICK_DIV if quick else POOL
    raw = array.array("Q")
    raw.frombytes(rng.randbytes(8 * n))
    nb, e0 = emax - emin + 1, emin + 127
    sg = 0x80000000 if signs else 0
    us = array.array("I", ((((u >> 23) & 0xFFFFF) % nb + e0) << 23 | (u & 0x7FFFFF) | ((u >> 32) & sg) for u in raw))
    del raw
    fl = array.array("f")
    fl.frombytes(us.tobytes())
    xs = fl.tolist()
    del us, fl
    keep = set()
    for fn in fns:
        q = array.array("Q")
        q.frombytes(array.array("d", map(fn, xs)).tobytes())
        keep.update(i for i, b in enumerate(q) if ((b - 0x10000000 + MID_W) & 0x1FFFFFFF) <= 2 * MID_W)
    return [xs[i] for i in sorted(keep)]


def args_expf(rng, lim):
    ovf, unf, sub = lim["EXPF_OVF"], lim["EXPF_UNF"], lim["EXPF_SUB"]
    edges = [2.0 ** -24, 2.0 ** -25, 2.0 ** -26, 2.0 ** -27, 2.0 ** -30]
    return [
        ("special+hard", list(SPECIALS32) + [ovf, unf, sub, -ovf]),
        ("binade-uniform", binade_uniform32(rng, 90_000, -149, 6)),
        ("typical [-104, 89]", [f32(rng.uniform(-104.0, 89.0)) for _ in range(20_000)]),
        ("[-1, 1]", [f32(rng.uniform(-1.0, 1.0)) for _ in range(10_000)]),
        ("subnormal results", [f32(rng.uniform(unf, sub)) for _ in range(10_000)]),
        ("thresholds+-ulps", around32(ovf, 2000) + around32(unf, 2000) + around32(sub, 2000)),
        ("near 1: |x| near 2^-24 ... 2^-30", [ulps32(s * v, d) for v in edges for s in (1.0, -1.0)
                                              for d in range(-300, 301)]),
    ]


def args_logf(rng, lim):
    p10 = [f32(10.0 ** k) for k in range(-45, 39)]
    p10 = [v for v in p10 if 0.0 < v < INF]
    p10 += [ulps32(f32(10.0 ** k), d) for k in range(-30, 31) for d in range(-50, 51) if d]
    return [
        ("special+hard", list(SPECIALS32) + [-1.0, -INF, -2.5]),
        ("powers of 10", p10),
        ("binade-uniform", binade_uniform32(rng, 100_000, -149, 127, signs=(1,))),
        ("negative", binade_uniform32(rng, 2_000, -149, 127, signs=(-1,))),
        ("near 1", [f32(rng.uniform(1 - 2.0 ** -6, 1 + 2.0 ** -6)) for _ in range(20_000)] + around32(1.0, 3000)),
        ("[0.5, 2]", [f32(rng.uniform(0.5, 2.0)) for _ in range(10_000)]),
        ("subnormal x", [fb32(rng.randrange(1, 1 << 23)) for _ in range(5_000)]),
    ]


def args_sc32(rng, lim):
    sp = list(SPECIALS32) + [f32(k * PI / 2) for k in range(-40, 41)] + \
        [ulps32(f32(k * PI / 2), d) for k in range(1, 9) for d in (-2, -1, 1, 2)] + \
        [f32(2 * PI), f32(-2 * PI), f32(PI), f32(-PI), 2.0 ** 20, ulps32(2.0 ** 20, -1), 2.0 ** 127, F32_MAX] + \
        [ulps32(s * v, d) for v in (2.0 ** -12, 2.0 ** -27) for s in (1.0, -1.0) for d in range(-3, 4)]
    mids = [fb32(b) for b in SIN_MID32 + COS_MID32]
    hard = mids + [ulps32(x, d) for x in mids for d in (-2, -1, 1, 2)]
    near = []
    for _ in range(5_000):                         # RN(k π/2) ± ulps, k < 2^40
        k = rng.choice([rng.randint(1, 64), rng.randint(1, 1 << 12), rng.randint(1, 1 << 20), rng.randint(1, 1 << 40)])
        x = f32(_kpio2(k))
        for d in (rng.randint(-40, 40), rng.randint(-3, 3), 0, rng.randint(-2000, 2000)):
            near.append(math.copysign(ulps32(x, d), rng.random() - 0.5))
    closest = closest_to_pio2_multiples(24, 127)
    closest = [ulps32(x, d) for x in closest for d in (-1, 0, 1)]
    closest += [-x for x in closest]
    tiny = [math.copysign(f32(2.0 ** rng.uniform(-149, -10)), rng.random() - 0.5) for _ in range(10_000)]
    tiny += [ulps32(s * v, d) for v in (2.0 ** -12, 2.0 ** -27) for s in (1.0, -1.0) for d in range(-500, 501)]
    return [
        ("special+hard", sp + hard),
        ("binade-uniform", binade_uniform32(rng, 60_000, -149, 127)),
        ("[-8, 8]", [f32(rng.uniform(-8.0, 8.0)) for _ in range(20_000)]),
        ("near k*pi/2 (k < 2^40)", near),
        ("closest to k*pi/2 per binade", closest),
        ("huge [2^20, 2^128)", binade_uniform32(rng, 10_000, 20, 127)),
        ("tiny |x|, the 2^-12 and 2^-27 edges", tiny),
    ]


def args_acosf(rng, lim):
    sp = list(SPECIALS32) + [s * ulps32(2.0 ** -56, d) for d in range(-3, 4) for s in (1.0, -1.0)] + \
        [ulps32(1.0, 1), -ulps32(1.0, 1), 2.0, -2.0, 1.5, -1.5]
    near1 = [f32(1.0 - 2.0 ** -rng.uniform(1, 24)) for _ in range(15_000)] + \
        [f32(-1.0 + 2.0 ** -rng.uniform(1, 24)) for _ in range(10_000)] + around32(1.0, 3000) + around32(-1.0, 3000)
    near1 = [v for v in near1 if abs(v) <= 1.0]
    branch = []
    for v in (0.5, f32(0.7071067811865476), 0.25, f32(0.1)):
        branch += around32(v, 500) + around32(-v, 500)
    return [
        ("special+hard", sp),
        ("[-1, 1]", [f32(rng.uniform(-1.0, 1.0)) for _ in range(60_000)]),
        ("near +-1", near1),
        ("near 0", [f32(math.copysign(2.0 ** -rng.uniform(1, 60), rng.random() - 0.5)) for _ in range(30_000)]),
        ("binade-uniform |x| < 1", binade_uniform32(rng, 40_000, -149, -1)),
        ("branch points +-1/2, +-1/sqrt2, ...", branch),
    ]


def args_atan2f(rng, lim):
    vals = [0.0, -0.0, F32_SUB, -F32_SUB, 1.0, -1.0, 2.0, -0.5, F32_MAX, -F32_MAX, INF, -INF, NAN, 3.0, -3.0,
            F32_MIN, -F32_MIN, f32(1e30), -f32(1e-30)]
    sgn = lambda: rng.choice((1.0, -1.0))                                       # noqa: E731
    bu = lambda e0, e1: binade_uniform32(rng, 1, e0, e1, signs=(1,))[0]         # noqa: E731
    quad = [(sgn() * bu(-149, 127), sgn() * bu(-149, 127)) for _ in range(50_000)]
    diffs = []
    for _ in range(40_000):                      # every exponent difference, -276 ... 276
        d = rng.randint(-276, 276)
        e = rng.randint(max(-149, -149 - d), min(127, 127 - d))
        diffs.append((sgn() * bu(e + d, e + d), sgn() * bu(e, e)))
    near_pi = [(sgn() * f32(x * 2.0 ** -rng.uniform(0, 40)), -x) for x in (bu(-100, 100) for _ in range(10_000))]
    near_pio2 = [(sgn() * y, sgn() * f32(y * 2.0 ** -rng.uniform(0, 40)))
                 for y in (bu(-100, 100) for _ in range(10_000))]
    sub = []                                     # kimiya's binary64 family at binary32's subnormal end
    for _ in range(10_000):                      # quotients from 2^-170 to 2^-120 (x > 0): subnormal, and below
        eq = rng.randint(-170, -120)
        ex = rng.randint(-149 - eq, 127)
        sub.append((sgn() * bu(eq + ex, eq + ex), bu(ex, ex)))
    for _ in range(5_000):                       # exact quotients, midpoints (2K+1)*2^-150 among them
        k = rng.randint(1, 1 << rng.randint(1, 22)) | 1
        b = rng.randint(1, 100)
        a = rng.choice([-150, -150, -151, -149, -140, rng.randint(-170, -130)])
        for y, x in ((math.ldexp(float(k), a + b), math.ldexp(1.0, b)),
                     (math.ldexp(3.0 * k, a + b), math.ldexp(3.0, b))):
            if y != 0.0 and f32(y) == y:
                sub.append((sgn() * y, x))
    jpts = []
    for _ in range(5_000):                       # |y/x| near (j + 1/2)/256, near j/256, near 1
        j = rng.randint(0, 255)
        x = sgn() * bu(-60, 60)
        for z in ((j + 0.5) / 256, j / 256 + 2.0 ** -rng.uniform(10, 23), 1.0 - 2.0 ** -rng.uniform(1, 24)):
            jpts.append((sgn() * f32(abs(x) * z), x))
    jpts += [(v, v) for v in binade_uniform32(rng, 2000, -149, 127)] + \
        [(v, -v) for v in binade_uniform32(rng, 2000, -149, 127)]
    return [
        ("special+hard", [(y, x) for y in vals for x in vals]),
        ("quadrants, binade-uniform", quad),
        ("every exponent difference", diffs),
        ("near +-pi (|y| << |x|, x < 0)", near_pi),
        ("near +-pi/2 (|x| << |y|)", near_pio2),
        ("subnormal and exact quotients", sub),
        ("|y/x| near j/256 and 1, |y| = |x|", jpts),
    ]


def args_powf(rng, lim):
    """binary32 pow: C99's specials over a grid of binary32 values; exact cases (`_km_pow_exact`'s: small integer
    powers, powers of two, squares and square roots of exact values); binade-uniform bases with exponents across
    [-8, 8] and integers; negative bases with integer exponents; results near binary32's overflow, underflow and
    subnormal range."""
    vals = [0.0, -0.0, 1.0, -1.0, 0.5, -0.5, 2.0, -2.0, 3.0, F32_SUB, -F32_SUB, F32_MIN, F32_MAX, INF, -INF, NAN,
            f32(0.33), -f32(0.33), f32(1e-3), f32(1e4)]
    spec = [(x, y) for x in vals for y in vals]
    exact = []
    for _ in range(20_000):
        a = rng.randint(2, 4095)
        p = rng.randint(1, 12)
        exact.append((float(a), float(p)))
        exact.append((float(a * a), 0.5))
        k = rng.randint(-60, 60)
        exact.append((math.ldexp(1.0, k), f32(rng.choice((0.5, 0.25, 1.5, 3.0, -0.5, -2.0)))))
    bu = lambda e0, e1: binade_uniform32(rng, 1, e0, e1, signs=(1,))[0]       # noqa: E731
    wide = [(bu(-149, 127), f32(rng.uniform(-8.0, 8.0))) for _ in range(60_000)]
    wide += [(bu(-149, 127), float(rng.randint(-20, 20))) for _ in range(20_000)]
    neg = [(-bu(-40, 40), float(rng.randint(-9, 9))) for _ in range(20_000)]
    edge = []
    for _ in range(20_000):                       # x^y near 2^128, 2^-126 and 2^-149: y = t / log2 x
        x = bu(-20, 20)
        if x == 1.0:
            continue
        t = rng.choice((128.0, -126.0, -149.0)) + rng.uniform(-1.0, 1.0)
        y = f32(t / math.log2(x))
        edge.append((x, y))
    return [
        ("special+hard", spec),
        ("exact cases", exact),
        ("binade-uniform bases", wide),
        ("negative bases, integer exponents", neg),
        ("near overflow, underflow, subnormal", edge),
    ]


def shar_powf(rng, w=32, sc=1.0):
    """allometry.rs's limb offset `mass_f.powf(0.33)` (binary32 in 1.2.0): masses 1e-3 ... 1e4 kg as binary32."""
    return [("sharira: allometry limb offset mass_f^0.33 (binary32)",
             [(f32(10.0 ** rng.uniform(-3.0, 4.0)), f32(0.33)) for _ in range(int(40_000 * sc))])]


# The screen for each one-argument binary32 function: the host libm functions, the binades of |x|, signed or not.
SCREEN32 = {
    "expf": ((math.exp,), -24, 6, True),
    "logf": ((math.log,), -126, 127, False),
    "sinf": ((math.sin,), -12, 6, True),
    "cosf": ((math.cos,), -12, 6, True),
    "sincosf": ((math.sin, math.cos), -12, 6, True),
    "acosf": ((math.acos,), -30, -1, True),
}


def golden_args(root, fn, arity, w32):
    """Every class-C argument of `fn` in tests/golden/math.tsv, in file order."""
    out = []
    tok = "g:" if w32 else "f:"
    for line in (root / "tests/golden/math.tsv").read_text().split("\n"):
        if not line or line.startswith("#"):
            continue
        cols = line.split("\t")
        if cols[0] != fn or cols[1] != "C":
            continue
        if any(not t.startswith(tok) for t in cols[2].split(" ")):
            raise ValueError(f"math.tsv: {fn} with an input not {tok}")
        vals = [(fb32 if w32 else fb)(int(t[2:], 16)) for t in cols[2].split(" ")]
        if len(vals) != arity:
            raise ValueError(f"math.tsv: {fn} with {len(vals)} inputs")
        out.append(vals[0] if arity == 1 else (vals[0], vals[1]))
    if not out:
        raise ValueError(f"math.tsv: no class-C {fn} rows (write the corpus: scripts/oracle/gen.py --write .)")
    return out


SEEDS = {"exp": 1001, "ln": 1004, "pow": 1006, "sin": 1007, "cos": 1008, "sincos": 1007, "atan2": 1009,
         "acos": 1010}                                                    # kimiya's; sincos on sin's arguments
SHAR_SEEDS = {"exp": 7001, "ln": 7004, "pow": 7006, "sin": 7007, "cos": 7008, "sincos": 7007, "atan2": 7009,
              "acos": 7010}                                               # sharira's own families
SEEDS32 = {"expf": 7101, "logf": 7104, "powf": 7106, "sinf": 7107, "cosf": 7108, "sincosf": 7107, "atan2f": 7109,
           "acosf": 7110}                                                 # binary32; the screen's pool: + 100
ARGS64 = {"exp": args_exp, "ln": args_log, "pow": args_pow, "sin": args_sc, "cos": args_sc, "sincos": args_sc,
          "atan2": args_atan2, "acos": args_acos}
SHAR64 = {"exp": shar_exp, "ln": shar_ln, "pow": shar_pow, "sin": shar_sc, "cos": shar_sc, "sincos": shar_sc,
          "atan2": shar_atan2, "acos": shar_acos}
ARGS32 = {"expf": (args_expf, shar_exp), "logf": (args_logf, shar_ln), "sinf": (args_sc32, shar_sc),
          "cosf": (args_sc32, shar_sc), "sincosf": (args_sc32, shar_sc), "acosf": (args_acosf, shar_acos),
          "atan2f": (args_atan2f, shar_atan2), "powf": (args_powf, shar_powf)}


def gen_args(root, f, lim, quick):
    """(arguments, accurate-forced arguments, [(section, start, end)]) for one function."""
    fid, name, gfn = f[0], f[1], f[6]
    if fid < 20:
        sections = ARGS64[name](random.Random(SEEDS[name]), lim)
        sections += SHAR64[name](random.Random(SHAR_SEEDS[name]))
    else:
        rng = random.Random(SEEDS32[name])
        base, own = ARGS32[name]
        sections = base(rng, lim) + own(rng, 32, 0.4)
        if name in SCREEN32:
            fns, e0, e1, signed = SCREEN32[name]
            sections.append((NEAR_MID, near_mid32(random.Random(SEEDS32[name] + 100), fns, e0, e1, signed, quick)))
    sections.append(("golden corpus (class C)", golden_args(root, gfn, ARITY.get(fid, 1), fid >= 20)))
    if quick:   # a fixed sample of each section, in order; the forced sections whole
        qr = random.Random(7)
        sections = [(tag, sec if tag in FORCED or tag == NEAR_MID else
                     [sec[i] for i in sorted(qr.sample(range(len(sec)), len(sec) // QUICK_DIV))])
                    for tag, sec in sections]
    xs = []
    spans = []
    for tag, sec in sections:
        spans.append((tag, len(xs), len(xs) + len(sec)))
        xs += sec
    if fid >= 20:
        return xs, [], spans
    head = [a for tag, sec in sections if tag in FORCED for a in sec]
    k = QUICK_ACC if quick else N_ACC
    acc = head + [xs[i] for i in random.Random(77).sample(range(len(xs)), min(k, len(xs)))]
    return xs, acc, spans


# The driver. Its own names carry `crv_`: the stdlib leaves share one namespace with it.
PROBE = r'''# GENERATED by scripts/oracle/cr_verify.py; do not edit (the script rewrites it on every run).
#
# Reads job.bin (u64 words: function id, mode, n, then n arguments, two words each for pow, atan2 and atan2f; a
# binary32 argument is its bits) and writes res.bin: k·n result words, k·n second words, then n flag bytes, with k = 2
# for sincos and sincosf (sin, cos) and 1 elsewhere. binary64, mode 0: the function's result, the fast path's result,
# and 1 if the fast path's rounding test passed. Mode 1: the accurate path's result (twice) and 0. binary32 (ids 20
# and up, mode 0 only): the crf32 result's bits, the binary64 result it narrows, and 1 if that is a binary32 midpoint
# (sincosf: 1 for sin, 2 for cos). Exit status 0, or 2 to 5 on a bad job, a failed allocation or a failed write.
include "src/crmath_data.cyr"
include "src/crmath.cyr"
include "src/crf32.cyr"

# --tamper's self-test: the id of a function whose result the driver corrupts at one argument, or -1.
var CRV_TAMPER = TAMPER_FID;

# The arity of function id fid, in argument words; 0 for an unknown id.
#must_use
fn crv_arity(fid): i64 {
    if (fid == 5 || fid == 8 || fid == 25 || fid == 28) { return 2; }
    if (fid == 0 || fid == 3 || fid == 6 || fid == 7 || fid == 9 || fid == 10) { return 1; }
    if (fid == 20 || fid == 23 || fid == 26 || fid == 27 || fid == 29 || fid == 30) { return 1; }
    return 0;
}

# The number of results of function id fid.
#must_use
fn crv_nout(fid): i64 {
    if (fid == 10 || fid == 30) { return 2; }
    return 1;
}

# A one-result binary64 function at (a, b) (pow's (x, y), atan2's (y, x)): (full result, fast result, fast flag) in
# mode 0, (accurate result, accurate result, 0) in mode 1.
#must_use
fn crv_run(fid, mode, a: f64, b: f64): (f64, f64, i64) {
    if (mode == 1) {
        if (fid == 0) { var ea: f64 = _shar_km_cr_exp_acc(a); return (ea, ea, 0); }
        if (fid == 3) { var la: f64 = _shar_km_cr_ln_acc(a); return (la, la, 0); }
        if (fid == 6) { var sa: f64 = _shar_km_cr_sin_acc(a); return (sa, sa, 0); }
        if (fid == 7) { var ca: f64 = _shar_km_cr_cos_acc(a); return (ca, ca, 0); }
        if (fid == 8) { var ta: f64 = _shar_km_cr_atan2_acc(a, b); return (ta, ta, 0); }
        if (fid == 9) { var qa: f64 = _shar_km_cr_acos_acc(a); return (qa, qa, 0); }
        var pa: f64 = _shar_km_cr_pow_acc(a, b);
        return (pa, pa, 0);
    }
    if (fid == 0) { var e0: f64 = _shar_km_cr_exp(a); var e1, e2 = _shar_km_cr_exp_fast(a); return (e0, e1, e2); }
    if (fid == 3) { var l0: f64 = _shar_km_cr_ln(a); var l1, l2 = _shar_km_cr_ln_fast(a); return (l0, l1, l2); }
    if (fid == 6) { var s0: f64 = _shar_km_cr_sin(a); var s1, s2 = _shar_km_cr_sin_fast(a); return (s0, s1, s2); }
    if (fid == 7) { var c0: f64 = _shar_km_cr_cos(a); var c1, c2 = _shar_km_cr_cos_fast(a); return (c0, c1, c2); }
    if (fid == 8) {
        var t0: f64 = _shar_km_cr_atan2(a, b);
        var t1, t2 = _shar_km_cr_atan2_fast(a, b);
        return (t0, t1, t2);
    }
    if (fid == 9) { var q0: f64 = _shar_km_cr_acos(a); var q1, q2 = _shar_km_cr_acos_fast(a); return (q0, q1, q2); }
    var p0: f64 = _shar_km_cr_pow(a, b);
    var p1, p2 = _shar_km_cr_pow_fast(a, b);
    return (p0, p1, p2);
}

# sincos at a: stores (sin, cos) at r and the fast pair (mode 0) or the accurate pair again (mode 1) at w; returns
# the fast flag (0 in mode 1).
#must_use
fn crv_sincos(mode, a: f64, r, w): i64 {
    if (mode == 1) {
        var sa, ca = _shar_km_cr_sincos_acc(a);
        store64(r, sa);
        store64(r + 8, ca);
        store64(w, sa);
        store64(w + 8, ca);
        return 0;
    }
    var s, c = _shar_km_cr_sincos(a);
    var fs, fc, fo = _shar_km_cr_sincos_fast(a);
    store64(r, s);
    store64(r + 8, c);
    store64(w, fs);
    store64(w + 8, fc);
    return fo;
}

# A binary32 function at the bits a (and b, atan2f's x): stores the crf32 result's bits at r (sin's, then cos's for
# sincosf) and the binary64 result it narrows at w; returns the midpoint flag.
#must_use
fn crv_f32(fid, a, b, r, w): i64 {
    var xf: f32 = a;
    var xd: f64 = f32_to(a);
    if (fid == 30) {
        var bs, bc = _shar_cr_sincosf(xf);
        var ys, yc = _shar_km_cr_sincos(xd);
        store64(r, bs);
        store64(r + 8, bc);
        store64(w, ys);
        store64(w + 8, yc);
        var ms = _shar_f32_is_mid(ys);
        var mc = _shar_f32_is_mid(yc);
        return ms + 2 * mc;
    }
    var rb = 0;
    var y: f64 = 0.0;
    if (fid == 20) {
        rb = _shar_cr_expf(xf);
        y = _shar_km_cr_exp(xd);
    } elif (fid == 23) {
        rb = _shar_cr_logf(xf);
        y = _shar_km_cr_ln(xd);
    } elif (fid == 26) {
        rb = _shar_cr_sinf(xf);
        y = _shar_km_cr_sin(xd);
    } elif (fid == 27) {
        rb = _shar_cr_cosf(xf);
        y = _shar_km_cr_cos(xd);
    } elif (fid == 29) {
        rb = _shar_cr_acosf(xf);
        y = _shar_km_cr_acos(xd);
    } elif (fid == 25) {
        var pf2: f32 = b;
        var pd2: f64 = f32_to(b);
        rb = _shar_cr_powf(xf, pf2);
        y = _shar_km_cr_pow(xd, pd2);
    } else {
        var xf2: f32 = b;
        var xd2: f64 = f32_to(b);
        rb = _shar_cr_atan2f(xf, xf2);
        y = _shar_km_cr_atan2(xd, xd2);
    }
    store64(r, rb);
    store64(w, y);
    var m = _shar_f32_is_mid(y);
    return m;
}

# Reads the job (its header first, for the size), runs every argument, writes the results.
fn main(): i64 {
    alloc_init();
    var hdr = alloc(24);
    if (file_read_all("job.bin", hdr, 24) != 24) { return 2; }
    var fid = load64(hdr);
    var mode = load64(hdr + 8);
    var n = load64(hdr + 16);
    var ar = crv_arity(fid);
    var k = crv_nout(fid);
    if (ar == 0 || mode < 0 || mode > 1 || (fid >= 20 && mode != 0) || n <= 0 || n > 50000000) { return 2; }
    var size = 8 * (3 + ar * n);
    var rsize = 16 * k * n + n;
    var buf = alloc(size + 8);
    var out = alloc(rsize + 8);
    if (buf == 0 || out == 0) { return 3; }
    if (file_read_all("job.bin", buf, size + 8) != size) { return 4; }
    var sec = out + 8 * k * n;
    var flg = out + 16 * k * n;
    var i = 0;
    while (i < n) {
        var at = buf + 24 + 8 * ar * i;
        var r = out + 8 * k * i;
        var w = sec + 8 * k * i;
        var ok = 0;
        if (fid >= 20) {
            ok = crv_f32(fid, load64(at), load64(at + 8 * (ar - 1)), r, w);
        } elif (fid == 10) {
            var xs: f64 = load64(at);
            ok = crv_sincos(mode, xs, r, w);
        } else {
            var x: f64 = load64(at);
            var y: f64 = 0.0;
            if (ar == 2) { y = load64(at + 8); }
            var v, vf, vo = crv_run(fid, mode, x, y);
            store64(r, v);
            store64(w, vf);
            ok = vo;
        }
        store8(flg + i, ok);
        if (fid == CRV_TAMPER && i == n / 2) { store64(r, load64(r) ^ 1); }
        i = i + 1;
    }
    if (file_write_all("res.bin", out, rsize) != rsize) { return 5; }
    return 0;
}

var crv_status = main();
sys_exit_group(crv_status);
'''

TARGETS = {   # flags, binary, runner
    "elf": ([], "probe", []),
    "aarch64": (["--aarch64"], "probe-aarch64", ["qemu-aarch64"]),
    "pe": (["--win"], "probe.exe", ["wine"]),
}


def build(root, work, targets, tamper_fid):
    src = work / "probe.cyr"
    src.write_text(PROBE.replace("TAMPER_FID", str(tamper_fid)))
    for t in targets:
        flags, out, _ = TARGETS[t]
        r = subprocess.run(["cyrius", "build", *flags, str(src), str(work / out)], cwd=root,
                           capture_output=True, text=True)
        log = r.stdout + r.stderr
        bad = [ln for ln in log.splitlines() if any(w in ln.lower() for w in ("warn", "error", "refus"))]
        if r.returncode != 0 or bad or not (work / out).exists():
            print(log)
            print(f"cr_verify: driver build failed for {t} (exit {r.returncode})")
            sys.exit(2)


def run_probe(work, target, fid, mode, args):
    """(results, second words, flags) for the arguments (floats, or pairs for pow, atan2 and atan2f): k words per
    argument in each of the first two (k outputs), one flag byte per argument."""
    _, out, runner = TARGETS[target]
    n = len(args)
    k = NOUT.get(fid, 1)
    enc = f32_bits if fid >= 20 else bits
    job = array.array("Q", (fid, mode, n))
    if isinstance(args[0], tuple):
        job.extend(enc(v) for a in args for v in a)
    else:
        job.extend(enc(a) for a in args)
    (work / "job.bin").write_bytes(job.tobytes())
    del job
    res = work / "res.bin"
    want = 16 * k * n + n
    env = dict(os.environ, WINEDEBUG="-all") if target == "pe" else None
    # The driver's output goes to a file, never a pipe: a cold `wine` starts wineserver and the prefix's services,
    # which inherit the driver's descriptors and outlive it, so a pipe would never reach EOF and the wait would hang
    # (it did, overnight, at M4 part 3). The timeout is the backstop for a runner that hangs itself.
    log = work / "run.log"
    rc = None
    for attempt in range(2):   # an emulator under load has been seen to exit 0 without its output, once
        if res.exists():
            res.unlink()
        with open(log, "wb") as h:
            try:
                rc = subprocess.run([*runner, str(work / out)], cwd=work, stdout=h, stderr=subprocess.STDOUT,
                                    env=env, timeout=RUN_TIMEOUT).returncode
            except subprocess.TimeoutExpired:
                rc = f"timed out after {RUN_TIMEOUT} s"
        if rc == 0 and res.exists() and res.stat().st_size == want:
            break
        if attempt == 0:
            size = res.stat().st_size if res.exists() else None
            print(f"  (retrying on {target}: exit {rc}, res.bin {size} bytes, want {want})")
    if rc != 0 or not res.exists() or res.stat().st_size != want:
        print(log.read_bytes().decode(errors="replace")[-4000:])
        size = res.stat().st_size if res.exists() else None
        print(f"cr_verify: driver failed on {target} (exit {rc}, res.bin {size} bytes, want {want})")
        sys.exit(2)
    log.unlink()
    data = res.read_bytes()
    res.unlink()
    (work / "job.bin").unlink()
    words = array.array("Q")
    words.frombytes(data[:16 * k * n])
    return words[:k * n], words[k * n:], data[16 * k * n:]


def _last_true(pred, lo, hi):
    """The last bit pattern in [lo, hi] (pred true at lo, false at hi) where pred holds: a binary search."""
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if pred(mid):
            lo = mid
        else:
            hi = mid
    return lo


def limits():
    """exp's overflow threshold (the largest x with a finite result) and underflow threshold (the most negative x with a
    nonzero result) in binary64 and binary32, and binary32's normal-result end (the most negative x with
    e^x ≥ 2^-126), from MPFR. Bit patterns increase with |x| on either side."""
    ovf = _last_true(lambda b: mpfr_ref.exp(fb(b)) < INF, bits(700.0), bits(720.0))
    unf = _last_true(lambda b: mpfr_ref.exp(fb(b)) > 0.0, bits(-740.0), bits(-750.0))
    ovf32 = _last_true(lambda b: mpfr_ref.expf(fb32(b)) < INF, f32_bits(80.0), f32_bits(100.0))
    unf32 = _last_true(lambda b: mpfr_ref.expf(fb32(b)) > 0.0, f32_bits(-100.0), f32_bits(-110.0))
    sub32 = _last_true(lambda b: mpfr_ref.expf(fb32(b)) >= F32_MIN, f32_bits(-80.0), f32_bits(-90.0))
    return {"EXP_OVF": fb(ovf), "EXP_UNF": fb(unf), "EXPF_OVF": fb32(ovf32), "EXPF_UNF": fb32(unf32),
            "EXPF_SUB": fb32(sub32)}


def same(a, b):
    """Bit-identical, or both NaN (the results compared against MPFR, whose NaN has no sign)."""
    if a == b:
        return True
    return math.isnan(fb(a)) and math.isnan(fb(b))


def same32(a, b):
    """The binary32 result word a (its high half must be 0) is b, or both are NaN."""
    if a == b:
        return True
    return a >> 32 == 0 and (a & 0x7FFFFFFF) > 0x7F800000 and (b & 0x7FFFFFFF) > 0x7F800000


def ref_of(ref, a):
    return ref(*a) if isinstance(a, tuple) else ref(a)


def wants(refs, args, w32):
    """The reference bits, k words per argument in output order."""
    enc = f32_bits if w32 else bits
    return array.array("Q", (enc(ref_of(r, a)) for a in args for r in refs))


def call(name, a, w32=False):
    """`name(x)` or `name(x, y)`, the arguments as Python reads them back (and their binary32 bits)."""
    show = (lambda v: f"{v!r} [{f32_bits(v):08x}]") if w32 else repr
    return f"{name}({', '.join(show(v) for v in a)})" if isinstance(a, tuple) else f"{name}({show(a)})"


def _libm(name, arity, w32):
    import ctypes
    f = getattr(ctypes.CDLL("libm.so.6"), name)
    t = ctypes.c_float if w32 else ctypes.c_double
    f.argtypes = [t] * arity
    f.restype = t
    return f


def special_checks(work, target, funcs, spec):
    """Each function's special values and published hard cases (its `special+hard` section): ours, MPFR and glibc.
    True if ours differs from MPFR anywhere (glibc is reported, not gated)."""
    failed = False
    for fid, name, _, _, refs, gnames, _ in funcs:
        sp = spec[name]
        w32 = fid >= 20
        k = len(refs)
        enc, eq = (f32_bits, same32) if w32 else (bits, same)
        gl = [_libm(g, ARITY.get(fid, 1), w32) for g in gnames]
        got, _, _ = run_probe(work, target, fid, 0, sp)
        n_om = n_og = n_mg = 0
        for i, a in enumerate(sp):
            for o in range(k):
                m = enc(ref_of(refs[o], a))
                g = enc(ref_of(gl[o], a))
                ours = got[i * k + o]
                if not eq(m, g):
                    n_mg += 1
                    if n_mg <= 5:
                        w = 8 if w32 else 16
                        print(f"  special: MPFR and glibc differ at {call(gnames[o], a, w32)}: MPFR {m:0{w}x}, "
                              f"glibc {g:0{w}x}, ours {ours:0{w}x}")
                n_om += not eq(ours, m)
                n_og += not eq(ours, g)
        print(f"{name} special values and hard cases: {len(sp)}; ours vs MPFR {n_om} differ, ours vs glibc {n_og}, "
              f"MPFR vs glibc {n_mg}")
        failed |= bool(n_om)
    return failed


def check64(work, targets, f, xs, acc, spans, t0):
    """One binary64 function on every target. True if anything failed."""
    fid, name, full, accname, refs, _, _ = f
    k = len(refs)
    out = ("", "") if k == 1 else (" (sin)", " (cos)")
    want = wants(refs, xs, False)
    want_acc = wants(refs, acc, False)
    t_ref = time.time() - t0
    failed = False
    first = None
    for t in targets:
        t1 = time.time()
        got, gotf, flags = run_probe(work, t, fid, 0, xs)
        got_acc, _, _ = run_probe(work, t, fid, 1, acc)
        t_run = time.time() - t1
        bad = [j for j in range(len(want)) if got[j] != want[j] and not same(got[j], want[j])]
        bad_acc = [j for j in range(len(want_acc)) if got_acc[j] != want_acc[j] and not same(got_acc[j], want_acc[j])]
        bad_fast = [j for j in range(len(want)) if flags[j // k] == 1 and gotf[j] != got[j]]
        for j in bad[:5]:
            print(f"  MISMATCH {call(full, xs[j // k])}{out[j % k]} on {t}: got {got[j]:016x}, want {want[j]:016x}")
        for j in bad_acc[:5]:
            print(f"  MISMATCH {call(accname, acc[j // k])}{out[j % k]} on {t}: got {got_acc[j]:016x}, "
                  f"want {want_acc[j]:016x}")
        for j in bad_fast[:5]:
            print(f"  FAST/FULL DIFFER {call(full + '_fast', xs[j // k])}{out[j % k]} on {t}: {gotf[j]:016x} vs "
                  f"{got[j]:016x}")
        slow = len(xs) - sum(flags)
        if first is None:
            first = (got, got_acc, flags)
            xdiff = 0
        else:
            xdiff = sum(1 for a, b in zip(got, first[0]) if a != b) + \
                sum(1 for a, b in zip(got_acc, first[1]) if a != b) + \
                sum(1 for a, b in zip(flags, first[2]) if a != b)
        print(f"{name:8} {t:8} {len(xs):9,} args: {len(bad)} mismatches; accurate path forced on "
              f"{len(acc):,}: {len(bad_acc)} mismatches; fast path: {len(bad_fast)} differ, fell back "
              f"{slow:,} ({slow / len(xs):.2e}); bits or flags differing from {targets[0]}: {xdiff} "
              f"[{t_run:.0f} s]")
        failed |= bool(bad or bad_acc or bad_fast or xdiff)
        if t == targets[0]:
            rates = [f"{tag} {(b - a) - sum(flags[a:b])}/{b - a}" for tag, a, b in spans]
            print("         fallbacks by section: " + "; ".join(rates))
    print(f"       [{name}: {time.time() - t0:.0f} s, of which arguments and MPFR {t_ref:.0f} s]")
    return failed


def check32(work, targets, f, xs, spans, t0):
    """One binary32 function on every target: its bits against MPFR at 24 bits, the binary64 result it narrows
    against MPFR at 53, the driver's midpoint flags against f32_mid's. True if anything failed."""
    fid, name, full, _, refs, _, _ = f
    k = len(refs)
    out = ("", "") if k == 1 else (" (sin)", " (cos)")
    want = wants(refs, xs, True)
    want64 = wants(REF64[fid], xs, False)
    pm = bytes(sum(f32_mid(want64[i * k + o]) << o for o in range(k)) for i in range(len(xs)))
    t_ref = time.time() - t0
    failed = False
    first = None
    for t in targets:
        t1 = time.time()
        got, got64, flags = run_probe(work, t, fid, 0, xs)
        t_run = time.time() - t1
        bad = [j for j in range(len(want)) if got[j] != want[j] and not same32(got[j], want[j])]
        bad64 = [j for j in range(len(want64)) if got64[j] != want64[j] and not same(got64[j], want64[j])]
        bad_mid = [i for i in range(len(xs)) if flags[i] != pm[i]]
        for j in bad[:5]:
            print(f"  MISMATCH {call(full, xs[j // k], True)}{out[j % k]} on {t}: got {got[j]:08x}, "
                  f"want {want[j]:08x} (binary64 {got64[j]:016x})")
        for j in bad64[:5]:
            print(f"  MISMATCH (binary64 under {full}) at {call(full, xs[j // k], True)}{out[j % k]} on {t}: "
                  f"got {got64[j]:016x}, want {want64[j]:016x}")
        for i in bad_mid[:5]:
            print(f"  MIDPOINT TEST DIFFERS {call(full, xs[i], True)} on {t}: driver {flags[i]}, script {pm[i]}")
        nmid = sum(bin(v).count("1") for v in flags)
        if first is None:
            first = (got, got64, flags)
            xdiff = 0
        else:
            xdiff = sum(1 for a, b in zip(got, first[0]) if a != b) + \
                sum(1 for a, b in zip(got64, first[1]) if a != b) + \
                sum(1 for a, b in zip(flags, first[2]) if a != b)
        print(f"{name:8} {t:8} {len(xs):9,} args: {len(bad)} mismatches; binary64 results narrowed: {len(bad64)} "
              f"mismatches; binary32 midpoints (tie-break) {nmid}, midpoint-test disagreements {len(bad_mid)}; "
              f"bits or flags differing from {targets[0]}: {xdiff} [{t_run:.0f} s]")
        failed |= bool(bad or bad64 or bad_mid or xdiff)
        if t == targets[0]:
            hits = [f"{tag} {sum(bin(v).count('1') for v in flags[a:b])}" for tag, a, b in spans if any(flags[a:b])]
            near = [b - a for tag, a, b in spans if tag == NEAR_MID]
            print("         " + (f"screened near-midpoint arguments: {near[0]:,}; " if near else "")
                  + "midpoints by section: " + ("; ".join(hits) if hits else "none"))
    print(f"       [{name}: {time.time() - t0:.0f} s, of which arguments and MPFR {t_ref:.0f} s]")
    return failed


def main():
    argv = sys.argv[1:]
    known = {"--quick", "--only", "--targets", "--work", "--tamper"}
    flags = [a for a in argv if a.startswith("--")]
    if any(a not in known for a in flags) or "-h" in argv:
        print(__doc__.split("\n\n")[1])
        sys.exit(2)
    root = Path(__file__).resolve().parents[2]
    work = root / "build/cr-verify"
    quick = "--quick" in argv
    targets = ["elf", "aarch64"] if quick else ["elf", "aarch64", "pe"]
    if "--work" in argv:
        work = Path(argv[argv.index("--work") + 1]).resolve()
    if "--targets" in argv:
        targets = argv[argv.index("--targets") + 1].split(",")
    only = argv[argv.index("--only") + 1].split(",") if "--only" in argv else None
    tamper = argv[argv.index("--tamper") + 1] if "--tamper" in argv else None
    names = [f[1] for f in FUNCS]
    if any(t not in TARGETS for t in targets) or (only and any(o not in names for o in only)) or \
            (tamper is not None and tamper not in names):
        print(f"cr_verify: targets are {', '.join(TARGETS)}; functions are {', '.join(names)}")
        sys.exit(2)
    if sys.byteorder != "little":
        print("cr_verify: the job and result files are read as little-endian words")
        sys.exit(2)
    t_start = time.time()
    work.mkdir(parents=True, exist_ok=True)
    lim = limits()
    tamper_fid = next((f[0] for f in FUNCS if f[1] == tamper), -1)
    build(root, work, targets, tamper_fid)
    funcs = [f for f in FUNCS if only is None or f[1] in only]
    mode = "quick (1/%d of each sampled section)" % QUICK_DIV if quick else "full"
    print(f"cr_verify: {mode}; MPFR {mpfr_ref.VERSION}; targets {', '.join(targets)}; driver in {work}"
          + (f"; TAMPERED: {tamper}'s result has its last bit flipped at one argument per run" if tamper else ""))

    failed = False
    spec = {}
    for f in funcs:
        t0 = time.time()
        xs, acc, spans = gen_args(root, f, lim, quick)
        spec[f[1]] = xs[spans[0][1]:spans[0][2]]
        if f[0] >= 20:
            failed |= check32(work, targets, f, xs, spans, t0)
        else:
            failed |= check64(work, targets, f, xs, acc, spans, t0)
        del xs, acc

    failed |= special_checks(work, targets[0], funcs, spec)
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    print(f"cr_verify: {time.time() - t_start:.0f} s; this script's peak memory {peak} MB")
    print("cr_verify: " + ("FAILED" if failed else "all results correctly rounded, identical on every target"))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
