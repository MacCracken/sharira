"""Probe 6 (port plan §3.2, §5 step 9; P6): where 1.2.0's binary32 loses accuracy against binary64, in sharira's
stateful and chained computations. Python only (stdlib, MPFR through mpfr_ref.py, glam.py, gen.py's IK model);
nothing runs Rust.

    python3 -I -B scripts/probes/p6_drift.py          # the report (ADR 005's table)
    python3 -I -B scripts/probes/p6_drift.py --lib    # the lines scripts/probes/p6_drift.cyr must print

Each case runs sharira 1.2.0's formula (rust-old/src, read as text) twice, with every operation rounded to binary32
(the f32 tier, and 1.2.0) and to binary64 (the f64 tier), from the same inputs, and reports how far binary32 drifts
from binary64; binary64's own error is about 2^-29 of binary32's, so the difference is binary32's error to within
that. A **stall** is a step where the binary32 state does not move while the binary64 one does: the per-step change
fell below half a binary32 ulp of the state. The f32 tier keeps every effect found here, as 1.2.0 has it (D1, ADR
005); the f64 tier removes it. Cases:
- **fatigue**: `FatigueState::update` (fatigue.rs: Xia & Frey-Law 2008's two-regime implicit Euler and the
  renormalization), sustained demand 0.3 and 0.8 for an hour, at dt 1/60, 1/30, 0.1 and 1 s;
- **activation**: `Muscle::update_activation` (muscle.rs: implicit Euler with τ = 15 ms rising, 50 ms falling), an
  excitation step 0 → 1 for 1 s then 1 → 0 for 1 s;
- **gait clock**: `limb_cycle_position` (gait.rs: `(t / duration − offset).rem_euclid(1.0)`), the phase's error at
  simulation times from 1 s to 10^7 s, against the exact phase, in both tiers, and in the f32 tier with the clock
  wrapped to the cycle (`fmod(t, duration)` in binary64, then rounded) before it is passed;
- **FK chain**: a chain of N bones (each a rotation about a fixed tilted axis and a 0.1 m offset), world matrices by
  glam's `Mat4 * Mat4` and `from_rotation_translation` as forward_kinematics composes them; the tip's position;
- **slerp blending**: `Quat::slerp(q, target, 0.1)` applied 10^4 times (a pose easing toward a target every frame);
  the norm's drift from 1;
- **FABRIK** (M8 part 2b): `solve_fabrik` (gen.py's model, ik.rs's order) on benchmarks.rs's 5-bone chain, 72 targets
  from 0.05 m to 0.499 m of its 0.5 m reach, at most 1000 rounds, tolerances 10^-3 … 10^-8: which solves converge in
  each tier, and in how many rounds.

**The library half** (M8 part 2b). scripts/probes/p6_drift.cyr runs the same cases on sharira's own functions, both
tiers in one program on [lib.dual], and prints for each a line of bits and digests (its header has the format).
`--lib` prints those lines from the models here; scripts/probes/run.sh compares the two on x86_64 ELF, aarch64 and PE
in every gate run, so the report is the library's.
"""
import math
import pathlib
import struct
import sys
from fractions import Fraction

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "oracle"))
import glam  # noqa: E402
import mpfr_ref  # noqa: E402
import rustsrc  # noqa: E402

F32 = mpfr_ref.f32
M64 = (1 << 64) - 1


def ident(x):
    return x


def lit(text, r):
    """A literal's value in a precision: rustc's nearest binary32 of the text, or the binary64."""
    return rustsrc.decimal_to(text, 32) if r is F32 else rustsrc.decimal_to(text, 64)


