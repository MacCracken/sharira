"""rasayan 1.2.0's bioenergetics, the part sharira 1.2.0's `MetabolicCoupling` calls (port plan D17), transcribed.

sharira 1.2.0's `bioenergetics.rs` drives `rasayan::energy` (rasayan 1.2.0, its Cargo.lock's version): `BioenergyState`
with `set_exertion`, `tick`, `energy_available` and `is_anaerobic`, and the free functions `atp_demand_from_power`,
`met_from_power`, `fatigue_rate_from_energy` and `recovery_rate_modifier`, over rasayan's private `guard` and
`integrate` helpers. This file is those functions, written from rasayan's frozen Rust text
(`rasayan/rust-old/src/{energy,guard,integrate}.rs`, read as text; rasayan's tag 2.0.1 freezes it) in its operation
order, every operation rounded to binary64 (Python's float arithmetic is IEEE binary64, round to nearest even, with
no contraction) and `exp_m1` correctly rounded (MPFR, through mpfr_ref.py). rasayan 2.0.1, the Cyrius port sharira
links (`lib/rasayan.cyr`), gates the same functions at 0 ulp against the same accuracy reference, so the two agree by
construction; tests/golden/bioenergetics.tsv checks that they do, through the coupling.

The text it was transcribed from is pinned by digest (`SPEC`): `spec_status(root)` compares the sibling checkout
`../rasayan/rust-old/src/` when it exists and fails on a difference, and reports the model unverified when it is
absent (CI has no sibling; the corpus does not need one). No Rust runs (ADR 001). Stdlib and mpfr_ref only.
"""
import hashlib
import math
import os

import mpfr_ref

# sha256 of the rasayan 1.2.0 files this model transcribes (rasayan tag 2.0.1, commit f04fea29, rust-old/src/).
SPEC = {
    "energy.rs": "548905b05998b4a025ded8569877d0626a117529f1d23fc1761fe96adaf2bed3",
    "guard.rs": "00ec873f6ee0e1151e6950f3ea272cc014a4a8c4170e300a83d22a079112eb72",
    "integrate.rs": "9f5cf63820be08d3527c5ed795481db05e8353e141a39f4ee12e590149459711",
}

INF = math.inf

# energy.rs's constants (lines 13–101, 295), each the nearest binary64 of its literal's text; PCR_RECOVERY_RATE is
# `std::f64::consts::LN_2 / PCR_RECOVERY_HALF_TIME`, one division of the rounded ln 2 (exact: a division by 0.5).
ATP_HYDROLYSIS_DG = -30.5
MET_O2_RATE = 3.5
PCR_RECOVERY_HALF_TIME = 0.5
PCR_RECOVERY_RATE = mpfr_ref.log(2.0) / PCR_RECOVERY_HALF_TIME
PCR_DEPLETION_RATE = 0.25
GLYCOGEN_DEPLETION_RATE = 0.0006
GLYCOGEN_ANAEROBIC_RATE = 0.00025
GLYCOGEN_RECOVERY_RATE = 0.001
GLYCOGEN_RECOVERY_THRESHOLD = 1.5
KGM_PER_MIN_PER_WATT = 6.12

# integrate.rs's step-factor series (lines 17, 32–35): const expressions, each one binary64 division.
SERIES_MAX = 0.0625
C1 = -1.0 / 2.0
C2 = 1.0 / 6.0
C3 = -1.0 / 24.0
C4 = 1.0 / 120.0

# BioenergyState's fields in declaration order (energy.rs:108), serde's and Debug's names, and Default (energy.rs:130).
FIELDS = ["phosphocreatine", "glycogen", "met", "anaerobic_threshold"]
DEFAULT = [0.9, 0.8, 1.0, 6.0]


def spec_status(root):
    """'verified' when ../rasayan/rust-old/src/ holds the pinned text, 'unverified' when there is no sibling checkout;
    a SystemExit naming the file when the sibling's text differs (the model would need transcribing again)."""
    base = os.path.join(os.path.dirname(os.path.abspath(root)), "rasayan", "rust-old", "src")
    if not os.path.isdir(base):
        return "unverified (no ../rasayan checkout)"
    for name, want in SPEC.items():
        path = os.path.join(base, name)
        if not os.path.exists(path):
            raise SystemExit(f"ry_energy: {path} is missing")
        with open(path, "rb") as h:
            got = hashlib.sha256(h.read()).hexdigest()
        if got != want:
            raise SystemExit(f"ry_energy: {path} is not the text this model was transcribed from ({got})")
    return "verified against ../rasayan/rust-old/src"


# ── Rust's float methods, as rustc 1.100.0 lowers them (src/mathx.cyr's rules) ──

def _finite(x):
    return x == x and abs(x) != INF


def _max(a, b):
    """`a.max(b)`: a NaN operand ignored, equal operands give b."""
    if b != b:
        return a
    return a if a > b else b


def _min(a, b):
    """`a.min(b)`: a NaN operand ignored, equal operands give b."""
    if b != b:
        return a
    return a if a < b else b


def _clamp(x, lo, hi):
    """`x.clamp(lo, hi)`: the two comparisons in order, so a NaN x passes through."""
    if x < lo:
        x = lo
    if x > hi:
        x = hi
    return x


# ── guard.rs (lines 91–134) ──

def valid_dt(dt):
    """`guard::valid_dt`: finite and > 0."""
    return _finite(dt) and dt > 0.0


def conc(x):
    """`guard::conc`: NaN, ±inf and non-positive values become 0."""
    return x if _finite(x) and x > 0.0 else 0.0


