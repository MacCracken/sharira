"""Probe 2's reference (port plan §5 step 9; P2): Rust 1.100's `rem_euclid` on the arguments
scripts/probes/p2_rem_euclid.cyr draws, with Python's exact math.fmod (IEEE's), printed in the probe's own format.

    python3 -I -B scripts/probes/p2_rem_euclid.py > build/probes/p2.ref

Rust 1.100's core::f32/f64::math::rem_euclid (library/core/src/num/f32.rs, read as text): `let r = x % rhs; if r < 0.0 {
r + rhs.abs() } else { r }`, with `%` C's fmod (Annex F: NaN for x = ±inf, rhs = ±0 or a NaN operand; x for rhs = ±inf)
and the addition rounded once in the operand's format. Nothing here runs Rust (ADR 001). Stdlib only.
"""
import math
import struct

M64 = (1 << 64) - 1


class Xorshift:
    def __init__(self):
        self.s = 0x9E3779B97F4A7C15

    def next(self):
        x = self.s
        x ^= x >> 12
        x ^= (x << 25) & M64
        x ^= x >> 27
        self.s = x
        return (x * 0x2545F4914F6CDD1D) & M64


def f32(x):
    try:
        return struct.unpack("<f", struct.pack("<f", x))[0]
    except OverflowError:
        return math.copysign(math.inf, x)


def b32(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def v32(b):
    return struct.unpack("<f", struct.pack("<I", b & 0xFFFFFFFF))[0]


def b64(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def v64(b):
    return struct.unpack("<d", struct.pack("<Q", b & M64))[0]


def fmod(x, y):
    if x != x or y != y or math.isinf(x) or y == 0:
        return math.nan
    if math.isinf(y):
        return x
    return math.fmod(x, y)


def rem_euclid(x, y, rnd):
    r = fmod(x, y)
    if r < 0.0:
        return rnd(r + abs(y))
    return r


DIV32 = [0x3F000000, 0x40000000, 0xBF800000, 0, 0x7F800000, 0x7FC00000, 0x40400000]
DIV64 = [0x3FE0000000000000, 0x4000000000000000, 0xBFF0000000000000, 0, 0x7FF0000000000000, 0x7FF8000000000000,
         0x4008000000000000]


def div(d, wide):
    if (d >> 61) & 7 != 0:
        return 0x3FF0000000000000 if wide else 0x3F800000
    k = (d >> 40) & 7
    return (DIV64 if wide else DIV32)[min(k, 6)]


def near(d, wide):
    k = ((d >> 8) & 0x1FFFFF) - 0x100000
    sel = (d >> 32) % 6
    if wide:
        b = b64(float(k))
        if sel == 1:
            return (b + 1) & M64
        if sel == 2:
            return (b - 1) & M64
        o = {3: 0.25, 4: -0.25, 5: -0.75}.get(sel, 0.0)
        return b64(float(k) + o)
    b = b32(f32(float(k)))
    if sel == 1:
        return b + 1
    if sel == 2:
        return b - 1
    if sel >= 3:
        return b32(f32(float(k) + {3: 0.25, 4: -0.25, 5: -0.75}[sel]))
    return b


def fnv(h, v, nb):
    for i in range(nb):
        h ^= (v >> (8 * i)) & 0xFF
        h = (h * 0x100000001B3) & M64
    return h


def run(rng, wide, n):
    h = 0xCBF29CE484222325
    for i in range(n):
        d = rng.next()
        if d & 1 == 0:
            xb = rng.next() if wide else rng.next() & 0xFFFFFFFF
        else:
            xb = near(rng.next(), wide)
        yb = div(d, wide)
        if wide:
            r = rem_euclid(v64(xb), v64(yb), lambda z: z)
            rb = 0x7FF8000000000000 if r != r else b64(r)
            h = fnv(h, rb, 8)
        else:
            r = rem_euclid(v32(xb), v32(yb), f32)
            rb = 0x7FC00000 if r != r else b32(r)
            h = fnv(h, rb, 4)
        if i < 8:
            print(f"{hex(xb)} {hex(yb)} -> {hex(rb)}")
    print(f"count {n} digest {hex(h)}")


def main():
    rng = Xorshift()
    print("## binary32: _shar_rem_euclid")
    run(rng, False, 1_000_000)
    print("## binary64: _shar64_rem_euclid")
    run(rng, True, 1_000_000)


if __name__ == "__main__":
    main()
