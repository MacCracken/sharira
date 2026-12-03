#!/usr/bin/env python3
"""Probe 4, part two's Python half: the `sample` lines of scripts/probes/p4_acos.cyr, from scripts/oracle/glam.py's
f32 `acos_approx` (glam's polynomial, every step rounded to binary32) and MPFR's correctly rounded `acosf`.

    python3 -I -B scripts/probes/p4_acos.py                       # print the sample lines
    python3 -I -B scripts/probes/p4_acos.py build/p4_acos.txt     # and compare them with the Cyrius run's output

The sample is every 4,096th binary32 pattern in [+0, 1] and [−0, −1] (the patterns ≡ 0 mod 4096, 520,194 arguments),
visited in the Cyrius scan's order (each positive pattern, then its negation), so the maxima's arguments agree too.
Stdlib, glam.py and mpfr_ref.py.
"""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "oracle"))
import glam as gl  # noqa: E402
import mpfr_ref  # noqa: E402


def f32_of(b):
    return struct.unpack("<f", struct.pack("<I", b))[0]


def bits32(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def bits64(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def ord32(b):
    return -(b & 0x7FFFFFFF) if b & 0x80000000 else b


def bucket(d):
    if d < 4:
        return d
    for k, top in ((4, 8), (5, 16), (6, 32), (7, 64)):
        if d < top:
            return k
    return 8


def sample_lines():
    P = gl.Prec(32)
    hist = [0] * 9
    max_ulp, max_ulp_at, max_abs, max_abs_at = 0, 0, 0.0, 0
    for b in range(0, 0x3F800001, 4096):
        for bb in (b, b | 0x80000000):
            x = f32_of(bb)
            a = P.acos_approx(x)
            c = mpfr_ref.acosf(x)
            d = abs(ord32(bits32(a)) - ord32(bits32(c)))
            e = abs(a - c)
            hist[bucket(d)] += 1
            if d > max_ulp:
                max_ulp, max_ulp_at = d, bb
            if e > max_abs:
                max_abs, max_abs_at = e, bb
    return ["sample " + " ".join(str(h) for h in hist),
            f"sample max ulp {max_ulp} at {hex(max_ulp_at)} | max abs error bits {hex(bits64(max_abs))} at "
            f"{hex(max_abs_at)}"]


def main(argv):
    mpfr_ref.self_checks()
    lines = sample_lines()
    print("\n".join(lines))
    if len(argv) > 1:
        got = [ln for ln in Path(argv[1]).read_text().splitlines() if ln.startswith("sample")]
        if got != lines:
            print("p4_acos: the Cyrius sample lines differ:")
            print("\n".join(got))
            return 1
        print("p4_acos: the Cyrius sample lines agree")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
