"""Probe 6 (port plan §3.2, §5 step 9; P6): where 1.2.0's binary32 loses accuracy against binary64, in sharira's
stateful and chained computations. Python only (stdlib, MPFR through mpfr_ref.py, glam.py); nothing runs Rust.

    python3 -I -B scripts/probes/p6_drift.py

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
  simulation times from 1 s to 10^7 s, against the exact phase;
- **FK chain**: a chain of N bones (each a rotation about a fixed tilted axis and a 0.1 m offset), world matrices by
  glam's `Mat4 * Mat4` and `from_rotation_translation` as forward_kinematics composes them; the tip's position;
- **slerp blending**: `Quat::slerp(q, target, 0.1)` applied 10^4 times (a pose easing toward a target every frame);
  the norm's drift from 1.
FABRIK's convergence in binary32 is measured at M3, with the IK model.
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


def ident(x):
    return x


def lit(text, r):
    """A literal's value in a precision: rustc's nearest binary32 of the text, or the binary64."""
    return rustsrc.decimal_to(text, 32) if r is F32 else rustsrc.decimal_to(text, 64)


def ulps32(a, b):
    """Distance in binary32 ulps between two binary32 values (both finite)."""
    def key(x):
        u = struct.unpack("<I", struct.pack("<f", x))[0]
        return u if u < 0x80000000 else -(u & 0x7FFFFFFF)
    return abs(key(a) - key(b))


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
    rows = []
    for demand in (0.3, 0.8):
        for dt_text, dt64 in (("1/60", 1 / 60), ("1/30", 1 / 30), ("0.1", 0.1), ("1", 1.0)):
            d32, d64 = F32(dt64), dt64
            s32, s64 = (1.0, 0.0, 0.0), (1.0, 0.0, 0.0)
            steps = int(3600 / dt64)
            worst, stalls = 0.0, 0
            for _ in range(steps):
                n32 = fatigue_update(s32, F32(demand), d32, F32)
                n64 = fatigue_update(s64, demand, d64, ident)
                if n32 == s32 and n64 != s64:
                    stalls += 1
                s32, s64 = n32, n64
                worst = max(worst, max(abs(a - b) for a, b in zip(s32, s64)))
            rows.append((demand, dt_text, steps, worst, stalls, s32[2], s64[2]))
    print("## fatigue: FatigueState::update, sustained demand for 3600 s")
    print("demand  dt     steps    max |f32 − f64| (any pool)  stalls  MF(f32) at 1 h   MF(f64) at 1 h")
    for d, dt, n, w, st, a, b in rows:
        print(f"{d:<7} {dt:<6} {n:<8} {w:<27.3e} {st:<7} {a:<16.9f} {b:.9f}")


# ── muscle.rs Muscle::update_activation ──

def activation_update(a, u, dt, r):
    tau = lit("0.015", r) if u > a else lit("0.050", r)
    ratio = r(dt / tau)
    v = r(r(a + r(ratio * u)) / r(1.0 + ratio))
    return min(max(v, 0.0), 1.0)


def case_activation():
    print("## activation: Muscle::update_activation, excitation 0 → 1 for 1 s, then 1 → 0 for 1 s")
    print("dt     max |f32 − f64|   a(f32) after rise   a(f64) after rise   a(f32) after fall   a(f64) after fall")
    for dt_text, dt64 in (("1/240", 1 / 240), ("1/60", 1 / 60), ("1/30", 1 / 30), ("0.1", 0.1)):
        d32 = F32(dt64)
        a32 = a64 = 0.0
        worst = 0.0
        n = int(round(1.0 / dt64))
        for u in (1.0, 0.0):
            for _ in range(n):
                a32 = activation_update(a32, u, d32, F32)
                a64 = activation_update(a64, u, dt64, ident)
                worst = max(worst, abs(a32 - a64))
            if u == 1.0:
                rise = (a32, a64)
        print(f"{dt_text:<6} {worst:<17.3e} {rise[0]:<19.9g} {rise[1]:<19.9g} {a32:<19.9g} {a64:.9g}")


# ── gait.rs limb_cycle_position ──

def phase(t, duration, offset, r):
    """rem_euclid((t / duration) − offset, 1.0), each operation rounded by r (gait.rs:157-161)."""
    cp = r(t / duration)
    x = r(cp - offset)
    m = math.fmod(x, 1.0)
    if m < 0.0:
        m = r(m + 1.0)
    return 0.0 if m >= 1.0 else m


def case_gait():
    print("## gait clock: limb_cycle_position, duration 0.6 s, offset 0.25, the phase error against the exact phase")
    print("simulated time   f32 ulp of t (s)   max phase error (cycles)   f32 phase resolution (cycles)")
    dur, off = F32(0.6), 0.25
    for k in range(0, 8):
        base = 10.0 ** k
        worst = 0.0
        for j in range(400):
            t = F32(base + j * 0.0137)
            exact = (Fraction(t) / Fraction(dur) - Fraction(off)) % 1
            got = phase(t, dur, off, F32)
            err = abs(Fraction(got) - exact)
            err = min(err, 1 - err)
            worst = max(worst, float(err))
        u = math.ulp(F32(base)) * 2 ** 29 if base else 0.0
        u32 = struct.unpack("<f", struct.pack("<I", struct.unpack("<I", struct.pack("<f", F32(base)))[0] + 1))[0] - F32(base)
        print(f"10^{k:<13} {u32:<18.3e} {worst:<26.3e} {u32 / float(dur):.3e}")


# ── FK chains (glam.py's scalar path) ──

def chain_tip(P, n):
    r = P.r
    axis = glam.vec3_normalize(P, (r(0.2), r(1.0), r(0.3)))
    world = glam.mat4_from_rotation_translation(P, glam.IDENTITY, (0.0, 0.0, 0.0))
    for i in range(n):
        q = glam.quat_from_axis_angle(P, axis, r(0.05 + 0.001 * (i % 7)))
        local = glam.mat4_from_rotation_translation(P, q, (0.0, r(0.1), 0.0))
        world = glam.mat4_mul_mat4(P, world, local)
    return glam.mat4_transform_point3(P, world, (0.0, 0.0, 0.0))


def case_fk():
    print("## FK chain: the tip of an N-bone chain (0.1 m bones), binary32 against binary64")
    print("N      |tip(f32) − tip(f64)| (m)   relative to the chain's reach")
    p32, p64 = glam.Prec(32), glam.Prec(64)
    for n in (5, 20, 100, 500):
        a, b = chain_tip(p32, n), chain_tip(p64, n)
        d = math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))
        print(f"{n:<6} {d:<27.3e} {d / (0.1 * n):.3e}")


# ── repeated slerp ──

def case_slerp():
    print("## slerp blending: q = slerp(q, target, 0.1), 10^4 frames; the norm's drift from 1 and the distance to target")
    print("tier   | |q| − 1 | at the end   max | |q| − 1 |   final angle to target (rad)")
    for P in (glam.Prec(32), glam.Prec(64)):
        r = P.r
        axis = glam.vec3_normalize(P, (r(1.0), r(-0.5), r(0.25)))
        target = glam.quat_from_axis_angle(P, axis, r(1.3))
        q = glam.IDENTITY
        worst = 0.0
        for i in range(10_000):
            if i % 2000 == 1000:      # the target moves now and then, as a pose would
                target = glam.quat_from_axis_angle(P, axis, r(1.3 - 0.2 * (i // 2000)))
            q = glam.quat_slerp(P, q, target, r(0.1))
            worst = max(worst, abs(glam.vec4_length(P, q) - 1.0))
        d = abs(glam.quat_dot(P, q, target))
        ang = 2 * math.acos(min(1.0, d))
        print(f"f{P.width:<5} {abs(glam.vec4_length(P, q) - 1.0):<24.3e} {worst:<20.3e} {ang:.3e}")


def main():
    case_fatigue()
    print()
    case_activation()
    print()
    case_gait()
    print()
    case_fk()
    print()
    case_slerp()


if __name__ == "__main__":
    main()