def unit(x):
    """`guard::unit`: NaN becomes 0, else `x.clamp(0.0, 1.0)`."""
    return 0.0 if x != x else _clamp(x, 0.0, 1.0)


def take(amount, pool):
    """`guard::take`: amount capped at the pool; nothing for a non-positive or NaN amount or pool."""
    if amount > 0.0 and pool > 0.0:
        return _min(amount, pool)
    return 0.0


def shift(amount, substrate, product):
    """`guard::shift`: `-take(-amount, product)` going backward (a −0 when nothing moves), else
    `take(amount, substrate)`."""
    if amount < 0.0:
        return -take(-amount, product)
    return take(amount, substrate)


# ── integrate.rs (lines 30–94) ──

def step_factors(y):
    """`(e^(−y), (1 − e^(−y))/y)`: below SERIES_MAX the Maclaurin series in Rust's grouping, the first factor as
    `1 − y·g`; else from `(−y).exp_m1()`, correctly rounded."""
    if y < SERIES_MAX:
        y2 = y * y
        g = (1.0 + C1 * y) + y2 * ((C2 + C3 * y) + y2 * C4)
        return 1.0 - y * g, g
    em1 = mpfr_ref.expm1(-y)
    return 1.0 + em1, -em1 / y


def activate(x, on, off, dt):
    """`integrate::activate`: `dx/dt = on·(1 − x) − off·x` exactly over dt, `(x·f + on·dt·g).min(1.0)`; x unchanged
    for a non-positive total rate."""
    total = on + off
    if total <= 0.0:
        return x
    f, g = step_factors(total * dt)
    return _min(x * f + on * dt * g, 1.0)


# ── energy.rs (lines 141–316) ──

def set_exertion(s, met):
    """`BioenergyState::set_exertion`: `met = conc(met).max(1.0)`. s is [pcr, glycogen, met, threshold]."""
    s = list(s)
    s[2] = _max(conc(met), 1.0)
    return s


def tick(s, dt_minutes):
    """`BioenergyState::tick`: PCr by `activate(unit(P), k_rec, k_use·e, dt)`, glycogen less its zero-order net use,
    capped by `shift`; a dt that is not finite and positive does nothing."""
    s = list(s)
    if not valid_dt(dt_minutes):
        return s
    above_rest = conc(s[2] - 1.0)
    met = 1.0 + above_rest
    above_threshold = conc(met - s[3])
    s[0] = activate(unit(s[0]), PCR_RECOVERY_RATE, PCR_DEPLETION_RATE * above_threshold, dt_minutes)
    net_use = GLYCOGEN_DEPLETION_RATE * above_rest + GLYCOGEN_ANAEROBIC_RATE * above_threshold * above_threshold
    if met <= GLYCOGEN_RECOVERY_THRESHOLD:
        net_use -= GLYCOGEN_RECOVERY_RATE
    glycogen = unit(s[1])
    s[1] = glycogen - shift(net_use * dt_minutes, glycogen, 1.0 - glycogen)
    return s


def energy_available(s):
    """`BioenergyState::energy_available`: `(P·0.3 + G·0.7).clamp(0.0, 1.0)`."""
    return _clamp(s[0] * 0.3 + s[1] * 0.7, 0.0, 1.0)


def is_anaerobic(s):
    """`BioenergyState::is_anaerobic`: `met > anaerobic_threshold`."""
    return s[2] > s[3]


def atp_demand_from_power(power):
    """`atp_demand_from_power`: `(conc(P)/0.40 / (|ΔG|·1000))·1000`."""
    efficiency = 0.40
    metabolic_power = conc(power) / efficiency
    return (metabolic_power / (abs(ATP_HYDROLYSIS_DG) * 1000.0)) * 1000.0


def fatigue_rate_from_energy(energy, max_multiplier):
    """`fatigue_rate_from_energy`: `1 + conc(max − 1)·(1 − unit(energy))`."""
    energy_clamped = unit(energy)
    return 1.0 + conc(max_multiplier - 1.0) * (1.0 - energy_clamped)


def recovery_rate_modifier(anaerobic, fraction):
    """`recovery_rate_modifier`: `unit(fraction)` when anaerobic, else 1."""
    return unit(fraction) if anaerobic else 1.0


def met_from_power(power, mass):
    """`met_from_power`: ACSM's leg-ergometry VO2 over 3.5, at least 1; 1 for a mass that is not finite and > 0."""
    if not (_finite(mass) and mass > 0.0):
        return 1.0
    p = conc(power)
    vo2 = MET_O2_RATE
    if p > 0.0:
        vo2 += MET_O2_RATE + 1.8 * KGM_PER_MIN_PER_WATT * p / mass
    return _max(vo2 / MET_O2_RATE, 1.0)


def self_check():
    """energy.rs's and integrate.rs's own unit tests' anchors, as a sanity check of the transcription."""
    s = list(DEFAULT)
    assert not is_anaerobic(s) and abs(energy_available(s) - 0.83) < 1e-12
    # 100 W at 70 kg ≈ 6.5 MET (energy.rs's doc example); 0 W rests.
    assert abs(met_from_power(100.0, 70.0) - 6.5) < 0.01 and met_from_power(0.0, 70.0) == 1.0
    # integrate.rs's relax test anchors activate's factors: e^(−1) through the exp_m1 branch.
    f, _ = step_factors(1.0)
    assert abs(f - math.exp(-1.0)) < 1e-15
    # PCr resynthesis half-time 30 s: from 0.5 at rest, half the gap closes in 0.5 min.
    s = tick([0.5, 0.8, 1.0, 6.0], 0.5)
    assert abs(s[0] - 0.75) < 1e-9, s
    return "ok"
