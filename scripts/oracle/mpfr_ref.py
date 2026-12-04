"""Correctly rounded results from the system MPFR library, and the accuracy check of the golden corpus.

    python3 -I -B scripts/oracle/mpfr_ref.py               # the self-checks
    python3 -I -B scripts/oracle/mpfr_ref.py --check .     # every class-C and -T golden row against its MPFR model

sharira has two precision tiers (port plan D1, ADR 005), and both are gated:
- **binary64** (the f64 tier): MPFR at 53 bits with binary64's exponent range (emin = -1073, emax = 1024) and
  `mpfr_subnormalize`, so subnormal results, overflow and exact ties round exactly as IEEE round-to-nearest does;
- **binary32** (the f32 tier): the same at 24 bits with binary32's range (emin = -148, emax = 128). A binary32 row's
  reference is the correctly rounded binary32 result, which the port's `src/crf32.cyr` must reach exactly (ADR 003).
  Rust 1.2.0's glibc `expf` / `logf` / `sinf` / `cosf` / `acosf` / `atan2f` are measured against it (class F), not
  gated. The f32 tier's f64 islands (allometry, the bridges) use the binary64 functions.

The core is jantu's scripts/oracle/mpfr_ref.py (mastishk's, rasayan 2.0.1's, ushma's and kimiya's before it), with
the primitives sharira's library calls, directly and through glam (port plan §8.1): exp, log, sin, cos, acos, atan2
and pow (binary64 for the f64 islands, binary32 for allometry's limb offset); acos and atan2 are new here, and log1p
goes. No Python package is needed: MPFR (libmpfr.so.6, MPFR 4.x) is
called through ctypes. Nothing here runs Rust (ADR 001).

The accuracy check: for every class-C and -T row this evaluates the call with these primitives, independently of
gen.py's emitters, and the golden output must be exactly that. A math row is one call (`f32::exp` / `f64::exp` is
`exp`, `ln` `log`, `sin`, `cos`, `sin_cos` both, `acos`, `atan2`, `powf` `pow`). Module models join as their modules
land (M1 onward).
"""
import ctypes
import ctypes.util
import math
import pathlib
import struct
import sys

_lib = ctypes.util.find_library("mpfr") or "libmpfr.so.6"
_m = ctypes.CDLL(_lib)

# mpfr_t on LP64: _mpfr_prec (long), _mpfr_sign (int, padded), _mpfr_exp (long), _mpfr_d (limb *).
_MPFR_T = ctypes.c_byte * 32
_RNDN = 0
_P = ctypes.c_void_p

_m.mpfr_get_version.restype = ctypes.c_char_p
_m.mpfr_set_emin.argtypes = [ctypes.c_long]
_m.mpfr_set_emax.argtypes = [ctypes.c_long]
_m.mpfr_init2.argtypes = [_P, ctypes.c_long]
_m.mpfr_set_prec.argtypes = [_P, ctypes.c_long]
_m.mpfr_set_d.argtypes = [_P, ctypes.c_double, ctypes.c_int]
_m.mpfr_get_d.argtypes = [_P, ctypes.c_int]
_m.mpfr_get_d.restype = ctypes.c_double
_m.mpfr_subnormalize.argtypes = [_P, ctypes.c_int, ctypes.c_int]

_UNARY = ("exp", "log", "sin", "cos", "acos")
_BINARY = ("pow", "atan2")
for _name in _UNARY:
    getattr(_m, "mpfr_" + _name).argtypes = [_P, _P, ctypes.c_int]
for _name in _BINARY:
    getattr(_m, "mpfr_" + _name).argtypes = [_P, _P, _P, ctypes.c_int]

# Inputs are held at 53 bits (a binary32 input is exact there too); the result's precision is the format's.
_a = _MPFR_T()
_b = _MPFR_T()
_r = _MPFR_T()
for _v in (_a, _b, _r):
    _m.mpfr_init2(ctypes.byref(_v), 53)

# (precision, emin, emax) of each format.
_F64 = (53, -1073, 1024)
_F32 = (24, -148, 128)

VERSION = _m.mpfr_get_version().decode()


