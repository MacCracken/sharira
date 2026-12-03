"""Rust 1.2.0's own bits on x86_64 Linux, modelled without Rust: class F (port plan §3.1, §6.1; ADR 005).

    python3 -I -B scripts/oracle/libm_model.py --report .    # where 1.2.0's bits differ from the reference (measured)

sharira 1.2.0's float methods lower to the host libm on x86_64 Linux: `f32::exp` / `ln` / `sin` / `cos` / `acos` /
`atan2` / `powf` call glibc's `expf`, `logf`, `sinf`, `cosf`, `acosf`, `atan2f` and `powf` (`sin_cos` is
`(sin, cos)`), and the f64 islands' `powf` calls `pow`. Its `+ − × ÷ √` are IEEE, exactly as the reference's. So
1.2.0's bits are the reference's formula with glibc's functions in place of the correctly rounded ones, and this module
supplies exactly that:
- `glibc` — the seven binary32 functions and binary64 `pow` through ctypes (`libm.so.6`), as callables;
- `prec(width)` — a `glam.Prec` whose transcendental hooks are glibc's, for the glam model's 1.2.0 variant;
- `--report` — every class-C row of the golden corpus recomputed with glibc and compared with the reference value:
  how many rows each function misrounds (and the first few arguments). Measured, never gated (class F); ADR 005's
  report draws on it.

The other half of 1.2.0's x86_64 behaviour, glam's SSE2 operation order for `Quat`, `Vec4` and `Mat4`, is
glam_sse2.py (M1b part 3b): its `REPLACES` names the glam.py functions whose SSE2 form differs, and
scripts/probes/p4_sse2.py measures how often each changes a result. Not modelled: the `libm` crate's functions in a
no-std build (sharira 1.2.0 is std-only, so none) and glam's NEON order on aarch64 (class F (1) models x86_64 Linux,
port plan §3.1). Nothing here runs Rust (ADR 001). Stdlib plus mpfr_ref.py and glam.py.
"""
import ctypes
import ctypes.util
import math
import pathlib
import platform
import sys

sys.dont_write_bytecode = True
_here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_here))
import glam  # noqa: E402
import mpfr_ref  # noqa: E402

_libm = ctypes.CDLL(ctypes.util.find_library("m") or "libm.so.6")
for _n in ("expf", "logf", "sinf", "cosf", "acosf"):
    getattr(_libm, _n).argtypes = [ctypes.c_float]
    getattr(_libm, _n).restype = ctypes.c_float
for _n in ("atan2f", "powf"):
    getattr(_libm, _n).argtypes = [ctypes.c_float, ctypes.c_float]
    getattr(_libm, _n).restype = ctypes.c_float
_libm.pow.argtypes = [ctypes.c_double, ctypes.c_double]
_libm.pow.restype = ctypes.c_double
try:
    _libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6")
    _libc.gnu_get_libc_version.restype = ctypes.c_char_p
    GLIBC = _libc.gnu_get_libc_version().decode()
except (OSError, AttributeError):
    GLIBC = "unknown"


def _f(name):
    fn = getattr(_libm, name)
    return lambda *a: float(fn(*a))


glibc = {
    "expf": _f("expf"), "logf": _f("logf"), "sinf": _f("sinf"), "cosf": _f("cosf"), "acosf": _f("acosf"),
    "atan2f": _f("atan2f"), "powf": _f("powf"), "pow": _f("pow"),
}

# The golden `fn` of each class-C row, and its 1.2.0 (glibc) model.
MODEL = {
    "f32::exp": glibc["expf"], "f32::ln": glibc["logf"], "f32::sin": glibc["sinf"], "f32::cos": glibc["cosf"],
    "f32::sin_cos": lambda x: (glibc["sinf"](x), glibc["cosf"](x)), "f32::acos": glibc["acosf"],
    "f32::atan2": glibc["atan2f"], "f32::powf": glibc["powf"], "f64::powf": glibc["pow"],
}


def prec(width):
    """A glam.Prec with glibc's transcendentals: 1.2.0's own model of glam's scalar path."""
    if width == 32:
        return glam.Prec(32, sin=glibc["sinf"], cos=glibc["cosf"], atan2=glibc["atan2f"], acos=glibc["acosf"])
    raise ValueError("1.2.0 has no f64 glam path: its glam types are f32")


def _val(tok):
    if tok.startswith("f:"):
        return mpfr_ref.from_bits(int(tok[2:], 16))
    if tok.startswith("g:"):
        return mpfr_ref.from_bits32(int(tok[2:], 16))
    raise ValueError(tok)


def _bits(x, wide):
    return mpfr_ref.bits(x) if wide else mpfr_ref.f32_bits(x)


def report(root):
    """Every class-C row the model covers: rows, misrounded rows, the largest distance in ulps, and the first few."""
    golden = pathlib.Path(root) / "tests" / "golden"
    stats = {}
    for path in sorted(golden.glob("*.tsv")):
        for line in path.read_text().splitlines():
            if line.startswith("#"):
                continue
            fn, cls, ins, outs, _ = line.split("\t")
            if cls != "C" or fn not in MODEL:
                continue
            args = [_val(t) for t in ins.split()]
            refs = [_val(t) for t in outs.split()]
            got = MODEL[fn](*args)
            gots = list(got) if isinstance(got, tuple) else [got]
            wide = fn.startswith("f64::")
            st = stats.setdefault(fn, [0, 0, 0, []])
            st[0] += 1
            bad = False
            for g_, r_ in zip(gots, refs):
                if (g_ != g_) and (r_ != r_):
                    continue
                if _bits(g_, wide) != _bits(r_, wide):
                    bad = True
                    if math.isfinite(g_) and math.isfinite(r_):
                        d = abs(_bits(g_, wide) - _bits(r_, wide)) if (g_ >= 0) == (r_ >= 0) else 1 << 40
                        st[2] = max(st[2], d)
            if bad:
                st[1] += 1
                if len(st[3]) < 3:
                    st[3].append((args, gots, refs))
    print(f"libm_model: Rust 1.2.0's bits modelled with glibc {GLIBC} ({platform.machine()}), against the reference")
    print("(class F: measured, never gated)")
    for fn, (n, bad, ulp, ex) in sorted(stats.items()):
        print(f"  {fn:14} {n:6} rows: {bad:4} misrounded by glibc (max {ulp} ulp)")
        for args, gots, refs in ex:
            print(f"      {fn}{tuple(args)}: glibc {gots}, reference {refs}")
    return stats


def main(argv):
    if len(argv) >= 2 and argv[1] == "--report":
        report(argv[2] if len(argv) > 2 else ".")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