def bits32(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def bits64(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def hex32(x):
    return f"{bits32(x):08x}"


def hex64(x):
    return f"{bits64(x):016x}"


class Digest:
    """FNV-1a over 64-bit words, as p6_drift.cyr folds them: a binary32 zero-extended, a binary64 as its bits, an
    integer as its two's complement."""

    def __init__(self):
        self.h = 0xCBF29CE484222325

    def mix(self, w):
        self.h = ((self.h ^ (w & M64)) * 0x100000001B3) & M64

    def f32(self, x):
        self.mix(bits32(x))

    def f64(self, x):
        self.mix(bits64(x))

    def hex(self):
        return f"{self.h:016x}"


# ── fatigue.rs FatigueState::update ──

def fatigue_update(st, demand, dt, r):
    """One FatigueState::update in the operation order of rust-old/src/fatigue.rs, each operation rounded by r."""
    mr, ma, mf = st
    f, rr_rate, l = lit("0.009", r), lit("0.002", r), lit("10.0", r)
    target = min(max(demand, 0.0), 1.0)
    one = 1.0
    ma_new = r(r(ma + r(r(dt * l) * target)) / r(one + r(dt * r(l + f))))
    mf_new = r(r(mf + r(r(dt * f) * ma_new)) / r(one + r(dt * rr_rate)))
    mr_new = r(r(one - ma_new) - mf_new)
    if mr_new < 0.0:
        a, rr, ll = r(dt * f), r(dt * rr_rate), r(dt * l)
        denom = r(r(one + a) - r(r(r(ll * rr) * a) / r(r(one + rr) * r(one + ll))))
        inner = r(mr + r(r(rr * mf) / r(one + rr)))
        ma_new = r(r(ma + r(r(ll * inner) / r(one + ll))) / denom)
        mf_new = r(r(mf + r(a * ma_new)) / r(one + rr))
        mr_new = r(r(mr + r(rr * mf_new)) / r(one + ll))
    c = [max(v, 0.0) for v in (mr_new, ma_new, mf_new)]
    s = r(r(c[0] + c[1]) + c[2])
    if s > lit("1e-9", r) and math.isfinite(s):
        return (r(c[0] / s), r(c[1] / s), r(c[2] / s))
    return (1.0, 0.0, 0.0)


def case_fatigue():
    report = ["## fatigue: FatigueState::update, sustained demand for 3600 s",
              "demand  dt     steps    max |f32 − f64| (any pool)  stalls  MF(f32) at 1 h   MF(f64) at 1 h"]
    lib = []
    for demand in (0.3, 0.8):
        for dt_text, dt64 in (("1/60", 1 / 60), ("1/30", 1 / 30), ("0.1", 0.1), ("1", 1.0)):
            d32 = F32(dt64)
            s32, s64 = (1.0, 0.0, 0.0), (1.0, 0.0, 0.0)
            steps = int(3600 / dt64)
            worst, stalls = 0.0, 0
            dg = Digest()
            for _ in range(steps):
                n32 = fatigue_update(s32, F32(demand), d32, F32)
                n64 = fatigue_update(s64, demand, dt64, ident)
                if n32 == s32 and n64 != s64:
                    stalls += 1
                s32, s64 = n32, n64
                for v in s32:
                    dg.f32(v)
                for v in s64:
                    dg.f64(v)
                worst = max(worst, max(abs(a - b) for a, b in zip(s32, s64)))
            report.append(f"{demand:<7} {dt_text:<6} {steps:<8} {worst:<27.3e} {stalls:<7} {s32[2]:<16.9f} {s64[2]:.9f}")
            lib.append(f"fatigue {demand} {dt_text} {steps} {dg.hex()} {hex64(worst)} {stalls} {hex32(s32[2])} "
                       f"{hex64(s64[2])}")
    return report, lib


# ── muscle.rs Muscle::update_activation ──

def activation_update(a, u, dt, r):
    tau = lit("0.015", r) if u > a else lit("0.050", r)
    ratio = r(dt / tau)
    v = r(r(a + r(ratio * u)) / r(1.0 + ratio))
    return min(max(v, 0.0), 1.0)


def case_activation():
    report = ["## activation: Muscle::update_activation, excitation 0 → 1 for 1 s, then 1 → 0 for 1 s",
              "dt     max |f32 − f64|   a(f32) after rise   a(f64) after rise   a(f32) after fall   a(f64) after fall"]
    lib = []
    for dt_text, dt64 in (("1/240", 1 / 240), ("1/60", 1 / 60), ("1/30", 1 / 30), ("0.1", 0.1)):
        d32 = F32(dt64)
        a32 = a64 = 0.0
        worst = 0.0
        dg = Digest()
        n = int(round(1.0 / dt64))
        for u in (1.0, 0.0):
            for _ in range(n):
                a32 = activation_update(a32, u, d32, F32)
                a64 = activation_update(a64, u, dt64, ident)
                dg.f32(a32)
                dg.f64(a64)
                worst = max(worst, abs(a32 - a64))
            if u == 1.0:
                rise = (a32, a64)
        report.append(f"{dt_text:<6} {worst:<17.3e} {rise[0]:<19.9g} {rise[1]:<19.9g} {a32:<19.9g} {a64:.9g}")
        lib.append(f"activation {dt_text} {dg.hex()} {hex64(worst)} {hex32(rise[0])} {hex64(rise[1])} {hex32(a32)} "
                   f"{hex64(a64)}")
    return report, lib


# ── gait.rs limb_cycle_position ──

def phase(t, duration, offset, r):
    """rem_euclid((t / duration) − offset, 1.0), each operation rounded by r (gait.rs:157-161)."""
    cp = r(t / duration)
    x = r(cp - offset)
    m = math.fmod(x, 1.0)
    if m < 0.0:
        m = r(m + 1.0)
    return 0.0 if m >= 1.0 else m


def phase_error(got, t, duration, offset):
    """The distance, in cycles, from got to the exact phase of time t (both on the circle)."""
    exact = (Fraction(t) / Fraction(duration) - Fraction(offset)) % 1
    err = abs(Fraction(got) - exact)
    return float(min(err, 1 - err))


def case_gait():
    """The clock is binary64 (t). The f32 tier gets it rounded (its error measured against the exact phase of the
    rounded time, as 1.2.0 sees it), or wrapped first, fmod(t, duration) rounded (measured against the exact phase of
    t: a consumer's f64 clock passed to the f32 tier); the f64 tier gets t (measured against t's exact phase)."""
    report = ["## gait clock: limb_cycle_position, duration 0.6 s, offset 0.25, the phase error against the exact phase",
              "simulated time   f32 ulp of t (s)   f32 tier (cycles)   f32 tier, clock wrapped (cycles)   "
              "f64 tier (cycles)"]
    lib = []
    dur, off = F32(0.6), 0.25
    for k in range(0, 8):
        base = 10.0 ** k
        worst, worstw, worst64 = 0.0, 0.0, 0.0
        d32, dw, d64 = Digest(), Digest(), Digest()
        for j in range(400):
            t64 = base + j * 0.0137
            t = F32(t64)
            got = phase(t, dur, off, F32)
            d32.f32(got)
            worst = max(worst, phase_error(got, t, dur, off))
            gotw = phase(F32(math.fmod(t64, dur)), dur, off, F32)
            dw.f32(gotw)
            worstw = max(worstw, phase_error(gotw, t64, dur, off))
            got64 = phase(t64, 0.6, off, ident)
            d64.f64(got64)
            worst64 = max(worst64, phase_error(got64, t64, 0.6, off))
        u32 = struct.unpack("<f", struct.pack("<I", bits32(F32(base)) + 1))[0] - F32(base)
        report.append(f"10^{k:<13} {u32:<18.3e} {worst:<19.3e} {worstw:<34.3e} {worst64:.3e}")
        lib.append(f"gait {k} {d32.hex()} {dw.hex()} {d64.hex()}")
    return report, lib


# ── FK chains (glam.py's scalar path) ──

def chain_tip(P, n):
    """The last bone's world position (column 3 of its matrix, as WorldTransforms::position reads it)."""
    r = P.r
    axis = glam.vec3_normalize(P, (r(0.2), r(1.0), r(0.3)))
    world = glam.mat4_from_rotation_translation(P, glam.IDENTITY, (0.0, 0.0, 0.0))
    for i in range(n):
        q = glam.quat_from_axis_angle(P, axis, r(0.05 + 0.001 * (i % 7)))
        local = glam.mat4_from_rotation_translation(P, q, (0.0, r(0.1), 0.0))
        world = glam.mat4_mul_mat4(P, world, local)
    return glam.vec4_truncate(world[3])


def case_fk():
    report = ["## FK chain: the tip of an N-bone chain (0.1 m bones), binary32 against binary64",
              "N      |tip(f32) − tip(f64)| (m)   relative to the chain's reach"]
    lib = []
    p32, p64 = glam.Prec(32), glam.Prec(64)
    for n in (5, 20, 100, 500):
        a, b = chain_tip(p32, n), chain_tip(p64, n)
        d = math.sqrt(sum((x - y) * (x - y) for x, y in zip(a, b)))
        report.append(f"{n:<6} {d:<27.3e} {d / (0.1 * n):.3e}")
        lib.append(f"fk {n} " + " ".join(hex32(x) for x in a) + " " + " ".join(hex64(x) for x in b))
    return report, lib


# ── repeated slerp ──

def case_slerp():
    report = ["## slerp blending: q = slerp(q, target, 0.1), 10^4 frames; the norm's drift from 1 and the distance to "
              "target",
              "tier   | |q| − 1 | at the end   max | |q| − 1 |   final angle to target (rad)"]
    lib = []
    for P in (glam.Prec(32), glam.Prec(64)):
        r = P.r
        hx = hex32 if P.width == 32 else hex64
        axis = glam.vec3_normalize(P, (r(1.0), r(-0.5), r(0.25)))
        target = glam.quat_from_axis_angle(P, axis, r(1.3))
        q = glam.IDENTITY
        worst = 0.0
        dg = Digest()
        for i in range(10_000):
            if i % 2000 == 1000:      # the target moves now and then, as a pose would
                target = glam.quat_from_axis_angle(P, axis, r(1.3 - 0.2 * (i // 2000)))
            q = glam.quat_slerp(P, q, target, r(0.1))
            for c in q:
                dg.mix(bits32(c) if P.width == 32 else bits64(c))
            worst = max(worst, abs(glam.vec4_length(P, q) - 1.0))
        last = abs(glam.vec4_length(P, q) - 1.0)
        dot = glam.quat_dot(P, q, target)
        ang = 2 * math.acos(min(1.0, abs(dot)))
        report.append(f"f{P.width:<5} {last:<24.3e} {worst:<20.3e} {ang:.3e}")
        lib.append(f"slerp f{P.width} {dg.hex()} {hex64(worst)} {hex64(last)} {hx(dot)}")
    return report, lib


# ── FABRIK (gen.py's model of ik.rs's solve_fabrik) ──

FABRIK_CAP = 1000
FABRIK_RADII = (0.05, 0.15, 0.3, 0.45, 0.49, 0.499)
# Integer directions, none along ±Y (the chain's rest line, where FABRIK has no side to bend to).
FABRIK_DIRS = ((1, 2, 0), (-1, 2, 1), (0, 2, -1), (2, 1, 1), (-2, 1, -1), (1, 1, -2), (1, -1, 2), (-1, -2, 1),
               (2, -1, -1), (-1, -1, -2), (3, 1, 2), (-2, -3, 1))
FABRIK_TOLS = (("1e-3", 1e-3), ("1e-4", 1e-4), ("1e-5", 1e-5), ("1e-6", 1e-6), ("1e-7", 1e-7), ("1e-8", 1e-8))


def fabrik_target(j):
    """Target j (radius-major), in binary64: radius · (direction / its length)."""
    rad = FABRIK_RADII[j // 12]
    d = FABRIK_DIRS[j % 12]
    n = math.sqrt(float(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]))
    return tuple(rad * (v / n) for v in d)


def case_fabrik():
    saved, sys.argv = sys.argv, sys.argv[:1]
    try:
        import gen
    finally:
        sys.argv = saved
    rounds = {}          # (width, tolerance label) → each target's rounds, None when it never converged
    lib = []
    for T in gen.TIERS:
        P = glam.Prec(T.width)
        _, bones = gen.fk_chain(T, 5)
        ids, joints = gen.ik_from_skeleton(bones, 0, 4)
        for label, tol in FABRIK_TOLS:
            tl = T.rnd(tol)
            dg = Digest()
            got = []
            for j in range(72):
                target = tuple(T.rnd(c) for c in fabrik_target(j))
                stats = {}
                pose = gen.ik_solve_fabrik(T, P, bones, ids, joints, target, None, (0.0, 0.0, 0.0), glam.IDENTITY,
                                           FABRIK_CAP, tl, stats)
                k = stats["rounds"] if stats["converged"] else -1
                got.append(None if k < 0 else k)
                dg.mix(k)
                dg.mix(len(pose))
                for slot in pose:
                    dg.mix(0 if slot is None else 1)
                    if slot is not None:
                        for c in slot:
                            dg.mix(bits32(c) if T.width == 32 else bits64(c))
            rounds[(T.width, label)] = got
            conv = [k for k in got if k is not None]
            lib.append(f"fabrik f{T.width} {label} {len(conv)} {sum(conv)} {dg.hex()}")
    report = ["## FABRIK: solve_fabrik on the bench's 5-bone chain (0.5 m reach), 72 targets, at most "
              f"{FABRIK_CAP} rounds",
              "tolerance  converged f32  converged f64  same rounds  max |Δ rounds|  f32 misses at radius (m)"]
    for label, _ in FABRIK_TOLS:
        a, b = rounds[(32, label)], rounds[(64, label)]
        same = sum(1 for x, y in zip(a, b) if x == y)
        both = [abs(x - y) for x, y in zip(a, b) if x is not None and y is not None]
        miss = sorted({FABRIK_RADII[j // 12] for j, (x, y) in enumerate(zip(a, b)) if x is None and y is not None})
        report.append(f"{label:<10} {sum(x is not None for x in a):<14} {sum(y is not None for y in b):<14} "
                      f"{same:<12} {max(both, default=0):<15} {', '.join(str(m) for m in miss) or '—'}")
    return report, lib


def main(argv):
    cases = (case_fatigue, case_activation, case_gait, case_fk, case_slerp, case_fabrik)
    for i, case in enumerate(cases):
        report, lib = case()
        if "--lib" in argv[1:]:
            print("\n".join(lib))
        else:
            if i:
                print()
            print("\n".join(report))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