def bits(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def from_bits(b):
    return struct.unpack("<d", struct.pack("<Q", b))[0]


def f32(x):
    """x rounded to binary32, nearest even (the value as a Python float: binary32 values are exact in binary64)."""
    try:
        return struct.unpack("<f", struct.pack("<f", x))[0]
    except OverflowError:
        return math.copysign(math.inf, x)


def f32_bits(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def from_bits32(b):
    return struct.unpack("<f", struct.pack("<I", b))[0]


def _call(fmt, name, args):
    prec, emin, emax = fmt
    _m.mpfr_set_emin(emin)
    _m.mpfr_set_emax(emax)
    _m.mpfr_set_prec(ctypes.byref(_r), prec)
    _m.mpfr_set_d(ctypes.byref(_a), args[0], _RNDN)
    if len(args) == 2:
        _m.mpfr_set_d(ctypes.byref(_b), args[1], _RNDN)
        t = getattr(_m, "mpfr_" + name)(ctypes.byref(_r), ctypes.byref(_a), ctypes.byref(_b), _RNDN)
    else:
        t = getattr(_m, "mpfr_" + name)(ctypes.byref(_r), ctypes.byref(_a), _RNDN)
    t = _m.mpfr_subnormalize(ctypes.byref(_r), t, _RNDN)
    out = _m.mpfr_get_d(ctypes.byref(_r), _RNDN)
    _m.mpfr_set_emin(_F64[1])
    _m.mpfr_set_emax(_F64[2])
    return out


def exp(x): return _call(_F64, "exp", (x,))
def expm1(x): return _call(_F64, "expm1", (x,))
def log(x): return _call(_F64, "log", (x,))
def sin(x): return _call(_F64, "sin", (x,))
def cos(x): return _call(_F64, "cos", (x,))
def acos(x): return _call(_F64, "acos", (x,))
def atan2(y, x): return _call(_F64, "atan2", (y, x))
def pow(x, y): return _call(_F64, "pow", (x, y))
def sin_cos(x): return sin(x), cos(x)


def _need32(*xs):
    for x in xs:
        if x == x and f32(x) != x:
            raise ValueError(f"{x!r} is not a binary32 value")


# binary32: the arguments must already be binary32 values (the f32 model rounds every operand it makes).
def expf(x): _need32(x); return _call(_F32, "exp", (x,))
def logf(x): _need32(x); return _call(_F32, "log", (x,))
def sinf(x): _need32(x); return _call(_F32, "sin", (x,))
def cosf(x): _need32(x); return _call(_F32, "cos", (x,))
def acosf(x): _need32(x); return _call(_F32, "acos", (x,))
def atan2f(y, x): _need32(y, x); return _call(_F32, "atan2", (y, x))
def sin_cosf(x): return sinf(x), cosf(x)
def powf(x, y): _need32(x, y); return _call(_F32, "pow", (x, y))


def self_checks():
    # Exact ties, rounded to even (glibc 2.44's pow returns 121 here: kimiya port-parity.md §8).
    assert bits(pow(3 * 2.0 ** -215, 5)) == 122
    assert pow(0.5, 1075) == 0.0 and bits(pow(0.5, 1074)) == 1
    # Subnormal and overflow ends of exp.
    assert bits(exp(-745.1332191019411)) == 1 and exp(-745.2) == 0.0
    assert exp(709.78) < math.inf and exp(709.8) == math.inf
    # Specials (C99 Annex F, as glibc's).
    assert bits(log(1.0)) == 0 and math.isnan(log(-1.0)) and log(0.0) == -math.inf and log(math.inf) == math.inf
    assert exp(-math.inf) == 0.0 and bits(exp(-0.0)) == bits(1.0) and math.isnan(exp(math.nan))
    assert pow(-1.0, math.inf) == 1.0 and pow(math.nan, 0.0) == 1.0 and pow(1.0, math.nan) == 1.0
    assert bits(pow(-0.0, 3.0)) == bits(-0.0) and pow(-0.0, -1.0) == -math.inf and math.isnan(pow(-1.0, 0.5))
    assert cos(0.0) == 1.0 and bits(cos(-0.0)) == bits(1.0) and math.isnan(cos(math.inf)) and math.isnan(cos(math.nan))
    assert cos(math.pi) == -1.0 and cos(math.pi / 2) == 6.123233995736766e-17
    # acos: exact 0 at 1, π and π/2 rounded at -1 and 0, NaN outside [-1, 1].
    assert bits(acos(1.0)) == 0 and acos(-1.0) == math.pi and acos(0.0) == math.pi / 2 and math.isnan(acos(1.5))
    # atan2 (C99 Annex F): the signed zeros, π for a negative x on the axis, π/4 on the diagonal.
    assert bits(atan2(0.0, 1.0)) == 0 and bits(atan2(-0.0, 1.0)) == bits(-0.0) and atan2(0.0, -1.0) == math.pi
    assert atan2(1.0, 1.0) == math.pi / 4 and atan2(1.0, 0.0) == math.pi / 2 and atan2(-math.inf, math.inf) == -math.pi / 4
    # sin: odd, exact at 0 with the sign kept, sin(pi) is pi's representation error.
    assert bits(sin(0.0)) == 0 and bits(sin(-0.0)) == bits(-0.0) and math.isnan(sin(math.inf))
    assert sin(math.pi) == 1.2246467991473532e-16 and sin(1e-300) == 1e-300
    # pow(x, 0.5) is sqrt(x) exactly (math.sqrt is correctly rounded).
    for x in (3.0, 10.0, 1e-300, 5e-324, 1.7976931348623157e308):
        assert pow(x, 0.5) == math.sqrt(x), x
    # Agrees with glibc where glibc is correctly rounded.
    assert exp(1.0) == math.e and log(10.0) == math.log(10.0) and log(2.0) == math.log(2.0)
    assert sin(0.5) == math.sin(0.5) and acos(0.5) == math.acos(0.5) and atan2(0.3, 0.7) == math.atan2(0.3, 0.7)
    # binary32: the format's range and rounding.
    assert f32_bits(expf(0.0)) == 0x3F800000 and f32_bits(expf(1.0)) == 0x402DF854
    assert expf(88.75) == math.inf and expf(-104.0) == 0.0 and f32_bits(expf(f32(-103.9))) == 1
    assert f32_bits(logf(2.0)) == 0x3F317218 and f32_bits(cosf(1.0)) == 0x3F0A5140
    assert f32_bits(sinf(1.0)) == 0x3F576AA4 and f32_bits(acosf(0.0)) == 0x3FC90FDB and acosf(1.0) == 0.0
    assert f32_bits(atan2f(1.0, 1.0)) == 0x3F490FDB and f32_bits(atan2f(0.0, -1.0)) == 0x40490FDB
    assert f32_bits(powf(2.0, 10.0)) == 0x44800000
    assert f32_bits(powf(f32(0.1), 2.0)) == f32_bits(f32(f32(0.1) ** 2))
    # atan2 at a binary32 subnormal midpoint: the exact quotient 3·2^-150 rounds toward zero (atan q < q).
    assert f32_bits(atan2f(3 * 2.0 ** -149, 2.0)) == 1
    # binary32's tiny decay: exp(-x) for x below half an ulp of 1 rounds to 1 (port plan §3.2's stall).
    assert expf(f32(-2.0 ** -26)) == 1.0 and expf(f32(-2.0 ** -24)) < 1.0
    # A binary32 argument is required.
    try:
        expf(0.1)
        raise AssertionError("expf accepted a binary64 argument")
    except ValueError:
        pass


# ── the accuracy check ──

CR_FN = {
    "f64::exp": exp, "f64::ln": log, "f64::sin": sin, "f64::cos": cos, "f64::sin_cos": sin_cos, "f64::acos": acos,
    "f64::atan2": atan2, "f64::powf": pow,
    "f32::exp": expf, "f32::ln": logf, "f32::sin": sinf, "f32::cos": cosf, "f32::sin_cos": sin_cosf, "f32::acos": acosf,
    "f32::atan2": atan2f, "f32::powf": powf,
}


def _val(tok):
    """A float token's value: `f:` (binary64) or `g:` (binary32)."""
    if tok.startswith("f:") and len(tok) == 18:
        return from_bits(int(tok[2:], 16)), "f"
    if tok.startswith("g:") and len(tok) == 10:
        return from_bits32(int(tok[2:], 16)), "g"
    raise ValueError(f"expected an f: or g: token, got {tok!r}")


def _same(x, y, kind):
    """Identical bits, or both NaN (a NaN's payload is not a rounding)."""
    if math.isnan(x) and math.isnan(y):
        return True
    if kind == "g":
        return f32_bits(x) == f32_bits(y)
    return bits(x) == bits(y)


def check(root):
    """Every class-C math row: one call, its golden output exactly the correctly rounded value at its precision."""
    golden = pathlib.Path(root) / "tests" / "golden"
    rows = bad = 0
    for path in sorted(golden.glob("*.tsv")):
        for line in path.read_text().splitlines():
            if line.startswith("#"):
                continue
            fn, cls, ins, outs, _ = line.split("\t")
            if cls not in ("C", "T"):
                continue
            if fn not in CR_FN:
                raise SystemExit(f"mpfr_ref: {path.name}: no model for class-{cls} fn {fn} (add it with its module)")
            args = [_val(t)[0] for t in ins.split()]
            gots = [_val(t) for t in outs.split()]
            want = CR_FN[fn](*args)
            wants = list(want) if isinstance(want, tuple) else [want]
            if len(wants) != len(gots):
                raise SystemExit(f"mpfr_ref: {path.name}: {fn} has {len(gots)} outputs, its model {len(wants)}")
            rows += 1
            for w, (g, kind) in zip(wants, gots):
                if (kind == "g") != fn.startswith("f32::"):
                    raise SystemExit(f"mpfr_ref: {path.name}: {fn} has a {kind}: output")
                if not _same(w, g, kind):
                    bad += 1
                    print(f"FAILED {path.name}: {fn}{tuple(args)} golden {g!r} != MPFR {w!r}")
    print(f"mpfr_ref --check: {rows} class C/T rows, {bad} failed (MPFR {VERSION})")
    return bad


def main(argv):
    self_checks()
    if len(argv) >= 2 and argv[1] == "--check":
        return 1 if check(argv[2] if len(argv) > 2 else ".") else 0
    print(f"mpfr_ref: self-checks pass (MPFR {VERSION})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
