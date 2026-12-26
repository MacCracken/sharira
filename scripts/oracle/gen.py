#!/usr/bin/env python3
"""sharira's golden-row and data-file generator (port plan §5 steps 5–6; ADR 001).

    python3 -I -B scripts/oracle/gen.py --write .      # write tests/golden/ (never committed) and the data files
    python3 -I -B scripts/oracle/gen.py --check .      # regenerate in memory: golden digests and data files agree
    python3 -I -B scripts/oracle/gen.py --digests .    # rewrite scripts/oracle/digests.txt (after a reviewed change)

The reference is accuracy, at each value's precision (D1, ADR 005): an f32-tier row's outputs are its function with
every f32 operation rounded to binary32 and every transcendental correctly rounded to binary32, and an f64-tier row's
(and an f64 island's) the same in binary64 (MPFR, through mpfr_ref.py's binding), in the operation order of sharira
1.2.0's source (glam 0.29.3's scalar path for its 3D math, D15). rust-old/ is the functional spec: rustsrc.py reads it
as text; nothing here runs Rust. The Cyrius port is the second implementation: the parity harness replays every row
against it. bioenergetics' rows drive rasayan 1.2.0's energy model, which ry_energy.py transcribes from rasayan's frozen
text (D17); each run checks that text against its pinned digests when a ../rasayan checkout is present.

The golden corpus is not committed (D2): CI and local runs write it with `--write` before `cyrius test`.
`scripts/oracle/digests.txt` (one sha256 per file) is committed, and `--check` requires the in-memory corpus to match
it. With MPFR the only reference (no host libm), the digests are the same on every host.

This is jantu's generator (port plan §1.1), with sharira's tiers and method set. Modules so far (M0 part 2a):
`constants` (every scalar const of the spec's library code: an f32 const in both tiers, an f64 const, an f64 island,
once at binary64, an integer once; class A) and `math` (each Rust float method the library calls, directly or through
glam, over sharira's ranges, in both tiers: classes A, B and C). Before writing, `--write` and `--check` also prove D9:
no float literal of the spec double-rounds through binary64.
"""
import hashlib
import math
import pathlib
import re
import struct
import sys
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import glam as gl  # noqa: E402
import golden as g  # noqa: E402
import mpfr_ref  # noqa: E402
import rustsrc as rs  # noqa: E402
import ry_energy as ry  # noqa: E402

ROOT = HERE.parents[1]
MPFR = mpfr_ref.VERSION
REGENERATE = "python3 -I -B scripts/oracle/gen.py --write ."
DIGESTS = HERE / "digests.txt"
NAN = math.nan
INF = math.inf
TWO63 = 9223372036854775808.0
TWO64 = 18446744073709551616.0
I64_MAX = 9223372036854775807
F32_MAX = 3.4028234663852886e38
F32_TINY = 1.1754943508222875e-38      # 2^-126
F32_SUB = 1.401298464324817e-45        # 2^-149
U32_MAX = 4294967295

f32 = mpfr_ref.f32
i = g.i


def bits(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def from_bits(b):
    return struct.unpack("<d", struct.pack("<Q", b))[0]


def bits32(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def from_bits32(b):
    return struct.unpack("<f", struct.pack("<I", b))[0]


class Tier:
    """One precision: its token, its rounding, its name prefix and its correctly rounded primitives."""

    def __init__(self, width):
        self.width = width
        self.ty = f"f{width}"
        self.tok = g.g if width == 32 else g.f
        self.rnd = f32 if width == 32 else (lambda x: x)
        self.prefix = "SHAR_" if width == 32 else "SHAR64_"
        self.const_fn = "const" if width == 32 else "const64"
        self.exp = mpfr_ref.expf if width == 32 else mpfr_ref.exp
        self.log = mpfr_ref.logf if width == 32 else mpfr_ref.log
        self.sin = mpfr_ref.sinf if width == 32 else mpfr_ref.sin
        self.cos = mpfr_ref.cosf if width == 32 else mpfr_ref.cos
        self.acos = mpfr_ref.acosf if width == 32 else mpfr_ref.acos
        self.atan2 = mpfr_ref.atan2f if width == 32 else mpfr_ref.atan2
        if width == 32:
            self.max, self.tiny, self.sub = F32_MAX, F32_TINY, F32_SUB
            self.flip = lambda x: from_bits32(bits32(x) ^ 0x80000000)
            self.clear = lambda x: from_bits32(bits32(x) & 0x7FFFFFFF)
            self.qnan_neg = from_bits32(0xFFC00000)
            self.snan = from_bits32(0x7F800001)
        else:
            self.max, self.tiny, self.sub = sys.float_info.max, sys.float_info.min, 5e-324
            self.flip = lambda x: from_bits(bits(x) ^ 0x8000000000000000)
            self.clear = lambda x: from_bits(bits(x) & 0x7FFFFFFFFFFFFFFF)
            self.qnan_neg = from_bits(0xFFF8000000000000)
            self.snan = from_bits(0x7FF0000000000001)

    def next_up(self, x):
        if self.width == 64:
            return math.nextafter(x, INF)
        if x != x or x == INF:
            return x
        if x == 0:
            return F32_SUB
        b = bits32(x)
        return from_bits32(b + 1 if x > 0 else b - 1)

    def next_down(self, x):
        return -self.next_up(-x)

    def specials(self):
        return [0.0, -0.0, 1.0, -1.0, 0.5, -0.5, 2.0, self.tiny, -self.tiny, self.sub, -self.sub, self.max,
                -self.max, INF, -INF, NAN, self.qnan_neg, self.snan]


T32 = Tier(32)
T64 = Tier(64)
TIERS = (T32, T64)


# ── Rust 1.100's semantics, as port-parity.md §0 records them (port plan §5 step 4) ──

def rmin(a, b):
    """`a.min(b)`: a NaN b gives a; otherwise the smaller, b when they compare equal (±0)."""
    if b != b:
        return a
    return a if a < b else b


def rmax(a, b):
    """`a.max(b)`: a NaN b gives a; otherwise the larger, b when they compare equal (±0)."""
    if b != b:
        return a
    return a if a > b else b


def rclamp(x, lo, hi):
    """`x.clamp(lo, hi)` (lo <= hi): NaN stays NaN, a zero keeps its sign."""
    if x < lo:
        x = lo
    if x > hi:
        x = hi
    return x


def rceil(x):
    """IEEE ceil, −0 kept: ceil(−0.5) is −0."""
    if x != x or math.isinf(x) or x == 0:
        return x
    c = float(math.ceil(x))
    return math.copysign(0.0, -1.0) if c == 0 and x < 0 else c


def rfloor(x):
    """IEEE floor, −0 kept: floor(−0.0) is −0, floor(0.5) is +0."""
    if x != x or math.isinf(x) or x == 0:
        return x
    return float(math.floor(x))


def as_u16(x):
    """Rust's saturating `x as u16`: NaN and x <= −1 give 0, truncation inside, 65535 at and past u16::MAX."""
    if x != x or x < 0.0:
        return 0
    if x >= 65535.0:
        return 65535
    return int(x)


def fmod(x, y):
    """C fmod, exact (Python's math.fmod is IEEE's), with Annex F's specials: Rust's `x % y` on floats."""
    if x != x or y != y or math.isinf(x) or y == 0:
        return NAN
    if math.isinf(y):
        return x
    return math.fmod(x, y)


def rem_euclid(t, x, y):
    """Rust 1.100's `x.rem_euclid(y)` (core::f32/f64::math::rem_euclid): r = x % y; r < 0 gives r + |y|, rounded once
    in the tier's format."""
    r = fmod(x, y)
    if r < 0.0:
        return t.rnd(r + abs(y))
    return r


def powi(t, x, n):
    """`x.powi(n)` in compiler-rt's `__powisf2` / `__powidf2` order (LLVM's constant expansion agrees for n = 2, 3, 4):
    r = 1, then per bit of n from the lowest, r *= a when set, then a *= a; 1/r for a negative n. Each product rounds
    in the tier's format."""
    b, a, r = n, x, 1.0
    while True:
        if b & 1:
            r = t.rnd(r * a)
        b = int(b / 2)
        if b == 0:
            break
        a = t.rnd(a * a)
    return t.rnd(1.0 / r) if n < 0 else r


# Rust 1.100's folded constants (core/src/num/f32.rs and f64.rs, read as text; port-parity.md §0).
RADS_PER_DEG = {32: from_bits32(0x3C8EFA35), 64: from_bits(0x3F91DF46A2529D39)}
PIS_IN_180 = {32: from_bits32(0x42652EE1), 64: from_bits(0x404CA5DC1A63C1F8)}


# ── the grids' generator (rasayan's xorshift64*) ──

LOG2_10 = 3.321928094887362


class Rng:
    def __init__(self, seed):
        self.s = max(seed, 1)

    def next(self):
        x = self.s
        x ^= x >> 12
        x ^= (x << 25) & 0xFFFFFFFFFFFFFFFF
        x ^= x >> 27
        self.s = x
        return (x * 0x2545F4914F6CDD1D) & 0xFFFFFFFFFFFFFFFF

    def unit(self):
        """Uniform in [0, 1): the top 53 bits as a fraction."""
        return float(self.next() >> 11) * (1.0 / 9007199254740992.0)

    def int(self, lo, hi):
        return lo + self.next() % (hi - lo + 1)

    def uniform(self, lo, hi):
        return lo + (hi - lo) * self.unit()

    def log_uniform(self, lo10, hi10):
        """Roughly 10^u, u uniform in [lo10, hi10): a binary exponent drawn uniformly over the binades, times a
        uniform mantissa in [1, 2); no transcendental."""
        lo = math.floor(lo10 * LOG2_10)
        hi = math.floor(hi10 * LOG2_10) - 1
        k = self.int(max(lo, -1074), min(hi, 1023))
        return (1.0 + self.unit()) * math.ldexp(1.0, k)


# ── constants ──

def upper_snake(name):
    """`FatigueState` → `FATIGUE_STATE`; `DEFAULT_FATIGUE_RATE` stays."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).upper()


def cyr_base(it):
    """`fatigue::FatigueState::DEFAULT_FATIGUE_RATE` → `FATIGUE_FATIGUE_STATE_DEFAULT_FATIGUE_RATE`; the module is its
    Cyrius module (`integration::soorat::…` → `SOORAT_…`)."""
    parts = it["path"].split("#")[0].split("::")
    if "#" in it["path"]:
        raise SystemExit(f"gen: {it['path']}: a repeated path needs a naming rule")
    if parts[0] == "integration":
        parts = parts[1:]
    return "_".join(upper_snake(p) for p in parts[:-1]) + "_" + parts[-1]


def doc_of(module, it):
    """The item's Rust doc comment (its first paragraph), or its trailing `//` comment, as text lines."""
    lines = rs.rust_text(module).split("\n")
    at = it["line"] - 1
    docs, k = [], at
    while k > 0:
        k -= 1
        s = lines[k].strip()
        if s.startswith("#["):
            continue
        if s.startswith("///"):
            rest = s[3:]
            docs.append((rest[1:] if rest.startswith(" ") else rest).rstrip())
        else:
            break
    docs = docs[::-1]
    if "" in docs:
        docs = docs[: docs.index("")]
    if not docs:
        m = re.search(r";\s*//\s*(.*)$", lines[at])
        if m:
            docs = [m.group(1)]
    return docs


def scalar_items():
    """[(item, {32: value, 64: value}, doc lines)] of every scalar const of the spec's library code; the coverage of all
    const / static items is proved here (each is a row)."""
    items = rs.all_items()
    vals = {t: rs.const_values(t) for t in (32, 64)}
    out = []
    for it in items:
        v = {t: vals[t][it["path"]] for t in (32, 64)}
        if isinstance(v[32], tuple):
            raise SystemExit(f"gen: {it['path']}: a tuple const needs a rule")
        out.append((it, v, doc_of(it["path"].split("::")[0], it)))
    if len(out) != len(items):
        raise SystemExit("gen: constants coverage does not add up")
    bases = [cyr_base(it) for it, _, _ in out]
    if len(set(bases)) != len(bases):
        raise SystemExit("gen: two constants map to one Cyrius name")
    return out


# Rust core's float constants that glam's code (D15) and sharira's call, which differ by precision, so each tier reads
# its own: `f32::EPSILON` in glam's `slerp` threshold and `to_euler` test, `consts::PI` in `acos_approx` and ik.rs's
# half turn, `FRAC_PI_2` and `FRAC_PI_4` in the spec's tests. Each value is the nearest binary32 or binary64 of core's own
# decimal text (Rust 1.100.0's library/core/src/num/f32.rs and f64.rs, read as text: port-parity.md §0), as rustc
# rounds a literal (rustsrc.decimal_to). `SHAR_CORE_<NAME>` is the f32 tier's, `SHAR64_CORE_<NAME>` the f64 tier's,
# so scripts/gen_f64.py's constant rule turns one into the other.
CORE_CONSTS = [
    ("EPSILON", "The difference between 1.0 and the next larger representable number (`f32::EPSILON`, `f64::EPSILON`).",
     {32: "1.19209290e-07", 64: "2.2204460492503131e-16"}),
    ("PI", "Archimedes' constant (π) (`consts::PI`).",
     {32: "3.14159265358979323846264338327950288", 64: "3.14159265358979323846264338327950288"}),
    ("FRAC_PI_2", "π/2 (`consts::FRAC_PI_2`).",
     {32: "1.57079632679489661923132169163975144", 64: "1.57079632679489661923132169163975144"}),
    ("FRAC_PI_4", "π/4 (`consts::FRAC_PI_4`).",
     {32: "0.785398163397448309615660845819875721", 64: "0.785398163397448309615660845819875721"}),
]


def core_items():
    """[(item, {32: value, 64: value}, doc lines)] of CORE_CONSTS, in scalar_items' shape (`core::<NAME>`, an f32 const
    with a value per tier)."""
    out = []
    for name, doc, texts in CORE_CONSTS:
        vals = {w: rs.decimal_to(texts[w], w) for w in (32, 64)}
        out.append(({"path": f"core::{name}", "pub": True, "ty": "f32"}, vals, [doc]))
    eps = dict((w, v) for w, v in out[0][1].items())
    if eps[32] != 2.0 ** -23 or eps[64] != 2.0 ** -52:
        raise SystemExit("gen: core EPSILON is not 2^-23 / 2^-52")
    return out


def constants():
    """Every scalar const and static of the spec's library code, class A: an f32 const once per tier (`const` with a
    binary32 output, `const64` with a binary64 one), an f64 const (an f64 island) once at binary64 (`const64`), an
    integer const once (`const`)."""
    m = g.Module("constants")
    for it, vals, _ in scalar_items() + core_items():
        vis = f"{'pub' if it['pub'] else 'private'} {it['ty']}"
        if it["ty"] == "f32":
            for t in TIERS:
                m.row(t.const_fn, "A", [g.s(it["path"])], [t.tok(vals[t.width])], f"{vis}, {t.ty} tier")
        elif it["ty"] == "f64":
            m.row("const64", "A", [g.s(it["path"])], [g.f(vals[64])], f"{vis}, both tiers (an f64 island)")
        else:
            m.row("const", "A", [g.s(it["path"])], [i(vals[32])], vis)
    return m


def f32_literal(v):
    """A decimal whose Cyrius f32 initialization (the binary64 of the text, rounded to binary32) is exactly v (D9)."""
    for prec in range(1, 10):
        text = f"{v:.{prec - 1}e}"
        if bits32(f32(float(text))) == bits32(v):
            return rs.positional_literal(float(text)) if float(text) != 0 else ("-0.0" if bits32(v) >> 31 else "0.0")
    raise SystemExit(f"gen: no f32 literal for {v!r} (needs a bit pattern, D9)")


def constants_data():
    """src/constants.cyr: every scalar const (D4 names; D9 values)."""
    out = ["# sharira — constants", "#",
           "# GENERATED by scripts/oracle/gen.py from sharira 1.2.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# Every scalar const of the spec's library code. An f32 const has one value per precision tier (D1, D9): the",
           "# f32 tier's `SHAR_<MODULE>_<SCOPE>_<NAME>` is the nearest binary32 of its decimal text (a typed f32 global,",
           "# not a `const`: ADR 002 row 1), and the f64 tier's `SHAR64_…` the nearest binary64 of the same text.",
           "# An f64 const belongs to an f64 island (the bridges) and is `SHAR64_…` alone, which both tiers read. An",
           "# integer const is precision-free: one `const SHAR_…`. Each float is written as the shortest decimal that",
           "# initializes it exactly (Cyrius has no exponent literals). tests/golden/constants.tsv pins every bit, and",
           "# tests/parity_const.cyr replays it. Each comment is the first paragraph of the Rust doc comment.", ""]
    for it, vals, doc in scalar_items():
        base = cyr_base(it)
        out += [f"# {d}" if d else "#" for d in doc]
        out.append(f"# Rust: sharira::{it['path']} ({'pub ' if it['pub'] else ''}{it['ty']})")
        if it["ty"] == "f32":
            out.append(f"var SHAR_{base}: f32 = {f32_literal(vals[32])};")
            out.append(f"var SHAR64_{base}: f64 = {rs.positional_literal(vals[64])};")
        elif it["ty"] == "f64":
            out.append(f"var SHAR64_{base}: f64 = {rs.positional_literal(vals[64])};")
        else:
            out.append(f"const SHAR_{base} = {vals[32]};")
        out.append("")
    out += ["# Rust core's float constants that glam's code and the spec call, one per tier: the nearest binary32 and",
            "# binary64 of core's own decimal text (gen.py's CORE_CONSTS).", ""]
    for it, vals, doc in core_items():
        name = it["path"].split("::")[1]
        out += [f"# {d}" for d in doc]
        out.append(f"# Rust: core::f32::{name} and core::f64::{name}" if name == "EPSILON"
                   else f"# Rust: core::f32::consts::{name} and core::f64::consts::{name}")
        out.append(f"var SHAR_{cyr_base(it)}: f32 = {f32_literal(vals[32])};")
        out.append(f"var SHAR64_{cyr_base(it)}: f64 = {rs.positional_literal(vals[64])};")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


# ── each module's preset literals (src/<module>_data.cyr; port plan §5 step 6) ──

# (module, type, constructor) whose struct literal becomes data, as the module is reached.
MODULE_DATA = {
    "joint": [("Joint", "human_knee"), ("Joint", "human_shoulder")],
    "allometry": [("AllometricParams", "mammalian"), ("AllometricParams", "avian")],
    "morphology": [("BoneScale", "identity"), ("Morphology", "identity"), ("Morphology", "average"),
                   ("Morphology", "heavy"), ("Morphology", "lean"), ("Morphology", "tall"), ("Morphology", "compact")],
    "muscle": [("Muscle", "new")],
    "fatigue": [("FatigueState", "with_rates")],
    "bioenergetics": [("MetabolicCoupling", "default")],
    "gait": [("Gait", "human_walk"), ("Gait", "human_run"), ("Gait", "quadruped_walk"), ("Gait", "quadruped_trot"),
             ("Gait", "quadruped_canter"), ("Gait", "quadruped_gallop")],
}
# (module, type, constructor) built as `Self::new(vec![(speed, gait), …], duration)` from literals (fn_preset_data).
MODULE_FN_DATA = {
    "gait": [("GaitController", "bipedal_default"), ("GaitController", "quadrupedal_default")],
}
# Types whose field names a module's data file carries as a NUL-separated byte array (rasayan's name_blob), for a list
# too long for one source line (lint's 120 columns): src/json.cyr's and src/debug.cyr's struct helpers take it.
MODULE_FIELDS = {
    "allometry": ["AllometricParams"],
    "muscle": ["Muscle"],
    "fatigue": ["FatigueState"],
    "bioenergetics": ["MetabolicCoupling"],
    "gait": ["GaitCycle", "Gait", "GaitController", "FootPlacement"],
}
# Field names of another crate's type a module's codecs write (MetabolicCoupling's `energy`, rasayan's BioenergyState):
# the model's transcription (ry_energy.FIELDS), checked against the dependency's declaration in lib/ (`struct
# RyBioenergyState`), which keeps Rust's field names.
EXTERNAL_FIELDS = {
    "bioenergetics": [("BioenergyState", "lib/rasayan.cyr", "RyBioenergyState", ry.FIELDS)],
}
FLOAT_LIT = re.compile(r"-?\d[\d_]*\.\d[\d_]*")


def ctor_literal(src, ty, ctor):
    """The `Self { … }` literal `<ty>::<ctor>` returns, as (field, value text) pairs in source order; `default` is the
    one `impl Default for <ty>` returns."""
    imp = rs.block(src, rf"impl Default for {ty} \{{" if ctor == "default" else rf"impl {ty} \{{")
    return rs.struct_fields(rs.block(rs.fn_body(imp, ctor)[1:], r"Self \{"))


def ctor_params(src, ty, ctor):
    """The parameter names of `<ty>::<ctor>`, in order (`hinge(min_deg, max_deg)` → [min_deg, max_deg])."""
    imp = rs.block(src, rf"impl {ty} \{{")
    m = re.search(rf"\bfn {ctor}\s*\(([^)]*)\)", imp)
    if not m:
        raise SystemExit(f"gen: no fn {ty}::{ctor}")
    return [a.split(":")[0].strip() for a in m.group(1).split(",") if a.strip() and a.strip() != "self"]


def split_args(text):
    """A call's arguments, split at the top-level commas."""
    out, depth, cur = [], 0, ""
    for c in text + ",":
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            if cur.strip():
                out.append(cur.strip())
            cur = ""
        else:
            cur += c
    return out


def enum_index(src, ty, variant):
    """A variant's index in `pub enum <ty>`'s declaration (the shared `SHAR_*` member's value)."""
    body = rs.block(src, rf"pub enum {ty}\b[^{{]*\{{")
    names = re.findall(r"^\s*(\w+)\s*,", body[1:-1], re.M)
    return names.index(variant)


def flatten_value(src, path, v):
    """The data leaves of one field's value text, as (path, kind, value): a float literal ("f", its text); a
    `"text".into()` ("s", the text); an enum variant ("e", its index); `Some(x)` as x; a constructor call
    `T::c(a, b)` as each literal argument under its parameter's name; a struct literal `T { f: v, … }` as each field.
    A field set from a parameter (`parent_bone: parent`, `name.into()`, `rest_length * 0.5`: the code computes it) gives
    nothing, and so do `Vec::new()` and glam's constants (`Vec3::ZERO`). An arithmetic expression of float literals
    (`1.15 * 1.15 * 1.15`) is ("x", its text)."""
    v = " ".join(v.split())
    if FLOAT_LIT.fullmatch(v):
        return [(path, "f", v.replace("_", ""))]
    if v == "Vec::new()" or re.fullmatch(r"[a-z_]\w*\.into\(\)", v) or re.fullmatch(r"(Vec2|Vec3|Vec4|Quat)::[A-Z_]+", v):
        return []
    # Another crate's constructor (`energy::BioenergyState::default()`, rasayan's): its data is that crate's.
    if re.fullmatch(r"[a-z_]\w*::[A-Z]\w*::\w+\(\)", v):
        return []
    if re.fullmatch(r"[a-z_]\w*(?: [*/+-] [-\d._]+)+", v):
        return []
    if re.fullmatch(r"[-\d._ ]+(?:[*/+-] [-\d._ ]+)+", v) and FLOAT_LIT.search(v):
        return [(path, "x", v)]
    m = re.fullmatch(r'"([^"\\]*)"\.into\(\)', v)
    if m:
        return [(path, "s", m.group(1))]
    m = re.fullmatch(r"Some\((.*)\)", v)
    if m:
        return flatten_value(src, path, m.group(1))
    # `vec![0.0, 0.5]` of float literals: one array per tier ("v", the literals' texts).
    m = re.fullmatch(r"vec!\[(.*)\]", v)
    if m:
        items = split_args(m.group(1))
        if not items or not all(FLOAT_LIT.fullmatch(x) for x in items):
            raise SystemExit(f"gen: no data form for `{v}` (a vec! of float literals only)")
        return [(path, "v", [x.replace("_", "") for x in items])]
    # A tuple `(0.5, 2.0)`: each element under its index (`SPEED_RANGE_0`, `SPEED_RANGE_1`).
    m = re.fullmatch(r"\((.*)\)", v)
    if m and len(split_args(m.group(1))) >= 2:
        out = []
        for k, a in enumerate(split_args(m.group(1))):
            out += flatten_value(src, path + [str(k)], a)
        return out
    m = re.fullmatch(r"([A-Z]\w*)::([A-Z]\w*)", v)
    if m:
        return [(path, "e", enum_index(src, m.group(1), m.group(2)))]
    m = re.fullmatch(r"([A-Z]\w*)::(\w+)\((.*)\)", v)
    if m:
        params = ctor_params(src, m.group(1), m.group(2))
        args = split_args(m.group(3))
        if len(params) != len(args):
            raise SystemExit(f"gen: {v}: {len(args)} arguments for {params}")
        out = []
        for name, a in zip(params, args):
            out += flatten_value(src, path + [name], a)
        return out
    m = re.fullmatch(r"([A-Z]\w*) \{(.*)\}", v)
    if m:
        out = []
        for f, fv in rs.struct_fields("{" + m.group(2) + "}"):
            out += flatten_value(src, path + [f], fv)
        return out
    if re.fullmatch(r"[a-z_]\w*", v):
        return []
    raise SystemExit(f"gen: no data form for `{v}`")


def field_types(src, ty):
    """{field: declared type text} of `pub struct <ty>`."""
    body = rs.block(src, rf"pub struct {ty}\b[^{{;]*\{{")
    return dict(re.findall(r"^\s*(?:pub(?:\(crate\))? )?(\w+):\s*([^,\n]+),", body[1:-1], re.M))


def preset_data(module, ty, ctor):
    """[(NAME_BASE, kind, value)] of `<ty>::<ctor>`'s literal data: `JOINT_HUMAN_KNEE_LIMITS_MIN_DEG`, …; a float a
    field declared `f64` holds (an f64 island's) has kind "d"."""
    src = rs.module_src(module)
    types = field_types(src, ty)
    out = []
    for f, v in ctor_literal(src, ty, ctor):
        for path, kind, val in flatten_value(src, [f], v):
            if kind == "f" and types.get(f, "").strip() == "f64":
                kind = "d"
            out.append(("_".join([upper_snake(ty), ctor.upper()] + [x.upper() for x in path]), kind, val))
    return out


def fn_preset_data(module, ty, ctor):
    """[(NAME_BASE, kind, value)] of a constructor that returns `Self::new(vec![(speed, gait), …], duration)`
    (`GaitController::bipedal_default`): each local `let x = T { … };` literal under its name, as preset_data flattens
    one; the vec's first elements as one array, `MAX_SPEEDS`; the last argument, `TRANSITION_DURATION`. The vec's second
    elements (a local, or a preset's call) are code: the constructor names them in the same order."""
    src = rs.module_src(module)
    body = rs.fn_body(rs.block(src, rf"impl {ty} \{{"), ctor)
    base = [upper_snake(ty), ctor.upper()]
    out = []
    for m in re.finditer(r"let (\w+) = ([A-Z]\w*) \{", body):
        lit = m.group(2) + " " + rs.block(body[m.start():], rf"{m.group(2)} \{{")
        for path, kind, val in flatten_value(src, [m.group(1)], lit):
            out.append(("_".join(base + [x.upper() for x in path]), kind, val))
    args = split_args(rs.block(body, r"Self::new\(")[1:-1])
    pairs = [split_args(x.strip()[1:-1]) for x in
             split_args(re.fullmatch(r"vec!\[(.*)\]", " ".join(args[0].split())).group(1))]
    if not all(len(x) == 2 and FLOAT_LIT.fullmatch(x[0]) for x in pairs) or not FLOAT_LIT.fullmatch(args[1]):
        raise SystemExit(f"gen: {ty}::{ctor}: no `Self::new(vec![(speed, gait), …], duration)` of literals")
    out.append(("_".join(base + ["MAX_SPEEDS"]), "v", [x[0].replace("_", "") for x in pairs]))
    out.append(("_".join(base + ["TRANSITION_DURATION"]), "f", args[1].replace("_", "")))
    return out


def module_data(module):
    """src/<module>_data.cyr: each listed constructor's literal data, both tiers (D4 names, D9 values)."""
    out = [f"# sharira — {module}.rs's preset literals", "#",
           "# GENERATED by scripts/oracle/gen.py from sharira 1.2.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# Each literal a preset constructor writes, named by its field's path (a nested constructor's argument by its",
           "# parameter's name). A float: the f32 tier's `SHAR_<TYPE>_<CTOR>_<PATH>` is the nearest binary32 of the",
           "# literal's text (a typed f32 global), the f64 tier's `SHAR64_…` the nearest binary64 of the same text, and",
           "# scripts/gen_f64.py renames the first to the second. An enum variant: its member's value, one `const SHAR_…`.",
           "# A String: its text and length, `_SHAR_…` and `_SHAR_…_LEN`, borrowed by the record the preset writes. A",
           "# float in a field Rust declares f64 (an f64 island's): only `SHAR64_…`, the nearest binary64, which both",
           "# tiers read under that name. A float the source writes as an expression of literals: its value at each",
           "# width, every literal and operation rounded there (rustsrc.eval_const).", ""]
    fields = [(ty, rs.struct_names(rs.module_src(module), ty), "") for ty in MODULE_FIELDS.get(module, [])]
    for ty, lib, decl, names in EXTERNAL_FIELDS.get(module, []):
        body = re.search(rf"^struct {decl} \{{(.*?)^\}}", (ROOT / lib).read_text(), re.M | re.S)
        declared = re.findall(r"^\s*(\w+)\s*:", body.group(1), re.M) if body else None
        if declared != names:
            raise SystemExit(f"gen: {lib}'s struct {decl} declares {declared}, not {names}")
        fields.append((ty, names, f"# The names {lib}'s struct {decl} declares, which are Rust's."))
    for ty, names, note in fields:
        out.append(f"# {ty}'s {len(names)} field names, NUL-separated, in declaration order (serde's and Debug's).")
        if note:
            out.append(note)
        out.append(f"var _SHAR_{upper_snake(ty)}_FIELDS: u8[{sum(len(n) + 1 for n in names)}] = {{")
        for n in names:
            codes = [str(c) for c in n.encode()] + ["0"]
            for k in range(0, len(codes), 16):
                label = f"  # {n}" if k == 0 else ""
                out.append(f"    {', '.join(codes[k:k + 16])},{label}")
        out.append("};")
        out.append(f"const _SHAR_{upper_snake(ty)}_NFIELDS = {len(names)};")
        out.append("")
    said_vec = False
    ctors = [(ty, ctor, preset_data(module, ty, ctor)) for ty, ctor in MODULE_DATA[module]]
    ctors += [(ty, ctor, fn_preset_data(module, ty, ctor)) for ty, ctor in MODULE_FN_DATA.get(module, [])]
    for ty, ctor, items in ctors:
        out.append(f"# Rust: sharira::{module}::{ty}::{ctor}()")
        for base, kind, val in items:
            if kind == "f":
                out.append(f"var SHAR_{base}: f32 = {f32_literal(f32(rs.decimal_to(val, 32)))};")
                out.append(f"var SHAR64_{base}: f64 = {rs.positional_literal(rs.decimal_to(val, 64))};")
            elif kind == "d":
                out.append(f"var SHAR64_{base}: f64 = {rs.positional_literal(rs.decimal_to(val, 64))};")
            elif kind == "x":
                v32 = rs.eval_const(val, lambda name: None, 32)
                v64 = rs.eval_const(val, lambda name: None, 64)
                out.append(f"# {val}, each operation rounded at the tier's width")
                out.append(f"var SHAR_{base}: f32 = {f32_literal(v32)};")
                out.append(f"var SHAR64_{base}: f64 = {rs.positional_literal(v64)};")
            elif kind == "e":
                out.append(f"const SHAR_{base} = {val};")
            elif kind == "v":
                if not said_vec:
                    out.append("# A vec! of float literals: one array per tier, each element as a float above, and its length.")
                    said_vec = True
                v32 = ", ".join(f32_literal(f32(rs.decimal_to(x, 32))) for x in val)
                v64 = ", ".join(rs.positional_literal(rs.decimal_to(x, 64)) for x in val)
                out.append(f"var SHAR_{base}: f32[{len(val)}] = {{ {v32} }};")
                out.append(f"var SHAR64_{base}: f64[{len(val)}] = {{ {v64} }};")
                out.append(f"const _SHAR_{base}_LEN = {len(val)};")
            else:
                out.append(f'var _SHAR_{base} = "{val}";')
                out.append(f"const _SHAR_{base}_LEN = {len(val.encode())};")
        out.append("")
    if module == "muscle":
        # P(-1) part 4: the passive curve's normalizer, which the port had computed on every call.
        d32 = f32(f32(mpfr_ref.expf(4.0)) - 1.0)
        d64 = mpfr_ref.exp(4.0) - 1.0
        out += ["# Derived: `Muscle::passive_force_length`'s normalizer e^4 − 1, at each tier's width: the correctly rounded",
                "# exp of 4, then the subtraction rounded, as the port computed it on every call before (P(-1) part 4).",
                f"var SHAR_MUSCLE_PASSIVE_DENOM: f32 = {f32_literal(d32)};",
                f"var SHAR64_MUSCLE_PASSIVE_DENOM: f64 = {rs.positional_literal(d64)};", ""]
    return "\n".join(out).rstrip() + "\n"


def parity_const():
    """tests/parity_const.cyr: the `const` / `const64` rows' dispatcher, one comparison per constant."""
    out = ["# parity_const.cyr — the `const` and `const64` rows of tests/golden/constants.tsv, answered from",
           "# src/constants.cyr.", "#", "# GENERATED by scripts/oracle/gen.py. Do not edit. Regenerate: " + REGENERATE, "",
           "# 1 when the row named a constant and its outputs were filled, -1 for an unusable row, 0 for an unknown name.",
           "# tier is 32 (`const`: the f32 tier's float, or an integer) or 64 (`const64`: the f64 tier's float, or an",
           "# f64 island's).",
           "fn _par_const(tier): i64 {",
           "    if (_par_in_n != 1 || load64(_par_in_k) != 115) { return 0 - 1; }",
           "    var np = load64(_par_in_v);",
           "    var nl = load64(_par_in_l);"]
    for it, vals, _ in scalar_items() + core_items():
        p = it["path"]
        base = cyr_base(it)
        if it["ty"] == "f32":
            out.append(f"    if (tier == 32 && _par_eq(np, nl, \"{p}\") == 1) {{")
            out.append(f"        var c32: f32 = SHAR_{base};")
            out.append("        _par_got_g(load32(&c32));")
            out.append("        return 1;")
            out.append("    }")
        if it["ty"] in ("f32", "f64"):
            out.append(f"    if (tier == 64 && _par_eq(np, nl, \"{p}\") == 1) {{")
            out.append(f"        var c64: f64 = SHAR64_{base};")
            out.append("        _par_got_f(c64);")
            out.append("        return 1;")
            out.append("    }")
        else:
            out.append(f"    if (tier == 32 && _par_eq(np, nl, \"{p}\") == 1) {{")
            out.append(f"        _par_got_i(SHAR_{base});")
            out.append("        return 1;")
            out.append("    }")
    out += ["    return 0;", "}"]
    for line in out:
        if len(line) > 120:
            raise SystemExit(f"gen: parity_const.cyr line over 120 columns: {line}")
    return "\n".join(out) + "\n"


# ── math ──

def clamp_bounds():
    """The distinct literal (lo, hi) pairs of the spec's `.clamp(lo, hi)` calls, each with lo <= hi (Rust panics
    otherwise, so a row there could not be meant)."""
    pairs = set()
    for mod in rs.modules():
        for m in re.finditer(r"\.clamp\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)", rs.module_src(mod)):
            pairs.add((m.group(1), m.group(2)))
    out = []
    for lo, hi in sorted(pairs):
        a, b = rs.decimal_to(lo, 32), rs.decimal_to(hi, 32)
        if not a <= b:
            raise SystemExit(f"gen: clamp({lo}, {hi}) has lo > hi")
        out.append((lo, hi))
    return out


MIDPOINTS32 = HERE / "midpoints32.tsv"
MID_FNS = ("exp", "ln", "sin", "cos", "acos")


def midpoints32():
    """Probe P3's list (scripts/oracle/midpoints32.tsv): [(fn, binary32 argument)] for exp, ln, sin, cos and acos, every
    finite argument whose correctly rounded binary64 value is exactly a binary32 midpoint, the only arguments where
    crf32's narrowing takes its accurate tie-break (ADR 003). Each listed binary64 is checked against MPFR and checked
    to be a midpoint, and each function's row count against its `count` line, so a stale or mistyped list stops gen."""
    ref = {"exp": mpfr_ref.exp, "ln": mpfr_ref.log, "sin": mpfr_ref.sin, "cos": mpfr_ref.cos, "acos": mpfr_ref.acos}
    out, counts = [], {}
    for line in MIDPOINTS32.read_text(encoding="utf-8").split("\n"):
        if not line.strip() or line.startswith("#"):
            continue
        f = line.split("\t")
        if f[0] == "count":
            counts[f[1]] = int(f[2])
            continue
        name, xb, yb = f[0], int(f[1], 16), int(f[2], 16)
        x, y = from_bits32(xb), from_bits(yb)
        if name not in ref or ref[name](x) != y or bits(ref[name](x)) != yb:
            raise SystemExit(f"gen: midpoints32.tsv: {name}({f[1]}) is not {f[2]} at binary64")
        near = f32(y)  # a midpoint rounds to one of its two binary32 neighbours; the other is one step toward y
        other = T32.next_up(near) if near < y else T32.next_down(near)
        if near == y or Fraction(near) + Fraction(other) != 2 * Fraction(y):
            raise SystemExit(f"gen: midpoints32.tsv: {name}({f[1]}) = {f[2]} is not a binary32 midpoint")
        out.append((name, x))
    for name in MID_FNS:
        n = sum(1 for k, _ in out if k == name)
        if counts.get(name) != n:
            raise SystemExit(f"gen: midpoints32.tsv: {n} {name} rows, count line {counts.get(name)}")
    return out


def math_rows():
    """Each Rust float method sharira's library calls, directly or inside glam (port plan §8.1), in both tiers, over
    special values, sharira's ranges and seeded draws. Classes: A for the exact ones, B for one correctly rounded
    operation (sqrt, powi's products, the degree conversions), C for the correctly rounded transcendentals. `powf` and
    the precision crossings run once each: the f64 islands' pow is binary64 in both tiers, allometry's one f32 powf is
    binary32 (the f64 tier's twin is the f64 pow), and `as f64` / `as f32` cross from one format to the other."""
    m = g.Module("math")
    bounds = clamp_bounds()
    for t in TIERS:
        rng = Rng(0x73686172 + t.width)  # "shar"
        T, R = t.tok, t.rnd
        fn = lambda name: f"{t.ty}::{name}"  # noqa: E731
        sp = t.specials()

        def draw(lo, hi):
            return R(rng.uniform(lo, hi))

        def draw_log(lo10, hi10):
            return R(rng.log_uniform(lo10, hi10))

        for x in sp:
            m.row(fn("abs"), "A", [T(x)], [T(t.clear(x))])
            m.row(fn("neg"), "A", [T(x)], [T(t.flip(x))], "Rust's -x: the sign bit flips")
            m.row(fn("is_finite"), "A", [T(x)], [g.b(math.isfinite(x))])
            m.row(fn("is_nan"), "A", [T(x)], [g.b(x != x)])

        # min / max: every ordered pair of specials, then lengths, activations and angles.
        for a in sp:
            for b in sp:
                m.row(fn("min"), "A", [T(a), T(b)], [T(rmin(a, b))])
                m.row(fn("max"), "A", [T(a), T(b)], [T(rmax(a, b))])
        for _ in range(300):
            a, b = draw(-1.5, 1.5), draw(-1.5, 1.5)
            m.row(fn("min"), "A", [T(a), T(b)], [T(rmin(a, b))])
            m.row(fn("max"), "A", [T(a), T(b)], [T(rmax(a, b))])

        # clamp: every literal bound pair the spec's `.clamp` calls use, at their edges and over the specials.
        for lo_t, hi_t in bounds:
            lo, hi = rs.decimal_to(lo_t, t.width), rs.decimal_to(hi_t, t.width)
            for x in sp + [lo, hi, t.next_down(lo), t.next_up(lo), t.next_down(hi), t.next_up(hi)]:
                m.row(fn("clamp"), "A", [T(x), T(lo), T(hi)], [T(rclamp(x, lo, hi))], f"clamp({lo_t}, {hi_t})")
        for _ in range(200):
            x = draw(-2.0, 2.0)
            lo_t, hi_t = bounds[rng.int(0, len(bounds) - 1)]
            lo, hi = rs.decimal_to(lo_t, t.width), rs.decimal_to(hi_t, t.width)
            m.row(fn("clamp"), "A", [T(x), T(lo), T(hi)], [T(rclamp(x, lo, hi))], f"clamp({lo_t}, {hi_t})")

        # floor and ceil: gait's circular wrap (`x − floor(x)`) and shortest arc (`d − ceil(d − 0.5)`).
        ints = [0.0, 1.0, 2.0, 3.0, 100.0, 2.0 ** 22, 2.0 ** 23, 2.0 ** 24]
        xs = list(sp)
        for k in ints:
            xs += [R(k), t.next_up(R(k)), t.next_down(R(k)), R(k + 0.5), R(-k), t.next_down(R(-k)), R(-k - 0.5)]
        for x in xs:
            m.row(fn("floor"), "A", [T(x)], [T(rfloor(x))])
            m.row(fn("ceil"), "A", [T(x)], [T(rceil(x))])
        for _ in range(200):
            x = draw(-4.0, 4.0)
            m.row(fn("floor"), "A", [T(x)], [T(rfloor(x))])
            m.row(fn("ceil"), "A", [T(x)], [T(rceil(x))])

        # rem_euclid (A: an exact remainder, then at most one rounded addition, which is exact here too): gait's cycle
        # position (t / duration − offset).rem_euclid(1.0), around whole cycles and their neighbours, and the specials.
        ys = list(sp)
        for k in (1, 2, 3, 10, 1000, 2 ** 20):
            for base in (float(k), -float(k)):
                ys += [R(base), t.next_up(R(base)), t.next_down(R(base)), R(base + 0.25), R(base - 0.75)]
        for x in ys:
            m.row(fn("rem_euclid"), "A", [T(x), T(1.0)], [T(rem_euclid(t, x, 1.0))])
        for x in sp:
            for d in (0.0, -0.0, INF, NAN, -1.0, 0.5):
                m.row(fn("rem_euclid"), "A", [T(x), T(d)], [T(rem_euclid(t, x, d))])
        for _ in range(300):
            x = draw(-50.0, 50.0) if rng.unit() < 0.7 else (1.0 if rng.unit() < 0.5 else -1.0) * draw_log(-6, 7)
            m.row(fn("rem_euclid"), "A", [T(x), T(1.0)], [T(rem_euclid(t, x, 1.0))])

        # `as u16` (A): allometry's spine count `(bone_count as f32 * 0.4).max(1.0) as u16`, and the saturation.
        for x in sp + [R(v) for v in (0.4, 1.0, 1.6, 65534.5, 65535.0, 65536.0, 1e6, -0.9, -1.0, 1e30)]:
            m.row(fn("as_u16"), "A", [T(x)], [i(as_u16(x))])
        for _ in range(100):
            x = R(R(float(rng.int(0, 400))) * R(0.4))
            m.row(fn("as_u16"), "A", [T(x)], [i(as_u16(x))])

        # Integer → float (`n as f32` / `as f64`): bone counts, and the binary32 rounding edges.
        for n in [0, 1, 2, 3, 20, 100, 2 ** 24 - 1, 2 ** 24, 2 ** 24 + 1, 2 ** 24 + 3, 2 ** 31, U32_MAX]:
            m.row(fn("from_int"), "A", [i(n)], [T(R(float(n)))])
        for _ in range(100):
            n = rng.int(0, U32_MAX)
            m.row(fn("from_int"), "A", [i(n)], [T(R(float(n)))])

        # sqrt (B, one correctly rounded operation): vector lengths, the two-bone law of cosines, specials.
        for x in sp + [3.0, 10.0, 1e6]:
            r = math.sqrt(x) if x == x and x >= 0 else (x if x == 0 or x != x else NAN)
            m.row(fn("sqrt"), "B", [T(R(x))], [T(R(r))])
        for _ in range(200):
            x = draw_log(-8, 8) if rng.unit() < 0.7 else draw(0.0, 4.0)
            m.row(fn("sqrt"), "B", [T(x)], [T(R(math.sqrt(x)))])

        # powi (B): muscle's force-length `(r − 1).powi(2)`, morphology's `height.powi(3)`, the bridges' `.powi(2..4)`.
        for x in sp + [R(v) for v in (3.0, 0.1, 1e10, 1e-20, 1.5)]:
            for n in (2, 3, 4):
                m.row(fn("powi"), "B", [T(x), i(n)], [T(powi(t, x, n))])
        for _ in range(300):
            x = draw(-3.0, 3.0) if rng.unit() < 0.6 else draw_log(-4, 4)
            n = (2, 3, 4)[rng.int(0, 2)]
            m.row(fn("powi"), "B", [T(x), i(n)], [T(powi(t, x, n))])

        # to_radians / to_degrees (B: one multiplication by core's folded constant): joint limits in degrees.
        for x in sp + [R(v) for v in (30.0, 45.0, 90.0, 180.0, 360.0, -170.0, 1e30)]:
            m.row(fn("to_radians"), "B", [T(x)], [T(R(x * RADS_PER_DEG[t.width]))])
            m.row(fn("to_degrees"), "B", [T(x)], [T(R(x * PIS_IN_180[t.width]))])
        for _ in range(200):
            x = draw(-360.0, 360.0)
            m.row(fn("to_radians"), "B", [T(x)], [T(R(x * RADS_PER_DEG[t.width]))])
            y = draw(-7.0, 7.0)
            m.row(fn("to_degrees"), "B", [T(y)], [T(R(y * PIS_IN_180[t.width]))])

        # exp (C): the force-length Gaussian exp(−(r − 1)²/0.45), the passive and tendon exponentials exp(k·ε); the
        # subnormal and overflow ends.
        ends = ([-103.97208, -103.98, -87.33655, 88.72283, 88.7229, -1e-7, -1e-10] if t.width == 32 else
                [-745.1332191019411, -745.2, 709.78, 709.8, -1e-17, -6.43e-9, -1e-300])
        for x in sp + [R(v) for v in ends]:
            m.row(fn("exp"), "C", [T(x)], [T(t.exp(x))])
        for _ in range(800):
            x = -draw_log(-8, 2) if rng.unit() < 0.6 else draw(-20.0, 60.0)
            m.row(fn("exp"), "C", [T(x)], [T(t.exp(x))])

        # ln (C): fatigue's endurance time, ln((MF∞ − MF0)/(MF∞ − MF_fail)), ratios around 1 and over decades.
        for x in sp + [R(v) for v in (1.0 + 2.0 ** -20, 1.0 - 2.0 ** -20, 0.1, 10.0, 1e-30, 1e30)]:
            m.row(fn("ln"), "C", [T(x)], [T(t.log(x))])
        for _ in range(500):
            x = draw_log(-6, 6) if rng.unit() < 0.7 else draw(0.5, 2.0)
            m.row(fn("ln"), "C", [T(x)], [T(t.log(x))])

        # sin, cos and sin_cos (C): glam's half angles in from_axis_angle / from_euler (|θ/2| up to π and beyond), the
        # pennation angle's cos, and wide bands.
        for x in sp + [R(math.pi), R(math.pi / 2), R(math.pi / 4), R(2 * math.pi), R(1e6), R(1e22)]:
            m.row(fn("sin"), "C", [T(x)], [T(t.sin(x))])
            m.row(fn("cos"), "C", [T(x)], [T(t.cos(x))])
            m.row(fn("sin_cos"), "C", [T(x)], [T(t.sin(x)), T(t.cos(x))])
        for _ in range(400):
            x = draw(-3.2, 3.2) if rng.unit() < 0.7 else draw(-100.0, 100.0)
            m.row(fn("sin"), "C", [T(x)], [T(t.sin(x))])
            y = draw(0.0, 1.6) if rng.unit() < 0.7 else draw(-100.0, 100.0)
            m.row(fn("cos"), "C", [T(y)], [T(t.cos(y))])
            z = draw(-3.2, 3.2)
            m.row(fn("sin_cos"), "C", [T(z)], [T(t.sin(z)), T(t.cos(z))])

        # acos (C): IK's rotation_between (a clamped dot product) and the joint violation 2·acos(min(|w|, 1)): ±1, the
        # neighbours of ±1 and 0, the tiny band, and [−1, 1].
        for x in sp + [t.next_down(1.0), t.next_up(-1.0), R(2.0 ** -60), R(-(2.0 ** -60)), R(0.5), R(-0.5)]:
            m.row(fn("acos"), "C", [T(x)], [T(t.acos(x))])
        for k in range(1, 24 if t.width == 32 else 53, 2):
            x = R(1.0 - 2.0 ** -k)
            m.row(fn("acos"), "C", [T(x)], [T(t.acos(x))])
        for _ in range(500):
            x = draw(-1.0, 1.0)
            m.row(fn("acos"), "C", [T(x)], [T(t.acos(x))])

        # atan2 (C): glam's Euler extraction atan2(m[j][k], m[k][k]) over rotation-matrix entries in [−1, 1], with
        # signed zeros, axis-aligned and tiny quotients (|y/x| < 2^-59), and the specials.
        pairs = [(a, b) for a in sp[:8] + [INF, -INF, NAN] for b in sp[:8] + [INF, -INF, NAN]]
        pairs += [(R(1e-20), R(0.7)), (R(-1e-20), R(0.7)), (R(1e-20), R(-0.7)), (R(0.7), R(1e-20)),
                  (R(3e-38), R(1.0)), (R(1e-45), R(1.0)), (R(1.0), R(1.0)), (R(-1.0), R(-1.0))]
        for a, b in pairs:
            m.row(fn("atan2"), "C", [T(a), T(b)], [T(t.atan2(a, b))])
        for _ in range(800):
            a, b = draw(-1.0, 1.0), draw(-1.0, 1.0)
            if rng.unit() < 0.15:
                a = R(a * 2.0 ** -rng.int(20, 70))
            m.row(fn("atan2"), "C", [T(a), T(b)], [T(t.atan2(a, b))])

        # The binary32 midpoints (C; probe P3, ADR 003): every argument whose correctly rounded binary64 value is a
        # binary32 midpoint, so each crf32 tie-break is a row on every target. sin and cos arguments also give a sin_cos
        # row (sincosf narrows the same values).
        if t.width == 32:
            for name, x in midpoints32():
                f = {"exp": t.exp, "ln": t.log, "sin": t.sin, "cos": t.cos, "acos": t.acos}[name]
                m.row(fn(name), "C", [T(x)], [T(f(x))], "a binary32 midpoint at binary64 (P3)")
                if name in ("sin", "cos"):
                    m.row(fn("sin_cos"), "C", [T(x)], [T(t.sin(x)), T(t.cos(x))], "a binary32 midpoint (P3)")

    # The f64 islands' powf (C, binary64 in both tiers): allometry's coeff·mass^exp and the bridges' Kleiber,
    # surface-area and bone-strength laws; with C99's specials.
    rng = Rng(0x73686172)
    T = g.f
    exps = [0.0, -0.0, 0.5, 1.0, 0.75, 0.33, 0.425, 0.725, 1.88, -0.25, 2.0, INF, NAN]
    bases = T64.specials()[:8] + [INF, NAN, 3.0, 70.0, 0.02, 175.0]
    for a in bases:
        for b in exps:
            m.row("f64::powf", "C", [T(a), T(b)], [T(mpfr_ref.pow(a, b))])
    for _ in range(800):
        a = rng.log_uniform(-3, 5)
        b = exps[rng.int(2, 10)] if rng.unit() < 0.6 else rng.uniform(-2.0, 2.0)
        m.row("f64::powf", "C", [T(a), T(b)], [T(mpfr_ref.pow(a, b))])

    # f32 powf (C, binary32): allometry's limb offset `mass_f.powf(0.33)` (mass_f = mass_kg as f32), the one binary32
    # powf of 1.2.0's library; masses 1e-3 ... 1e4 kg, the exponent's neighbours, and C99's specials.
    rng = Rng(0x73686172 + 2)
    G = g.g
    e32 = [f32(v) for v in (0.0, -0.0, 0.5, 1.0, 0.33, -0.33, 2.0, 3.0, -1.0, INF, NAN)]
    b32 = T32.specials()[:8] + [INF, NAN, f32(3.0), f32(70.0), f32(0.02), f32(1e-3), f32(1e4)]
    for a in b32:
        for b in e32:
            m.row("f32::powf", "C", [G(a), G(b)], [G(mpfr_ref.powf(a, b))])
    for _ in range(600):
        a = f32(rng.log_uniform(-3, 4))
        b = f32(0.33) if rng.unit() < 0.6 else f32(rng.uniform(-2.0, 2.0))
        m.row("f32::powf", "C", [G(a), G(b)], [G(mpfr_ref.powf(a, b))])

    # The crossings (A): Rust's `x as f64` from f32 (exact) and `x as f32` from f64 (one rounding to nearest even).
    rng = Rng(0x73686172 + 1)
    for x in T32.specials() + [f32(0.1), f32(1.0 / 3.0)]:
        m.row("f32::as_f64", "A", [g.g(x)], [g.f(x)])
    for x in T64.specials() + [0.1, 1.0 / 3.0, F32_MAX, 3.4028235677973366e38, 3.402823669209385e38, 1e-46, 7e-46]:
        m.row("f64::as_f32", "A", [g.f(x)], [g.g(f32(x))])
    for _ in range(300):
        x = (1.0 if rng.unit() < 0.5 else -1.0) * rng.log_uniform(-40, 40)
        m.row("f64::as_f32", "A", [g.f(x)], [g.g(f32(x))])
    return m


# ── error (M1a part 1): ShariraError's names, messages, Display and Debug text ──

ERROR_VARIANTS = ["InvalidSkeleton", "InvalidJoint", "InvalidGait", "BoneNotFound", "ComputationError", "IKError"]

# Code points the text rows use beyond ASCII, one per kind of char rustc's `<str as Debug>` treats its own way (the
# escape set is rustc's, src/str_debug_data.cyr; the comments give each one's general category and what rustc does).
# The Hangul fillers and the halfwidth sound marks are the six code points where a rule rebuilt from the category and
# Grapheme_Extend differs from rustc (mastishk's port-parity.md §4.4). mastishk's set.
TEXT_CHARS = [
    "é",      # Ll, printable
    " ",      # Zs NO-BREAK SPACE: escaped
    "­",      # Cf SOFT HYPHEN: escaped
    "\u0085",      # Cc NEXT LINE: escaped
    "́",      # Mn COMBINING ACUTE ACCENT: grapheme-extended, escaped
    "⃝",      # Me COMBINING ENCLOSING CIRCLE: grapheme-extended, escaped
    "ா",      # Mc TAMIL VOWEL SIGN AA: Other_Grapheme_Extend, escaped
    "ः",      # Mc DEVANAGARI SIGN VISARGA: printable, not grapheme-extended
    "ﾞ",      # Lm HALFWIDTH KATAKANA VOICED SOUND MARK: Grapheme_Extend in Unicode 17, yet rustc writes it
    "ﾟ",      # Lm HALFWIDTH KATAKANA SEMI-VOICED SOUND MARK: the same
    "ㅤ",      # Lo HANGUL FILLER: printable by category, yet rustc escapes it
    "ᅟ",      # Lo HANGUL CHOSEONG FILLER: the same
    "ﾠ",      # Lo HALFWIDTH HANGUL FILLER: the same
    "‌",      # Cf ZERO WIDTH NON-JOINER: grapheme-extended, escaped
    "‍",      # Cf ZERO WIDTH JOINER: escaped
    " ",      # Zl LINE SEPARATOR: escaped
    " ",      # Zp PARAGRAPH SEPARATOR: escaped
    "͸",      # Cn (unassigned): escaped
    "﻿",      # Cf BYTE ORDER MARK: escaped
    "￿",      # Cn (noncharacter): escaped
    "�",      # So REPLACEMENT CHARACTER: printable
    "",      # Co private use: escaped
    "中",      # Lo CJK: printable
    "\U0001f600",  # So emoji: printable
    "\U0001d165",  # Mc MUSICAL SYMBOL COMBINING STEM: Other_Grapheme_Extend, escaped
    "\U000e0041",  # Cf TAG LATIN CAPITAL LETTER A: escaped
    "\U000e0100",  # Mn VARIATION SELECTOR-17: escaped
    "\U0010fffd",  # Co plane-16 private use: escaped
    "˿",      # Sk, the last code point below the Grapheme_Extend fast path: printable
    "̀",      # Mn, the first Grapheme_Extend code point: escaped
]

# Ill-formed UTF-8: each maximal subpart becomes one U+FFFD.
LOSSY = [b"a\x80b", b"\xc0\xaf", b"\xe2\x82", b"\xed\xa0\x80", b"\xf4\x90\x80\x80", b"\xf0\x9f\x98", b"ok\xff"]

DEBUG_STR = [
    b"", b"femur", b"left_upper_arm", b"it's", b'say "hi"', b"back\\slash", b"\x00\t\r\n", b"\x01\x1b\x1f\x7f", b" ~",
    "café".encode(), "é".encode(), "́start".encode(), "\U0001f600 中".encode(),
] + [ch.encode() for ch in TEXT_CHARS] + LOSSY


def error_variants():
    """[(variant, message)] of `ShariraError`, in declaration order, read from the spec's text: each variant is a
    tuple variant over a String, and its message is its `#[error("…")]` format up to `: {0}`."""
    body = rs.block(rs.module_src("error"), r"pub enum ShariraError \{")
    out = []
    for m in re.finditer(r'#\[error\("([^"]*)"\)\]\s*(\w+)\((\w+)\)', body):
        fmt, name, ty = m.group(1), m.group(2), m.group(3)
        if ty != "String" or not fmt.endswith(": {0}"):
            raise SystemExit(f"gen: ShariraError::{name} is not a String tuple variant with `<message>: {{0}}`")
        out.append((name, fmt[:-len(": {0}")]))
    if [n for n, _ in out] != ERROR_VARIANTS:
        raise SystemExit(f"gen: ShariraError's variants changed: {out}")
    return out


def debug_tuple(name, fields, alternate):
    """Rust's derived Debug of a tuple struct or variant (`Formatter::debug_tuple`) over the fields' own Debug texts:
    `Name(a, b)`, or with `{:#?}` one field a line, indented four spaces (the PadAdapter indents a field's own line
    breaks too), each followed by a comma."""
    if not alternate:
        return f"{name}(" + ", ".join(fields) + ")"
    return f"{name}(\n" + "".join("    " + fld.replace("\n", "\n    ") + ",\n" for fld in fields) + ")"


def error_rows():
    """error.rs (M1a part 1, ADR 002 row 3): each variant's message, read from its `#[error]` text; thiserror's
    Display (`<message>: <text>`) and the derived Debug, `{:?}` and `{:#?}` (`BoneNotFound("…")`), of every variant
    over texts that exercise every branch of a String's text; and Rust's `{:?}` of a str on its own (which the soorat
    bridge's String fields write too, at M6). A text is bytes, read as `String::from_utf8_lossy` reads them. Class A."""
    m = g.Module("error")
    rng = Rng(0x73686572)  # "sher"
    variants = error_variants()
    for name, msg in variants:
        m.row("error::ShariraError::message", "A", [g.s(name)], [g.s(msg)])
    # The Rust test's payload, the library's own kinds of text, then texts over every escaping branch.
    texts = [b"femur", b"bone 3 has parent 7, which does not exist", b"cycle at bone 12", b"", b"a",
             b'say "hi"', b"back\\slash", b"tab\there\nnewline", "café é \U0001f600".encode()]
    texts += [ch.encode() for ch in TEXT_CHARS] + LOSSY
    for name, msg in variants:
        for raw in texts:
            text = rs.from_utf8_lossy(raw)
            m.row("error::ShariraError::display", "A", [g.s(name), g.sb(raw)], [g.s(f"{msg}: {text}")])
            m.row("error::ShariraError::debug", "A", [g.s(name), g.sb(raw)],
                  [g.s(debug_tuple(name, [rs.debug_str(text)], False))])
            m.row("error::ShariraError::debug_alt", "A", [g.s(name), g.sb(raw)],
                  [g.s(debug_tuple(name, [rs.debug_str(text)], True))])
    # A str's Debug text: every branch of `impl Debug for str`, over bytes read as from_utf8_lossy reads them.
    for raw in DEBUG_STR:
        m.row("error::str::debug", "A", [g.sb(raw)], [g.s(rs.debug_str(rs.from_utf8_lossy(raw)))])
    pool = [bytes([c]) for c in range(0x20, 0x7F)] + [bytes([c]) for c in range(0x00, 0x20)] + [b"\x7f"]
    pool += [ch.encode() for ch in TEXT_CHARS] + [b"\x80", b"\xc0", b"\xe2\x82", b"\xed\xa0", b"\xf4\x90", b"\xff"]
    for _ in range(120):
        raw = b"".join(pool[rng.int(0, len(pool) - 1)] for _ in range(rng.int(1, 12)))
        m.row("error::str::debug", "A", [g.sb(raw)], [g.s(rs.debug_str(rs.from_utf8_lossy(raw)))])
    return m


# ── logging (M1a part 2): the level SHARIRA_LOG gives sharira's events ──
#
# logging.rs builds `EnvFilter::try_from_env("SHARIRA_LOG").unwrap_or_else(|_| EnvFilter::new("warn"))`
# (tracing-subscriber 0.3). The port reads the directives whose effect is one level for every sharira target, and
# refuses the rest (ADR 002 row 14). This is that grammar, mastishk's (from rasayan 2.0.1's scripts/oracle/validate.py,
# whose rows came from Rust's own filter): a comma-separated list of level words (a name in any ASCII case, or a
# decimal 0-5; after `sharira=` an optional `+`) and `sharira`, `sharira=`, `sharira=<word>` items, the last sharira item
# winning over the last word; no item at all gives OFF. A value outside the grammar is refused and `warn` applies; so
# does a variable that is not UTF-8, which Rust's `env::var` refuses. Each row's output is the level the port applies;
# the refused rows are noted, and scripts/oracle/logging_xcheck.py compares every form with what Rust's filter gave it
# for rasayan.

LOG_NAMES = {b"trace": "TRACE", b"debug": "DEBUG", b"info": "INFO", b"warn": "WARN", b"error": "ERROR", b"off": "OFF"}
LOG_DIGITS = {0: "OFF", 1: "ERROR", 2: "WARN", 3: "INFO", 4: "DEBUG", 5: "TRACE"}
CRATE = b"sharira"
# The modules whose library code emits a tracing event (port plan D12: 10 `trace!` and 1 `warn!`).
EVENT_MODULES = ["bioenergetics", "fatigue", "ik", "muscle", "skeleton"]


def event_targets():
    """`sharira::<module>` for each module whose library code emits a tracing event, sorted; checked against
    EVENT_MODULES, and the events against D12's count."""
    out, events = [], 0
    for path in sorted((ROOT / "rust-old/src").glob("*.rs")):
        lib = rs.strip_comments(rs.library_part(path.read_text()))
        n = len(re.findall(r"\b(?:tracing::)?(?:trace|debug|info|warn|error)!\(", lib))
        if n:
            out.append(f"sharira::{path.stem}")
            events += n
    if out != [f"sharira::{m}" for m in EVENT_MODULES] or events != 11:
        raise SystemExit(f"gen: the spec's events changed: {events} in {out}")
    return out


def log_word(w, plus):
    if plus and w.startswith(b"+"):
        w = w[1:]
    if re.fullmatch(rb"[0-9]+", w):
        return LOG_DIGITS.get(int(w))
    return LOG_NAMES.get(w.lower()) if w.isascii() else None


def log_list(text, empty):
    """The level of a list in the grammar, or None outside it."""
    target = word = None
    for item in text.split(b","):
        if not item:
            continue
        if item.startswith(CRATE):
            rest = item[len(CRATE):]
            if rest in (b"", b"="):
                target = "TRACE"
            elif rest.startswith(b"="):
                target = log_word(rest[1:], True)
                if target is None:
                    return None
            else:
                return None
        else:
            word = log_word(item, False)
            if word is None:
                return None
    return target or word or empty


def log_level_of(env):
    """(level, refused): the level logging applies for SHARIRA_LOG `env` (None: unset), and whether the port refused
    the variable (then 1.2.0's default, `warn`, applies)."""
    if env is None:
        return "WARN", False
    try:
        env.decode("utf-8")
        lv = log_list(env, "OFF")
    except UnicodeDecodeError:
        lv = None
    return ("WARN", True) if lv is None else (lv, False)


# SHARIRA_LOG forms: rasayan 2.0.1's forms (tests/golden/logging.tsv there), in its row order, through mastishk's
# list: the crate's name and its prefixes (`sharir`, `sha`, `s`) carried over to sharira's, and its modules to
# sharira's (`skeleton` has events, `pose` none, `bio` is a prefix of `bioenergetics`).
def _c(s):
    return s.replace(b"{c}", CRATE).replace(b"{p}", CRATE[:-1])


LOG_ENV_FORMS = [_c(s) for s in [
    b"trace", b"TRACE", b"Trace", b"debug", b"DEBUG", b"Debug", b"info", b"INFO", b"Info", b"warn", b"WARN", b"Warn",
    b"error", b"ERROR", b"Error", b"off", b"OFF", b"Off", b"", b" ", b"\t", b",", b",,",
    b"0", b"1", b"2", b"3", b"4", b"5", b"6", b"-1", b"deb", b"inf", b"err", b"warning", b"verbose", b"all", b"none",
    b"infoo", b"debug!", b"tracee", b"05", b"003", b"0000000000000000000005", b"99999999999999999999999", b"+3", b"+",
    b"-0", b"1.0", b" debug", b"debug ", b"\tdebug", b"debug\t", b"debug\n", b" debug ", b"de bug",
    b"{c}=trace", b"{c}=debug", b"{c}=info", b"{c}=warn", b"{c}=error", b"{c}=off", b"{c}=DEBUG", b"{c}=Warn",
    b"{c}=3", b"{c}", b"{c}=", b"=debug", b"{c}==debug", b"{c}=debug=info", b"Sharira=debug", b"SHARIRA=debug",
    b"{c} =debug", b"{c}= debug", b" {c}=debug", b"{c}=debug ", b"{c}=verbose", b"{c}:debug", b"{c}=+3", b"{c}=03",
    b"{c}=+", b"{c}=6", b"{c}=-1", b"{c}=0", b"{c}=OFF,debug", b"{c},warn", b"{c}=,info",
    b"other=debug", b"bhava=trace", b"{c}x=debug", b"{p}=debug", b"s=trace", b"sha=warn", b"::=debug",
    b"{c}::skeleton=debug", b"{c}::pose=trace", b"{c}::bio=trace", b"{c}::bioenergetics=trace", b"{c}::skeleton", b"{c}::=trace",
    b"{c}::muscle=warn,{c}=trace",
    b"debug,info", b"info,debug", b"warn,trace", b"info,{c}=debug", b"{c}=debug,warn", b"warn,{c}=trace",
    b"{c}=debug,{c}=warn", b"{c}=warn,{c}=debug", b"debug,", b",debug", b"debug,,info", b"other=trace,{c}=error",
    b"{c}=trace,other=off", b"{c}::gait=trace,{c}=warn", b"debug,{c}=off", b"off,{c}::skeleton=trace",
    b"[span]=debug", b"{c}[span]=debug", b"{c}[{x}]=debug", b"[{x=1}]=trace", b"{c}[]=debug", b"[", b"{c}[",
    b"{c}[span", b"]=debug", b"{c}[{x=]=debug", b"{c}=debug;info", b"debug info", b"=", b"==", b"{c}==", b"info=",
    b"/debug", "débug".encode(), "{c}=débug".encode(), "शरीर=debug".encode(),
    b"debug\xff", b"\xfe",
]]


def logging_rows():
    """logging.rs (M1a part 2): `init` (and `try_init`, which builds the same filter) over every SHARIRA_LOG form and
    the variable unset. Class A; one LevelFilter per row, the level every one of sharira's event targets gets."""
    event_targets()
    m = g.Module("logging")
    m.row("logging::init", "A", [g.NONE], [g.e("LevelFilter", "WARN")])
    for env in LOG_ENV_FORMS:
        lv, refused = log_level_of(env)
        m.row("logging::init", "A", [g.sb(env)], [g.e("LevelFilter", lv)],
              "refused by the port: warn (ADR 002 row 14)" if refused else None)
    return m


# ── json (M1a part 3): serde_json's text of every float the writers take ──
#
# jantu's rows (its gen.py, M1 part 3): the f32 tier writes serde_json 1.0.154's f32 text (the shortest digits that
# read back to the binary32, positional for decimal exponents −6 … 12 with `.0` on an integer, else `d.ddde±x`), the f64
# tier its f64 text (positional for −5 … 15), and both `null` for NaN and ±∞ (D6, ADR 004). The model is
# rustsrc.json_float, on exact shortest digits; probe P7 checks it against the Rust text selah recorded (part 3b).
# The readers' rows join at part 3b.

def g_bits(b):
    """A `g:` token from a binary32 bit pattern (NaN payloads kept)."""
    return g.Tok(f"g:{b:08x}", g.rust_debug_f32(g.from_bits32(b)))


def f_bits(b):
    """An `f:` token from a binary64 bit pattern."""
    return g.Tok(f"f:{b:016x}", g.rust_debug_f64(g.from_bits(b)))


def json_floats32(rng):
    """The binary32 patterns the f32 rows write: the spec's literals, specials and NaN payloads, the layout's edges
    (serde_json's f32 text is positional for decimal exponents −6 … 12), every binade's first value with its
    neighbours, the binary32 nearest every power of ten with its neighbours, integers about 2^24, uniform draws in
    [0, 1) and random patterns; both signs. (structured, random) lists of patterns."""
    vals = set()
    for _, _, text in rs.float_literals():
        vals.add(g.bits32(rs.decimal_to(text, 32)))
    vals |= {0x00000000, 0x7F800000, 0x7FC00000, 0x7F800001, 0x7FFFFFFF, 0x00000001, 0x007FFFFF, 0x00800000,
             0x7F7FFFFF, 0x7F7FFFFE}
    for e in range(-149, 128):
        b = g.bits32(math.ldexp(1.0, e))
        vals |= {b, b + 1, b - 1}
    for k in range(-45, 39):
        b = g.bits32(rs.decimal_to(f"1e{k}", 32))
        if b < 0x7F800000:
            vals |= {b, b + 1, b - 1}
    for n in [1, 2, 3, 7, 10, 100, 1000, 65535, 16777215, 16777216, 16777217, 16777218, 33554432, 33554436]:
        vals.add(g.bits32(f32(float(n))))
    vals = {b for b in vals if 0 <= b <= 0x7FFFFFFF}
    structured = sorted(vals | {b | 0x80000000 for b in vals})
    rand = []
    for _ in range(3000):
        rand.append(g.bits32(f32(rng.unit())))
    for _ in range(5000):
        rand.append(rng.int(0, 0x7F7FFFFF) | (rng.int(0, 1) << 31))
    seen = set(structured)
    rand = [b for b in rand if not (b in seen or seen.add(b))]
    return structured, rand


def json_floats64(rng):
    """The binary64 patterns the f64 rows write, as json_floats32 chooses them, plus every binade's first value and
    binary32 values widened (1.x documents read by the f64 tier)."""
    vals = set()
    for _, _, text in rs.float_literals():
        vals.add(g.bits(rs.decimal_to(text, 64)))
    vals |= {0, 0x7FF0000000000000, 0x7FF8000000000000, 0x7FF0000000000001, 1, 0x000FFFFFFFFFFFFF,
             0x0010000000000000, 0x7FEFFFFFFFFFFFFF}
    for e in range(-1074, 1024):
        vals.add(g.bits(math.ldexp(1.0, e)))
    for k in range(-323, 309):
        b = g.bits(rs.decimal_to(f"1e{k}", 64))
        if b < 0x7FF0000000000000:
            vals |= {b, b + 1, b - 1}
    for n in [9007199254740991, 9007199254740992, 9007199254740993, 2**63, 2**64 - 1, 2**64]:
        vals.add(g.bits(float(n)))
    vals = {b for b in vals if 0 <= b <= 0x7FFFFFFFFFFFFFFF}
    structured = sorted(vals | {b | (1 << 63) for b in vals})
    rand = []
    for _ in range(2000):
        rand.append(g.bits(rng.unit()))
    for _ in range(1000):
        rand.append(g.bits(float(g.from_bits32(rng.int(0, 0x7F7FFFFF)))))
    for _ in range(4000):
        rand.append(rng.int(0, 0x7FEFFFFFFFFFFFFF) | (rng.int(0, 1) << 63))
    seen = set(structured)
    rand = [b for b in rand if not (b in seen or seen.add(b))]
    return structured, rand


# The readers' model (M1a part 3b; jantu's): a float is the value nearest the number's decimal text at the tier's
# precision (MPFR's correctly rounded decimal conversion, rustsrc.decimal_to), refused when the text is past binary64's
# range (serde_json's "number out of range"); an unsigned integer is a JSON integer in range; a String is a JSON string
# whose bytes are UTF-8. Probe P7 compares the float model with the Rust text selah recorded.

JSON_WS = b" \t\n\r"
JSON_NUMBER = re.compile(rb"-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?")


def json_number_text(doc):
    """The number of a document that is one JSON number (JSON whitespace around it allowed), or None."""
    body = doc.strip(JSON_WS)
    if not JSON_NUMBER.fullmatch(body):
        return None
    return body.decode()


def json_read_float(doc, width):
    """A float field's value from a document, or None when serde_json refuses it: the binary32 (width 32) or binary64
    nearest the number's text. A text past binary64's range is refused; an f32 past binary32's range is ±∞, as 1.x's
    `as f32` gives it. An integer is the same rounding of its exact value (`as f32` / `as f64`)."""
    t = json_number_text(doc)
    if t is None:
        return None
    if math.isinf(rs.decimal_to(t, 64)):
        return None
    return rs.decimal_to(t, width)


def json_read_uint(doc, bits_):
    """An unsigned integer field (u32: 32, u64 / usize: 64) from a document, or None: a JSON integer token (no
    fraction or exponent, no minus sign: serde_json reads `-0` as a float) in range."""
    t = json_number_text(doc)
    if t is None or t.startswith("-") or any(c in t for c in ".eE"):
        return None
    v = int(t)
    return v if v < (1 << bits_) else None


def json_read_bool(doc):
    body = doc.strip(JSON_WS)
    return {b"true": 1, b"false": 0}.get(body)


class JsonRefused(Exception):
    pass


class JNum:
    """A JSON number as its document writes it (json_value keeps the text, so nothing rounds through a Python float)."""
    __slots__ = ("text",)

    def __init__(self, text):
        self.text = text


# The documents sharira refuses where serde_json reads them, each in a member serde's derive skips unread (ADR 004):
# json_value refuses them as sharira does, and json_xcheck.py counts them as mapped.
SKIPPED_GAPS = ("too deep", "lone surrogate escape", "not UTF-8")

# src/json.cyr's `_SHAR_JSON_DEPTH`: the most nested containers of a document, the root counted.
JSON_DEPTH = 512


def lone_surrogate_escape(doc):
    """1 when a string of doc holds a `\\uD800`–`\\uDFFF` escape that is not half of a surrogate pair (bayan refuses
    one anywhere; serde_json only in a string it reads)."""
    i, n, inside, pending = 0, len(doc), False, False
    while i < n:
        c = doc[i]
        if not inside:
            inside = c == 0x22
            i += 1
            continue
        if c == 0x5C and i + 1 < n:
            if doc[i + 1] == 0x75 and i + 5 < n:
                try:
                    u = int(doc[i + 2:i + 6], 16)
                except ValueError:
                    return 0
                if 0xD800 <= u <= 0xDBFF:
                    if pending:
                        return 1
                    pending = True
                elif 0xDC00 <= u <= 0xDFFF:
                    if not pending:
                        return 1
                    pending = False
                elif pending:
                    return 1
                i += 6
                continue
            if pending:
                return 1
            i += 2
            continue
        if pending:
            return 1
        if c == 0x22:
            inside = False
        i += 1
    return 0


def json_depth(text):
    """The most containers of a JSON text open at once (a scalar alone is 0)."""
    depth = most = i = 0
    inside = False
    while i < len(text):
        c = text[i]
        if inside:
            if c == "\\":
                i += 1
            elif c == '"':
                inside = False
        elif c == '"':
            inside = True
        elif c in "[{":
            depth += 1
            most = max(most, depth)
        elif c in "]}":
            depth -= 1
        i += 1
    return most


def json_value(doc):
    """A whole document as src/json.cyr's tree holds it, every object as ("obj", its (key, value) pairs), a repeated key
    kept, and every number as a JNum; raises JsonRefused(reason) where sharira refuses the text: not one RFC 8259 value
    (NaN and Infinity included), a raw control character in a string, or one of SKIPPED_GAPS anywhere: more than
    JSON_DEPTH nested containers (the root counts; a scalar does not), a lone surrogate escape, bytes that are not
    UTF-8."""
    import json
    if lone_surrogate_escape(doc):
        raise JsonRefused("lone surrogate escape")
    try:
        text = doc.decode("utf-8")
    except UnicodeDecodeError:
        raise JsonRefused("not UTF-8")
    if json_depth(text) > JSON_DEPTH:
        raise JsonRefused("too deep")

    def constant(name):
        raise JsonRefused(name)

    try:
        return json.loads(text, parse_constant=constant, object_pairs_hook=lambda ps: ("obj", ps), parse_int=JNum,
                          parse_float=JNum)
    except ValueError:
        raise JsonRefused("not JSON")


def json_node_float(node, width):
    """A float field's value from a document's node (json_value's), or None: as json_read_float."""
    if not isinstance(node, JNum):
        return None
    return json_read_float(node.text.encode(), width)


def serde_struct(v, names):
    """The nodes of a struct's fields, by serde derive's rules (src/json.cyr's `_shar_jr_struct`), or None: an object by
    field name, unknown members skipped and every field present once, or an array of exactly the fields, in order."""
    return serde_struct_opt(v, names, ())


# A field a document leaves out (distinct from JSON null, which json_value gives as None).
MISSING = object()


def serde_struct_opt(v, names, optional):
    """serde_struct, except that a field named in `optional` (an `Option<T>`) may be left out of the map form: serde's
    derive reads a missing Option field as None. It is MISSING in the list. The sequence form still needs every field."""
    if isinstance(v, list):
        return v if len(v) == len(names) else None
    if not isinstance(v, tuple):
        return None
    got = {n: [x for k, x in v[1] if k == n] for n in names}
    if any(len(xs) > 1 or (not xs and n not in optional) for n, xs in got.items()):
        return None
    return [got[n][0] if got[n] else MISSING for n in names]


def json_node_uint(node, maxv):
    """An unsigned integer field (`u16`: maxv 65535) from a node, or None: a JSON integer token in range."""
    if not isinstance(node, JNum):
        return None
    v = json_read_uint(node.text.encode(), 64)
    return v if v is not None and v <= maxv else None


def json_node_floats(node, n, width):
    """A glam vector field from a node (glam's serde, json_read_floats), or None."""
    if not isinstance(node, list) or len(node) != n:
        return None
    out = [json_node_float(e, width) for e in node]
    return None if any(x is None for x in out) else tuple(out)


def serde_unit(v, names):
    """A unit variant's index among names, externally tagged (`"Name"` or `{"Name":null}`), or None."""
    if isinstance(v, str):
        key = v
    elif isinstance(v, tuple) and len(v[1]) == 1 and v[1][0][1] is None:
        key = v[1][0][0]
    else:
        return None
    return names.index(key) if key in names else None


def json_read_string(doc):
    """A String field's text (UTF-8 bytes) from a document, or None."""
    try:
        v = json_value(doc)
    except JsonRefused:
        return None
    return v.encode("utf-8") if isinstance(v, str) else None


def json_layouts(x, width):
    """The texts a document may hold for a finite x: serde_json's own, and the same shortest digits in the other layout
    (positional or exponent), as another writer would put them."""
    t = rs.json_float(x, width)
    out = [t]
    if x != 0:
        d, k = rs.shortest_digits(x, width, True)
        sign = "-" if x < 0 else ""
        for alt in (sign + rs.positional(d, k, True), rs._exp_form(sign, d, k, True)):
            if alt not in out:
                out.append(alt)
    return out


def exact_decimal(x):
    """x's exact decimal expansion, positional (a binary64 is a finite decimal)."""
    from decimal import Decimal
    return format(Decimal(x), "f")


def f32_midpoint_texts(m):
    """Texts on and beside the binary32 midpoint m > 0 (a binary64): its shortest binary64 digits (which read back to m
    in binary64 but lie off it), its exact expansion (a tie: to even), the expansion with a digit past it (just above),
    the expansion lowered in its last place (just below), and the same two past 800 kept digits (decided by a sticky
    digit)."""
    from decimal import Decimal
    e = exact_decimal(m)
    out = [repr(m), e]
    if "." in e:
        above = e + "1"
        below = e[:-1] + str(int(e[-1]) - 1) + "9999"
        long_above = e + "0" * 900 + "1"
    else:
        above = e + ".0000000000000000000000001"
        below = format(Decimal(e) - Decimal("1e-25"), "f")
        long_above = e + "." + "0" * 900 + "1"
    out += [above, below, long_above]
    return out


def f32_midpoints(rng):
    """Binary32 midpoints (as binary64 values): the subnormal ones 2^-150 and 3·2^-150, the first normal's, those above
    1 and 2^24, the overflow threshold f32::MAX + 2^103, and seeded ones over every binade."""
    ms = [math.ldexp(1.0, -150), 3 * math.ldexp(1.0, -150), F32_TINY - math.ldexp(1.0, -150), 1.0 + 2.0 ** -24,
          16777217.0, F32_MAX + 2.0 ** 103, 1152921573326323712.0]
    for _ in range(150):
        b = rng.int(1, 0x7F7FFFFE)
        a = g.from_bits32(b)
        ms.append((a + g.from_bits32(b + 1)) / 2)
    return ms


JSON_MALFORMED = [b"", b" ", b"01", b"-01", b"1.", b".5", b"+1", b"-", b"1e", b"1e+", b"1.e5", b"0x10", b"NaN",
                  b"Infinity", b"-Infinity", b"null", b"true", b"\"1\"", b"[1]", b"{}", b"1 2", b"1,", b"--1",
                  b"\xef\xbb\xbf1", b"1\x00", b"\x0c1", b"1e5.5"]
JSON_RANGE = [b"1e39", b"-1e39", b"3.4028235e38", b"3.4028236e38", b"3.4028235677973366e38", b"-3.4028235677973366e38",
              b"3.40282356779733661637539395458142568448e38", b"1e-46", b"-1e-46", b"7e-46", b"7.1e-46", b"1e-45",
              b"1.401298464324817e-45", b"1e308", b"1.7976931348623157e308", b"1.7976931348623158e308",
              b"1.7976931348623159e308", b"-1.7976931348623159e308", b"1e309", b"1e400", b"-1e400", b"1e-400",
              b"-1e-400", b"4.9e-324", b"2.4e-324", b"2.5e-324", b"1e1000000", b"1e-1000000", b"-1e-1000000",
              b"1.5e+0000000000000000001", b"0.000000000000000000000000000000000000000000000001e48", b" 0.5 ",
              b"\t\n\r-0.0\r\n", b"-0", b"-0.0", b"0e0", b"-0e-0", b"0.0e5"]
JSON_INTEGERS = [0, 1, 7, 255, 4294967295, 4294967296, 16777216, 16777217, 16777219, 33554433, 9007199254740992,
                 9007199254740993, 9007199254740995, 1152921573326323711, 1152921573326323712, 1152921573326323713,
                 2**63 - 1, 2**63, 2**63 + 1, 2**64 - 1, 2**64, 2**64 + 1, 10**30, -1, -16777217, -16777219,
                 -9007199254740993, -(2**63), -(2**63) - 1, -(10**30)]


def json_rows():
    """src/json.cyr's helpers (M1a part 3): serde_json's text of every float the writers take (9k+ at each precision),
    the readers' value for each 1.x text of those floats, for texts on and beside every kind of binary32 midpoint,
    integers, the range edges and malformed numbers; Strings both ways; u32, u64 and bool both ways. Class A."""
    m = g.Module("json")
    rng = Rng(0x6A736F6E)  # "json"
    s32, r32 = json_floats32(rng)
    s64, r64 = json_floats64(rng)
    for b in s32 + r32:
        m.row("json::f32::to_json", "A", [g_bits(b)], [g.s(rs.json_float(g.from_bits32(b), 32))])
    for b in s64 + r64:
        m.row("json::f64::to_json", "A", [f_bits(b)], [g.s(rs.json_float(g.from_bits(b), 64))])
    def read_row(width, doc, extra=None):
        v = json_read_float(doc, width)
        tok = g.err("Deserialize") if v is None else (g.g(v) if width == 32 else g.f(v))
        m.row(f"json::f{width}::from_json", "A", [g.sb(doc)], [tok], extra)

    texts32 = []
    for b in s32 + r32[:1500]:
        x = g.from_bits32(b)
        if x == x and not math.isinf(x):
            texts32 += json_layouts(x, 32)
    for t in texts32:
        read_row(32, t.encode())
    for mid in f32_midpoints(rng):
        for t in f32_midpoint_texts(mid):
            read_row(32, t.encode(), "a binary32 midpoint's text")
            read_row(32, ("-" + t).encode(), "a binary32 midpoint's text")
    texts64 = []
    for b in s64[::3] + r64[:1000]:
        x = g.from_bits(b)
        if x == x and not math.isinf(x):
            texts64 += json_layouts(x, 64)
    for t in texts64:
        read_row(64, t.encode())
    for doc in JSON_MALFORMED + JSON_RANGE + [str(n).encode() for n in JSON_INTEGERS]:
        read_row(32, doc)
        read_row(64, doc)

    for doc in JSON_MALFORMED + JSON_RANGE + [str(n).encode() for n in JSON_INTEGERS] + [b" 7 ", b"1.0", b"1e2"]:
        for width, name in ((32, "u32"), (64, "u64")):
            v = json_read_uint(doc, width)
            tok = g.err("Deserialize") if v is None else g.i(v - (1 << 64) if v >= 1 << 63 else v)
            m.row(f"json::{name}::from_json", "A", [g.sb(doc)], [tok])
    for n in [0, 1, 7, 4294967295, 4294967296, 2**53 + 1, 2**63 - 1, 2**63, 2**64 - 1]:
        word = n - (1 << 64) if n >= 1 << 63 else n
        m.row("json::u64::to_json", "A", [g.i(word)], [g.s(str(n))])
    for v in (0, 1):
        m.row("json::bool::to_json", "A", [g.i(v)], [g.s("true" if v else "false")])
    for doc in [b"true", b"false", b" true ", b"\nfalse\t", b"True", b"1", b"0", b"null", b"\"true\"", b"tru",
                b"truex", b"[true]"]:
        v = json_read_bool(doc)
        m.row("json::bool::from_json", "A", [g.sb(doc)], [g.err("Deserialize") if v is None else g.i(v)])

    raws = [b"", b"a", b"left_femur", b'say "hi"', b"back\\slash", b"/", b"\x7f", "caf\u00e9 \u00e9 \U0001f600".encode(),
            "\u2028\u2029".encode(), b"tab\there\nnewline\r\x0c\x08"] + [bytes([c]) for c in range(0, 32)]
    raws += [ch.encode() for ch in TEXT_CHARS] + LOSSY
    for raw in raws:
        m.row("json::String::to_json", "A", [g.sb(raw)], [g.s(json_str(rs.from_utf8_lossy(raw)))])
    docs = [json_str(rs.from_utf8_lossy(raw)).encode() for raw in raws]
    docs += [b'"\\u0041\\u00e9\\u4e2d\\ud83d\\ude00"', b'"\\/\\b\\f\\n\\r\\t\\"\\\\"', b'"\\u0000"', b' "x" ',
             b'"\\ud83d"', b'"\\ude00"', b'"\\ud83dx"', b'"\\x"', b'"\\u12"', b'"a\x01b"', b'"a\x7fb"', b'"\xff"',
             b'"\xc0\xaf"', b'"\xed\xa0\x80"', b'"\xf4\x90\x80\x80"', b'"abc', b'abc"', b"'abc'", b'"a" "b"', b"1",
             b"null", b'["a"]', b'{"a":"b"}', b"", b'\xef\xbb\xbf"a"', b'"' + b"x" * 300 + b'"']
    for doc in docs:
        v = json_read_string(doc)
        m.row("json::String::from_json", "A", [g.sb(doc)], [g.err("Deserialize") if v is None else g.sb(v)])
    glam_json_rows(m, Rng(0x676C6A73), s32 + r32, s64 + r64)  # "gljs"
    skeleton_json_rows(m, Rng(0x736B6A73))  # "skjs"
    joint_json_rows(m, Rng(0x6A746A73))  # "jtjs"
    pose_json_rows(m, Rng(0x706F6A73))  # "pojs"
    bp_json_rows(m)
    allometry_json_rows(m, Rng(0x616C6A73))  # "aljs"
    morphology_json_rows(m, Rng(0x6D6F6A73))  # "mojs"
    muscle_json_rows(m, Rng(0x6D756A73))  # "mujs"
    fatigue_json_rows(m, Rng(0x66616A73))  # "fajs"
    bioenergetics_json_rows(m, Rng(0x62696A73))  # "bijs"
    gait_json_rows(m, Rng(0x67616A73))  # "gajs"
    gait_controller_json_rows(m, Rng(0x67636A73))  # "gcjs"
    soorat_json_rows(m, Rng(0x736F6A73))  # "sojs"
    skipped_json_rows(m)
    return m


# glam 0.29.3's types sharira's own types hold, with their float count: features/impl_serde.rs writes each as
# `serialize_tuple_struct` of its floats in field order (Mat3 and Mat4 column by column), and reads each with
# `deserialize_tuple_struct`, a sequence of exactly that many. glam names the f64 ones `DVec3`, `DQuat`, ….
GLAM_TYPES = [("Vec2", 2), ("Vec3", 3), ("Vec4", 4), ("Quat", 4), ("Mat3", 9), ("Mat4", 16)]


def glam_name(name, width):
    return name if width == 32 else "D" + name


def json_read_floats(doc, n, width):
    """One of glam's types from a document, as its serde reads it, or None: a JSON array (glam's visitor has no map
    form, so `{"x":1,…}` is refused) of exactly n elements (serde_json refuses the rest of a longer one), each a float
    as json_node_float reads it."""
    try:
        v = json_value(doc)
    except JsonRefused:
        return None
    if not isinstance(v, list) or len(v) != n:
        return None
    out = [json_node_float(e, width) for e in v]
    return None if any(x is None for x in out) else out


def glam_json_rows(m, rng, pool32, pool64):
    """The glam types' codecs (M1b part 4, src/vecmath.cyr), both tiers: the writer's text for fixed and drawn values
    (specials write `null`, as serde_json writes a non-finite float); the reader on each finite text written (the round
    trip), on other layouts of the same numbers, on integers and range edges as elements, and on everything glam's own
    serde tests refuse (`[]` and every short or long length, `{}`), plus objects, nulls, strings and nesting."""
    def fmt(x, width):
        return rs.json_float(x, width)

    def tok(x, width):
        return g.g(x) if width == 32 else g.f(x)

    def bits(x, width):
        return g_bits(g.bits32(x)) if width == 32 else f_bits(g.bits(x))

    for name, n in GLAM_TYPES:
        for width, pool in ((32, pool32), (64, pool64)):
            tn = glam_name(name, width)
            frm = g.from_bits32 if width == 32 else g.from_bits
            top = frm(0x7F7FFFFF) if width == 32 else frm(0x7FEFFFFFFFFFFFFF)
            specials = [math.nan, math.inf, -math.inf, -0.0, 0.0, 1.0, -1.0, 0.5, frm(1), top]
            values = [[float(k + 1) for k in range(n)], [specials[k % len(specials)] for k in range(n)],
                      [specials[(k + 3) % len(specials)] for k in range(n)]]
            values += [[frm(pool[rng.int(0, len(pool) - 1)]) for _ in range(n)] for _ in range(8)]
            texts = []
            for vs in values:
                text = "[" + ",".join(fmt(x, width) for x in vs) + "]"
                m.row(f"json::{tn}::to_json", "A", [bits(x, width) for x in vs], [g.s(text)])
                if all(x == x and not math.isinf(x) for x in vs):
                    texts.append(text)
            docs = [t.encode() for t in texts]
            docs.append(("[ " + " , ".join(str(k) for k in range(n)) + " ]\n").encode())
            docs.append(("[" + ",".join(f"{k}e0" for k in range(n)) + "]").encode())
            edges = ["-0", "1e39", "-1e39", "1e-46", "0.1"]
            docs.append(("[" + ",".join(edges[k % 5] for k in range(n)) + "]").encode())
            docs.append(("[1e400" + ",1" * (n - 1) + "]").encode())
            docs += [("[" + ",".join(f"{k}.0" for k in range(j)) + "]").encode() for j in range(n)]
            docs.append(("[" + ",".join(f"{k}.0" for k in range(n + 1)) + "]").encode())
            fields = ["x", "y", "z", "w"] if n <= 4 else [f"m{k}" for k in range(n)]
            docs.append(b"{}")
            docs.append(("{" + ",".join(f'"{fields[k]}":{k}' for k in range(n)) + "}").encode())
            docs += [b"null", b"1", b'"[1]"', ("[null" + ",1" * (n - 1) + "]").encode(),
                     ('["1"' + ",1" * (n - 1) + "]").encode(), ("[true" + ",1" * (n - 1) + "]").encode(),
                     ("[[1]" + ",1" * (n - 1) + "]").encode(), ("[1" + ",1" * (n - 1) + ",]").encode(),
                     ("[1" + ",1" * (n - 1) + "] x").encode(), ("[NaN" + ",1" * (n - 1) + "]").encode(), b""]
            for doc in docs:
                v = json_read_floats(doc, n, width)
                outs = [g.err("Deserialize")] if v is None else [tok(x, width) for x in v]
                m.row(f"json::{tn}::from_json", "A", [g.sb(doc)], outs)


def json_str(text):
    """serde_json's text of a String: quoted, `"` and `\\` escaped, `\\b \\t \\n \\f \\r`, the other C0 controls as
    `\\u00xx`, everything else raw. Python's json.dumps(ensure_ascii=False) escapes exactly these (jantu's json_xcheck.py
    checks it against serde_json's recorded text)."""
    import json
    return json.dumps(text, ensure_ascii=False)


# ── debug (M1a part 4): Rust's `{:?}` of every float, and the derived layout of the shapes sharira's types hold ──

def debug_rows():
    """Rust's `{:?}` of every float the JSON rows write, at each precision, and the derived layout of the shapes sharira
    1.2.0's types are made of, each row giving `{:?}` then
    `{:#?}`: glam's `Vec3` and `Quat` (tuple structs, glam's own Debug), the `BoneId` newtype over an integer,
    `[f32; 3]`, `Vec<f32>` and `Vec<Vec3>` (lists nested two deep), `Bone` itself (a newtype, a String, an
    `Option<BoneId>`, two f32s, a Vec3 and a Quat), and the f64 tier's `DVec3` and `Vec<f64>`. jantu's rows and model
    (rustsrc.debug_render), on sharira's shapes. Class A."""
    m = g.Module("debug")
    rng = Rng(0x64656267)  # "debg"
    s32, r32 = json_floats32(rng)
    s64, r64 = json_floats64(rng)
    for b in s32 + r32:
        m.row("f32::debug", "A", [g_bits(b)], [g.s(rs.debug_float(g.from_bits32(b), 32))])
    for b in s64 + r64:
        m.row("f64::debug", "A", [f_bits(b)], [g.s(rs.debug_float(g.from_bits(b), 64))])

    def both(fn, ins, v):
        m.row(fn, "A", ins, [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])

    pool32 = s32 + r32
    pool64 = s64 + r64

    def pick32():
        return pool32[rng.int(0, len(pool32) - 1)]

    def pick64():
        return pool64[rng.int(0, len(pool64) - 1)]

    def f32s(bs):
        return [("f32", g.from_bits32(b)) for b in bs]

    fixed3 = [[0x3F800000, 0x40000000, 0x40400000], [0x00000000, 0x80000000, 0x3F000000],
              [0x7FC00000, 0x7F800000, 0xFF800000], [0x33D6BF95, 0x5A0E1BCA, 0x00000001]]
    for bs in fixed3 + [[pick32() for _ in range(3)] for _ in range(6)]:
        both("Debug<Vec3>", [g_bits(b) for b in bs], ("tuple", "Vec3", f32s(bs)))
    fixed4 = [[0x00000000, 0x00000000, 0x00000000, 0x3F800000], [0x3F3504F3, 0x00000000, 0x00000000, 0x3F3504F3],
              [0x80000000, 0x7FC00000, 0x38D1B717, 0xBF800000]]
    for bs in fixed4 + [[pick32() for _ in range(4)] for _ in range(5)]:
        both("Debug<Quat>", [g_bits(b) for b in bs], ("tuple", "Quat", f32s(bs)))
    for n in (0, 1, 7, 255, 65535):
        both("Debug<BoneId>", [g.i(n)], ("tuple", "BoneId", [("int", n)]))
    for _ in range(6):
        bs = [pick32() for _ in range(3)]
        both("Debug<[f32; 3]>", [g_bits(b) for b in bs], ("list", f32s(bs)))
    for n in (0, 1, 2, 5, 12):
        bs = [pick32() for _ in range(n)]
        both("Debug<Vec<f32>>", [g_bits(b) for b in bs], ("list", f32s(bs)))
    for k in (0, 1, 2, 3):
        groups = [[pick32() for _ in range(3)] for _ in range(k)]
        both("Debug<Vec<Vec3>>", [g_bits(b) for grp in groups for b in grp],
             ("list", [("tuple", "Vec3", f32s(grp)) for grp in groups]))
    names = [b"pelvis", b"", b"left_femur", b'say "hi"', b"tab\there\nnewline", "caf\u00e9 \U0001f600".encode(),
             b"\x00\x01\x7f", b"a\x80b", "\u3164\uff9e".encode(), b"spine_3"]
    parents = [-1, 0, 1, -1, 65535, 3, -1, 2, 7, 0]
    for i, raw in enumerate(names):
        idn = [0, 1, 2, 3, 4, 65535, 9, 10, 11, 12][i]
        par = parents[i]
        vals = [pick32() for _ in range(9)] if i >= 2 else [0x3E4CCCCD, 0x40A00000] + [0] * 3 + [0, 0, 0, 0x3F800000]
        ins = [g.i(idn), g.sb(raw), g.i(par)] + [g_bits(b) for b in vals]
        parent = ("unit", "None") if par < 0 else ("tuple", "Some", [("tuple", "BoneId", [("int", par)])])
        both("Debug<Bone>", ins,
             ("struct", "Bone", [("id", ("tuple", "BoneId", [("int", idn)])), ("name", ("str", rs.from_utf8_lossy(raw))),
                                 ("parent", parent), ("length", ("f32", g.from_bits32(vals[0]))),
                                 ("mass", ("f32", g.from_bits32(vals[1]))),
                                 ("local_position", ("tuple", "Vec3", f32s(vals[2:5]))),
                                 ("local_rotation", ("tuple", "Quat", f32s(vals[5:9])))]))
    for bs in [[0x3FF0000000000000, 0x8000000000000000, 0x7FF8000000000000]] + [[pick64() for _ in range(3)]
                                                                                for _ in range(5)]:
        both("Debug<DVec3>", [f_bits(b) for b in bs], ("tuple", "DVec3", [("f64", g.from_bits(b)) for b in bs]))
    for n in (0, 1, 3, 7):
        bs = [pick64() for _ in range(n)]
        both("Debug<Vec<f64>>", [f_bits(b) for b in bs], ("list", [("f64", g.from_bits(b)) for b in bs]))
    # The rest of glam's types, through src/vecmath.cyr's writers (M1b part 4): `Vec2`, `Vec4` and `Quat` are
    # `debug_tuple`s, `Mat3` and `Mat4` `debug_struct`s of their columns (`x_axis: Vec3(…)`), with each tier's names.
    def glam_value(name, width, bs):
        kind = "f32" if width == 32 else "f64"
        frm = g.from_bits32 if width == 32 else g.from_bits
        tn = glam_name(name, width)
        if name in ("Mat3", "Mat4"):
            k = 3 if name == "Mat3" else 4
            col = glam_name("Vec3" if k == 3 else "Vec4", width)
            axes = ["x_axis", "y_axis", "z_axis", "w_axis"][:k]
            return ("struct", tn, [(axes[c], ("tuple", col, [(kind, frm(b)) for b in bs[k * c:k * (c + 1)]]))
                                   for c in range(k)])
        return ("tuple", tn, [(kind, frm(b)) for b in bs])

    for name, n in GLAM_TYPES:
        for width in (32, 64):
            if (name, width) in (("Vec3", 32), ("Quat", 32), ("Vec3", 64)):
                continue
            pick = pick32 if width == 32 else pick64
            enc = g_bits if width == 32 else f_bits
            one = 0x3F800000 if width == 32 else 0x3FF0000000000000
            sets = [[one if k % (n // 2 + 1) == 0 else 0 for k in range(n)]] + [[pick() for _ in range(n)]
                                                                               for _ in range(4)]
            for bs in sets:
                both(f"Debug<{glam_name(name, width)}>", [enc(b) for b in bs], glam_value(name, width, bs))
    skeleton_debug_rows(both, Rng(0x736B6462))  # "skdb"
    joint_debug_rows(both, Rng(0x6A746462))  # "jtdb"
    pose_debug_rows(both, Rng(0x706F6462))  # "podb"
    allometry_debug_rows(both, Rng(0x616C6462))  # "aldb"
    fixed_rows(m, Rng(0x66697864), pool32, pool64)  # "fixd"
    morphology_debug_rows(both, Rng(0x6D6F6462))  # "modb"
    kinematics_debug_rows(both, Rng(0x6B696462))  # "kidb"
    body_debug_rows(both, Rng(0x626F6462))  # "bodb"
    ik_debug_rows(both, Rng(0x696B6462))  # "ikdb"
    muscle_debug_rows(both, Rng(0x6D756462))  # "mudb"
    fatigue_debug_rows(both, Rng(0x66616462))  # "fadb"
    bioenergetics_debug_rows(both, Rng(0x62696462))  # "bidb"
    gait_debug_rows(both, Rng(0x67616462))  # "gadb"
    gait_controller_debug_rows(both, Rng(0x67636462))  # "gcdb"
    soorat_debug_rows(both, Rng(0x736F6462))  # "sodb"
    return m


# ── vecmath: glam 0.29.3's scalar path (D15) ──

def vecmath_rows():
    """Each glam operation sharira's library calls (port plan §8.2), through scripts/oracle/glam.py, in both tiers:
    `Vec3::dot` at binary32 and `DVec3::dot` at binary64, as glam names its f64 types. Inputs: the specials; zero
    vectors with every mix of zero signs; the unit axes; components whose squares overflow, underflow to zero or land
    in the subnormal range (so `length` is infinite, zero or inexact, and `try_normalize` refuses); vectors with one
    NaN or infinite component; and seeded draws over three ranges. Class A: the transcription's bits, every operation
    rounded at the tier's precision in glam's order, compared bit for bit (a NaN matching any NaN)."""
    m = g.Module("vecmath")
    for t in TIERS:
        P = gl.Prec(t.width)
        T, R = t.tok, t.rnd
        rng = Rng(0x76656331 + t.width)  # "vec1"
        sp = t.specials()
        d = "" if t.width == 32 else "D"
        # Components whose squares overflow, sit at the edge, underflow to zero, or fall in the subnormal range.
        e_big, e_edge, e_zero, e_sub = (64, 63, -80, -70) if t.width == 32 else (512, 511, -540, -530)
        big, edge, tiny, sub = (R(math.ldexp(1.0, e)) for e in (e_big, e_edge, e_zero, e_sub))

        def comp():
            u = rng.unit()
            if u < 0.08:
                return sp[rng.int(0, len(sp) - 1)]
            if u < 0.5:
                return R(rng.uniform(-2.0, 2.0))
            if u < 0.75:
                return R(rng.uniform(-100.0, 100.0))
            sign = -1.0 if rng.unit() < 0.5 else 1.0
            return R(sign * (rng.log_uniform(-30, 30) if t.width == 32 else rng.log_uniform(-300, 300)))

        def vec(n):
            return tuple(comp() for _ in range(n))

        z, nz = 0.0, -0.0
        fixed3 = [(z, z, z), (nz, nz, nz), (z, nz, z), (nz, z, nz), (1.0, z, z), (z, 1.0, z), (z, z, 1.0),
                  (-1.0, z, z), (3.0, 4.0, z), (1.0, 1.0, 1.0), (R(0.1), R(-0.2), R(0.3)), (big, z, z),
                  (edge, edge, edge), (tiny, tiny, tiny), (sub, sub, z), (t.sub, z, z), (INF, z, z),
                  (z, -INF, 1.0), (NAN, 1.0, 1.0), (1.0, z, NAN), (t.max, t.max, z)]
        fixed2 = [(a[0], a[1]) for a in fixed3]
        fixed4 = [a + (w,) for a in fixed3 for w in (1.0,)] + [(z, z, z, nz), (1.0, 2.0, 3.0, INF)]
        scalars = sp + [R(v) for v in (0.25, -3.0, 1e-3, 7.5)] + [big, tiny]

        def toks(v):
            return [T(c) for c in v]

        # Vec3: the binary operations over every pair of the fixed vectors, then seeded pairs.
        pairs3 = [(a, b) for a in fixed3 for b in fixed3] + [(vec(3), vec(3)) for _ in range(500)]
        for a, b in pairs3:
            m.row(f"{d}Vec3::add", "A", toks(a) + toks(b), toks(gl.vec3_add(P, a, b)))
            m.row(f"{d}Vec3::sub", "A", toks(a) + toks(b), toks(gl.vec3_sub(P, a, b)))
            m.row(f"{d}Vec3::mul", "A", toks(a) + toks(b), toks(gl.vec3_mul(P, a, b)))
            m.row(f"{d}Vec3::cross", "A", toks(a) + toks(b), toks(gl.vec3_cross(P, a, b)))
            m.row(f"{d}Vec3::dot", "A", toks(a) + toks(b), [T(gl.vec3_dot(P, a, b))])
        # Vec3 and a scalar: `* f32` and `/ f32`.
        for a, s in [(a, s) for a in fixed3 for s in scalars] + [(vec(3), comp()) for _ in range(400)]:
            m.row(f"{d}Vec3::mul_scalar", "A", toks(a) + [T(s)], toks(gl.vec3_scale(P, a, s)))
            m.row(f"{d}Vec3::div_scalar", "A", toks(a) + [T(s)], toks(gl.vec3_div(P, a, s)))
        # Vec3 alone: negation, length and the normalizations.
        for a in fixed3 + [vec(3) for _ in range(800)]:
            m.row(f"{d}Vec3::neg", "A", toks(a), toks(gl.vec3_neg(a)))
            m.row(f"{d}Vec3::length", "A", toks(a), [T(gl.vec3_length(P, a))])
            m.row(f"{d}Vec3::length_recip", "A", toks(a), [T(gl.vec3_length_recip(P, a))])
            m.row(f"{d}Vec3::normalize", "A", toks(a), toks(gl.vec3_normalize(P, a)))
            n = gl.vec3_try_normalize(P, a)
            m.row(f"{d}Vec3::try_normalize", "A", toks(a), [g.NONE] if n is None else toks(n))
            m.row(f"{d}Vec3::normalize_or_zero", "A", toks(a), toks(gl.vec3_normalize_or_zero(P, a)))
            m.row(f"{d}Vec3::is_finite", "A", toks(a), [g.b(gl.vec3_is_finite(a))])

        # Vec2: the hull's and the stability margin's operations.
        pairs2 = [(a, b) for a in fixed2 for b in fixed2] + [(vec(2), vec(2)) for _ in range(300)]
        for a, b in pairs2:
            m.row(f"{d}Vec2::add", "A", toks(a) + toks(b), toks(gl.vec2_add(P, a, b)))
            m.row(f"{d}Vec2::sub", "A", toks(a) + toks(b), toks(gl.vec2_sub(P, a, b)))
            m.row(f"{d}Vec2::dot", "A", toks(a) + toks(b), [T(gl.vec2_dot(P, a, b))])
        for a, s in [(a, s) for a in fixed2 for s in scalars[:6]] + [(vec(2), comp()) for _ in range(300)]:
            m.row(f"{d}Vec2::mul_scalar", "A", toks(a) + [T(s)], toks(gl.vec2_scale(P, a, s)))
        for a in fixed2 + [vec(2) for _ in range(400)]:
            m.row(f"{d}Vec2::length", "A", toks(a), [T(gl.vec2_length(P, a))])

        # Vec4: Mat4's columns (the sums and scalings of `Mat4 * Vec4`), is_finite and truncate.
        for a, b in [(a, b) for a in fixed4[:8] for b in fixed4[:8]] + [(vec(4), vec(4)) for _ in range(300)]:
            m.row(f"{d}Vec4::add", "A", toks(a) + toks(b), toks(gl.vec4_add(P, a, b)))
        for a, s in [(a, s) for a in fixed4 for s in scalars[:6]] + [(vec(4), comp()) for _ in range(300)]:
            m.row(f"{d}Vec4::mul_scalar", "A", toks(a) + [T(s)], toks(gl.vec4_scale(P, a, s)))
        for a in fixed4 + [vec(4) for _ in range(300)]:
            m.row(f"{d}Vec4::is_finite", "A", toks(a), [g.b(gl.vec4_is_finite(a))])
            m.row(f"{d}Vec4::truncate", "A", toks(a), toks(gl.vec4_truncate(a)))

        # glam's `math::acos_approx` (slerp's angle): the polynomial at binary32, acos(clamp) at binary64 (src/mathx.cyr);
        # the specials, ±1 and their neighbours inside and out, and seeded draws in [-1, 1], denser near ±1.
        xs = list(sp)
        for e in (1.0, -1.0, 0.0, 0.5, -0.5):
            xs += [R(e), t.next_up(R(e)), t.next_down(R(e))]
        xs += [R(v) for v in (1.5, -1.5, 2.0, -7.0, 0.999, -0.999, 0.7071067811865476, 0.3)]
        xs += [R(rng.uniform(-1.0, 1.0)) for _ in range(600)]
        xs += [R((1.0 - rng.log_uniform(-7, -1)) * (-1.0 if rng.unit() < 0.5 else 1.0)) for _ in range(200)]
        for x in xs:
            m.row(f"glam::{t.ty}::acos_approx", "A", [T(x)], [T(P.acos_approx(x))])

        # ── Quat, Mat3, Mat4 (M1b part 2) ──
        pi = math.pi

        def angle():
            u = rng.unit()
            if u < 0.06:
                return sp[rng.int(0, len(sp) - 1)]
            if u < 0.85:
                return R(rng.uniform(-pi, pi))
            return R(rng.uniform(-8.0 * pi, 8.0 * pi))

        def unit3():
            while True:
                v = tuple(R(rng.uniform(-1.0, 1.0)) for _ in range(3))
                if gl.vec3_dot(P, v, v) > 0.01:
                    return gl.vec3_normalize(P, v)

        def unit_quat():
            if rng.unit() < 0.5:
                return gl.quat_from_axis_angle(P, unit3(), R(rng.uniform(-pi, pi)))
            while True:
                q = tuple(R(rng.uniform(-1.0, 1.0)) for _ in range(4))
                if gl.vec4_dot(P, q, q) > 0.01:
                    return gl.quat_normalize(P, q)

        def any_quat():
            u = rng.unit()
            return unit_quat() if u < 0.6 else vec(4)

        def mat4_rt():
            return gl.mat4_from_rotation_translation(P, unit_quat(), tuple(R(rng.uniform(-3.0, 3.0)) for _ in range(3)))

        def mat4_any():
            return tuple(vec(4) for _ in range(4))

        def flat(mm):
            return [c for col in mm for c in col]

        ident = gl.IDENTITY
        zq, nzq = (0.0, 0.0, 0.0, 0.0), (nz, nz, nz, nz)
        nanq, infq = (NAN, 0.0, 0.0, 1.0), (0.0, INF, 0.0, 1.0)
        fixedq = [ident, zq, nzq, nanq, infq, (0.0, 0.0, 0.0, -1.0), (1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0),
                  (0.0, 0.0, 1.0, 0.0), (R(0.5), R(0.5), R(0.5), R(0.5)), (R(3.0), R(-4.0), R(12.0), R(0.5)),
                  (big, 0.0, 0.0, 1.0), (tiny, tiny, tiny, tiny)]
        half_pi, quarter = R(pi / 2), R(pi / 4)
        special_angles = [0.0, nz, half_pi, -half_pi, R(pi), -R(pi), quarter, R(2 * pi), t.next_up(half_pi),
                          t.next_down(half_pi), INF, NAN, R(1e-6), R(-1e-30)]

        # Constructors from angles.
        for ang in special_angles + [angle() for _ in range(300)]:
            m.row(f"{d}Quat::from_rotation_x", "A", [T(ang)], toks(gl.quat_from_rotation_x(P, ang)))
            m.row(f"{d}Quat::from_rotation_y", "A", [T(ang)], toks(gl.quat_from_rotation_y(P, ang)))
            m.row(f"{d}Quat::from_rotation_z", "A", [T(ang)], toks(gl.quat_from_rotation_z(P, ang)))
        axes = [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0), (0.0, 0.0, 0.0), (NAN, 0.0, 0.0)]
        for ax, ang in [(a, b) for a in axes for b in special_angles] + [(unit3(), angle()) for _ in range(500)] + \
                [(vec(3), angle()) for _ in range(100)]:
            m.row(f"{d}Quat::from_axis_angle", "A", toks(ax) + [T(ang)], toks(gl.quat_from_axis_angle(P, ax, ang)))
        grid = [0.0, nz, half_pi, -half_pi, R(pi), R(0.3)]
        for e in [(a, b, c) for a in grid for b in grid for c in grid] + \
                [(angle(), angle(), angle()) for _ in range(500)]:
            m.row(f"{d}Quat::from_euler", "A", toks(e), toks(gl.quat_from_euler_xyz(P, *e)))

        # to_euler: unit quaternions, the gimbal lock (y within a few ulps of ±π/2, where cy <= 16·EPSILON picks the
        # second branch), and non-unit or special ones.
        tq = list(fixedq) + [unit_quat() for _ in range(500)] + [vec(4) for _ in range(100)]

        def gimbal_quat(yy):
            """An input near the gimbal lock: the quaternion of drawn x and z about y = yy."""
            return gl.quat_from_euler_xyz(P, R(rng.uniform(-pi, pi)), yy, R(rng.uniform(-pi, pi)))
        for _ in range(150):
            yy = half_pi if rng.unit() < 0.5 else -half_pi
            for _ in range(rng.int(0, 3)):
                yy = t.next_up(yy) if rng.unit() < 0.5 else t.next_down(yy)
            tq.append(gimbal_quat(yy))
        tq += [(0.0, R(math.sqrt(0.5)), 0.0, R(math.sqrt(0.5))), (0.0, -R(math.sqrt(0.5)), 0.0, R(math.sqrt(0.5)))]
        lock = 0
        for q in tq:
            mq = gl.mat3_from_quat(P, q)
            cy = P.sqrt(P.r(P.r(mq[0][0] * mq[0][0]) + P.r(mq[1][0] * mq[1][0])))
            lock += not (cy > 16.0 * P.eps)
            m.row(f"{d}Quat::to_euler", "A", toks(q), toks(gl.quat_to_euler_xyz(P, q)))
            m.row(f"{d}Mat3::from_quat", "A", toks(q), toks(flat(mq)))
        if lock < 100:
            raise SystemExit(f"gen: vecmath: only {lock} to_euler rows reach glam's gimbal-lock branch")

        # from_mat3: rotation matrices (every branch), the branch edges, and arbitrary or special matrices.
        branches = [0, 0, 0, 0]
        mats = [gl.mat3_from_quat(P, q) for q in [unit_quat() for _ in range(600)] + list(fixedq)]
        mats += [((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), ((-1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0)),
                 ((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0)), ((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0)),
                 ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)), ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, nz)),
                 ((NAN, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))]
        mats += [tuple(vec(3) for _ in range(3)) for _ in range(100)]
        for mm in mats:
            m22, m00, m11 = mm[2][2], mm[0][0], mm[1][1]
            if m22 <= 0.0:
                branches[0 if P.r(m11 - m00) <= 0.0 else 1] += 1
            elif m22 > 0.0:
                branches[2 if P.r(m11 + m00) <= 0.0 else 3] += 1
            m.row(f"{d}Quat::from_mat3", "A", toks(flat(mm)), toks(gl.quat_from_mat3(P, mm)))
        if min(branches) < 40:
            raise SystemExit(f"gen: vecmath: from_mat3's branches are thin: {branches}")
        for _ in range(100):
            c0, c1, c2 = vec(3), vec(3), vec(3)
            m.row(f"{d}Mat3::from_cols", "A", toks(c0) + toks(c1) + toks(c2), toks(flat(gl.mat3_from_cols(c0, c1, c2))))

        # The quaternion's own arithmetic.
        for q in fixedq + [any_quat() for _ in range(400)]:
            m.row(f"{d}Quat::inverse", "A", toks(q), toks(gl.quat_inverse(q)))
            m.row(f"{d}Quat::normalize", "A", toks(q), toks(gl.quat_normalize(P, q)))
            m.row(f"{d}Quat::is_finite", "A", toks(q), [g.b(gl.quat_is_finite(q))])
        for a, b in [(a, b) for a in fixedq[:8] for b in fixedq[:8]] + [(any_quat(), any_quat()) for _ in range(700)]:
            m.row(f"{d}Quat::mul", "A", toks(a) + toks(b), toks(gl.quat_mul_quat(P, a, b)))
            m.row(f"{d}Quat::dot", "A", toks(a) + toks(b), [T(gl.quat_dot(P, a, b))])
        for q, v in [(q, v) for q in fixedq for v in fixed3[:8]] + [(unit_quat(), vec(3)) for _ in range(600)] + \
                [(any_quat(), vec(3)) for _ in range(150)]:
            m.row(f"{d}Quat::rotate", "A", toks(q) + toks(v), toks(gl.quat_mul_vec3(P, q, v)))

        # slerp: unit pairs, the same rotation (the lerp branch), the opposite sign (the shorter arc), pairs a tiny
        # angle apart that straddle the 1 − EPSILON threshold in this tier, s outside [0, 1], and specials.
        sl = [(unit_quat(), unit_quat(), R(rng.uniform(0.0, 1.0))) for _ in range(500)]
        sl += [(unit_quat(), unit_quat(), R(rng.uniform(-0.5, 1.5))) for _ in range(100)]
        for _ in range(60):
            a = unit_quat()
            s = R(rng.uniform(0.0, 1.0))
            sl += [(a, a, s), (a, gl.quat_neg(P, a), s)]
        lerp_hits = 0

        def near_pair(a, k):
            """An input k radians from a: a turned about a drawn axis."""
            return gl.quat_mul_quat(P, gl.quat_from_axis_angle(P, unit3(), R(k)), a)
        for _ in range(300):
            a = unit_quat()
            k = rng.log_uniform(-9, -1) if t.width == 64 else rng.log_uniform(-5, -1)
            b = near_pair(a, k)
            if rng.unit() < 0.3:
                b = gl.quat_neg(P, b)
            sl.append((a, b, R(rng.uniform(0.0, 1.0))))
        for a, b in [(ident, ident), (ident, (1.0, 0.0, 0.0, 0.0)), (ident, zq), (nanq, ident), (ident, infq)]:
            for s in (0.0, 1.0, R(0.5), nz, NAN):
                sl.append((a, b, s))
        for a, b, s in sl:
            dt = gl.quat_dot(P, a, b)
            lerp_hits += abs(dt) > P.r(1.0 - P.eps)
            m.row(f"{d}Quat::slerp", "A", toks(a) + toks(b) + [T(s)], toks(gl.quat_slerp(P, a, b, s)))
        if lerp_hits < 150:
            raise SystemExit(f"gen: vecmath: only {lerp_hits} slerp rows take the lerp branch")

        # Mat4: the FK transforms (rotation then translation), their products, arbitrary matrices.
        for q, tv in [(q, v) for q in fixedq for v in fixed3[:6]] + [(unit_quat(), vec(3)) for _ in range(400)]:
            m.row(f"{d}Mat4::from_rotation_translation", "A", toks(q) + toks(tv),
                  toks(flat(gl.mat4_from_rotation_translation(P, q, tv))))
        for _ in range(60):
            mm = mat4_rt() if rng.unit() < 0.5 else mat4_any()
            for ci in (0, 1, 2, 3, 4, -1):
                out = toks(gl.mat4_col(mm, ci)) if 0 <= ci <= 3 else [g.NONE]
                m.row(f"{d}Mat4::col", "A", toks(flat(mm)) + [i(ci)], out,
                      None if 0 <= ci <= 3 else "glam panics; the port returns 0 (ADR 002 row 18)")
        pairs4 = [(mat4_rt(), mat4_rt()) for _ in range(400)] + [(mat4_any(), mat4_any()) for _ in range(150)]
        for a, b in pairs4:
            m.row(f"{d}Mat4::mul", "A", toks(flat(a)) + toks(flat(b)), toks(flat(gl.mat4_mul_mat4(P, a, b))))
        for mm, pt in [(mat4_rt(), vec(3)) for _ in range(450)] + [(mat4_any(), vec(3)) for _ in range(150)]:
            m.row(f"{d}Mat4::transform_point3", "A", toks(flat(mm)) + toks(pt),
                  toks(gl.mat4_transform_point3(P, mm, pt)))
    return m


# ── skeleton (M2a part 1a): rust-old/src/skeleton.rs, transcribed ──
# A bone is (id, name bytes, parent or None, length, mass, local_position, local_rotation); a skeleton is its name and
# its list of bones in storage order. Each function below transcribes the Rust method it names, line for line; the
# vector steps go through glam.py at the tier's precision (D15).

def sk_get_bone(bones, bid):
    """`Skeleton::get_bone` (skeleton.rs:108): the bone stored at index id when its id matches, else the first bone
    with that id; its index, or None."""
    if 0 <= bid < len(bones) and bones[bid][0] == bid:
        return bid
    for k, b in enumerate(bones):
        if b[0] == bid:
            return k
    return None


def sk_find_bone(bones, name):
    """`Skeleton::find_bone` (skeleton.rs:97): the first bone with this name, by index, or None."""
    for k, b in enumerate(bones):
        if b[1] == name:
            return k
    return None


def sk_total_mass(T, bones):
    """`Skeleton::total_mass` (skeleton.rs:117): `f32: Sum`, a fold from −0.0 in storage order."""
    s = -0.0
    for b in bones:
        s = T.rnd(s + b[4])
    return s


def sk_roots(bones):
    """`Skeleton::roots` (skeleton.rs:130), by index."""
    return [k for k, b in enumerate(bones) if b[2] is None]


def sk_children(bones, pid):
    """`Skeleton::children` (skeleton.rs:136), by index."""
    return [k for k, b in enumerate(bones) if b[2] == pid]


def sk_chain_to_root(bones, bid):
    """`Skeleton::chain_to_root` (skeleton.rs:151): bone_id, then each parent while the bone has one; once the chain
    is longer than the skeleton (a cycle) the walk stops (1.2.0's `warn!`). Returns (chain, cycle guard fired)."""
    chain, cur = [bid], bid
    while True:
        k = sk_get_bone(bones, cur)
        if k is None or bones[k][2] is None:
            return chain, False
        parent = bones[k][2]
        if len(chain) > len(bones):
            return chain, True
        chain.append(parent)
        cur = parent


def sk_bone_direction(P, bones, bid):
    """`Skeleton::bone_direction` (skeleton.rs:180): the children's normalized offsets summed (glam's Vec3 `Sum`
    folds from ZERO) and normalized; else, with a parent, the inverse local rotation applied to the bone's offset,
    normalized; else +Y. None when no bone has this id."""
    k = sk_get_bone(bones, bid)
    if k is None:
        return None
    s = (0.0, 0.0, 0.0)
    for b in bones:
        if b[2] == bid:
            s = gl.vec3_add(P, s, gl.vec3_normalize_or_zero(P, b[5]))
    d = gl.vec3_try_normalize(P, s)
    if d is not None:
        return d
    bone = bones[k]
    if bone[2] is not None:
        d = gl.vec3_try_normalize(P, gl.quat_mul_vec3(P, gl.quat_inverse(bone[6]), bone[5]))
        if d is not None:
            return d
    return (0.0, 1.0, 0.0)


SK_KINDS = ("duplicate id", "stored before its parent", "parent not found", "invalid length", "invalid mass",
            "non-finite local transform")


def sk_validate(bones):
    """`Skeleton::validate` (skeleton.rs:211): None, or (the variant, the violation's index in SK_KINDS) for the first
    violation in storage order, checked in Rust's order."""
    max_id = max((b[0] for b in bones), default=None)
    seen = [False] * (0 if max_id is None else max_id + 1)
    for b in bones:
        bid = b[0]
        if seen[bid]:
            return ("InvalidSkeleton", 0)
        if b[2] is not None:
            p = b[2]
            if not (p < len(seen) and seen[p]):
                if any(o[0] == p for o in bones):
                    return ("InvalidSkeleton", 1)
                return ("BoneNotFound", 2)
        if not (math.isfinite(b[3]) and b[3] >= 0.0):
            return ("InvalidSkeleton", 3)
        if not (math.isfinite(b[4]) and b[4] >= 0.0):
            return ("InvalidSkeleton", 4)
        if not all(math.isfinite(x) for x in b[5] + b[6]):
            return ("InvalidSkeleton", 5)
        seen[bid] = True
    return None


SK_NAMES = [b"root", b"spine", b"head", b"left_arm", b"right_arm", b"hip", b"thigh", b"shin", b"", "café".encode(),
            "\U0001f9b4 bone".encode(), b"tail", b"spine"]


def sk_fixed():
    """The Rust tests' skeletons (skeleton.rs:267-464), each as (name, bones)."""
    I = (0.0, 0.0, 0.0, 1.0)
    Z = (0.0, 0.0, 0.0)

    def bone(bid, name, parent, length, mass, pos=Z, rot=I):
        return (bid, name, parent, length, mass, pos, rot)

    def test_skeleton():
        return [bone(0, b"root", None, 0.5, 10.0), bone(1, b"spine", 0, 0.4, 8.0, (0.0, 0.5, 0.0)),
                bone(2, b"head", 1, 0.2, 5.0, (0.0, 0.4, 0.0)), bone(3, b"left_arm", 1, 0.6, 4.0, (-0.2, 0.3, 0.0)),
                bone(4, b"right_arm", 1, 0.6, 4.0, (0.2, 0.3, 0.0))]
    out = [(b"test", test_skeleton()), (b"empty", []),
           (b"sparse", [bone(10, b"a", None, 1.0, 1.0), bone(3, b"b", 10, 1.0, 1.0)]),
           (b"cycle", [bone(0, b"a", 1, 1.0, 1.0), bone(1, b"b", 0, 1.0, 1.0)]),
           (b"self", [bone(0, b"a", 0, 1.0, 1.0)]),
           (b"leg", [bone(0, b"hip", None, 0.1, 1.0), bone(1, b"thigh", 0, 0.45, 1.0, (0.0, -0.1, 0.0)),
                     bone(2, b"shin", 1, 0.4, 1.0, (0.0, -0.45, 0.0))]),
           (b"lone", [bone(0, b"a", None, 1.0, 1.0)])]
    dup = test_skeleton()
    dup[2] = (1,) + dup[2][1:]
    missing = test_skeleton()
    missing[2] = missing[2][:2] + (42,) + missing[2][3:]
    order = test_skeleton()
    order[0], order[1] = order[1], order[0]
    nan = test_skeleton()
    nan[1] = nan[1][:4] + (NAN,) + nan[1][5:]
    neg = test_skeleton()
    neg[1] = neg[1][:3] + (-1.0,) + neg[1][4:]
    inf = test_skeleton()
    inf[1] = inf[1][:5] + ((INF, 0.0, 0.0),) + inf[1][6:]
    out += [(b"test", dup), (b"test", missing), (b"test", order), (b"test", nan), (b"test", neg), (b"test", inf)]
    return out


def sk_literal(T, skel):
    """A fixed skeleton at tier T: each finite float is the Rust test's literal text read as rustc reads it at the tier's
    width (D9; Python's repr of the literal is its text), the specials as they are."""
    def lit(x):
        return rs.decimal_to(repr(x), T.width) if math.isfinite(x) else x
    name, bones = skel
    return (name, [(b[0], b[1], b[2], lit(b[3]), lit(b[4]), tuple(lit(x) for x in b[5]), tuple(lit(x) for x in b[6]))
                   for b in bones])


def sk_random(T, rng, mode):
    """A seeded skeleton, by mode: 0 well formed (ids 0 … n − 1 in order, each parent an earlier bone or none); 1
    sparse ids anywhere in 0 … 65535; 2 one structural fault (a duplicate id, a missing parent, a parent stored later,
    a self-parent, a cycle); 3 one bad value (a NaN, infinite, negative or −0 length or mass, a non-finite position or
    rotation component); 4 anything."""
    P = gl.Prec(T.width)
    r = T.rnd

    def val(lo, hi):
        return r(rng.uniform(lo, hi))

    def vec3():
        c = rng.int(0, 9)
        if c == 0:
            return (0.0, 0.0, 0.0)
        if c == 1:
            return (-0.0, 0.0, -0.0)
        if c == 2:
            big = T.max if rng.int(0, 1) else T.sub
            return (r(big), r(big), r(-big))
        return (val(-1, 1), val(-1, 1), val(-1, 1))

    def quat():
        c = rng.int(0, 5)
        if c == 0:
            return (0.0, 0.0, 0.0, 1.0)
        q = (val(-1, 1), val(-1, 1), val(-1, 1), val(-1, 1))
        if c == 5:
            return q
        n = gl.quat_normalize(P, q)
        return n if all(math.isfinite(x) for x in n) else (0.0, 0.0, 0.0, 1.0)

    n = rng.int(0, 10)
    if mode == 1:
        ids = []
        while len(ids) < n:
            x = rng.int(0, 65535) if rng.int(0, 3) else rng.int(0, 12)
            if x not in ids:
                ids.append(x)
    else:
        ids = list(range(n))
    bones = []
    for k in range(n):
        parent = None if k == 0 or rng.int(0, 4) == 0 else ids[rng.int(0, k - 1)]
        name = SK_NAMES[rng.int(0, len(SK_NAMES) - 1)]
        bones.append((ids[k], name, parent, val(0, 1), val(0, 20), vec3(), quat()))
    if n and mode == 2:
        k = rng.int(0, n - 1)
        b = list(bones[k])
        fault = rng.int(0, 4)
        if fault == 0 and n > 1:
            b[0] = bones[rng.int(0, n - 1)][0]
        elif fault == 1:
            b[2] = 65535 if rng.int(0, 1) else 4000
        elif fault == 2 and k + 1 < n:
            b[2] = bones[rng.int(k + 1, n - 1)][0]
        elif fault == 3:
            b[2] = b[0]
        elif n > 1:
            j = rng.int(0, n - 1)
            b[2] = bones[j][0]
            o = list(bones[j])
            o[2] = b[0]
            bones[j] = tuple(o)
        bones[k] = tuple(b)
    if n and mode == 3:
        k = rng.int(0, n - 1)
        b = list(bones[k])
        bad = [NAN, INF, -INF, r(-1.0), -0.0, r(-T.sub), T.max][rng.int(0, 6)]
        which = rng.int(0, 3)
        if which == 0:
            b[3] = bad
        elif which == 1:
            b[4] = bad
        elif which == 2:
            v = list(b[5])
            v[rng.int(0, 2)] = bad
            b[5] = tuple(v)
        else:
            q = list(b[6])
            q[rng.int(0, 3)] = bad
            b[6] = tuple(q)
        bones[k] = tuple(b)
    if mode == 4:
        bones = [(rng.int(0, 12), SK_NAMES[rng.int(0, len(SK_NAMES) - 1)],
                  None if rng.int(0, 3) == 0 else rng.int(0, 12),
                  T.specials()[rng.int(0, 17)] if rng.int(0, 3) == 0 else val(0, 2),
                  T.specials()[rng.int(0, 17)] if rng.int(0, 3) == 0 else val(0, 20), vec3(), quat())
                 for _ in range(n)]
    return (SK_NAMES[rng.int(0, len(SK_NAMES) - 1)], bones)


def skeleton_rows():
    """skeleton.rs's queries (M2a part 1a), in both tiers (`Skeleton::…` at binary32, `Skeleton64::…` at binary64):
    `total_mass`, `get_bone`, `find_bone`, `roots`, `children`, `chain_to_root`, `bone_direction` and `validate`, over
    the Rust tests' skeletons and seeded ones (well formed, sparse ids, structural faults, bad values, anything). A
    skeleton is given as its name, its bone count and each bone's id, name, parent (−1 for none), length, mass, local
    position and local rotation; a bone found is its storage index. Class A: the code of `validate` (its Display text
    is a DEBUG event, D7), the bits of the sums and directions, the indices and ids."""
    m = g.Module("skeleton")
    kinds = [0] * len(SK_KINDS)
    cycles = sparse_fallbacks = 0
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "Skeleton" if T.width == 32 else "Skeleton64"
        rng = Rng(0x736B656C + T.width)  # "skel"
        skels = [sk_literal(T, s) for s in sk_fixed()] + [sk_random(T, rng, k % 5) for k in range(300)]
        for name, bones in skels:
            ins = [g.sb(name), g.v(len(bones))]
            for b in bones:
                ins += [g.i(b[0]), g.sb(b[1]), g.i(-1 if b[2] is None else b[2]), T.tok(b[3]), T.tok(b[4])]
                ins += [T.tok(x) for x in b[5] + b[6]]
            m.row(f"{d}::total_mass", "A", ins, [T.tok(sk_total_mass(T, bones))])
            roots = sk_roots(bones)
            m.row(f"{d}::roots", "A", ins, [g.v(len(roots))] + [g.i(k) for k in roots])
            res = sk_validate(bones)
            if res is not None:
                kinds[res[1]] += 1
            m.row(f"{d}::validate", "A", ins, [g.i(0) if res is None else g.err(res[0])],
                  None if res is None else SK_KINDS[res[1]])
            ids = sorted({b[0] for b in bones} | {b[2] for b in bones if b[2] is not None}) + [0, 7, 65535]
            for bid in ids:
                k = sk_get_bone(bones, bid)
                if k is not None and not (bid < len(bones) and bones[bid][0] == bid):
                    sparse_fallbacks += 1
                m.row(f"{d}::get_bone", "A", ins + [g.i(bid)], [g.NONE if k is None else g.i(k)])
                kids = sk_children(bones, bid)
                m.row(f"{d}::children", "A", ins + [g.i(bid)], [g.v(len(kids))] + [g.i(x) for x in kids])
                chain, cyc = sk_chain_to_root(bones, bid)
                cycles += cyc
                m.row(f"{d}::chain_to_root", "A", ins + [g.i(bid)], [g.v(len(chain))] + [g.i(x) for x in chain],
                      "the parent-cycle guard" if cyc else None)
                dirn = sk_bone_direction(P, bones, bid)
                m.row(f"{d}::bone_direction", "A", ins + [g.i(bid)],
                      [g.NONE] if dirn is None else [T.tok(x) for x in dirn])
            for nm in sorted({b[1] for b in bones}) + [b"missing", b""]:
                k = sk_find_bone(bones, nm)
                m.row(f"{d}::find_bone", "A", ins + [g.sb(nm)], [g.NONE if k is None else g.i(k)])
    # Coverage floors: each violation, the cycle guard and get_bone's scan stay exercised as the seeds change.
    for kind, count in zip(SK_KINDS, kinds):
        if count < 10:
            raise SystemExit(f"gen: skeleton rows reach `{kind}` only {count} times")
    if cycles < 20 or sparse_fallbacks < 100:
        raise SystemExit(f"gen: skeleton rows reach the cycle guard {cycles} times, get_bone's scan {sparse_fallbacks}")
    return m



# ── the skeleton's text (M2a part 1b): serde's derive and Rust's derived Debug on skeleton.rs's types ──

BONE_FIELDS = ["id", "name", "parent", "length", "mass", "local_position", "local_rotation"]


def sk_bone_tokens(T, b):
    """A bone as row tokens: id, name, parent (−1 for none), length, mass, position (3), rotation (4)."""
    return ([g.i(b[0]), g.sb(b[1]), g.i(-1 if b[2] is None else b[2]), T.tok(b[3]), T.tok(b[4])]
            + [T.tok(x) for x in b[5] + b[6]])


def sk_skeleton_tokens(T, name, bones):
    """A skeleton as row tokens: its name, its bone count, each bone's tokens."""
    out = [g.sb(name), g.v(len(bones))]
    for b in bones:
        out += sk_bone_tokens(T, b)
    return out


def json_bone_text(b, width):
    """serde_json's text of a Bone: its fields in declaration order, `BoneId` a bare number, `None` `null`, glam's
    arrays."""
    f = rs.json_float
    return ("{" + f'"id":{b[0]},"name":' + json_str(rs.from_utf8_lossy(b[1])) + ',"parent":'
            + ("null" if b[2] is None else str(b[2])) + f',"length":{f(b[3], width)},"mass":{f(b[4], width)}'
            + ',"local_position":[' + ",".join(f(x, width) for x in b[5]) + "]"
            + ',"local_rotation":[' + ",".join(f(x, width) for x in b[6]) + "]}")


def json_skeleton_text(name, bones, width):
    """serde_json's text of a Skeleton: `{"name":…,"bones":[…]}`."""
    return ('{"name":' + json_str(rs.from_utf8_lossy(name)) + ',"bones":['
            + ",".join(json_bone_text(b, width) for b in bones) + "]}")


def json_node_bone(v, width):
    """A Bone from a node, as serde's derive reads one, or None. `parent` (an Option) may be left out or `null`."""
    f = serde_struct_opt(v, BONE_FIELDS, {"parent"})
    if f is None:
        return None
    bid = json_node_uint(f[0], 65535)
    name = f[1].encode("utf-8") if isinstance(f[1], str) else None
    if f[2] is MISSING or f[2] is None:
        parent, ok = None, True
    else:
        parent = json_node_uint(f[2], 65535)
        ok = parent is not None
    length, mass = json_node_float(f[3], width), json_node_float(f[4], width)
    pos, rot = json_node_floats(f[5], 3, width), json_node_floats(f[6], 4, width)
    if bid is None or name is None or not ok or None in (length, mass, pos, rot):
        return None
    return (bid, name, parent, length, mass, pos, rot)


def json_read_bone(doc, width):
    """A Bone document, or None."""
    try:
        v = json_value(doc)
    except JsonRefused:
        return None
    return json_node_bone(v, width)


def json_read_skeleton(doc, width):
    """A Skeleton document, or None: `{"name":…,"bones":[…]}` (or the two-element array), every bone as
    json_node_bone reads it. No validation: 1.2.0's derive reads any skeleton (ADR 004 point 4)."""
    try:
        v = json_value(doc)
    except JsonRefused:
        return None
    f = serde_struct(v, ["name", "bones"])
    if f is None or not isinstance(f[0], str) or not isinstance(f[1], list):
        return None
    bones = [json_node_bone(b, width) for b in f[1]]
    if any(b is None for b in bones):
        return None
    return (f[0].encode("utf-8"), bones)


def json_bone_variants(b, width, rng):
    """Other texts of one bone that serde reads the same, and edits it refuses: `parent` left out, the fields reordered,
    an unknown member, the sequence form, extra whitespace; then a missing field, an id or parent past u16, a float
    id, a name that is no string, a vector of the wrong length, a repeated key, a field twice through the sequence."""
    f = rs.json_float
    pos = "[" + ",".join(f(x, width) for x in b[5]) + "]"
    rot = "[" + ",".join(f(x, width) for x in b[6]) + "]"
    name = json_str(rs.from_utf8_lossy(b[1]))
    par = "null" if b[2] is None else str(b[2])
    fields = [("id", str(b[0])), ("name", name), ("parent", par), ("length", f(b[3], width)),
              ("mass", f(b[4], width)), ("local_position", pos), ("local_rotation", rot)]

    def obj(fs):
        return "{" + ",".join(f'"{k}":{v}' for k, v in fs) + "}"
    out = []
    if b[2] is None:
        out.append(obj([x for x in fields if x[0] != "parent"]))
    order = fields[:]
    order.reverse()
    out.append(obj(order))
    out.append(obj(fields[:3] + [("extra", '{"nested":[1,2,{"x":null}]}')] + fields[3:]))
    out.append("[" + ",".join(v for _, v in fields) + "]")
    out.append(" {\n  " + ",\n  ".join(f'"{k}" : {v}' for k, v in fields) + "\n} ")
    k = rng.int(0, 6)
    if fields[k][0] != "parent":
        out.append(obj(fields[:k] + fields[k + 1:]))
    out.append(obj([("id", "65536")] + fields[1:]))
    out.append(obj(fields[:2] + [("parent", "65536")] + fields[3:]))
    out.append(obj([("id", "1.0")] + fields[1:]))
    out.append(obj(fields[:1] + [("name", "7")] + fields[2:]))
    out.append(obj(fields[:5] + [("local_position", "[1.0,2.0]")] + fields[6:]))
    out.append(obj(fields + [("id", "3")]))
    out.append("[" + ",".join(v for _, v in fields[:6]) + "]")
    out.append(obj(fields[:2] + [("parent", "-1")] + fields[3:]))
    return out


def skeleton_json_rows(m, rng):
    """The skeleton's JSON (M2a part 1b): `BoneId` both ways (a bare u16), and `Bone` and `Skeleton` both ways in
    each tier (`json::Bone::…` / `json::Bone64::…`), on the Rust tests' skeletons and seeded ones. A reader's row
    gives the value it reads (a bone's tokens; a skeleton's name, count and bones) or Err(Deserialize)."""
    for n in (0, 1, 7, 255, 4096, 65535):
        m.row("json::BoneId::to_json", "A", [g.i(n)], [g.s(str(n))])
    for doc in [b"0", b"3", b"65535", b"65536", b"-1", b"-0", b"1.0", b"1e2", b" 7 ", b"null", b"[3]", b'"3"', b"{}",
                b"", b"18446744073709551616", b"00", b"3 4"]:
        v = json_node_uint_doc(doc, 65535)
        m.row("json::BoneId::from_json", "A", [g.sb(doc)], [g.err("Deserialize") if v is None else g.i(v)])
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        skels = [sk_literal(T, s) for s in sk_fixed()] + [sk_random(T, rng, k % 5) for k in range(60)]
        for name, bones in skels:
            text = json_skeleton_text(name, bones, T.width)
            m.row(f"json::Skeleton{d}::to_json", "A", sk_skeleton_tokens(T, name, bones), [g.s(text)])
            docs = [text.encode()]
            if bones:
                docs.append(("[" + json_str(rs.from_utf8_lossy(name)) + ",["
                             + ",".join(json_bone_text(b, T.width) for b in bones) + "]]").encode())
                docs.append(text[:-2].encode() + b",{}]}")
            docs += [('{"bones":[],"name":' + json_str(rs.from_utf8_lossy(name)) + ',"x":1}').encode(),
                     b'{"name":"a"}', b'{"name":"a","bones":{}}', b'{"name":7,"bones":[]}', b'["a"]']
            for doc in docs:
                r = json_read_skeleton(doc, T.width)
                m.row(f"json::Skeleton{d}::from_json", "A", [g.sb(doc)],
                      [g.err("Deserialize")] if r is None else sk_skeleton_tokens(T, r[0], r[1]))
            for b in bones:
                text_b = json_bone_text(b, T.width)
                m.row(f"json::Bone{d}::to_json", "A", sk_bone_tokens(T, b), [g.s(text_b)])
                for doc in [text_b] + json_bone_variants(b, T.width, rng):
                    r = json_read_bone(doc.encode(), T.width)
                    m.row(f"json::Bone{d}::from_json", "A", [g.sb(doc.encode())],
                          [g.err("Deserialize")] if r is None else sk_bone_tokens(T, r))


def json_node_uint_doc(doc, maxv):
    """A `u16` document (BoneId's newtype: serde_json reads the bare inner value), or None."""
    v = json_read_uint(doc, 64)
    return v if v is not None and v <= maxv else None


def sk_bone_value(b, width):
    """A Bone as rustsrc.debug_render's value: the derive's struct, glam's types under the tier's names."""
    kind = "f32" if width == 32 else "f64"
    parent = ("unit", "None") if b[2] is None else ("tuple", "Some", [("tuple", "BoneId", [("int", b[2])])])
    return ("struct", "Bone", [("id", ("tuple", "BoneId", [("int", b[0])])),
                               ("name", ("str", rs.from_utf8_lossy(b[1]))), ("parent", parent),
                               ("length", (kind, b[3])), ("mass", (kind, b[4])),
                               ("local_position", ("tuple", glam_name("Vec3", width), [(kind, x) for x in b[5]])),
                               ("local_rotation", ("tuple", glam_name("Quat", width), [(kind, x) for x in b[6]]))])


def skeleton_debug_rows(both, rng):
    """The skeleton's Debug (M2a part 1b), through src/skeleton.cyr's writers: `Bone` in the f64 tier (`Debug<Bone64>`,
    glam's `DVec3` / `DQuat` inside; the f32 tier's `Debug<Bone>` rows date from M1a) and `Skeleton` in both
    (`Skeleton { name: …, bones: [Bone { … }, …] }`), on the Rust tests' skeletons and small seeded ones."""
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        skels = [sk_literal(T, s) for s in sk_fixed()[:7]] + [sk_random(T, rng, k % 5) for k in range(12)]
        for name, bones in skels:
            bones = bones[:4]
            both(f"Debug<Skeleton{d}>", sk_skeleton_tokens(T, name, bones),
                 ("struct", "Skeleton", [("name", ("str", rs.from_utf8_lossy(name))),
                                         ("bones", ("list", [sk_bone_value(b, T.width) for b in bones]))]))
            if T.width == 64:
                for b in bones:
                    both("Debug<Bone64>", sk_bone_tokens(T, b), sk_bone_value(b, T.width))



# ── joint (M2a part 2a): rust-old/src/joint.rs, transcribed ──
# An axis limit is (min_rad, max_rad); joint limits are three axes, each None or a limit; a joint is (name, joint
# type, parent, child, limits, stiffness, damping).

JT_DOF = {0: 3, 1: 1, 2: 1, 3: 2, 4: 0, 5: 2}   # JointType::degrees_of_freedom (joint.rs:19), by member index
JT_FIXED = 4


def jt_to_radians(T, x):
    """`f32::to_radians` (one product by core's folded RADS_PER_DEG)."""
    return T.rnd(x * RADS_PER_DEG[T.width])


def axis_new(T, min_deg, max_deg):
    """`AxisLimit::new` (joint.rs:40)."""
    return (jt_to_radians(T, min_deg), jt_to_radians(T, max_deg))


def axis_clamp(lim, angle):
    """`AxisLimit::clamp` (joint.rs:55): a NaN bound open on its side, bounds out of order swapped, a NaN angle read
    as 0, then `angle.max(lo).min(hi)`."""
    lo = -INF if lim[0] != lim[0] else lim[0]
    hi = INF if lim[1] != lim[1] else lim[1]
    if not lo <= hi:
        lo, hi = hi, lo
    a = 0.0 if angle != angle else angle
    return rmin(rmax(a, lo), hi)


def axis_range_degrees(T, lim):
    """`AxisLimit::range_degrees` (joint.rs:74)."""
    return T.rnd(T.rnd(lim[1] - lim[0]) * PIS_IN_180[T.width])


def limits_clamp_rotation(P, lims, q):
    """`JointLimits::clamp_rotation` (joint.rs:113): XYZ Euler angles, each limited axis clamped, recomposed."""
    e = gl.quat_to_euler_xyz(P, q)
    c = [axis_clamp(lim, a) if lim is not None else a for lim, a in zip(lims, e)]
    return gl.quat_from_euler_xyz(P, *c)


def limits_violation(T, P, lims, q):
    """`JointLimits::violation` (joint.rs:126): Σ |a − clamp(a)| over the limited axes, from +0, in order x, y, z."""
    e = gl.quat_to_euler_xyz(P, q)
    total = 0.0
    for lim, a in zip(lims, e):
        if lim is not None:
            total = T.rnd(total + abs(T.rnd(a - axis_clamp(lim, a))))
    return total


def joint_clamp_rotation(P, jtype, lims, q):
    """`Joint::clamp_rotation` (joint.rs:178): the identity for a fixed joint."""
    return gl.IDENTITY if jtype == JT_FIXED else limits_clamp_rotation(P, lims, q)


def joint_violation(T, P, jtype, lims, q):
    """`Joint::violation` (joint.rs:192): for a fixed joint 2·acos(min(|w|, 1))."""
    if jtype == JT_FIXED:
        return T.rnd(2.0 * T.acos(rmin(abs(q[3]), 1.0)))
    return limits_violation(T, P, lims, q)


def joint_preset(T, ctor, parent, child):
    """`Joint::human_knee` / `human_shoulder`, from joint.rs's literals (module_data's flattening) and the calls they
    feed: (name, type, parent, child, limits, stiffness, damping)."""
    d = {base.split(ctor.upper() + "_", 1)[1]: (kind, val) for base, kind, val in preset_data("joint", "Joint", ctor)}

    def f(key):
        return rs.decimal_to(d[key][1], T.width)
    if "LIMITS_MIN_DEG" in d:
        lims = (axis_new(T, f("LIMITS_MIN_DEG"), f("LIMITS_MAX_DEG")), None, None)
    else:
        lims = tuple(axis_new(T, f(f"LIMITS_{a}_MIN_DEG"), f(f"LIMITS_{a}_MAX_DEG")) for a in "XYZ")
    sat = lambda x: max(0, min(65535, x))  # noqa: E731
    return (d["NAME"][1].encode(), d["JOINT_TYPE"][1], sat(parent), sat(child), lims, f("STIFFNESS"), f("DAMPING"))


def jt_limits_tokens(T, lims):
    """Limits as row tokens: per axis its presence (i:0 / i:1) and two floats (0 when absent)."""
    out = []
    for lim in lims:
        out += [g.i(0), T.tok(0.0), T.tok(0.0)] if lim is None else [g.i(1), T.tok(lim[0]), T.tok(lim[1])]
    return out


def jt_limits_out(T, lims):
    """Limits as output tokens: per axis None, or its two bounds."""
    out = []
    for lim in lims:
        out += [g.NONE] if lim is None else [T.tok(lim[0]), T.tok(lim[1])]
    return out


def joint_rows():
    """joint.rs (M2a part 2a), both tiers (`AxisLimit::…` / `AxisLimit64::…`, `JointLimits…`, `Joint…`): the degrees of
    freedom of every member (and of a value that is none); AxisLimit's constructor, clamp and range over every kind of
    bound (NaN, inverted, infinite, equal, ±0) and angle; JointLimits' hinge, clamp_rotation and violation, and Joint's
    presets, clamp_rotation and violation (fixed joints too) over rotations inside and outside the limits, near gimbal
    lock, unnormalized and with NaN. Class A: glam's Euler path at the tier's precision (D15), `acos` correctly rounded."""
    m = g.Module("joint")
    for k in range(-1, 8):
        m.row("JointType::degrees_of_freedom", "A", [g.i(k)], [g.i(JT_DOF.get(k, -1))],
              None if k in JT_DOF else "no member: -1")
    nan_bounds = inverted = fixed = gimbal = viol = 0
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        rng = Rng(0x6A6F696E + T.width)  # "join"
        r = T.rnd
        degs = [0.0, -0.0, 90.0, -90.0, 135.0, 180.0, -180.0, 45.0, -45.0, 1e-30, 360.0, 720.0, 1e30]
        for a in degs:
            for b in degs[:8]:
                lo, hi = r(a), r(b)
                m.row(f"AxisLimit{d}::new", "A", [T.tok(lo), T.tok(hi)], [T.tok(x) for x in axis_new(T, lo, hi)])
                m.row(f"JointLimits{d}::hinge", "A", [T.tok(lo), T.tok(hi)],
                      jt_limits_out(T, (axis_new(T, lo, hi), None, None)))
        specials = [NAN, INF, -INF, 0.0, -0.0, r(1.5707964), r(-1.5707964), r(3.1415927), r(-0.5), r(2.0)]

        def bound():
            k = rng.int(0, 5)
            if k == 0:
                return specials[rng.int(0, len(specials) - 1)]
            return r(rng.uniform(-3.5, 3.5))

        def angle():
            k = rng.int(0, 4)
            if k == 0:
                return specials[rng.int(0, len(specials) - 1)]
            return r(rng.uniform(-4.0, 4.0))
        lims_pool = [(bound(), bound()) for _ in range(400)] + [(lo, hi) for lo in specials for hi in specials]
        for lim in lims_pool:
            nan_bounds += lim[0] != lim[0] or lim[1] != lim[1]
            inverted += lim[0] > lim[1]
            for a in [angle() for _ in range(3)] + [lim[0], lim[1], NAN]:
                m.row(f"AxisLimit{d}::clamp", "A", [T.tok(lim[0]), T.tok(lim[1]), T.tok(a)],
                      [T.tok(axis_clamp(lim, a))])
            m.row(f"AxisLimit{d}::range_degrees", "A", [T.tok(lim[0]), T.tok(lim[1])],
                  [T.tok(axis_range_degrees(T, lim))])

        def quat():
            k = rng.int(0, 9)
            if k <= 3:   # from Euler angles inside and beyond the usual ranges
                return gl.quat_from_euler_xyz(P, angle(), r(rng.uniform(-1.6, 1.6)), angle())
            if k == 4:   # near gimbal lock (y = ±π/2)
                return gl.quat_from_euler_xyz(P, angle(), r(1.5707964 * (1 if rng.int(0, 1) else -1)), angle())
            if k == 5:
                return [gl.IDENTITY, (0.0, 0.0, 0.0, -1.0), (-0.0, -0.0, -0.0, 1.0)][rng.int(0, 2)]
            if k == 6:   # unnormalized
                return tuple(r(rng.uniform(-2.0, 2.0)) for _ in range(4))
            if k == 7:   # a NaN or infinite component
                q = [r(rng.uniform(-1.0, 1.0)) for _ in range(4)]
                q[rng.int(0, 3)] = [NAN, INF, -INF][rng.int(0, 2)]
                return tuple(q)
            return gl.quat_from_axis_angle(P, gl.vec3_normalize(P, (r(rng.uniform(-1, 1)), r(rng.uniform(-1, 1)), 0.5)),
                                           r(rng.uniform(-6.3, 6.3)))

        def limits():
            k = rng.int(0, 5)
            if k == 0:
                return (None, None, None)
            if k == 1:
                return (axis_new(T, r(rng.uniform(-90, 0)), r(rng.uniform(0, 180))), None, None)
            return tuple(None if rng.int(0, 3) == 0 else (bound(), bound()) for _ in range(3))
        for _ in range(900):
            lims = limits()
            q = quat()
            gimbal += abs(abs(gl.quat_to_euler_xyz(P, q)[1]) - 1.5707964) < 1e-3 if all(x == x for x in q) else 0
            ins = jt_limits_tokens(T, lims) + [T.tok(x) for x in q]
            m.row(f"JointLimits{d}::clamp_rotation", "A", ins, [T.tok(x) for x in limits_clamp_rotation(P, lims, q)])
            v = limits_violation(T, P, lims, q)
            viol += v > 0
            m.row(f"JointLimits{d}::violation", "A", ins, [T.tok(v)])
            jtype = rng.int(0, 6)
            fixed += jtype == JT_FIXED
            jins = [g.i(jtype)] + ins
            m.row(f"Joint{d}::clamp_rotation", "A", jins, [T.tok(x) for x in joint_clamp_rotation(P, jtype, lims, q)])
            m.row(f"Joint{d}::violation", "A", jins, [T.tok(joint_violation(T, P, jtype, lims, q))])
        for ctor in ("human_knee", "human_shoulder"):
            for parent, child in [(0, 1), (7, 8), (65535, 0), (-3, 70000)]:
                j = joint_preset(T, ctor, parent, child)
                m.row(f"Joint{d}::{ctor}", "A", [g.i(parent), g.i(child)],
                      [g.sb(j[0]), g.i(j[1]), g.i(j[2]), g.i(j[3])] + jt_limits_out(T, j[4]) + [T.tok(j[5]), T.tok(j[6])])
    if nan_bounds < 50 or inverted < 100 or fixed < 100 or gimbal < 20 or viol < 300:
        raise SystemExit(f"gen: joint rows: NaN bounds {nan_bounds}, inverted {inverted}, fixed {fixed}, "
                         f"gimbal {gimbal}, violations {viol}")
    return m



# ── the joint's text (M2a part 2b): serde's derive and Rust's derived Debug on joint.rs's types ──

AXIS_FIELDS = ["min_rad", "max_rad"]
LIMITS_FIELDS = ["x", "y", "z"]
JOINT_FIELDS = ["name", "joint_type", "parent_bone", "child_bone", "limits", "stiffness", "damping"]


def jt_names():
    """JointType's variant names in declaration order, read from joint.rs."""
    body = rs.block(rs.module_src("joint"), r"pub enum JointType\b[^{]*\{")
    return re.findall(r"^\s*(\w+)\s*,", body[1:-1], re.M)


def json_axis_text(lim, width):
    f = rs.json_float
    return '{"min_rad":' + f(lim[0], width) + ',"max_rad":' + f(lim[1], width) + "}"


def json_limits_text(lims, width):
    return "{" + ",".join(f'"{k}":' + ("null" if lim is None else json_axis_text(lim, width))
                          for k, lim in zip(LIMITS_FIELDS, lims)) + "}"


def json_joint_text(j, width):
    """serde_json's text of a Joint (name, type, parent, child, limits, stiffness, damping)."""
    f = rs.json_float
    return ('{"name":' + json_str(rs.from_utf8_lossy(j[0])) + f',"joint_type":"{jt_names()[j[1]]}"'
            + f',"parent_bone":{j[2]},"child_bone":{j[3]},"limits":' + json_limits_text(j[4], width)
            + f',"stiffness":{f(j[5], width)},"damping":{f(j[6], width)}' + "}")


def json_node_axis(v, width):
    """An AxisLimit from a node, or None."""
    f = serde_struct(v, AXIS_FIELDS)
    if f is None:
        return None
    lo, hi = json_node_float(f[0], width), json_node_float(f[1], width)
    return None if lo is None or hi is None else (lo, hi)


def json_node_limits(v, width):
    """JointLimits from a node (each axis `null`, left out, or an AxisLimit), or None when serde refuses it."""
    f = serde_struct_opt(v, LIMITS_FIELDS, set(LIMITS_FIELDS))
    if f is None:
        return None
    out = []
    for node in f:
        if node is MISSING or node is None:
            out.append(None)
        else:
            lim = json_node_axis(node, width)
            if lim is None:
                return None
            out.append(lim)
    return tuple(out)


def json_node_joint(v, width):
    """A Joint from a node, as serde's derive reads one, or None."""
    f = serde_struct(v, JOINT_FIELDS)
    if f is None:
        return None
    name = f[0].encode("utf-8") if isinstance(f[0], str) else None
    kind = serde_unit(f[1], jt_names())
    parent, child = json_node_uint(f[2], 65535), json_node_uint(f[3], 65535)
    lims = json_node_limits(f[4], width)
    k, c = json_node_float(f[5], width), json_node_float(f[6], width)
    if None in (name, kind, parent, child, lims, k, c):
        return None
    return (name, kind, parent, child, lims, k, c)


def json_read_node(doc, read, width):
    """A document read by one of the node readers, or None."""
    try:
        v = json_value(doc)
    except JsonRefused:
        return None
    return read(v, width)


def jt_joint_tokens(T, j):
    return [g.sb(j[0]), g.i(j[1]), g.i(j[2]), g.i(j[3])] + jt_limits_tokens(T, j[4]) + [T.tok(j[5]), T.tok(j[6])]


def jt_joint_out(T, j):
    return [g.sb(j[0]), g.i(j[1]), g.i(j[2]), g.i(j[3])] + jt_limits_out(T, j[4]) + [T.tok(j[5]), T.tok(j[6])]


def jt_draws(T, rng):
    """Axis limits, joint limits and joints to write and read: the presets, specials, and seeded ones."""
    r = T.rnd
    specials = [NAN, INF, -INF, 0.0, -0.0, r(1.5707964), r(-1.0471976), r(3.1415927), r(0.1), r(1e-40), r(3e38)]

    def val():
        return specials[rng.int(0, len(specials) - 1)] if rng.int(0, 3) == 0 else r(rng.uniform(-3.5, 3.5))
    axes = [(val(), val()) for _ in range(60)]
    limits = [(None, None, None)] + [tuple(None if rng.int(0, 2) == 0 else (val(), val()) for _ in range(3))
                                     for _ in range(60)]
    joints = [joint_preset(T, c, 0, 1) for c in ("human_knee", "human_shoulder")]
    names = [b"knee", b"", b"wrist", "épaule".encode(), b'say "x"']
    for _ in range(40):
        joints.append((names[rng.int(0, len(names) - 1)], rng.int(0, 5), rng.int(0, 65535), rng.int(0, 20),
                       limits[rng.int(0, len(limits) - 1)], val(), val()))
    return axes, limits, joints


def joint_json_rows(m, rng):
    """The joint's JSON (M2a part 2b): `JointType` both ways (shared), and `AxisLimit`, `JointLimits` and `Joint` both
    ways in each tier (`json::AxisLimit::…` / `json::AxisLimit64::…`). A reader's row gives the value it reads or
    Err(Deserialize)."""
    names = jt_names()
    for k, nm in enumerate(names):
        m.row("json::JointType::to_json", "A", [g.i(k)], [g.s(f'"{nm}"')])
    docs = [f'"{nm}"'.encode() for nm in names] + [f'{{"{nm}":null}}'.encode() for nm in names]
    docs += [b'"hinge"', b'"HINGE"', b'"Knee"', b"1", b"null", b'{"Hinge":1}', b'{"Hinge":null,"Ball":null}', b"[]",
             b' "Hinge" ', b"{}", b'["Hinge"]', b'""']
    for doc in docs:
        v = json_read_node(doc, lambda node, w: serde_unit(node, names), 32)
        m.row("json::JointType::from_json", "A", [g.sb(doc)], [g.err("Deserialize") if v is None else g.i(v)])
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        w = T.width
        axes, limits, joints = jt_draws(T, rng)
        for lim in axes:
            text = json_axis_text(lim, w)
            m.row(f"json::AxisLimit{d}::to_json", "A", [T.tok(lim[0]), T.tok(lim[1])], [g.s(text)])
            f = rs.json_float
            for doc in [text, '{"max_rad":' + f(lim[1], w) + ',"min_rad":' + f(lim[0], w) + "}",
                        "[" + f(lim[0], w) + "," + f(lim[1], w) + "]", '{"min_rad":1}', '{"min_rad":1,"max_rad":2,"x":3}',
                        '{"min_rad":null,"max_rad":2}', "[1]"]:
                r = json_read_node(doc.encode(), json_node_axis, w)
                m.row(f"json::AxisLimit{d}::from_json", "A", [g.sb(doc.encode())],
                      [g.err("Deserialize")] if r is None else [T.tok(r[0]), T.tok(r[1])])
        for lims in limits:
            text = json_limits_text(lims, w)
            m.row(f"json::JointLimits{d}::to_json", "A", jt_limits_tokens(T, lims), [g.s(text)])
            parts = [("null" if lim is None else json_axis_text(lim, w)) for lim in lims]
            variants = [text, "{" + ",".join(f'"{k}":{p}' for k, p in zip(LIMITS_FIELDS, parts) if p != "null") + "}",
                        "[" + ",".join(parts) + "]", "[" + ",".join(parts[:2]) + "]", '{"x":[1,2],"w":7}',
                        '{"x":{"min_rad":1}}', '{"x":7}']
            for doc in variants:
                r = json_read_node(doc.encode(), json_node_limits, w)
                m.row(f"json::JointLimits{d}::from_json", "A", [g.sb(doc.encode())],
                      [g.err("Deserialize")] if r is None else jt_limits_out(T, r))
        for j in joints:
            text = json_joint_text(j, w)
            m.row(f"json::Joint{d}::to_json", "A", jt_joint_tokens(T, j), [g.s(text)])
            fields = [("name", json_str(rs.from_utf8_lossy(j[0]))), ("joint_type", f'"{names[j[1]]}"'),
                      ("parent_bone", str(j[2])), ("child_bone", str(j[3])), ("limits", json_limits_text(j[4], w)),
                      ("stiffness", rs.json_float(j[5], w)), ("damping", rs.json_float(j[6], w))]

            def obj(fs):
                return "{" + ",".join(f'"{k}":{v}' for k, v in fs) + "}"
            variants = [text, obj(fields[::-1]), obj(fields[:4] + [("extra", "[1,{}]")] + fields[4:]),
                        "[" + ",".join(v for _, v in fields) + "]", obj(fields[:4] + fields[5:]),
                        obj(fields[:1] + [("joint_type", '"Elbow"')] + fields[2:]),
                        obj(fields[:1] + [("joint_type", '{"Fixed":null}')] + fields[2:]),
                        obj(fields[:2] + [("parent_bone", "65536")] + fields[3:]),
                        obj(fields[:4] + [("limits", "{}")] + fields[5:]),
                        obj(fields[:5] + [("stiffness", "null")] + fields[6:])]
            for doc in variants:
                r = json_read_node(doc.encode(), json_node_joint, w)
                m.row(f"json::Joint{d}::from_json", "A", [g.sb(doc.encode())],
                      [g.err("Deserialize")] if r is None else jt_joint_out(T, r))


# What a member the type does not have may hold (ADR 004). serde_json skips it unread, so it reads each document but the
# malformed ones; sharira refuses three of the kinds it reads (SKIPPED_GAPS).
SKIPPED_MEMBERS = [
    b'{"a":1,"a":2}', b'1,"x":2', b'[{"min_rad":1,"min_rad":2}]', b'{"x":{"":0,"":0}}',            # repeated keys
    b"1e400", b"[-1e400,1e1000000,-1e-1000000]", b"18446744073709551616", b"-9223372036854775809",  # past every type
    b"[" * 127 + b"]" * 127, b"[" * 128 + b"]" * 128, b"[" * 511 + b"]" * 511, b"[" * 512 + b"]" * 512,
    b'{"":' * 511 + b"0" + b"}" * 511, b'{"":' * 512 + b"0" + b"}" * 512,                            # nesting
    b'"\\ud83d\\ude00"', b'"\\ud83d"', b'"\\ude00"', b'{"\\ud800":0}',                           # surrogates
    b'"\xe2\x82\xac"', b'"\xff"', b'{"\xc0\xaf":0}', b'["a","\xed\xa0\x80"]', b'0,"\xff":0',        # UTF-8 or not
    b'"\x7f"', b'"\x01"', b'"\\u0001"', b"01", b"[1,]", b"nul", b'"\\x"', b"",                      # malformed, or not
]


def skipped_json_rows(m):
    """SKIPPED_MEMBERS as an unknown member of an AxisLimit, after its fields and between them, in both tiers; then a
    field named again, which refuses whatever the member holds. Class A."""
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        docs = [b'{"min_rad":-0.5,"max_rad":1.25,"x":' + x + b"}" for x in SKIPPED_MEMBERS]
        docs += [b'{"min_rad":-0.5,"x":' + x + b',"max_rad":1.25}' for x in SKIPPED_MEMBERS]
        docs += [b'{"min_rad":-0.5,"max_rad":1.25,"x":{"a":1,"a":2},"min_rad":-0.5}',
                 b'{"max_rad":1.25,"max_rad":1.25,"min_rad":-0.5}']
        for doc in docs:
            r = json_read_node(doc, json_node_axis, T.width)
            m.row(f"json::AxisLimit{d}::from_json", "A", [g.sb(doc)],
                  [g.err("Deserialize")] if r is None else [T.tok(r[0]), T.tok(r[1])], "an unread member")


def jt_axis_value(lim, width):
    kind = "f32" if width == 32 else "f64"
    return ("struct", "AxisLimit", [("min_rad", (kind, lim[0])), ("max_rad", (kind, lim[1]))])


def jt_limits_value(lims, width):
    return ("struct", "JointLimits",
            [(k, ("unit", "None") if lim is None else ("tuple", "Some", [jt_axis_value(lim, width)]))
             for k, lim in zip(LIMITS_FIELDS, lims)])


def jt_joint_value(j, width):
    kind = "f32" if width == 32 else "f64"
    return ("struct", "Joint", [("name", ("str", rs.from_utf8_lossy(j[0]))), ("joint_type", ("unit", jt_names()[j[1]])),
                                ("parent_bone", ("tuple", "BoneId", [("int", j[2])])),
                                ("child_bone", ("tuple", "BoneId", [("int", j[3])])),
                                ("limits", jt_limits_value(j[4], width)),
                                ("stiffness", (kind, j[5])), ("damping", (kind, j[6]))])


def joint_debug_rows(both, rng):
    """The joint's Debug (M2a part 2b): `JointType`'s names, and `AxisLimit`, `JointLimits` and `Joint` in each tier
    (`Debug<Joint>` / `Debug<Joint64>`), nested to three levels."""
    for k, nm in enumerate(jt_names()):
        both("Debug<JointType>", [g.i(k)], ("unit", nm))
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        axes, limits, joints = jt_draws(T, rng)
        for lim in axes[:12]:
            both(f"Debug<AxisLimit{d}>", [T.tok(lim[0]), T.tok(lim[1])], jt_axis_value(lim, T.width))
        for lims in limits[:16]:
            both(f"Debug<JointLimits{d}>", jt_limits_tokens(T, lims), jt_limits_value(lims, T.width))
        for j in joints[:16]:
            both(f"Debug<Joint{d}>", jt_joint_tokens(T, j), jt_joint_value(j, T.width))



# ── pose (M2a part 3): rust-old/src/pose.rs, transcribed ──
# A pose is a list of slots, each None or a quaternion.

def pose_get(p, i):
    """`Pose::get_joint` (pose.rs:42): slot i's rotation, or the identity when unset or past the end."""
    return p[i] if 0 <= i < len(p) and p[i] is not None else gl.IDENTITY


def pose_set(p, bid, q):
    """`Pose::set_joint` (pose.rs:31): the slot grown to with None slots, then set (the id a u16)."""
    idx = max(0, min(65535, bid))
    if idx >= len(p):
        p.extend([None] * (idx + 1 - len(p)))
    p[idx] = q


def pose_clear(p, bid):
    """`Pose::clear_joint` (pose.rs:52): None, when the slot exists."""
    if 0 <= bid < len(p):
        p[bid] = None


def pose_blend(T, P, a, b, t):
    """`Pose::blend` (pose.rs:76): slerp slot by slot over the longer pose, kept when `|x| + |y| + |z| > 1e-6` or
    `|w − 1| > 1e-6` (the sum left to right, the literal at the tier's width), else None."""
    eps = rs.decimal_to("1e-6", T.width)
    out = []
    for i in range(max(len(a), len(b))):
        q = gl.quat_slerp(P, pose_get(a, i), pose_get(b, i), t)
        s = T.rnd(T.rnd(abs(q[0]) + abs(q[1])) + abs(q[2]))
        dw = abs(T.rnd(q[3] - 1.0))
        out.append(q if (s > eps or dw > eps) else None)
    return out


def pose_tokens(T, p):
    """A pose as row inputs: its slot count, then per slot its presence and four floats (the identity when None)."""
    out = [g.v(len(p))]
    for q in p:
        out += [g.i(0)] + [T.tok(x) for x in gl.IDENTITY] if q is None else [g.i(1)] + [T.tok(x) for x in q]
    return out


def pose_out(T, p):
    """A pose as row outputs: its slot count, then per slot None or four floats."""
    out = [g.v(len(p))]
    for q in p:
        out += [g.NONE] if q is None else [T.tok(x) for x in q]
    return out


def pose_draw_quat(T, P, rng):
    """A slot's rotation: unit, ±identity, near the identity on either side of 1e-6, unnormalized, or with a NaN."""
    r = T.rnd
    k = rng.int(0, 9)
    if k <= 3:
        return gl.quat_normalize(P, tuple(r(rng.uniform(-1, 1)) for _ in range(4)))
    if k == 4:
        return [gl.IDENTITY, (0.0, 0.0, 0.0, -1.0), (-0.0, 0.0, -0.0, 1.0)][rng.int(0, 2)]
    if k <= 6:
        return gl.quat_from_rotation_z(P, r([1e-6, 2e-6, 3e-6, 4e-6, 8e-6, 1e-5][rng.int(0, 5)]))
    if k == 7:
        return tuple(r(rng.uniform(-2, 2)) for _ in range(4))
    if k == 8:
        return (NAN, 0.0, 0.0, 1.0)
    return gl.quat_from_rotation_x(P, r(rng.uniform(-3.2, 3.2)))


def pose_draw(T, P, rng, nmax=8):
    return [None if rng.int(0, 2) == 0 else pose_draw_quat(T, P, rng) for _ in range(rng.int(0, nmax))]


def pose_rows():
    """pose.rs (M2a part 3), both tiers (`Pose::…` / `Pose64::…`): `rest` of every small count; scripts of `set_joint`
    and `clear_joint` from a rest pose (ids past the end, saturated and negative), with the pose they leave; `get_joint`
    of every slot and past them; `blend` of drawn poses of unequal length at t = 0, 1, ½, ±0, past [0, 1] and NaN,
    antipodal pairs included, and results on both sides of the 1e-6 identity test. Class A: glam's `slerp` (D15)."""
    m = g.Module("pose")
    kept = dropped = antipodal = 0
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        rng = Rng(0x706F7365 + T.width)  # "pose"
        r = T.rnd
        for n in (0, 1, 2, 5, 20):
            m.row(f"Pose{d}::rest", "A", [g.i(n)], pose_out(T, [None] * n))
        for _ in range(250):
            n = rng.int(0, 6)
            p = [None] * n
            ops = []
            for _ in range(rng.int(1, 6)):
                kind = 1 if rng.int(0, 2) else 2
                bid = [rng.int(0, 9), rng.int(0, 3), 65535, 70000, -1, rng.int(0, 20)][rng.int(0, 5)]
                q = pose_draw_quat(T, P, rng)
                ops.append((kind, bid, q))
                if kind == 1:
                    if bid > 1000:
                        continue
                    pose_set(p, bid, q)
                else:
                    pose_clear(p, bid)
            ops = [op for op in ops if not (op[0] == 1 and op[1] > 1000)]
            p = [None] * n
            for kind, bid, q in ops:
                pose_set(p, bid, q) if kind == 1 else pose_clear(p, bid)
            ins = [g.i(n), g.v(len(ops))]
            for kind, bid, q in ops:
                ins += [g.i(kind), g.i(bid)] + [T.tok(x) for x in q]
            m.row(f"Pose{d}::ops", "A", ins, pose_out(T, p))
            for i in list(range(len(p))) + [len(p), 99, -1]:
                m.row(f"Pose{d}::get_joint", "A", pose_tokens(T, p) + [g.i(i)], [T.tok(x) for x in pose_get(p, i)])
        ts = [0.0, 1.0, 0.5, -0.0, r(0.25), r(-0.5), r(1.5), NAN]
        for k in range(700):
            a = pose_draw(T, P, rng)
            if k % 4 == 0:   # antipodal: b holds −a's rotations
                b = [None if q is None else tuple(-x for x in q) for q in a]
                antipodal += 1
            else:
                b = pose_draw(T, P, rng)
            t = ts[rng.int(0, len(ts) - 1)] if rng.int(0, 2) == 0 else r(rng.uniform(0.0, 1.0))
            out = pose_blend(T, P, a, b, t)
            kept += sum(q is not None for q in out)
            dropped += sum(q is None for q in out)
            m.row(f"Pose{d}::blend", "A", pose_tokens(T, a) + pose_tokens(T, b) + [T.tok(t)], pose_out(T, out))
    if kept < 1000 or dropped < 300 or antipodal < 300:
        raise SystemExit(f"gen: pose rows: kept {kept}, dropped {dropped}, antipodal {antipodal}")
    return m


# ── the pose's text (M2a part 3) ──

def json_pose_text(p, width):
    """serde_json's text of a Pose: its one field, `{"joint_rotations":[null,[x,y,z,w],…]}`."""
    f = rs.json_float
    return ('{"joint_rotations":[' + ",".join("null" if q is None else "[" + ",".join(f(x, width) for x in q) + "]"
                                              for q in p) + "]}")


def json_node_pose(v, width):
    """A Pose from a node, as serde's derive reads one, or None: each slot `null` or glam's Quat array."""
    f = serde_struct(v, ["joint_rotations"])
    if f is None or not isinstance(f[0], list):
        return None
    out = []
    for node in f[0]:
        if node is None:
            out.append(None)
        else:
            q = json_node_floats(node, 4, width)
            if q is None:
                return None
            out.append(q)
    return out


def pose_value(p, width):
    kind = "f32" if width == 32 else "f64"
    return ("struct", "Pose", [("joint_rotations", ("list", [
        ("unit", "None") if q is None else
        ("tuple", "Some", [("tuple", glam_name("Quat", width), [(kind, x) for x in q])]) for q in p]))])


def pose_json_rows(m, rng):
    """The pose's JSON (M2a part 3), both tiers (`json::Pose::…` / `json::Pose64::…`): the writer, and the reader on
    each text written, the sequence form, an unknown member, and its refusals."""
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        for _ in range(60):
            p = pose_draw(T, P, rng)
            text = json_pose_text(p, T.width)
            m.row(f"json::Pose{d}::to_json", "A", pose_tokens(T, p), [g.s(text)])
            inner = text[len('{"joint_rotations":'):-1]
            docs = [text, "[" + inner + "]", '{"x":1,"joint_rotations":' + inner + "}", '{"joint_rotations":[[1,2,3]]}',
                    '{"joint_rotations":null}', "{}", '{"joint_rotations":[null,7]}', '{"joint_rotations":[]}']
            for doc in docs:
                rr = json_read_node(doc.encode(), json_node_pose, T.width)
                m.row(f"json::Pose{d}::from_json", "A", [g.sb(doc.encode())],
                      [g.err("Deserialize")] if rr is None else pose_out(T, rr))


def pose_debug_rows(both, rng):
    """The pose's Debug (M2a part 3), both tiers: `Pose { joint_rotations: [None, Some(Quat(…))] }`."""
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        for _ in range(12):
            p = pose_draw(T, P, rng, 4)
            both(f"Debug<Pose{d}>", pose_tokens(T, p), pose_value(p, T.width))


# ── preset (M2b part 1): rust-old/src/preset.rs, read as text ──
# BodyPlan's tables are read from its match arms, so the model shares no typed number with src/preset.cyr.

def bp_names():
    """BodyPlan's variant names in declaration order, read from preset.rs."""
    body = rs.block(rs.module_src("preset"), r"pub enum BodyPlan\b[^{]*\{")
    return re.findall(r"^\s*(\w+)\s*,", body[1:-1], re.M)


def bp_fn(name):
    """The body of `BodyPlan::<name>`."""
    return rs.fn_body(rs.block(rs.module_src("preset"), r"impl BodyPlan \{"), name)


def bp_table(name):
    """{member index: value} of `BodyPlan::<name>`'s match, from its arms (`Self::Bipedal => 2,`)."""
    names = bp_names()
    arms = re.findall(r"Self::(\w+)\s*=>\s*(\d+)\s*,", bp_fn(name))
    t = {names.index(n): int(v) for n, v in arms}
    if sorted(t) != list(range(len(names))):
        raise SystemExit(f"gen: BodyPlan::{name}: arms {arms}")
    return t


def bp_matches(name):
    """The member indices `BodyPlan::<name>`'s `matches!(self, …)` names."""
    names = bp_names()
    m = re.search(r"matches!\(\s*self\s*,([^)]*)\)", bp_fn(name))
    return {names.index(n) for n in re.findall(r"Self::(\w+)", m.group(1))}


def preset_rows():
    """preset.rs (M2b part 1), one file both tiers share: each BodyPlan property of every member, and of a value that is
    none (−1, or false). Class A."""
    m = g.Module("preset")
    n = len(bp_names())
    limbs, joints = bp_table("limb_count"), bp_table("typical_joint_count")
    fly, swim = bp_matches("can_fly"), bp_matches("can_swim")
    for k in range(-1, n + 2):
        note = None if 0 <= k < n else "no member"
        m.row("BodyPlan::limb_count", "A", [g.i(k)], [g.i(limbs.get(k, -1))], note)
        m.row("BodyPlan::can_fly", "A", [g.i(k)], [g.b(k in fly)], note)
        m.row("BodyPlan::can_swim", "A", [g.i(k)], [g.b(k in swim)], note)
        m.row("BodyPlan::typical_joint_count", "A", [g.i(k)], [g.i(joints.get(k, -1))], note)
    return m


def bp_json_rows(m):
    """BodyPlan's JSON (M2b part 1, shared): each member written, and the reader on both tagged forms and refusals."""
    names = bp_names()
    for k, nm in enumerate(names):
        m.row("json::BodyPlan::to_json", "A", [g.i(k)], [g.s(f'"{nm}"')])
    docs = [f'"{nm}"'.encode() for nm in names] + [f'{{"{nm}":null}}'.encode() for nm in names]
    docs += [b'"bipedal"', b'"AVIAN"', b'"Tripod"', b"0", b"null", b'{"Avian":0}', b'{"Avian":null,"Aquatic":null}',
             b"[]", b' "Hexapod" ', b"{}", b'["Octopod"]', b'""']
    for doc in docs:
        v = json_read_node(doc, lambda node, w: serde_unit(node, names), 32)
        m.row("json::BodyPlan::from_json", "A", [g.sb(doc)], [g.err("Deserialize") if v is None else g.i(v)])


# ── allometry (M2b part 1): rust-old/src/allometry.rs, transcribed ──
# AllometricParams is an f64 island in both tiers: every predictor is `coeff × mass^exp` in binary64, pow correctly
# rounded (ganita's, `_shar64_cr_pow`), and the f64 tier's rows (`AllometricParams64::…`) give the same values.

def al_src():
    return rs.module_src("allometry")


def al_fields():
    """AllometricParams' 16 field names in declaration order (serde's and Debug's)."""
    return rs.struct_names(al_src(), "AllometricParams")


def al_preset(ctor):
    """`AllometricParams::<ctor>()`'s values in field order, each the nearest binary64 of its literal's text."""
    vals = dict(ctor_literal(al_src(), "AllometricParams", ctor))
    return [rs.decimal_to(vals[f].replace("_", ""), 64) for f in al_fields()]


def al_default():
    """`AllometricParams::default()`: the preset its body names (`Self::mammalian()`)."""
    body = rs.fn_body(rs.block(al_src(), r"impl Default for AllometricParams \{"), "default")
    return al_preset(re.search(r"Self::(\w+)\(\)", body).group(1))


def al_predictors():
    """[(predictor, coeff field index, exp field index)] for each fn of `impl AllometricParams` that calls `scale`
    with two of its fields, in source order, read from the bodies."""
    imp = rs.block(al_src(), r"impl AllometricParams \{")
    fields = al_fields()
    out = []
    for m in re.finditer(r"pub fn (\w+)\(&self, mass_kg: f64\)", imp):
        body = rs.fn_body(imp[m.start():], m.group(1))
        s = re.search(r"Self::scale\(\s*self\.(\w+),\s*self\.(\w+),\s*mass_kg,?\s*\)", body)
        if s:
            out.append((m.group(1), fields.index(s.group(1)), fields.index(s.group(2))))
    return out


def al_scale(coeff, ex, mass):
    """`AllometricParams::scale` (allometry.rs:105): 0 for a non-positive, NaN or infinite mass, else coeff × mass^exp,
    pow correctly rounded and the product rounded to binary64."""
    if not math.isfinite(mass) or mass <= 0.0:
        return 0.0
    return coeff * mpfr_ref.pow(mass, ex)


def al_masses(rng):
    """Masses (kg): the Rust tests' and the bench's, f32 masses widened (bhava passes an f32 to the bridge's Kleiber
    law, `(mass_kg as f64).powf(0.75)`, M6), 0.001 … 10⁴ kg drawn over the binades, and the edges: ±0, negatives, NaN,
    ±∞, the least subnormal and normal, the largest finite."""
    out = [rs.decimal_to(t, 64) for t in ["0.025", "70.0", "5000.0", "10.0", "100.0", "1.0", "1000.0", "25.0", "30.0",
                                          "0.001", "10000.0", "0.5"]]
    out += [rs.decimal_to(t, 32) for t in ["0.025", "0.1", "70.3", "0.001", "62.5"]]
    out += [rng.log_uniform(-3, 4) for _ in range(20)]
    out += [0.0, -0.0, -1.0, -5.0, NAN, T64.qnan_neg, INF, -INF, 5e-324, sys.float_info.min, sys.float_info.max,
            1e300, 1e-300]
    return out


def allometry_rows():
    """allometry.rs's AllometricParams (M2b part 1), both tiers (`AllometricParams::…` / `AllometricParams64::…`, the
    same binary64 values): the presets and Default, each predictor (coeff, exp, mass) over its two presets' pairs and
    the full mass grid, over drawn and edge pairs (zero, negative, NaN and infinite coefficients and exponents) at a
    third of it, and walking_speed. Class A: pow correctly rounded (class C's 0 ulp, through a product)."""
    m = g.Module("allometry")
    rng = Rng(0x616C6C6F)  # "allo"
    masses = al_masses(rng)
    presets = [al_preset("mammalian"), al_preset("avian")]
    drawn = [(rng.log_uniform(-3, 3), rng.uniform(-1.5, 1.5)) for _ in range(3)]
    edges = [(0.0, 0.5), (-2.0, 0.75), (1.0, 0.0), (1.0, NAN), (NAN, 0.5), (INF, -0.5), (1.0, 1000.0), (1.0, -1000.0),
             (1.0, INF), (1.0, -INF)]
    for d in ("", "64"):
        for ctor in ("mammalian", "avian"):
            m.row(f"AllometricParams{d}::{ctor}", "A", [], [g.f(x) for x in al_preset(ctor)])
        m.row(f"AllometricParams{d}::default", "A", [], [g.f(x) for x in al_default()])
        for name, kc, ke in al_predictors():
            pairs = [(p[kc], p[ke], masses) for p in presets] + [(c, e, masses[::3]) for c, e in drawn + edges]
            for c, e, ms in pairs:
                for x in ms:
                    m.row(f"AllometricParams{d}::{name}", "A", [g.f(c), g.f(e), g.f(x)], [g.f(al_scale(c, e, x))])
        sl = [k for k in al_predictors() if k[0] == "stride_length"][0]
        sf = [k for k in al_predictors() if k[0] == "stride_frequency"][0]
        quads = [(p[sl[1]], p[sl[2]], p[sf[1]], p[sf[2]]) for p in presets]
        quads += [(rng.log_uniform(-2, 2), rng.uniform(-1, 1), rng.log_uniform(-2, 2), rng.uniform(-1, 1))
                  for _ in range(2)]
        for q in quads:
            for x in masses:
                m.row(f"AllometricParams{d}::walking_speed", "A", [g.f(v) for v in q] + [g.f(x)],
                      [g.f(al_scale(q[0], q[1], x) * al_scale(q[2], q[3], x))])
    allometry_skeleton_rows(m)
    return m


def al_json_text(vals):
    return "{" + ",".join(f'"{f}":{rs.json_float(x, 64)}' for f, x in zip(al_fields(), vals)) + "}"


def json_node_allometric(v, width):
    """AllometricParams from a document's node (16 f64 fields by serde derive's rules), or None."""
    nodes = serde_struct(v, al_fields())
    if nodes is None:
        return None
    out = [json_node_float(x, 64) for x in nodes]
    return None if any(x is None for x in out) else out


def al_draws(rng):
    """Parameter sets: the two presets, and draws mixing the presets' values with zeros, NaN, ±∞ and binades from
    10⁻³⁰⁰ to 10³⁰⁰."""
    pool = al_preset("mammalian") + al_preset("avian") + [0.0, -0.0, NAN, INF, -INF, 5e-324, sys.float_info.max]
    sets = [al_preset("mammalian"), al_preset("avian")]
    for k in range(10):
        vals = []
        for _ in range(16):
            r = rng.int(0, 2)
            if r == 0 or k < 4:
                x = pool[rng.int(0, len(pool) - 1)]
                vals.append(x if (k >= 4 or math.isfinite(x)) else 1.5)
            else:
                vals.append(rng.log_uniform(-300, 300) * (1 if rng.int(0, 1) else -1))
        sets.append(vals)
    return sets


def allometry_json_rows(m, rng):
    """AllometricParams' JSON (M2b part 1), both tiers (`json::AllometricParams::…` / `…64::…`, binary64 text in
    both): the writer, and the reader on each text written, the reordered and sequence forms, an unknown member, an
    integer field, and refusals (a missing, null, string or out-of-range field; a short sequence)."""
    fields = al_fields()
    for d in ("", "64"):
        for vals in al_draws(rng):
            text = al_json_text(vals)
            m.row(f"json::AllometricParams{d}::to_json", "A", [g.f(x) for x in vals], [g.s(text)])
            parts = [(f, rs.json_float(x, 64)) for f, x in zip(fields, vals)]

            def obj(ps):
                return "{" + ",".join(f'"{k}":{v}' for k, v in ps) + "}"
            docs = [text, obj(parts[::-1]), "[" + ",".join(v for _, v in parts) + "]",
                    obj(parts[:3] + [("wingspan", "[1,{}]")] + parts[3:]), obj(parts[:5] + [(fields[5], "2")] + parts[6:]),
                    obj(parts[1:]), obj(parts[:7] + [(fields[7], "null")] + parts[8:]),
                    obj(parts[:9] + [(fields[9], '"1.0"')] + parts[10:]), obj(parts[:2] + [(fields[2], "1e400")] + parts[3:]),
                    "[" + ",".join(v for _, v in parts[:15]) + "]"]
            for doc in docs:
                r = json_read_node(doc.encode(), json_node_allometric, 64)
                m.row(f"json::AllometricParams{d}::from_json", "A", [g.sb(doc.encode())],
                      [g.err("Deserialize")] if r is None else [g.f(x) for x in r])


def allometry_debug_rows(both, rng):
    """BodyPlan's Debug names (shared), and AllometricParams' derived Debug in both tiers (f64 fields in both)."""
    for k, nm in enumerate(bp_names()):
        both("Debug<BodyPlan>", [g.i(k)], ("unit", nm))
    for d in ("", "64"):
        for vals in al_draws(rng)[:8]:
            both(f"Debug<AllometricParams{d}>", [g.f(x) for x in vals],
                 ("struct", "AllometricParams", [(f, ("f64", x)) for f, x in zip(al_fields(), vals)]))


# ── allometry's skeletons (M2b part 2): rust-old/src/allometry.rs, transcribed ──

def rust_fixed(x, prec):
    """Rust's `format!("{:.prec$}", x)` of an f32 or an f64 (core::fmt's exact mode, flt2dec's format_exact): the
    exact value rounded to prec decimals, half to even; `-` before every negative value, −0 and one that rounds to
    zero included; `NaN`, `inf`, `-inf`. Python's `f` format is exact and rounds half to even as well."""
    if x != x:
        return "NaN"
    if x in (INF, -INF):
        return "inf" if x > 0 else "-inf"
    out = f"{x:.{prec}f}"
    if math.copysign(1.0, x) < 0 and not out.startswith("-"):
        out = "-" + out
    return out


def fixed_rows(m, rng, pool32, pool64):
    """Rust's `{:.N}` (src/logging.cyr's `_shar_text_fixed` pair, M2b part 2): each tier's specials, exact ties at
    every scale (k + ½ over a power of ten that binary holds exactly: 0.125, 2.5, 0.375 …), values a hair either side
    of a tie, the JSON rows' floats, at 0, 1, 2, 3, 9 and 30 decimals."""
    precs = [0, 1, 2, 3, 9, 30]
    ties = [0.5, 1.5, 2.5, -0.5, -2.5, 0.25, 0.75, 0.125, 0.375, 0.625, 0.875, 1.005, 2.675, 0.045, 0.0625, 1e-7,
            123456.5, 8388607.5, 4503599627370495.5, 9.5, 99.995]
    for T, pool, name in ((T32, pool32, "f32::fixed"), (T64, pool64, "f64::fixed")):
        frm = from_bits32 if T.width == 32 else from_bits
        vals = T.specials() + [T.rnd(x) for x in ties]
        vals += [T.next_up(T.rnd(x)) for x in ties[:10]] + [T.next_down(T.rnd(x)) for x in ties[:10]]
        vals += [frm(pool[rng.int(0, len(pool) - 1)]) for _ in range(120)]
        for x in vals:
            for prec in precs:
                m.row(name, "A", [T.tok(x), g.i(prec)], [g.s(rust_fixed(x, prec))])


def scale_skeleton_model(T, name, bones, factor):
    """`scale_skeleton` (allometry.rs:178): the name `{name}_scaled_{factor:.2}x`; each bone's length × factor, mass ×
    factor³ (`factor * factor * factor`, left to right), local position × factor (glam's `Vec3 * f32`), the rest
    kept."""
    r = T.rnd
    f3 = r(r(factor * factor) * factor)
    nm = name + b"_scaled_" + rust_fixed(factor, 2).encode() + b"x"
    out = [(b[0], b[1], b[2], r(b[3] * factor), r(b[4] * f3), tuple(r(c * factor) for c in b[5]), b[6]) for b in bones]
    return nm, out


def allometric_skeleton_model(T, mass_kg, plan, params):
    """`allometric_skeleton` (allometry.rs:204), every operation at the tier's width (f32 in the f32 tier, its f64
    island's `as f32` rounding to binary32; f64 in the f64 tier, where `as f32` is no change), the literals the nearest
    value of their text at that width, powf correctly rounded. Returns (name, bones)."""
    r = T.rnd
    w = T.width

    def L(text):
        return rs.decimal_to(text, w)

    narrow = f32 if w == 32 else (lambda x: x)
    mass_kg = rmax(mass_kg, 0.0) if math.isfinite(mass_kg) else 0.0
    mass_f = narrow(mass_kg)
    bone_len = narrow(al_scale(params[0], params[1], mass_kg))
    total_bone_mass = narrow(al_scale(params[4], params[5], mass_kg))
    limb_count = bp_table("limb_count")[plan]
    joint_count = bp_table("typical_joint_count")[plan]
    bone_count = max(joint_count, 1)
    mass_per_bone = r(total_bone_mass / bone_count)
    name = f"{bp_names()[plan]}_{rust_fixed(mass_kg, 1)}kg".encode()
    spine_count = as_u16(rmax(r(bone_count * L("0.4")), 1.0))
    spine_len = r(bone_len * L("1.2"))
    spine_spacing = r(spine_len / spine_count)
    ident = (0.0, 0.0, 0.0, 1.0)
    bones = [(0, b"pelvis", None, r(spine_len * L("0.3")), r(mass_per_bone * L("2.0")), (0.0, 0.0, 0.0), ident)]
    for i in range(1, spine_count):
        bones.append((i, f"spine_{i}".encode(), i - 1, r(spine_len / spine_count), mass_per_bone,
                      (0.0, spine_spacing, 0.0), ident))
    head_id = spine_count
    bones.append((head_id, b"head", spine_count - 1, r(bone_len * L("0.4")), r(mass_per_bone * L("1.5")),
                  (0.0, spine_spacing, 0.0), ident))
    lateral_spread = r(bone_len * L("0.3"))
    pw = mpfr_ref.powf(mass_f, L("0.33")) if w == 32 else mpfr_ref.pow(mass_f, L("0.33"))
    drop = r(L("-0.05") * pw)
    next_id = head_id + 1
    for limb_idx in range(limb_count):
        side = -1.0 if limb_idx % 2 == 0 else 1.0
        attach = min(spine_count - 1, spine_count // 2) if limb_idx < 2 else 0
        lateral = (r(side * lateral_spread), 0.0, 0.0)
        upper_pos = (r(lateral[0] + 0.0), r(lateral[1] + drop), r(lateral[2] + 0.0))
        bones.append((next_id, f"limb_{limb_idx}_upper".encode(), attach, r(bone_len * L("0.45")),
                      r(mass_per_bone * L("1.2")), upper_pos, ident))
        upper = next_id
        next_id += 1
        bones.append((next_id, f"limb_{limb_idx}_lower".encode(), upper, r(bone_len * L("0.4")), mass_per_bone,
                      (0.0, r(-bone_len * L("0.45")), 0.0), ident))
        lower = next_id
        next_id += 1
        bones.append((next_id, f"limb_{limb_idx}_extremity".encode(), lower, r(bone_len * L("0.15")),
                      r(mass_per_bone * L("0.5")), (0.0, r(-bone_len * L("0.4")), 0.0), ident))
        next_id += 1
    return name, bones


def allometry_skeleton_rows(m):
    """scale_skeleton and allometric_skeleton (M2b part 2), both tiers (`allometry::…` / `allometry64::…`).
    scale_skeleton: the Rust tests' skeletons and drawn ones, at factors with every kind of `{:.2}` (ties, NaN, ±∞,
    ±0, the largest finite, a subnormal). allometric_skeleton: every BodyPlan over masses from 10⁻³ to 10⁴ kg with the
    edges (NaN, ±∞, ±0, negatives, the least subnormal, one past binary32's range) under the mammalian preset, some
    under the avian one and under drawn parameters, and a value that is no member (refused)."""
    rng = Rng(0x616C736B)  # "alsk"
    mam, avi = al_preset("mammalian"), al_preset("avian")
    odd = list(mam)
    odd[0], odd[4] = -0.3, 0.061  # a negative length coefficient
    big = list(mam)
    big[0] = 1e30  # lengths past binary32's range
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        r = T.rnd
        factors = [2.0, 0.5, 1.0, 0.0, -0.0, -1.0, NAN, INF, -INF, 0.125, 0.375, 1.005, 2.675, 1e-10, T.max, T.sub,
                   1e30, -3.25]
        factors = [r(x) for x in factors]
        skels = [sk_literal(T, s) for s in sk_fixed()]
        for name, bones in skels:
            for f in factors:
                nm, out = scale_skeleton_model(T, name, bones, f)
                m.row(f"allometry{d}::scale_skeleton", "A", sk_skeleton_tokens(T, name, bones) + [T.tok(f)],
                      sk_skeleton_tokens(T, nm, out))
        for k in range(20):
            name, bones = sk_random(T, rng, k % 5)
            for f in [factors[rng.int(0, len(factors) - 1)] for _ in range(3)] + [r(rng.uniform(0.1, 4.0))]:
                nm, out = scale_skeleton_model(T, name, bones, f)
                m.row(f"allometry{d}::scale_skeleton", "A", sk_skeleton_tokens(T, name, bones) + [T.tok(f)],
                      sk_skeleton_tokens(T, nm, out))
        masses = [70.0, 30.0, 25.0, NAN, -5.0, INF, 0.001, 0.025, 1.0, 5000.0, 10000.0, 0.0, -0.0, -INF, 1e300,
                  3.5e38, 5e-324, 0.05, 0.25] + [rng.log_uniform(-3, 4) for _ in range(4)]
        sets = [(mam, masses), (avi, [70.0, 0.025, 5000.0, NAN]), (odd, [70.0, 1.0]), (big, [70.0])]
        for plan in range(len(bp_names())):
            for params, ms in sets:
                for x in ms:
                    nm, bones = allometric_skeleton_model(T, x, plan, params)
                    m.row(f"allometry{d}::allometric_skeleton", "A", [g.f(x), g.i(plan)] + [g.f(v) for v in params],
                          sk_skeleton_tokens(T, nm, bones))
        for plan in (-1, len(bp_names())):
            m.row(f"allometry{d}::allometric_skeleton", "A", [g.f(70.0), g.i(plan)] + [g.f(v) for v in mam],
                  [g.err("InvalidSkeleton")], "no member")


# ── morphology (M2b part 3): rust-old/src/morphology.rs, transcribed ──
# A bone scale is (bone id, length, mass, width); a morphology is (name bytes, [bone scale], height factor, mass
# factor).

M64 = (1 << 64) - 1
MORPH_PRESETS = ["identity", "average", "heavy", "lean", "tall", "compact"]


def mo_src():
    return rs.module_src("morphology")


def mo_preset(T, ctor):
    """`Morphology::<ctor>()` at tier T: its name and factors from the literal, an expression evaluated at the tier's
    width, and no bone scales."""
    vals = dict(ctor_literal(mo_src(), "Morphology", ctor))
    name = re.fullmatch(r'"([^"]*)"\.into\(\)', vals["name"]).group(1).encode()

    def num(text):
        return rs.eval_const(text, lambda n: None, T.width)
    return (name, [], num(vals["height_factor"]), num(vals["mass_factor"]))


def mo_identity_scale(T, bid):
    """`BoneScale::identity` (morphology.rs:38), the id saturated into a BoneId."""
    vals = dict(ctor_literal(mo_src(), "BoneScale", "identity"))
    return (min(max(bid, 0), 65535), *(rs.decimal_to(vals[k], T.width) for k in ("length_scale", "mass_scale",
                                                                                   "width_scale")))


def mo_uniform(T, bid, scale):
    """`BoneScale::uniform` (morphology.rs:28): length and width the scale, mass scale³ (left to right)."""
    r = T.rnd
    return (min(max(bid, 0), 65535), scale, r(r(scale * scale) * scale), scale)


def mo_hash(seed):
    """random's `h` before its float steps: `((x >> 33) ^ x) as u32`, x = seed × 6364136223846793005 +
    1442695040888963407, both wrapping (u64)."""
    x = (seed * 6364136223846793005 + 1442695040888963407) & M64
    return ((x >> 33) ^ x) & 0xFFFFFFFF


def mo_random(T, seed, variance):
    """`Morphology::random` (morphology.rs:130): the variance clamped to [0, 0.5] (NaN kept), `h(s)` = bits as float /
    u32::MAX as float × 2 − 1 (u32::MAX is 2³² as an f32, 2³² − 1 as an f64), height = 1 + h(seed) × variance, mass =
    height.powi(3) × (1 + h(seed + 1) × variance × 0.5); named `random_{seed}`."""
    r = T.rnd
    v = rclamp(variance, 0.0, 0.5)
    umax = r(4294967295.0)

    def h(sd):
        return r(r(r(r(float(mo_hash(sd))) / umax) * 2.0) - 1.0)
    height = r(1.0 + r(h(seed) * v))
    mass = r(powi(T, height, 3) * r(1.0 + r(r(h((seed + 1) & M64) * v) * 0.5)))
    return (f"random_{seed}".encode(), [], height, mass)


def mo_scale_for(m, bid, which):
    """morphology.rs's private bone_length_scale / bone_mass_scale: the first bone scale with this id, times the
    global factor; the global factor when none has it."""
    factor = m[2] if which == 1 else m[3]
    for sc in m[1]:
        if sc[0] == bid:
            return sc[which] * factor
    return factor


def mo_apply(T, name, bones, m):
    """`apply_morphology` (morphology.rs:178): named `{skeleton}_{morphology}`; each bone's length and mass by its own
    scales, its position by its parent's length scale (1 for a root), the rest kept."""
    r = T.rnd

    def ls(bid):
        return r(mo_scale_for(m, bid, 1))

    def ms(bid):
        return r(mo_scale_for(m, bid, 2))
    out = []
    for b in bones:
        ps = 1.0 if b[2] is None else ls(b[2])
        out.append((b[0], b[1], b[2], r(b[3] * ls(b[0])), r(b[4] * ms(b[0])), tuple(r(c * ps) for c in b[5]), b[6]))
    return name + b"_" + m[0], out


def mo_scale_tokens(T, sc):
    return [g.i(sc[0]), T.tok(sc[1]), T.tok(sc[2]), T.tok(sc[3])]


def mo_tokens(T, m):
    """A morphology as row tokens: its name, its bone-scale count, each scale, the two factors."""
    out = [g.sb(m[0]), g.v(len(m[1]))]
    for sc in m[1]:
        out += mo_scale_tokens(T, sc)
    return out + [T.tok(m[2]), T.tok(m[3])]


def mo_draw(T, rng, nmax=4):
    """A morphology: a drawn name, 0 … nmax bone scales (ids often repeated, so the first must win), and factors from
    a pool with zeros, NaN and ±∞."""
    pool = [1.0, 0.5, 2.0, 0.95, 1.4, 0.0, -0.0, -1.0, NAN, INF, 1e-30, 3.0]
    pick = lambda: T.rnd(pool[rng.int(0, len(pool) - 1)] if rng.int(0, 2) else rng.uniform(0.2, 3.0))
    n = rng.int(0, nmax)
    scales = [(rng.int(0, 5), pick(), pick(), pick()) for _ in range(n)]
    name = [b"m", b"", b"heavy", "é中".encode(), b"a_b"][rng.int(0, 4)]
    return (name, scales, pick(), pick())


def morphology_rows():
    """morphology.rs (M2b part 3), both tiers (`BoneScale::…` / `BoneScale64::…`, `Morphology…`): BoneScale's uniform
    and identity over every kind of scale and id; the six presets; random over seeds (0, 1, 42, 99, the u64 edges,
    drawn) and variances inside, at and past [0, 0.5], ±0, NaN, ±∞; apply_morphology on the Rust tests' and drawn
    skeletons under the presets, random ones, and drawn ones with repeated per-bone overrides. Class A."""
    m = g.Module("morphology")
    rng = Rng(0x6D6F7270)  # "morp"
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        r = T.rnd
        scales = [r(x) for x in [1.0, 2.0, 0.5, 0.0, -0.0, -1.5, NAN, INF, -INF, 1e-20, 1e20, 1.15]] + [T.max, T.sub]
        for bid in [0, 2, 65535, 65536, -1, 70000]:
            m.row(f"BoneScale{d}::identity", "A", [g.i(bid)], mo_scale_tokens(T, mo_identity_scale(T, bid)))
            for sc in scales:
                m.row(f"BoneScale{d}::uniform", "A", [g.i(bid), T.tok(sc)], mo_scale_tokens(T, mo_uniform(T, bid, sc)))
        for ctor in MORPH_PRESETS:
            m.row(f"Morphology{d}::{ctor}", "A", [], mo_tokens(T, mo_preset(T, ctor)))
        seeds = [0, 1, 42, 99, 7, 2 ** 63 - 1, 2 ** 63, M64, M64 - 1] + [rng.next() for _ in range(30)]
        variances = [r(x) for x in [0.1, 0.0, -0.0, 0.5, 0.75, -0.1, NAN, INF, -INF, 0.25, 1e-30]]
        for seed in seeds:
            for v in variances:
                sgn = seed - (1 << 64) if seed >= 1 << 63 else seed
                m.row(f"Morphology{d}::random", "A", [g.i(sgn), T.tok(v)], mo_tokens(T, mo_random(T, seed, v)))
        morphs = [mo_preset(T, c) for c in MORPH_PRESETS] + [mo_random(T, s, r(0.1)) for s in (42, 99)]
        morphs += [mo_draw(T, rng) for _ in range(30)]
        ident = mo_preset(T, "identity")
        morphs.append((ident[0], [(2, r(2.0), r(8.0), r(2.0))], ident[2], ident[3]))  # per_bone_override
        skels = [sk_literal(T, s) for s in sk_fixed()]
        for name, bones in skels:
            for mo in morphs:
                nm, out = mo_apply(T, name, bones, mo)
                m.row(f"Morphology{d}::apply", "A", sk_skeleton_tokens(T, name, bones) + mo_tokens(T, mo),
                      sk_skeleton_tokens(T, nm, out))
        for k in range(20):
            name, bones = sk_random(T, rng, k % 5)
            for mo in [mo_draw(T, rng, 6) for _ in range(3)] + [mo_preset(T, "tall")]:
                nm, out = mo_apply(T, name, bones, mo)
                m.row(f"Morphology{d}::apply", "A", sk_skeleton_tokens(T, name, bones) + mo_tokens(T, mo),
                      sk_skeleton_tokens(T, nm, out))
    return m


MO_SCALE_FIELDS = ["bone_id", "length_scale", "mass_scale", "width_scale"]
MO_FIELDS = ["name", "bone_scales", "height_factor", "mass_factor"]


def json_scale_text(sc, width):
    f = rs.json_float
    return (f'{{"bone_id":{sc[0]},"length_scale":{f(sc[1], width)},"mass_scale":{f(sc[2], width)},'
            f'"width_scale":{f(sc[3], width)}}}')


def json_morph_text(mo, width):
    f = rs.json_float
    return ('{"name":' + json_str(rs.from_utf8_lossy(mo[0])) + ',"bone_scales":['
            + ",".join(json_scale_text(sc, width) for sc in mo[1]) + f'],"height_factor":{f(mo[2], width)},'
            f'"mass_factor":{f(mo[3], width)}}}')


def json_node_scale(v, width):
    """A BoneScale from a node (serde derive's rules), or None."""
    f = serde_struct(v, MO_SCALE_FIELDS)
    if f is None:
        return None
    bid = json_node_uint(f[0], 65535)
    vals = [json_node_float(x, width) for x in f[1:]]
    if bid is None or None in vals:
        return None
    return (bid, *vals)


def json_node_morph(v, width):
    """A Morphology from a node, or None: a UTF-8 name, a list of bone scales, two floats."""
    f = serde_struct(v, MO_FIELDS)
    if f is None or not isinstance(f[0], str) or not isinstance(f[1], list):
        return None
    scales = [json_node_scale(x, width) for x in f[1]]
    h, ms = json_node_float(f[2], width), json_node_float(f[3], width)
    if None in scales or h is None or ms is None:
        return None
    return (f[0].encode("utf-8"), scales, h, ms)


def morphology_json_rows(m, rng):
    """morphology's JSON (M2b part 3), both tiers (`json::BoneScale::…` / `json::Morphology64::…`): the writers, and
    the readers on each text written, reordered, as a sequence, with an unknown member, and refused (a missing or null
    field, an id past u16, a scale that is no object)."""
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        w = T.width
        for _ in range(40):
            mo = mo_draw(T, rng)
            sc = (rng.int(0, 70000) if rng.int(0, 3) == 0 else rng.int(0, 9), *mo_draw(T, rng, 0)[2:], T.rnd(1.5))
            sc = (min(sc[0], 65535),) + sc[1:]
            text = json_scale_text(sc, w)
            m.row(f"json::BoneScale{d}::to_json", "A", mo_scale_tokens(T, sc), [g.s(text)])
            parts = text[1:-1].split(",")
            docs = [text, "{" + ",".join(parts[::-1]) + "}", "[" + ",".join(p.split(":", 1)[1] for p in parts) + "]",
                    "{" + ",".join(parts[:2]) + ',"x":[1]' + "," + ",".join(parts[2:]) + "}",
                    "{" + ",".join(parts[1:]) + "}", '{"bone_id":65536' + "," + ",".join(parts[1:]) + "}",
                    "{" + ",".join(parts[:3]) + ',"width_scale":null}']
            for doc in docs:
                rr = json_read_node(doc.encode(), json_node_scale, w)
                m.row(f"json::BoneScale{d}::from_json", "A", [g.sb(doc.encode())],
                      [g.err("Deserialize")] if rr is None else mo_scale_tokens(T, rr))
            text = json_morph_text(mo, w)
            m.row(f"json::Morphology{d}::to_json", "A", mo_tokens(T, mo), [g.s(text)])
            name = json_str(rs.from_utf8_lossy(mo[0]))
            sc_text = "[" + ",".join(json_scale_text(x, w) for x in mo[1]) + "]"
            f = rs.json_float
            hf, mf = f(mo[2], w), f(mo[3], w)
            docs = [text, f'{{"mass_factor":{mf},"height_factor":{hf},"bone_scales":{sc_text},"name":{name}}}',
                    f"[{name},{sc_text},{hf},{mf}]", f'{{"name":{name},"bone_scales":{sc_text},"height_factor":{hf}}}',
                    f'{{"name":{name},"bone_scales":[7],"height_factor":{hf},"mass_factor":{mf}}}',
                    f'{{"name":{name},"bone_scales":null,"height_factor":{hf},"mass_factor":{mf}}}',
                    f'{{"name":1,"bone_scales":[],"height_factor":{hf},"mass_factor":{mf}}}',
                    f'{{"z":0,"name":{name},"bone_scales":[],"height_factor":1,"mass_factor":2}}']
            for doc in docs:
                rr = json_read_node(doc.encode(), json_node_morph, w)
                m.row(f"json::Morphology{d}::from_json", "A", [g.sb(doc.encode())],
                      [g.err("Deserialize")] if rr is None else mo_tokens(T, rr))


def mo_scale_value(sc, width):
    kind = "f32" if width == 32 else "f64"
    return ("struct", "BoneScale", [("bone_id", ("tuple", "BoneId", [("int", sc[0])])), ("length_scale", (kind, sc[1])),
                                    ("mass_scale", (kind, sc[2])), ("width_scale", (kind, sc[3]))])


def morphology_debug_rows(both, rng):
    """morphology's Debug (M2b part 3), both tiers: `BoneScale { bone_id: BoneId(2), … }` and `Morphology { name: …,
    bone_scales: [BoneScale { … }], height_factor: …, mass_factor: … }`."""
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        kind = "f32" if T.width == 32 else "f64"
        for _ in range(12):
            mo = mo_draw(T, rng, 3)
            for sc in mo[1][:1]:
                both(f"Debug<BoneScale{d}>", mo_scale_tokens(T, sc), mo_scale_value(sc, T.width))
            both(f"Debug<Morphology{d}>", mo_tokens(T, mo),
                 ("struct", "Morphology", [("name", ("str", rs.from_utf8_lossy(mo[0]))),
                                           ("bone_scales", ("list", [mo_scale_value(sc, T.width) for sc in mo[1]])),
                                           ("height_factor", (kind, mo[2])), ("mass_factor", (kind, mo[3]))]))


# ── kinematics (M2c part 1): rust-old/src/kinematics.rs, transcribed ──
# World transforms are (matrices, index): each matrix glam's column tuple, the index a list of slots or NO_SLOT.

NO_SLOT = 4294967295


def fk_model(P, bones, pose, root_pos, root_rot):
    """`forward_kinematics` (kinematics.rs:96): the root matrix from the root rotation and position; per bone in
    storage order, its parent's world matrix when the parent's id has a slot already (else the root's), times
    `from_rotation_translation(local_rotation * pose rotation, local_position)`; the index starts as bones.len() slots
    of NO_SLOT and grows to an id past it, and a repeated id takes its latest bone's slot."""
    matrices, index = [], [NO_SLOT] * len(bones)
    root_mat = gl.mat4_from_rotation_translation(P, root_rot, root_pos)
    for b in bones:
        pm = root_mat
        if b[2] is not None and b[2] < len(index) and index[b[2]] != NO_SLOT:
            pm = matrices[index[b[2]]]
        combined = gl.quat_mul_quat(P, b[6], pose_get(pose, b[0]))
        local = gl.mat4_from_rotation_translation(P, combined, b[5])
        if b[0] >= len(index):
            index += [NO_SLOT] * (b[0] + 1 - len(index))
        index[b[0]] = len(matrices)
        matrices.append(gl.mat4_mul_mat4(P, pm, local))
    return matrices, index


def wt_slot(wt, bid):
    index = wt[1]
    return index[bid] if 0 <= bid < len(index) and index[bid] != NO_SLOT else None


def wt_position(wt, bid):
    """`WorldTransforms::position`: column 3's xyz of the bone's matrix, or None."""
    k = wt_slot(wt, bid)
    return None if k is None else gl.vec4_truncate(wt[0][k][3])


def wt_rotation(P, wt, bid):
    """`WorldTransforms::rotation`: columns 0 … 2, each truncated and normalized, as a Mat3, to a quaternion."""
    k = wt_slot(wt, bid)
    if k is None:
        return None
    m = wt[0][k]
    return gl.quat_from_mat3(P, gl.mat3_from_cols(*(gl.vec3_normalize(P, gl.vec4_truncate(m[i])) for i in range(3))))


def world_com_model(T, P, bones, wt):
    """`world_center_of_mass` (kinematics.rs:146): mass-weighted positions over the total mass, both sums from +0 in
    storage order; zipped with the matrices when there are as many as bones, else through position lookups (a bone
    with no transform skipped); the zero vector when the total is not positive."""
    total, w = 0.0, (0.0, 0.0, 0.0)
    if len(wt[0]) == len(bones):
        pairs = [(b[4], gl.vec4_truncate(m[3])) for b, m in zip(bones, wt[0])]
    else:
        pairs = [(b[4], wt_position(wt, b[0])) for b in bones]
    for mass, pos in pairs:
        if pos is None:
            continue
        w = gl.vec3_add(P, w, gl.vec3_scale(P, pos, mass))
        total = T.rnd(total + mass)
    return gl.vec3_div(P, w, total) if total > 0 else (0.0, 0.0, 0.0)


def wt_tokens(T, wt):
    """World transforms as row outputs: the matrix count and each matrix's 16 floats, then the index's length and its
    occupied slots as (id, slot) pairs, which with the length determine it."""
    out = [g.v(len(wt[0]))]
    for m in wt[0]:
        out += [T.tok(x) for col in m for x in col]
    pairs = [(k, v) for k, v in enumerate(wt[1]) if v != NO_SLOT]
    out += [g.i(len(wt[1])), g.v(len(pairs))]
    for k, v in pairs:
        out += [g.i(k), g.i(v)]
    return out


def fk_chain(T, n):
    """benchmarks.rs's `build_skeleton(n)`: `root` (0.2 m, 5 kg), then `bone_1` … each 0.1 m up from the one before."""
    r = T.rnd
    bones = [(0, b"root", None, r(0.2), r(5.0), (0.0, 0.0, 0.0), gl.IDENTITY)]
    bones += [(i, f"bone_{i}".encode(), i - 1, r(0.1), r(1.0), (0.0, r(0.1), 0.0), gl.IDENTITY) for i in range(1, n)]
    return (b"bench", bones)


def fk_tests_skeletons(T):
    """kinematics.rs's test skeletons, every value exact at either width: the 3-bone chain, the sparse pair (500 and
    7), the unordered pair; and an empty one."""
    I, Z = gl.IDENTITY, (0.0, 0.0, 0.0)
    up = (0.0, 1.0, 0.0)
    chain = (b"chain", [(0, b"root", None, 1.0, 1.0, Z, I), (1, b"mid", 0, 1.0, 1.0, up, I),
                        (2, b"tip", 1, 1.0, 1.0, up, I)])
    sparse = (b"sparse", [(500, b"root", None, 1.0, 1.0, Z, I), (7, b"child", 500, 1.0, 3.0, (0.0, 2.0, 0.0), I)])
    unordered = (b"unordered", [(1, b"child", 0, 1.0, 1.0, up, I), (0, b"root", None, 1.0, 1.0, (5.0, 0.0, 0.0), I)])
    return [chain, sparse, unordered, (b"empty", [])]


def fk_root_draw(T, P, rng):
    """A root placement: the origin and identity, an offset, a quarter turn about z, a drawn unit rotation, an
    unnormalized one, or a NaN."""
    r = T.rnd
    k = rng.int(0, 6)
    if k == 0:
        return (0.0, 0.0, 0.0), gl.IDENTITY
    if k == 1:
        return (r(10.0), 0.0, 0.0), gl.IDENTITY
    if k == 2:
        return (0.0, 0.0, 0.0), gl.quat_from_rotation_z(P, P.pi / 2 if T.width == 64 else r(1.5707964))
    if k <= 4:
        pos = tuple(r(rng.uniform(-5, 5)) for _ in range(3))
        return pos, gl.quat_normalize(P, tuple(r(rng.uniform(-1, 1)) for _ in range(4)))
    if k == 5:
        return tuple(r(rng.uniform(-5, 5)) for _ in range(3)), tuple(r(rng.uniform(-2, 2)) for _ in range(4))
    return (NAN, 0.0, 0.0), gl.IDENTITY


def fk_cases(T, P, rng):
    """[(name, bones, pose, root_pos, root_rot)]: kinematics.rs's test skeletons, the Rust tests' skeleton set, drawn
    ones of every mode (sparse, faulty, ill-valued), the bench's chains of 1, 2, 5, 20 and 100 bones, and allometric
    skeletons, each under drawn poses and roots."""
    skels = fk_tests_skeletons(T) + [sk_literal(T, sk) for sk in sk_fixed()]
    skels += [sk_random(T, rng, k % 5) for k in range(60)]
    skels += [fk_chain(T, n) for n in (1, 2, 5, 20, 100)]
    mam = al_preset("mammalian")
    skels += [allometric_skeleton_model(T, 25.0, plan, mam) for plan in (0, 1, 5)]
    out = []
    for name, bones in skels:
        reps = 1 if len(bones) > 30 else 2
        for k in range(reps):
            n = max([b[0] for b in bones] + [0]) + 1
            pose = [] if k == 0 and rng.int(0, 1) else pose_draw(T, P, rng, min(n + 1, 12))
            pos, rot = fk_root_draw(T, P, rng)
            out.append((name, bones, pose, pos, rot))
    return out


def fk_in_tokens(T, case):
    name, bones, pose, pos, rot = case
    return sk_skeleton_tokens(T, name, bones) + pose_tokens(T, pose) + [T.tok(x) for x in tuple(pos) + tuple(rot)]


def kinematics_rows():
    """kinematics.rs (M2c part 1), both tiers (`kinematics::…` / `kinematics64::…`): forward_kinematics's whole world
    transforms; position, rotation and matrix of every bone's id and of ids with none (past the index, 65535, a gap);
    world_center_of_mass on its own transforms and on another skeleton's (the lookup branch). Class A: glam's scalar
    path (D15)."""
    m = g.Module("kinematics")
    rng = Rng(0x6B696E65)  # "kine"
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        cases = fk_cases(T, P, rng)
        for case in cases:
            name, bones, pose, pos, rot = case
            wt = fk_model(P, bones, pose, pos, rot)
            ins = fk_in_tokens(T, case)
            m.row(f"kinematics{d}::forward_kinematics", "A", ins, wt_tokens(T, wt))
            com = world_com_model(T, P, bones, wt)
            m.row(f"kinematics{d}::world_center_of_mass", "A", ins + [g.v(0)], [T.tok(x) for x in com])
            if len(bones) > 30:
                continue
            ids = sorted({b[0] for b in bones} | {len(wt[1]), len(wt[1]) + 3, 65535, 0, 8})
            idt = [g.v(len(ids))] + [g.i(k) for k in ids]
            pos_out, rot_out, mat_out = [], [], []
            for k in ids:
                p3, q = wt_position(wt, k), wt_rotation(P, wt, k)
                slot = wt_slot(wt, k)
                pos_out += [g.NONE] if p3 is None else [T.tok(x) for x in p3]
                rot_out += [g.NONE] if q is None else [T.tok(x) for x in q]
                mat_out += [g.NONE] if slot is None else [T.tok(x) for col in wt[0][slot] for x in col]
            m.row(f"kinematics{d}::position", "A", ins + idt, pos_out)
            m.row(f"kinematics{d}::rotation", "A", ins + idt, rot_out)
            m.row(f"kinematics{d}::matrix", "A", ins + idt, mat_out)
        # The lookup branch: one skeleton's masses over another's transforms (a bone dropped, or a stranger).
        for k in range(0, len(cases) - 1, 3):
            name, bones, pose, pos, rot = cases[k]
            other = cases[k + 1][1] if k % 2 else bones[:-1]
            if len(other) > 30 or len(bones) > 30:
                continue
            wt = fk_model(P, other, pose, pos, rot)
            ins = fk_in_tokens(T, (name, other, pose, pos, rot)) + [g.v(1)] + sk_skeleton_tokens(T, name, bones)
            m.row(f"kinematics{d}::world_center_of_mass", "A", ins,
                  [T.tok(x) for x in world_com_model(T, P, bones, wt)])
    return m


def wt_debug_value(wt, width):
    kind = "f32" if width == 32 else "f64"
    mats = [("struct", glam_name("Mat4", width),
             [(axis, ("tuple", glam_name("Vec4", width), [(kind, x) for x in col]))
              for axis, col in zip(("x_axis", "y_axis", "z_axis", "w_axis"), m)]) for m in wt[0]]
    return ("struct", "WorldTransforms", [("matrices", ("list", mats)), ("index", ("list", [("int", v) for v in wt[1]]))])


def kinematics_debug_rows(both, rng):
    """WorldTransforms' derived Debug (M2c part 1), both tiers: `WorldTransforms { matrices: [Mat4 { x_axis: Vec4(…),
    … }], index: [0, 4294967295] }`, on small skeletons (ids below 8)."""
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        skels = fk_tests_skeletons(T)[:1] + [fk_tests_skeletons(T)[2], fk_tests_skeletons(T)[3]]
        skels += [sk_random(T, rng, 0) for _ in range(6)]
        for name, bones in skels:
            bones = [b for b in bones if b[0] < 8 and (b[2] is None or b[2] < 8)][:3]
            pose = pose_draw(T, P, rng, 3)
            pos, rot = fk_root_draw(T, P, rng)
            wt = fk_model(P, bones, pose, pos, rot)
            both(f"Debug<WorldTransforms{d}>", fk_in_tokens(T, (name, bones, pose, pos, rot)), wt_debug_value(wt, T.width))


# ── body (M2c part 2): rust-old/src/body.rs, transcribed ──
# A body is (skeleton name, bones, pose, joints, transforms or None, center of mass or None). A script is a list of
# operations; a row gives what each one leaves observable.

BODY_UPDATE, BODY_SET_POSE, BODY_SET_JOINT, BODY_ADD_JOINT, BODY_CONSTRAIN, BODY_VIOLATION, BODY_QUERY = range(1, 8)
BODY_ADD_MUSCLE = 8  # M4 part 1


def body_new(name, bones):
    """`Body::new` (body.rs:34): a rest pose of the bone count's slots, no joints or muscles, nothing computed."""
    return {"name": name, "bones": bones, "pose": [None] * len(bones), "joints": [], "muscles": [], "wt": None,
            "com": None}


def body_violation(T, P, b, j):
    """A joint's violation of its child's pose rotation, the child a stored BoneId read saturated."""
    return joint_violation(T, P, j[1], j[4], pose_get(b["pose"], bone_id_sat(j[3])))


def body_step(T, P, b, op):
    """One operation on body b (updated in place): its outputs."""
    r = T.rnd
    k = op[0]
    out = []
    if k == BODY_UPDATE:
        b["wt"] = fk_model(P, b["bones"], b["pose"], op[1], op[2])
        b["com"] = world_com_model(T, P, b["bones"], b["wt"])
    elif k == BODY_SET_POSE:
        b["pose"], b["wt"], b["com"] = list(op[1]), None, None
    elif k == BODY_SET_JOINT:
        b["wt"], b["com"] = None, None
        pose_set(b["pose"], op[1], op[2])
    elif k == BODY_ADD_JOINT:
        b["joints"].append(op[1])
        out.append(g.i(len(b["joints"])))
    elif k == BODY_ADD_MUSCLE:
        mu = list(op[1])
        mu[2], mu[3] = max(0, min(65535, mu[2])), max(0, min(65535, mu[3]))
        b["muscles"].append(mu)
        out.append(g.i(len(b["muscles"])))
    elif k == BODY_CONSTRAIN:
        # `constrain_pose` (body.rs:118): each joint in order clamps its child's pose rotation when its violation
        # passes 1e-6 (a NaN does not), and any clamp invalidates.
        count = 0
        for j in b["joints"]:
            child = bone_id_sat(j[3])
            cur = pose_get(b["pose"], child)
            if joint_violation(T, P, j[1], j[4], cur) > rs.decimal_to("0.000001", T.width):
                pose_set(b["pose"], child, joint_clamp_rotation(P, j[1], j[4], cur))
                count += 1
        if count:
            b["wt"], b["com"] = None, None
        out.append(g.i(count))
    elif k == BODY_VIOLATION:
        # `total_violation` (body.rs:141): Rust's float Sum, seeded with −0.
        total = -0.0
        for j in b["joints"]:
            total = r(total + body_violation(T, P, b, j))
        out.append(T.tok(total))
    elif k == BODY_QUERY:
        wt = b["wt"]
        pos = None if wt is None else wt_position(wt, op[1])
        rot = None if wt is None else wt_rotation(P, wt, op[1])
        out += [g.NONE] if pos is None else [T.tok(x) for x in pos]
        out += [g.NONE] if rot is None else [T.tok(x) for x in rot]
    out.append(g.b(b["wt"] is not None))
    if k in (BODY_UPDATE, BODY_QUERY):
        out += [g.NONE] if b["com"] is None else [T.tok(x) for x in b["com"]]
    return out


def body_op_tokens(T, op):
    k = op[0]
    if k == BODY_UPDATE:
        return [g.i(k)] + [T.tok(x) for x in tuple(op[1]) + tuple(op[2])]
    if k == BODY_SET_POSE:
        return [g.i(k)] + pose_tokens(T, op[1])
    if k == BODY_SET_JOINT:
        return [g.i(k), g.i(op[1])] + [T.tok(x) for x in op[2]]
    if k == BODY_ADD_JOINT:
        return [g.i(k)] + jt_joint_tokens(T, op[1])
    if k == BODY_ADD_MUSCLE:
        return [g.i(k)] + mu_tokens(T, op[1])
    if k == BODY_QUERY:
        return [g.i(k), g.i(op[1])]
    return [g.i(k)]


def body_biped(T):
    """body.rs's test skeleton: pelvis (0.2 m, 10 kg), femur_l off it, tibia_l below the femur."""
    r = T.rnd
    I = gl.IDENTITY
    return (b"biped", [(0, b"pelvis", None, r(0.2), r(10.0), (0.0, 0.0, 0.0), I),
                       (1, b"femur_l", 0, r(0.45), r(4.0), (r(-0.1), r(-0.1), 0.0), I),
                       (2, b"tibia_l", 1, r(0.4), r(3.0), (0.0, r(-0.45), 0.0), I)])


def body_script(T, P, rng, bones, nops):
    """A drawn script: updates, poses set whole or joint by joint (ids inside, past the end, the skeleton's own),
    joints added (the presets on the skeleton's bones, drawn ones with every type and limit kind), constraints, the
    total violation, and queries before and after updates."""
    ids = sorted({b[0] for b in bones}) or [0]
    _, _, joints = jt_draws(T, rng)
    ops = []
    for _ in range(nops):
        k = rng.int(1, 7)
        if k == BODY_UPDATE:
            ops.append((k,) + fk_root_draw(T, P, rng))
        elif k == BODY_SET_POSE:
            ops.append((k, pose_draw(T, P, rng, min(len(bones) + 2, 10))))
        elif k == BODY_SET_JOINT:
            bid = ids[rng.int(0, len(ids) - 1)] if rng.int(0, 2) else rng.int(0, len(bones) + 3)
            ops.append((k, bid, pose_draw_quat(T, P, rng)))
        elif k == BODY_ADD_JOINT:
            if rng.int(0, 1):
                c = ids[rng.int(0, len(ids) - 1)]
                j = joint_preset(T, ("human_knee", "human_shoulder")[rng.int(0, 1)], max(c - 1, 0), c)
            else:
                j = joints[rng.int(0, len(joints) - 1)]
                j = j[:3] + (ids[rng.int(0, len(ids) - 1)] if rng.int(0, 2) else j[3],) + j[4:]
            ops.append((k, j))
        elif k == BODY_QUERY:
            ops.append((k, ids[rng.int(0, len(ids) - 1)] if rng.int(0, 3) else rng.int(0, 70000)))
        else:
            ops.append((k,))
    return ops


def body_rows():
    """body.rs (M2c part 2), both tiers (`Body::script` / `Body64::script`): scripts of updates, whole and per-joint
    pose changes, joints added, constraints, total violations and queries on body.rs's biped, kinematics.rs's chain,
    the Rust tests' skeletons, chains and drawn ones (sparse, faulty, ill-valued), each output what the operation
    leaves observable: whether the body is updated, its center of mass, a query's position and rotation, a
    constraint's count, the violation. Class A: FK in glam's scalar order, `acos` correctly rounded."""
    m = g.Module("body")
    rng = Rng(0x626F6479)  # "body"
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        skels = [body_biped(T), fk_tests_skeletons(T)[0]] + [sk_literal(T, sk) for sk in sk_fixed()]
        skels += [fk_chain(T, n) for n in (5, 20)] + [sk_random(T, rng, k % 5) for k in range(40)]
        skels = [(n, bs) for n, bs in skels if len(bs) <= 30]
        for name, bones in skels:
            scripts = [body_script(T, P, rng, bones, rng.int(4, 12)) for _ in range(2)]
            # One aimed at constrain_pose: a knee bent backwards is clamped once (invalidating an update), then a NaN
            # rotation on the same bone gives a NaN violation, which clamps nothing.
            c = bones[-1][0] if bones else 1
            back = gl.quat_from_rotation_x(P, T.rnd(-0.8))
            origin = ((0.0, 0.0, 0.0), gl.IDENTITY)
            scripts.append([(BODY_ADD_JOINT, joint_preset(T, "human_knee", max(c - 1, 0), c)), (BODY_SET_JOINT, c, back),
                            (BODY_UPDATE,) + origin, (BODY_VIOLATION,), (BODY_CONSTRAIN,), (BODY_QUERY, c),
                            (BODY_VIOLATION,), (BODY_UPDATE,) + origin, (BODY_SET_JOINT, c, (NAN, 0.0, 0.0, 1.0)),
                            (BODY_CONSTRAIN,), (BODY_VIOLATION,), (BODY_QUERY, c)])
            for ops in scripts:
                b = body_new(name, bones)
                ins = sk_skeleton_tokens(T, name, bones) + [g.v(len(ops))]
                outs = []
                for op in ops:
                    ins += body_op_tokens(T, op)
                    outs += body_step(T, P, b, op)
                m.row(f"Body{d}::script", "A", ins, outs)
    body_muscle_rows(m, Rng(0x62646D75))  # "bdmu"
    return m


def body_script_mu(T, rng, ops, k):
    """ops with k muscles added at drawn places, the first with ids drawn past the BoneId range as well as inside it
    (saturated on the way in)."""
    ops = list(ops)
    far = [-5, -1, 0, 65535, 65536, 70000]
    for j in range(k):
        mu = mu_draw(T, rng)
        if j == 0:
            mu[2], mu[3] = far[rng.int(0, 5)], far[rng.int(0, 5)]
        ops.insert(rng.int(0, len(ops)), (BODY_ADD_MUSCLE, mu))
    return ops


def body_muscle_rows(m, rng):
    """M4 part 1's body rows, both tiers (`Body::script` / `Body64::script`): body.rs's `add_joint_and_muscle` script
    (a knee and a quad on the biped), and drawn scripts with muscles added among the other operations (each add's
    output the muscle count, which nothing else changes)."""
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        r = T.rnd
        name, bones = body_biped(T)
        quad = mu_new(T, b"quad", 1, 2, 1, r(5000.0), r(0.3))
        scripts = [[(BODY_ADD_JOINT, joint_preset(T, "human_knee", 1, 2)), (BODY_ADD_MUSCLE, quad)]]
        skels = [body_biped(T), fk_chain(T, 5)] + [sk_random(T, rng, k % 5) for k in range(10)]
        skels = [(n, bs) for n, bs in skels if len(bs) <= 30]
        for sname, sbones in skels:
            ops = body_script_mu(T, rng, body_script(T, P, rng, sbones, rng.int(3, 8)), rng.int(1, 4))
            scripts.append((sname, sbones, ops))
        for k, sc in enumerate(scripts):
            sname, sbones, ops = (name, bones, sc) if k == 0 else sc
            b = body_new(sname, sbones)
            ins = sk_skeleton_tokens(T, sname, sbones) + [g.v(len(ops))]
            outs = []
            for op in ops:
                ins += body_op_tokens(T, op)
                outs += body_step(T, P, b, op)
            m.row(f"Body{d}::script", "A", ins, outs)


def body_debug_value(T, b):
    w = T.width
    kind = "f32" if w == 32 else "f64"
    skel = ("struct", "Skeleton", [("name", ("str", rs.from_utf8_lossy(b["name"]))),
                                   ("bones", ("list", [sk_bone_value(x, w) for x in b["bones"]]))])
    wt = ("unit", "None") if b["wt"] is None else ("tuple", "Some", [wt_debug_value(b["wt"], w)])
    com = ("unit", "None") if b["com"] is None else ("tuple", "Some", [("tuple", glam_name("Vec3", w),
                                                                         [(kind, x) for x in b["com"]])])
    return ("struct", "Body", [("skeleton", skel), ("pose", pose_value(b["pose"], w)),
                               ("joints", ("list", [jt_joint_value(j, w) for j in b["joints"]])),
                               ("muscles", ("list", [mu_value(x, w) for x in b["muscles"]])), ("transforms", wt),
                               ("center_of_mass", com)])


def body_debug_rows(both, rng):
    """Body's derived Debug (M2c part 2, muscles from M4 part 1), both tiers, after short scripts on body.rs's biped
    and small skeletons: `Body { skeleton: …, pose: …, joints: […], muscles: […], transforms: None | Some(…),
    center_of_mass: … }`."""
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        skels = [body_biped(T), body_biped(T)] + [sk_random(T, rng, 0) for _ in range(6)]
        for name, bones in skels:
            bones = [x for x in bones if x[0] < 6 and (x[2] is None or x[2] < 6)][:3]
            ops = [op for op in body_script(T, P, rng, bones, rng.int(1, 4)) if op[0] != BODY_SET_POSE]
            b = body_new(name, bones)
            for op in ops:
                body_step(T, P, b, op)
            if len(b["pose"]) > 6:
                continue
            both(f"Debug<Body{d}>", sk_skeleton_tokens(T, name, bones) + [g.v(len(ops))]
                 + [t for op in ops for t in body_op_tokens(T, op)], body_debug_value(T, b))
    # M4 part 1: bodies with muscles (on their own draws, after the rows above).
    rng = Rng(0x62646D64)  # "bdmd"
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        for name, bones in [body_biped(T)] + [sk_random(T, rng, 0) for _ in range(3)]:
            bones = [x for x in bones if x[0] < 6 and (x[2] is None or x[2] < 6)][:3]
            ops = [op for op in body_script(T, P, rng, bones, rng.int(1, 3)) if op[0] != BODY_SET_POSE]
            ops = body_script_mu(T, rng, ops, rng.int(1, 2))
            b = body_new(name, bones)
            for op in ops:
                body_step(T, P, b, op)
            if len(b["pose"]) > 6:
                continue
            both(f"Debug<Body{d}>", sk_skeleton_tokens(T, name, bones) + [g.v(len(ops))]
                 + [t for op in ops for t in body_op_tokens(T, op)], body_debug_value(T, b))


# ── ik (M3 part 1: the chain and its geometry): rust-old/src/ik.rs, transcribed ──
# A chain is (bone ids, joints); a joint as the joint model's tuple. The geometry is (positions n + 1, lengths n,
# axes n, the parent frame's rotation).

def ik_bone(bones, bid):
    """`Skeleton::get_bone`: the bone itself (sk_get_bone gives its index), or None."""
    k = sk_get_bone(bones, bid)
    return None if k is None else bones[k]


def ik_free_joint(name, parent, child):
    """IKChain::from_skeleton's joint per bone: a free ball joint, stiffness and damping 0."""
    return (name, 0, parent, child, (None, None, None), 0.0, 0.0)


def ik_from_skeleton(bones, root, effector):
    """`IKChain::from_skeleton` (ik.rs:51): from the effector up to the root, a free ball joint per bone (its parent
    the bone's parent, or itself for a root); None when a bone is missing, the walk leaves the skeleton before the
    root, or it visits more bones than the skeleton has (a parent cycle). Returns (ids, joints) root first."""
    path, joints = [], []
    cur = effector
    while True:
        if len(path) >= len(bones):
            return None
        b = ik_bone(bones, cur)
        if b is None:
            return None
        path.append(cur)
        joints.append(ik_free_joint(b[1], cur if b[2] is None else b[2], cur))
        if cur == root:
            break
        if b[2] is None:
            return None
        cur = b[2]
    return path[::-1], joints[::-1]


def ik_total_length(T, bones, ids):
    """`IKChain::total_length`: the lengths of the chain's bones that exist, Rust's float sum (from −0)."""
    total = -0.0
    for k in ids:
        b = ik_bone(bones, k)
        if b is not None:
            total = T.rnd(total + b[3])
    return total


def ik_any_perpendicular(T, P, v):
    """ik.rs's `any_perpendicular`: v × X when |v.x| < 0.9, else v × Z, normalized."""
    helper = (1.0, 0.0, 0.0) if abs(v[0]) < rs.decimal_to("0.9", T.width) else (0.0, 0.0, 1.0)
    return gl.vec3_normalize(P, gl.vec3_cross(P, v, helper))


def ik_rotation_between(T, P, a, b):
    """ik.rs's `rotation_between`: the dot clamped to [−1, 1] (NaN kept); the identity past 0.999999, a half turn
    about any perpendicular below −0.999999, else the axis a × b normalized and the angle acos(dot) (correctly
    rounded)."""
    lim = rs.decimal_to("0.999999", T.width)
    dot = rclamp(gl.vec3_dot(P, a, b), -1.0, 1.0)
    if dot > lim:
        return gl.IDENTITY
    if dot < -lim:
        return gl.quat_from_axis_angle(P, ik_any_perpendicular(T, P, a), P.pi)
    return gl.quat_from_axis_angle(P, gl.vec3_normalize(P, gl.vec3_cross(P, a, b)), T.acos(dot))


def ik_geometry(T, P, bones, ids, root_pos, root_rot):
    """`ChainGeometry::new` (ik.rs:116): None for an empty chain, a missing bone or a pair that is not parent → child;
    else the parent frame from the root through the first bone's ancestry (root first, a missing ancestor skipped),
    and per chain bone its rest origin, the segment to the next bone (or along its direction for its length), the
    segment's length and unit axis (the bone's direction when the segment is zero)."""
    if not ids:
        return None
    for pp, pc in zip(ids, ids[1:]):
        c = ik_bone(bones, pc)
        if c is None or c[2] != pp:
            return None
    first = ik_bone(bones, ids[0])
    if first is None:
        return None
    prot, ppos = root_rot, root_pos
    if first[2] is not None:
        for k in reversed(sk_chain_to_root(bones, first[2])[0]):
            b = ik_bone(bones, k)
            if b is None:
                continue
            ppos = gl.vec3_add(P, ppos, gl.quat_mul_vec3(P, prot, b[5]))
            prot = gl.quat_mul_quat(P, prot, b[6])
    positions, lengths, axes = [], [], []
    origin = gl.vec3_add(P, ppos, gl.quat_mul_vec3(P, prot, first[5]))
    frame = prot
    n = len(ids)
    for i, k in enumerate(ids):
        b = ik_bone(bones, k)
        frame = gl.quat_mul_quat(P, frame, b[6])
        if i + 1 < n:
            seg = ik_bone(bones, ids[i + 1])[5]
        else:
            d = sk_bone_direction(P, bones, k)
            if d is None:
                return None
            seg = gl.vec3_scale(P, d, b[3])
        length = gl.vec3_length(P, seg)
        axis = gl.vec3_try_normalize(P, seg)
        if axis is None:
            axis = sk_bone_direction(P, bones, k)
            if axis is None:
                return None
        positions.append(origin)
        lengths.append(length)
        axes.append(axis)
        origin = gl.vec3_add(P, origin, gl.quat_mul_vec3(P, frame, seg))
    positions.append(origin)
    return positions, lengths, axes, prot


def ik_to_pose(T, P, bones, ids, joints, geom, positions, effector_rot):
    """`ChainGeometry::to_pose` (ik.rs:193): a rest pose of the bone count's slots; per chain bone, the effector's
    given world rotation (last bone) or the shortest arc from its axis to the next solved position (the identity when
    that direction is zero), clamped to its joint's limits when it has one, the clamp feeding the frames below."""
    pose = [None] * len(bones)
    prot = geom[3]
    n = len(ids)
    for i, k in enumerate(ids):
        b = ik_bone(bones, k)
        frame = gl.quat_mul_quat(P, prot, b[6])
        if effector_rot is not None and i + 1 == n:
            local = gl.quat_mul_quat(P, gl.quat_inverse(frame), effector_rot)
        else:
            desired = gl.vec3_normalize_or_zero(P, gl.vec3_sub(P, positions[i + 1], positions[i]))
            ld = gl.quat_mul_vec3(P, gl.quat_inverse(frame), desired)
            local = gl.IDENTITY if ld == (0.0, 0.0, 0.0) else ik_rotation_between(T, P, geom[2][i], ld)
        clamped = joint_clamp_rotation(P, joints[i][1], joints[i][4], local) if i < len(joints) else local
        pose_set(pose, k, clamped)
        prot = gl.quat_mul_quat(P, frame, clamped)
    return pose


def ik_two_bone_skeleton(T):
    I, Z = gl.IDENTITY, (0.0, 0.0, 0.0)
    return (b"two_bone", [(0, b"upper", None, 1.0, 1.0, Z, I), (1, b"lower", 0, 1.0, 1.0, (0.0, 1.0, 0.0), I)])


def ik_three_bone_skeleton(T):
    I, Z = gl.IDENTITY, (0.0, 0.0, 0.0)
    up = (0.0, 1.0, 0.0)
    return (b"three_bone", [(0, b"a", None, 1.0, 1.0, Z, I), (1, b"b", 0, 1.0, 1.0, up, I),
                            (2, b"c", 1, 1.0, 1.0, up, I)])


def ik_downward_leg(T):
    """ik.rs's `downward_leg`: pelvis, thigh, shin and foot hanging along −Y."""
    r = T.rnd
    I = gl.IDENTITY
    return (b"leg", [(0, b"pelvis", None, r(0.2), r(10.0), (0.0, 0.0, 0.0), I),
                     (1, b"thigh", 0, r(0.45), r(4.0), (r(0.1), r(-0.1), 0.0), I),
                     (2, b"shin", 1, r(0.4), r(3.0), (0.0, r(-0.45), 0.0), I),
                     (3, b"foot", 2, r(0.15), r(1.0), (0.0, r(-0.4), 0.0), I)])


def ik_arm(T):
    """benchmarks.rs's `build_two_bone_chain` skeleton: shoulder, upper_arm and forearm hanging along −Y."""
    r = T.rnd
    I = gl.IDENTITY
    return (b"arm", [(0, b"shoulder", None, 0.0, 1.0, (0.0, 0.0, 0.0), I),
                     (1, b"upper_arm", 0, r(0.3), 1.0, (0.0, r(-0.3), 0.0), I),
                     (2, b"forearm", 1, r(0.25), r(0.8), (0.0, r(-0.25), 0.0), I)])


def ik_skeletons(T, rng):
    """The skeletons IK rows run on: ik.rs's fixtures, the bench's arm and chain, the Rust tests' set, allometric ones,
    and drawn ones of every mode."""
    skels = [ik_two_bone_skeleton(T), ik_three_bone_skeleton(T), ik_downward_leg(T), ik_arm(T), fk_chain(T, 5)]
    skels += [sk_literal(T, sk) for sk in sk_fixed()]
    mam = al_preset("mammalian")
    skels += [allometric_skeleton_model(T, 70.0, 0, mam), allometric_skeleton_model(T, 30.0, 1, mam)]
    skels += [sk_random(T, rng, k % 5) for k in range(30)]
    return [(n, bs) for n, bs in skels if len(bs) <= 25]


def ik_chain_out(T, ids, joints):
    """A chain as row outputs: its id count and ids, its joint count and each joint (jt_joint_out's form)."""
    out = [g.v(len(ids))] + [g.i(k) for k in ids] + [g.v(len(joints))]
    for j in joints:
        out += jt_joint_out(T, j)
    return out


def ik_chains_of(bones, rng):
    """(root, effector) pairs: every leaf to the root, short spans, a bone with itself, missing ids, reversed pairs."""
    ids = [b[0] for b in bones]
    pairs = []
    for _ in range(4):
        if not ids:
            break
        e = ids[rng.int(0, len(ids) - 1)]
        chain = sk_chain_to_root(bones, e)[0]
        pairs.append((chain[-1], e))
        pairs.append((chain[min(len(chain) - 1, rng.int(0, 3))], e))
    if ids:
        pairs += [(ids[0], ids[0]), (ids[-1], ids[0]), (ids[0], 65535), (9999, ids[-1])]
    return pairs


def ik_rows():
    """ik.rs part 1 (M3 part 1), both tiers (`IKChain::…` / `IKChain64::…`, `ik::…` / `ik64::…`): from_skeleton over
    every kind of span (cycles, missing bones, a root that is no ancestor) and total_length; the chain geometry over
    those chains and malformed ones (non-contiguous, empty, missing bones) under drawn roots; rotation_between over
    unit pairs around its ±0.999999 thresholds (±1 ulp), parallel, opposite, perpendicular, zero and NaN;
    any_perpendicular either side of |x| = 0.9; and to_pose over drawn solved positions, with and without an effector
    rotation and joint limits. Class A: glam's scalar order, acos and sin_cos correctly rounded."""
    m = g.Module("ik")
    rng = Rng(0x696B6331)  # "ikc1"
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        r = T.rnd
        for name, bones in ik_skeletons(T, rng):
            sk = sk_skeleton_tokens(T, name, bones)
            for root, eff in ik_chains_of(bones, rng):
                ch = ik_from_skeleton(bones, root, eff)
                out = [g.NONE] if ch is None else ik_chain_out(T, ch[0], ch[1])
                m.row(f"IKChain{d}::from_skeleton", "A", sk + [g.i(root), g.i(eff)], out)
                if ch is None:
                    ids = [eff, root] if rng.int(0, 1) else []
                    joints = []
                else:
                    ids, joints = ch
                    if rng.int(0, 3) == 0 and len(ids) > 1:
                        ids = ids[::-1]
                m.row(f"IKChain{d}::total_length", "A", sk + [g.v(len(ids))] + [g.i(k) for k in ids],
                      [T.tok(ik_total_length(T, bones, ids))])
                pos, rot = fk_root_draw(T, P, rng)
                geom = ik_geometry(T, P, bones, ids, pos, rot)
                ins = sk + [g.v(len(ids))] + [g.i(k) for k in ids] + [T.tok(x) for x in tuple(pos) + tuple(rot)]
                if geom is None:
                    m.row(f"ik{d}::geometry", "A", ins, [g.NONE])
                    continue
                gout = [g.v(len(geom[0]))] + [T.tok(x) for v in geom[0] for x in v] + [T.tok(x) for x in geom[1]]
                gout += [T.tok(x) for v in geom[2] for x in v] + [T.tok(x) for x in geom[3]]
                m.row(f"ik{d}::geometry", "A", ins, gout)
                # to_pose over the rest positions moved by a drawn amount, with or without an effector rotation (on
                # skeletons whose ids stay small: the pose has a slot for every id up to the largest).
                if max(b[0] for b in bones) >= 64:
                    continue
                if not joints:
                    joints = [ik_free_joint(b"j", k, k) for k in ids]
                joints = [j if rng.int(0, 2) else joint_preset(T, "human_knee", j[2], j[3]) for j in joints]
                joints = joints[:len(joints) - rng.int(0, 1)]
                for _ in range(2):
                    sol = [gl.vec3_add(P, p, tuple(r(rng.uniform(-0.3, 0.3)) for _ in range(3))) for p in geom[0]]
                    if rng.int(0, 5) == 0:
                        sol[1] = sol[0]
                    eff_rot = None if rng.int(0, 2) else pose_draw_quat(T, P, rng)
                    pose = ik_to_pose(T, P, bones, ids, joints, geom, sol, eff_rot)
                    tins = ins + [g.v(len(joints))] + [t for j in joints for t in jt_joint_tokens(T, j)]
                    tins += [T.tok(x) for v in sol for x in v]
                    tins += [g.NONE] if eff_rot is None else [T.tok(x) for x in eff_rot]
                    m.row(f"ik{d}::to_pose", "A", tins, pose_out(T, pose))
        for _ in range(400):
            a = gl.vec3_normalize(P, tuple(r(rng.uniform(-1, 1)) for _ in range(3)))
            k = rng.int(0, 7)
            if k == 0:
                b = a
            elif k == 1:
                b = tuple(-x for x in a)
            elif k == 2:
                b = ik_any_perpendicular(T, P, a)
            elif k == 3:
                # Near the thresholds: a tilted by a tiny angle either way.
                tilt = r([1e-3, 1.4e-3, 1.414e-3, 1.415e-3, 1.42e-3, 1.5e-3, 2e-3][rng.int(0, 6)])
                b = gl.vec3_normalize(P, gl.vec3_add(P, a, gl.vec3_scale(P, ik_any_perpendicular(T, P, a), tilt)))
                if rng.int(0, 1):
                    b = tuple(-x for x in b)
            elif k == 4:
                b = (0.0, 0.0, 0.0)
            elif k == 5:
                b = (NAN, 0.0, 0.0)
            else:
                b = gl.vec3_normalize(P, tuple(r(rng.uniform(-1, 1)) for _ in range(3)))
            m.row(f"ik{d}::rotation_between", "A", [T.tok(x) for x in a + b],
                  [T.tok(x) for x in ik_rotation_between(T, P, a, b)])
        nine = r(rs.decimal_to("0.9", T.width))
        for x in [nine, T.next_up(nine), T.next_down(nine), -nine, T.next_down(-nine), 0.0, 1.0, -1.0]:
            for yz in [(0.0, 0.0), (r(0.3), r(0.1)), (r(rng.uniform(-1, 1)), r(rng.uniform(-1, 1)))]:
                v = (x,) + yz
                m.row(f"ik{d}::any_perpendicular", "A", [T.tok(c) for c in v],
                      [T.tok(c) for c in ik_any_perpendicular(T, P, v)])
    ik_two_bone_rows(m)
    ik_fabrik_rows(m)
    return m


def ik_tip_after(P, bones, pose, bone, root_pos, root_rot):
    """ik.rs's test helper `tip_after`: FK of the pose, then the bone's matrix applied to its direction × length."""
    wt = fk_model(P, bones, pose, root_pos, root_rot)
    k = wt_slot(wt, bone)
    b = ik_bone(bones, bone)
    d = sk_bone_direction(P, bones, bone)
    return gl.mat4_transform_point3(P, wt[0][k], gl.vec3_scale(P, d, b[3]))


def ik_solve_two_bone(T, P, bones, ids, joints, target, pole, root_pos, root_rot):
    """`solve_two_bone` (ik.rs:247): None unless the chain has two bones and the target is finite, and unless the
    geometry stands and the target is within the sum of the segments less 1e-6; else the elbow by the law of cosines in
    the bend plane (toward a finite pole, else away from the first bone's rest direction, else any perpendicular), and
    the pose aiming both bones through it to the target. Every operation in Rust's order at the tier's width."""
    r = T.rnd
    eps = rs.decimal_to("0.000001", T.width)
    if len(ids) != 2 or not gl.vec3_is_finite(target):
        return None
    geom = ik_geometry(T, P, bones, ids, root_pos, root_rot)
    if geom is None:
        return None
    la, lb = geom[1][0], geom[1][1]
    root = geom[0][0]
    to_target = gl.vec3_sub(P, target, root)
    dist = gl.vec3_length(P, to_target)
    if dist > r(r(la + lb) - eps):
        return None
    rest_dir = gl.vec3_normalize_or_zero(P, gl.vec3_sub(P, geom[0][1], geom[0][0]))
    td = gl.vec3_try_normalize(P, to_target)
    if td is None:
        td = rest_dir

    def perp(v):
        return gl.vec3_try_normalize(P, gl.vec3_sub(P, v, gl.vec3_scale(P, td, gl.vec3_dot(P, v, td))))
    bend = None
    if pole is not None and gl.vec3_is_finite(pole):
        bend = perp(gl.vec3_sub(P, pole, root))
    if bend is None:
        v = perp(rest_dir)
        bend = None if v is None else gl.vec3_neg(v)
    if bend is None:
        bend = ik_any_perpendicular(T, P, td)
    if dist > eps and la > eps:
        num = r(r(r(la * la) + r(dist * dist)) - r(lb * lb))
        cos_a = rclamp(r(num / r(r(2.0 * la) * dist)), -1.0, 1.0)
    else:
        cos_a = 0.0
    sin_a = r(math.sqrt(rmax(r(1.0 - r(cos_a * cos_a)), 0.0)))
    elbow = gl.vec3_add(P, root, gl.vec3_scale(P, gl.vec3_add(P, gl.vec3_scale(P, td, cos_a),
                                                              gl.vec3_scale(P, bend, sin_a)), la))
    return ik_to_pose(T, P, bones, ids, joints, geom, [root, elbow, target], None)


def ik_two_bone_chains(T, bones, rng):
    """Two-bone chains on a skeleton: parent → child pairs (from_skeleton's free joints, some given knee or shoulder
    limits, some a joint short), and chains the solver refuses (one bone, three, a pair that is not parent → child)."""
    out = []
    pairs = [(b[2], b[0]) for b in bones if b[2] is not None and ik_bone(bones, b[2]) is not None]
    for _ in range(min(3, len(pairs))):
        root, eff = pairs[rng.int(0, len(pairs) - 1)]
        ch = ik_from_skeleton(bones, root, eff)
        if ch is None:
            continue
        ids, joints = ch
        k = rng.int(0, 4)
        if k == 0:
            joints = [joint_preset(T, "human_shoulder", j[2], j[3]) for j in joints[:1]] + \
                     [joint_preset(T, "human_knee", j[2], j[3]) for j in joints[1:]]
        elif k == 1:
            joints = joints[:1]
        out.append((ids, joints))
    if bones:
        ids = [b[0] for b in bones]
        out.append(([ids[0]], [ik_free_joint(b"j", ids[0], ids[0])]))
        if len(ids) >= 3:
            out.append((ids[:3], []))
            out.append(([ids[2], ids[0]], []))
    return out


def ik_two_bone_targets(T, P, rng, geom, ids):
    """(target, pole) pairs for a chain: reachable draws, the reach's edge (the threshold's neighbours in ulps), past
    the reach, the root itself, along the rest axis, non-finite targets; poles absent, drawn, along the target line
    (no bend plane), opposite, at the root, non-finite."""
    r = T.rnd
    if geom is None or len(ids) != 2:
        return [((r(0.5), r(0.5), 0.0), None)]
    la, lb = geom[1][0], geom[1][1]
    root = geom[0][0]
    eps = rs.decimal_to("0.000001", T.width)
    edge = r(r(la + lb) - eps)

    def unit():
        return gl.vec3_normalize(P, tuple(r(rng.uniform(-1, 1)) for _ in range(3)))
    out = []
    for _ in range(3):
        u = unit()
        out.append((gl.vec3_add(P, root, gl.vec3_scale(P, u, r(rng.uniform(0.05, 0.95) * (la + lb)))), None))
    u = unit()
    s = edge
    for _ in range(3):
        s = T.next_down(s)
    for _ in range(7):
        out.append((gl.vec3_add(P, root, gl.vec3_scale(P, u, s)), None))
        s = T.next_up(s)
    out.append((gl.vec3_add(P, root, gl.vec3_scale(P, unit(), r(1.5 * (la + lb) + 0.1))), None))
    out.append((root, None))
    rest = gl.vec3_normalize_or_zero(P, gl.vec3_sub(P, geom[0][1], geom[0][0]))
    out.append((gl.vec3_add(P, root, gl.vec3_scale(P, rest, r(0.75 * (la + lb)))), None))
    out.append(((NAN, 0.0, 0.0), None))
    out.append(((INF, 0.0, 0.0), None))
    tgt = gl.vec3_add(P, root, gl.vec3_scale(P, unit(), r(0.6 * (la + lb))))
    line = gl.vec3_sub(P, tgt, root)
    for pole in [unit(), gl.vec3_add(P, root, gl.vec3_scale(P, line, r(2.0))),
                 gl.vec3_sub(P, root, gl.vec3_scale(P, line, r(3.0))), root, (NAN, 0.0, 0.0), (0.0, INF, 0.0)]:
        out.append((tgt, pole))
    return out


def ik_two_bone_rows(m):
    """solve_two_bone (M3 part 2), both tiers (`ik::solve_two_bone` / `ik64::…`): every chain ik_two_bone_chains gives
    on ik.rs's fixtures, the bench's arm, the Rust tests' skeletons, allometric and drawn ones, under drawn roots, at
    every target and pole ik_two_bone_targets gives. A solved row also gives the effector's tip after FK of its pose
    (ik.rs's `tip_after`): the FK round trip, on every row. Class A."""
    rng = Rng(0x696B7432)  # "ikt2"
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        r = T.rnd
        fixtures = [ik_two_bone_skeleton(T), ik_three_bone_skeleton(T), ik_downward_leg(T), ik_arm(T)]
        skels = fixtures + ik_skeletons(T, rng)[5:]
        reached = 0
        for si, (name, bones) in enumerate(skels):
            if bones and max(b[0] for b in bones) >= 64:
                continue
            sk = sk_skeleton_tokens(T, name, bones)
            for ids, joints in ik_two_bone_chains(T, bones, rng):
                pos, rot = fk_root_draw(T, P, rng) if rng.int(0, 2) else ((0.0, 0.0, 0.0), gl.IDENTITY)
                geom = ik_geometry(T, P, bones, ids, pos, rot)
                for tgt, pole in ik_two_bone_targets(T, P, rng, geom, ids):
                    pose = ik_solve_two_bone(T, P, bones, ids, joints, tgt, pole, pos, rot)
                    ins = sk + ik_chain_in(T, ids, joints) + [T.tok(x) for x in tgt] + [g.NONE]
                    ins += [g.NONE] if pole is None else [T.tok(x) for x in pole]
                    ins += [T.tok(x) for x in tuple(pos) + tuple(rot)]
                    if pose is None:
                        m.row(f"ik{d}::solve_two_bone", "A", ins, [g.NONE])
                        continue
                    tip = ik_tip_after(P, bones, pose, ids[1], pos, rot)
                    # The round trip holds for free joints under a unit root rotation (glam's inverse is the
                    # conjugate, so an unnormalized root scales the frames, in Rust as here) with no pole: a pole on
                    # the root → target line leaves a rounding residual that try_normalize accepts, so 1.2.0 bends
                    # toward noise and the elbow leaves the circle (port-parity.md §29).
                    free = all(j[1] == 0 and j[4] == (None, None, None) for j in joints) and len(joints) == 2
                    unit_root = abs(math.sqrt(sum(x * x for x in rot)) - 1.0) < 1e-5 and gl.vec3_is_finite(pos)
                    # And only in the reachable shell: a target nearer the root than |a − b| gets 1.2.0's documented
                    # best-effort fold toward it.
                    geo = ik_geometry(T, P, bones, ids, pos, rot)
                    dist = gl.vec3_length(P, gl.vec3_sub(P, tgt, geo[0][0]))
                    shell = dist >= abs(geo[1][0] - geo[1][1]) + 1e-3
                    # Nor with the target (nearly) along the first bone's rest direction: unless exactly along it,
                    # rounding leaves a residual try_normalize accepts, and 1.2.0 bends toward noise (§29).
                    rest = gl.vec3_normalize_or_zero(P, gl.vec3_sub(P, geo[0][1], geo[0][0]))
                    tdir = gl.vec3_normalize_or_zero(P, gl.vec3_sub(P, tgt, geo[0][0]))
                    shell = shell and abs(gl.vec3_dot(P, rest, tdir)) < 1.0 - 1e-4
                    if si < len(fixtures) and free and unit_root and pole is None and shell and gl.vec3_is_finite(tip):
                        miss = gl.vec3_length(P, gl.vec3_sub(P, tip, tgt))
                        if miss > 1e-3 * max(1.0, gl.vec3_length(P, tgt)):
                            raise SystemExit(f"gen: two-bone FK round trip misses by {miss} ({name}, {ids}, {tgt})")
                        reached += 1
                    m.row(f"ik{d}::solve_two_bone", "A", ins, pose_out(T, pose) + [T.tok(x) for x in tip])
        if reached < 20:
            raise SystemExit(f"gen: only {reached} two-bone round trips checked")


def ik_solve_fabrik(T, P, bones, ids, joints, target, orientation, root_pos, root_rot, max_iter, tol, stats=None):
    """`solve_fabrik` (ik.rs:308): None for a non-finite target or a chain the geometry refuses; a finite orientation,
    normalized, fixes the effector's world rotation and moves the goal to where its origin must be; None past the reach
    (the segments' sum from −0, plus max(tolerance, 1e-6), unless nothing is left to move and the goal is at the root);
    then from the rest positions, up to max_iter rounds while the end misses the goal by tolerance or more: the forward
    pass from the goal to the root, the backward pass from the root out; the tip set to the target under an
    orientation; and to_pose. Every operation in Rust's order at the tier's width."""
    r = T.rnd
    eps = rs.decimal_to("0.000001", T.width)
    if not gl.vec3_is_finite(target):
        return None
    geom = ik_geometry(T, P, bones, ids, root_pos, root_rot)
    if geom is None:
        return None
    n = len(ids)
    ori = gl.quat_normalize(P, orientation) if orientation is not None and gl.quat_is_finite(orientation) else None
    if ori is not None:
        tip_offset = gl.quat_mul_vec3(P, ori, gl.vec3_scale(P, geom[2][n - 1], geom[1][n - 1]))
        goal, seg = gl.vec3_sub(P, target, tip_offset), n - 1
    else:
        goal, seg = target, n
    pos = list(geom[0])
    lengths = geom[1][:seg]
    reach = -0.0
    for length in lengths:
        reach = r(reach + length)
    root = pos[0]
    d = gl.vec3_length(P, gl.vec3_sub(P, goal, root))
    if d > r(reach + rmax(tol, eps)) and (seg > 0 or d > eps):
        return None
    converged, rounds = False, 0
    while rounds < max_iter and seg > 0:
        err = gl.vec3_length(P, gl.vec3_sub(P, pos[seg], goal))
        if err < tol:
            converged = True
            break
        pos[seg] = goal
        for i in range(seg - 1, -1, -1):
            dr = gl.vec3_normalize_or_zero(P, gl.vec3_sub(P, pos[i], pos[i + 1]))
            pos[i] = gl.vec3_add(P, pos[i + 1], gl.vec3_scale(P, dr, lengths[i]))
        pos[0] = root
        for i in range(seg):
            dr = gl.vec3_normalize_or_zero(P, gl.vec3_sub(P, pos[i + 1], pos[i]))
            pos[i + 1] = gl.vec3_add(P, pos[i], gl.vec3_scale(P, dr, lengths[i]))
        rounds += 1
    if stats is not None:
        stats["converged"] = converged
        stats["rounds"] = rounds  # the rounds run: at convergence, the `FABRIK converged` event's `iteration`
    if ori is not None:
        pos[n] = target
    return ik_to_pose(T, P, bones, ids, joints, geom, pos, ori)


def ik_fabrik_rows(m):
    """solve_fabrik (M3 part 3), both tiers (`ik::solve_fabrik` / `ik64::…`): chains of one to six bones (from_skeleton's
    free joints, some with human knee or shoulder limits, some short of joints) on ik.rs's fixtures, the bench's chain,
    the Rust tests' skeletons, allometric and drawn ones, under drawn roots; at reachable draws, the reach's edge (its
    threshold's neighbours in ulps), past it, the root, NaN; with orientations absent, drawn, unnormalized and NaN; at
    0, 1, 10 and 100 iterations and tolerances 0.001, 1e-4, 0, a negative one and NaN; and refused chains. A solved row
    also gives the effector's tip after FK of its pose. Class A."""
    rng = Rng(0x696B6633)  # "ikf3"
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        r = T.rnd
        eps = rs.decimal_to("0.000001", T.width)
        fixtures = [ik_two_bone_skeleton(T), ik_three_bone_skeleton(T), ik_downward_leg(T), ik_arm(T), fk_chain(T, 5)]
        mam = al_preset("mammalian")
        skels = fixtures + [allometric_skeleton_model(T, 70.0, 0, mam)] + ik_skeletons(T, rng)[5:]
        checked = 0
        for si, (name, bones) in enumerate(skels):
            if not bones or max(b[0] for b in bones) >= 64:
                continue
            sk = sk_skeleton_tokens(T, name, bones)
            chains = []
            for _ in range(3):
                e = bones[rng.int(0, len(bones) - 1)][0]
                up = sk_chain_to_root(bones, e)[0]
                root = up[min(len(up) - 1, rng.int(0, 5))]
                ch = ik_from_skeleton(bones, root, e)
                if ch is None:
                    continue
                ids, joints = ch
                k = rng.int(0, 5)
                if k == 0:
                    joints = [joint_preset(T, ("human_knee", "human_shoulder")[rng.int(0, 1)], j[2], j[3]) for j in joints]
                elif k == 1:
                    joints = joints[:-1]
                chains.append((ids, joints))
            ids_all = [b[0] for b in bones]
            if len(ids_all) >= 2:
                chains.append(([ids_all[-1], ids_all[0]], []))
            for ids, joints in chains:
                pos, rot = fk_root_draw(T, P, rng) if rng.int(0, 2) else ((0.0, 0.0, 0.0), gl.IDENTITY)
                geom = ik_geometry(T, P, bones, ids, pos, rot)
                cases = []
                if geom is None:
                    cases.append(((r(0.5), r(0.5), 0.0), None, 10, r(0.001)))
                else:
                    reach = -0.0
                    for length in geom[1]:
                        reach = r(reach + length)
                    root = geom[0][0]

                    def unit():
                        return gl.vec3_normalize(P, tuple(r(rng.uniform(-1, 1)) for _ in range(3)))
                    tols = [r(0.001), r(0.0001), 0.0, r(-0.5), NAN]
                    for _ in range(4):
                        tgt = gl.vec3_add(P, root, gl.vec3_scale(P, unit(), r(rng.uniform(0.1, 0.95) * reach)))
                        cases.append((tgt, None, [0, 1, 10, 100][rng.int(0, 3)], tols[rng.int(0, 2)]))
                    tol = r(0.001)
                    edge = r(reach + rmax(tol, eps))
                    u = unit()
                    sc = edge
                    for _ in range(2):
                        sc = T.next_down(sc)
                    for _ in range(5):
                        cases.append((gl.vec3_add(P, root, gl.vec3_scale(P, u, sc)), None, 10, tol))
                        sc = T.next_up(sc)
                    cases.append((gl.vec3_add(P, root, gl.vec3_scale(P, unit(), r(reach * 1.5 + 0.1))), None, 10, tol))
                    cases.append((root, None, 10, tol))
                    cases.append(((NAN, 0.0, 0.0), None, 10, tol))
                    for tl in [r(-0.5), NAN]:
                        cases.append((gl.vec3_add(P, root, gl.vec3_scale(P, unit(), r(0.5 * reach))), None, 20, tl))
                    for _ in range(3):
                        tgt = gl.vec3_add(P, root, gl.vec3_scale(P, unit(), r(rng.uniform(0.1, 0.9) * reach)))
                        ori = [pose_draw_quat(T, P, rng), tuple(r(rng.uniform(-2, 2)) for _ in range(4)),
                               (NAN, 0.0, 0.0, 1.0)][rng.int(0, 2)]
                        cases.append((tgt, ori, 30, r(0.0001)))
                    if si <= len(fixtures):
                        # The round trip's own cases: reachable targets, 100 iterations at 1e-4 (ik.rs's settings).
                        for _ in range(8):
                            tgt = gl.vec3_add(P, root, gl.vec3_scale(P, unit(), r(rng.uniform(0.3, 0.9) * reach)))
                            cases.append((tgt, None, 100, r(0.0001)))
                for tgt, ori, iters, tol in cases:
                    st = {}
                    pose = ik_solve_fabrik(T, P, bones, ids, joints, tgt, ori, pos, rot, iters, tol, st)
                    ins = sk + ik_chain_in(T, ids, joints) + [T.tok(x) for x in tgt]
                    ins += ([g.NONE] if ori is None else [T.tok(x) for x in ori]) + [g.NONE]
                    ins += [T.tok(x) for x in tuple(pos) + tuple(rot)] + [g.i(iters), T.tok(tol)]
                    if pose is None:
                        m.row(f"ik{d}::solve_fabrik", "A", ins, [g.NONE])
                        continue
                    tip = ik_tip_after(P, bones, pose, ids[-1], pos, rot)
                    # The round trip, where it must hold: a fixture's free chain under a unit root, no orientation,
                    # converged within its tolerance.
                    free = all(j[1] == 0 and j[4] == (None, None, None) for j in joints) and len(joints) == len(ids)
                    unit_root = abs(math.sqrt(sum(x * x for x in rot)) - 1.0) < 1e-5 and gl.vec3_is_finite(pos)
                    # Nor inside the radius the chain cannot fold to, max(0, 2 · longest − total): a target there
                    # (its root, for one bone) converges with the bones collapsed onto it, and to_pose leaves them
                    # at rest.
                    lens = geom[1]
                    inner = max(0.0, 2 * max(lens) - sum(lens)) + 1e-3
                    outside = gl.vec3_length(P, gl.vec3_sub(P, tgt, geom[0][0])) >= inner
                    if si < len(fixtures) + 1 and free and unit_root and ori is None and st.get("converged") \
                            and outside and gl.vec3_is_finite(tip) and tol > 0:
                        miss = gl.vec3_length(P, gl.vec3_sub(P, tip, tgt))
                        if miss > 2 * tol + 1e-3:
                            raise SystemExit(f"gen: FABRIK FK round trip misses by {miss} ({name}, {ids}, {tgt})")
                        checked += 1
                    m.row(f"ik{d}::solve_fabrik", "A", ins, pose_out(T, pose) + [T.tok(x) for x in tip])
        if checked < 30:
            raise SystemExit(f"gen: only {checked} FABRIK round trips checked")


def ik_chain_in(T, ids, joints):
    """A chain as row inputs: its id count and ids, its joint count and each joint (jt_joint_tokens)."""
    return [g.v(len(ids))] + [g.i(k) for k in ids] + [g.v(len(joints))] + [t for j in joints for t in jt_joint_tokens(T, j)]


def ik_debug_rows(both, rng):
    """IKChain's and IKTarget's derived Debug (M3 part 1), both tiers: `IKChain { bone_ids: [BoneId(1), …], joints:
    [Joint { … }] }`, and `IKTarget { position: Vec3(…), orientation: None | Some(Quat(…)), pole_vector: … }`."""
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        w = T.width
        kind = "f32" if w == 32 else "f64"
        v3, q4 = glam_name("Vec3", w), glam_name("Quat", w)
        for name, bones in [ik_two_bone_skeleton(T), ik_three_bone_skeleton(T), ik_downward_leg(T), ik_arm(T)]:
            ch = ik_from_skeleton(bones, bones[0][0], bones[-1][0])
            ids, joints = ch
            joints = [j if rng.int(0, 1) else joint_preset(T, "human_knee", j[2], j[3]) for j in joints][:3]
            ins = [g.v(len(ids))] + [g.i(k) for k in ids] + [g.v(len(joints))]
            ins += [t for j in joints for t in jt_joint_tokens(T, j)]
            both(f"Debug<IKChain{d}>", ins,
                 ("struct", "IKChain", [("bone_ids", ("list", [("tuple", "BoneId", [("int", k)]) for k in ids])),
                                        ("joints", ("list", [jt_joint_value(j, w) for j in joints]))]))
        for _ in range(8):
            pos = tuple(T.rnd(rng.uniform(-2, 2)) for _ in range(3))
            ori = None if rng.int(0, 1) else pose_draw_quat(T, P, rng)
            pole = None if rng.int(0, 1) else tuple(T.rnd(rng.uniform(-2, 2)) for _ in range(3))
            ins = [T.tok(x) for x in pos] + ([g.NONE] if ori is None else [T.tok(x) for x in ori])
            ins += [g.NONE] if pole is None else [T.tok(x) for x in pole]
            some = lambda val, name: ("unit", "None") if val is None else ("tuple", "Some", [("tuple", name, [(kind, x) for x in val])])  # noqa: E731
            both(f"Debug<IKTarget{d}>", ins,
                 ("struct", "IKTarget", [("position", ("tuple", v3, [(kind, x) for x in pos])),
                                         ("orientation", some(ori, q4)), ("pole_vector", some(pole, v3))]))


# ── muscle (M4 part 1): rust-old/src/muscle.rs, transcribed ──
# A muscle is a list in Muscle's field order: name, group, origin, insertion, max_force_n, rest_length, activation,
# max_velocity, passive_strain, pennation_angle, origin_offset (3), insertion_offset (3), excitation, tau_activation,
# tau_deactivation, tendon_slack_length, tendon_stiffness.

MU_FIELDS = ["name", "group", "origin_bone", "insertion_bone", "max_force_n", "rest_length", "activation",
             "max_velocity", "passive_strain", "pennation_angle", "origin_offset", "insertion_offset", "excitation",
             "tau_activation", "tau_deactivation", "tendon_slack_length", "tendon_stiffness"]
MU_ANTAGONISTS = {(0, 1), (1, 0), (2, 3), (3, 2)}   # (Flexor, Extensor), (Abductor, Adductor), both ways


def mu_const(path, T):
    """A constant of muscle.rs at the tier's width, as the generated constants hold it."""
    for it, vals, _ in scalar_items():
        if it["path"] == path:
            return vals[T.width]
    raise SystemExit(f"gen: no constant {path}")


def mu_group_names():
    body = rs.block(rs.module_src("muscle"), r"pub enum MuscleGroup\b[^{]*\{")
    return re.findall(r"^\s*(\w+)\s*,", body[1:-1], re.M)


def mu_new(T, name, origin, insertion, group, max_force, rest_length):
    """`Muscle::new` (muscle.rs:46): the defaults from its literal (generated), the tendon's slack half the rest
    length."""
    d = {base.split("NEW_", 1)[1]: rs.decimal_to(val, T.width) for base, kind, val in preset_data("muscle", "Muscle", "new")
         if kind == "f"}
    sat = lambda x: max(0, min(65535, x))  # noqa: E731
    return [name, group, sat(origin), sat(insertion), max_force, rest_length, d["ACTIVATION"], d["MAX_VELOCITY"],
            d["PASSIVE_STRAIN"], d["PENNATION_ANGLE"], (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), d["EXCITATION"],
            d["TAU_ACTIVATION"], d["TAU_DEACTIVATION"], T.rnd(rest_length * rs.decimal_to("0.5", T.width)),
            d["TENDON_STIFFNESS"]]


def mu_unit_clamp(x):
    """muscle.rs's `unit_clamp`: NaN to 0, else clamped to [0, 1]."""
    return 0.0 if x != x else rclamp(x, 0.0, 1.0)


def mu_active_fl(T, x):
    """`active_force_length`: exp(−(x − 1)² / 0.45), powi(2) one product."""
    r = T.rnd
    dd = r(x - 1.0)
    return T.exp(r(-r(dd * dd) / rs.decimal_to("0.45", T.width)))


def mu_passive_fl(T, x, strain):
    """`passive_force_length`: 0 at or below rest length or for a non-positive strain; else
    (e^(4·(x − 1)/strain) − 1) / (e⁴ − 1)."""
    r = T.rnd
    if x <= 1.0 or strain <= 0.0:
        return 0.0
    k = 4.0
    n = r(r(x - 1.0) / strain)
    return r(r(T.exp(r(k * n)) - 1.0) / r(T.exp(k) - 1.0))


def mu_fv(T, v, vmax):
    """`force_velocity`: 1 for a NaN or non-positive max velocity or a NaN ratio; concentric (1 + v)/(1 − v/K) floored
    at 0; eccentric 1 + (F_LEN − 1)·v/(v + C_ECC)."""
    r = T.rnd
    K = mu_const("muscle::force_velocity::K", T)
    F_LEN = mu_const("muscle::force_velocity::F_LEN", T)
    C = mu_const("muscle::force_velocity::C_ECC", T)
    if vmax != vmax or vmax <= 0.0:
        return 1.0
    vn = r(v / vmax)
    if vn != vn:
        return 1.0
    if vn <= 0.0:
        return rmax(r(r(1.0 + vn) / r(1.0 - r(vn / K))), 0.0)
    return r(1.0 + r(r(r(F_LEN - 1.0) * vn) / r(vn + C)))


def mu_force_at(T, mu, length, velocity):
    """`Muscle::force_at` (muscle.rs:147): 0 for a non-positive rest length; else
    F_max · (activation · fl_active · fv + fl_passive) · cos(pennation), left to right."""
    r = T.rnd
    if mu[5] <= 0.0:
        return 0.0
    x = r(length / mu[5])
    fla = mu_active_fl(T, x)
    flp = mu_passive_fl(T, x, mu[8])
    fv = mu_fv(T, velocity, mu[7])
    pc = T.cos(mu[9])
    return r(r(mu[4] * r(r(r(mu[6] * fla) * fv) + flp)) * pc)


def mu_update_activation(T, mu, dt):
    """`Muscle::update_activation` (muscle.rs:192), implicit Euler; returns the new activation."""
    r = T.rnd
    act, exc = mu[6], mu[12]
    if dt != dt or dt <= 0.0:
        return act
    tau = mu[13] if exc > act else mu[14]
    if tau != tau or tau <= 0.0:
        return mu_unit_clamp(exc)
    ratio = r(dt / tau)
    return mu_unit_clamp(r(r(act + r(ratio * exc)) / r(1.0 + ratio)))


def mu_tendon_force(T, mu, length):
    """`Muscle::tendon_force` (muscle.rs:234): 0 when slack or degenerate; the exponential toe to 3.3% strain, then
    the tangent line."""
    r = T.rnd
    eps0 = mu_const("muscle::tendon_force::EPS0", T)
    slack = mu[15]
    if slack != slack or slack <= 0.0 or length != length or length <= slack:
        return 0.0
    strain = r(r(length - slack) / slack)
    k = mu[16]
    norm = r(T.exp(r(k * eps0)) - 1.0)
    if norm != norm or norm <= 0.0:
        return 0.0
    if strain <= eps0:
        return r(r(mu[4] * r(T.exp(r(k * strain)) - 1.0)) / norm)
    slope = r(r(k * T.exp(r(k * eps0))) / norm)
    return r(mu[4] * r(1.0 + r(slope * r(strain - eps0))))


def mu_moment_arm(P, joint, axis, origin, insertion):
    """`Muscle::moment_arm` (muscle.rs:269): |(origin − joint) × dir(insertion − origin) · axis|."""
    d = gl.vec3_normalize_or_zero(P, gl.vec3_sub(P, insertion, origin))
    c = gl.vec3_cross(P, gl.vec3_sub(P, origin, joint), d)
    return abs(gl.vec3_dot(P, c, axis))


def mu_tokens(T, mu):
    """A muscle as row tokens, its fields in order (each Vec3 as three floats)."""
    out = [g.sb(mu[0]), g.i(mu[1]), g.i(mu[2]), g.i(mu[3])] + [T.tok(x) for x in mu[4:10]]
    out += [T.tok(x) for x in mu[10]] + [T.tok(x) for x in mu[11]] + [T.tok(x) for x in mu[12:17]]
    return out


def mu_draw(T, rng):
    """A muscle: Muscle::new's defaults, then fields drawn from a pool with zeros, negatives, NaN and ±∞."""
    r = T.rnd
    names = [b"biceps", b"quad", b"", "müscle".encode(), b'a "b"']
    mu = mu_new(T, names[rng.int(0, 4)], rng.int(0, 9), rng.int(0, 9), rng.int(0, 5), r(rng.uniform(50, 3000)),
                r(rng.uniform(0.05, 0.6)))
    specials = [0.0, -1.0, NAN, INF, -0.0]
    for k in (4, 5, 6, 7, 8, 9, 12, 13, 14, 15, 16):
        if rng.int(0, 5) == 0:
            mu[k] = specials[rng.int(0, 4)]
        elif k in (6, 12):
            mu[k] = r(rng.uniform(0, 1))
        elif k == 9 and rng.int(0, 2) == 0:
            mu[k] = r(rng.uniform(0, 0.6))
    if rng.int(0, 2) == 0:
        mu[10] = tuple(r(rng.uniform(-0.1, 0.1)) for _ in range(3))
        mu[11] = tuple(r(rng.uniform(-0.1, 0.1)) for _ in range(3))
    return mu


def muscle_rows():
    """muscle.rs (M4 part 1), both tiers (`Muscle::…` / `Muscle64::…`): new over names, groups, saturated ids and
    every kind of force and rest length; force_at and current_force over length ratios across the force-length curves,
    velocities across both force-velocity branches and past max velocity, with NaN and ±∞ anywhere; the activation
    and excitation setters; update_activation sessions at many dt; the tendon over the toe and linear regions; moment
    arms; antagonist pairs of every group (and none). Class A: exp and cos correctly rounded."""
    m = g.Module("muscle")
    rng = Rng(0x6D75736C)  # "musl"
    n_groups = len(mu_group_names())
    for a in range(-1, n_groups + 1):
        for b in range(-1, n_groups + 1):
            m.row("Muscle::is_antagonist", "A", [g.i(a), g.i(b)], [g.b((a, b) in MU_ANTAGONISTS)])
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        r = T.rnd
        for nm, o, ins, grp, mf, rl in [(b"biceps", 0, 1, 0, 300.0, 0.3), (b"quad", 1, 2, 1, 5000.0, 0.3),
                                        (b"", 70000, -1, 5, 0.0, -0.1), (b"x", 3, 3, 2, NAN, NAN), (b"y", 0, 0, 3, INF, 0.0)]:
            mu = mu_new(T, nm, o, ins, grp, r(mf), r(rl))
            m.row(f"Muscle{d}::new", "A", [g.sb(nm), g.i(o), g.i(ins), g.i(grp), T.tok(r(mf)), T.tok(r(rl))],
                  mu_tokens(T, mu))
        ratios = [0.0, 0.5, 0.8, 1.0, 1.2, 1.5, 1.6, 2.0, 3.0, -0.5, NAN, INF]
        vels = [-20.0, -10.0, -5.0, -1.0, -0.0, 0.0, 0.5, 2.0, 10.0, 40.0, NAN, INF, -INF]
        for k in range(40):
            mu = mu_draw(T, rng)
            rl = mu[5] if mu[5] == mu[5] and mu[5] > 0 else 0.3
            for _ in range(15):
                x = ratios[rng.int(0, len(ratios) - 1)] if rng.int(0, 2) else rng.uniform(0, 2.5)
                length = r(x * rl) if x == x and abs(x) != INF else x
                v = vels[rng.int(0, len(vels) - 1)] if rng.int(0, 2) else r(rng.uniform(-12, 12))
                m.row(f"Muscle{d}::force_at", "A", mu_tokens(T, mu) + [T.tok(length), T.tok(r(v))],
                      [T.tok(mu_force_at(T, mu, length, r(v)))])
            length = r(rng.uniform(0, 2) * rl)
            m.row(f"Muscle{d}::current_force", "A", mu_tokens(T, mu) + [T.tok(length)],
                  [T.tok(mu_force_at(T, mu, length, 0.0))])
            for level in [r(rng.uniform(-0.5, 1.5)), NAN, INF, -0.0]:
                m.row(f"Muscle{d}::set_activation", "A", mu_tokens(T, mu) + [T.tok(level)],
                      [T.tok(mu_unit_clamp(level))])
                m.row(f"Muscle{d}::set_excitation", "A", mu_tokens(T, mu) + [T.tok(level)],
                      [T.tok(mu_unit_clamp(level))])
            # An activation session: steps of dt with the excitation held; every step's activation.
            dt = [r(0.001), r(0.01), r(0.1), r(1.0), r(100.0), 0.0, r(-0.01), NAN, INF][rng.int(0, 8)]
            steps = [1, 5, 20][rng.int(0, 2)]
            st = list(mu)
            out = []
            for _ in range(steps):
                st[6] = mu_update_activation(T, st, dt)
                out.append(T.tok(st[6]))
            m.row(f"Muscle{d}::update_activation", "A", mu_tokens(T, mu) + [T.tok(dt), g.i(steps)], out)
            slack = mu[15]
            base = slack if slack == slack and slack > 0 else r(0.15)
            for f in [0.5, 1.0, 1.01, 1.02, 1.033, 1.034, 1.05, 1.5, 10.0]:
                length = r(base * f)
                m.row(f"Muscle{d}::tendon_force", "A", mu_tokens(T, mu) + [T.tok(length)],
                      [T.tok(mu_tendon_force(T, mu, length))])
            m.row(f"Muscle{d}::tendon_force", "A", mu_tokens(T, mu) + [T.tok(NAN)], [T.tok(mu_tendon_force(T, mu, NAN))])
            o3, i3 = tuple(r(rng.uniform(-1, 1)) for _ in range(3)), tuple(r(rng.uniform(-1, 1)) for _ in range(3))
            mu2 = list(mu)
            mu2[10], mu2[11] = o3, i3
            m.row(f"Muscle{d}::with_attachments", "A", mu_tokens(T, mu) + [T.tok(x) for x in o3 + i3], mu_tokens(T, mu2))
        for _ in range(200):
            vs = [tuple(r(rng.uniform(-1, 1)) for _ in range(3)) for _ in range(4)]
            k = rng.int(0, 5)
            if k == 0:
                vs[3] = vs[2]
            elif k == 1:
                vs[1] = gl.vec3_normalize(P, gl.vec3_sub(P, vs[3], vs[2]))
            elif k == 2:
                vs[0] = (NAN, 0.0, 0.0)
            if k != 1:
                vs[1] = gl.vec3_normalize(P, vs[1])
            m.row(f"Muscle{d}::moment_arm", "A", [T.tok(x) for v in vs for x in v],
                  [T.tok(mu_moment_arm(P, *vs))])
    return m


def mu_json_text(mu, width):
    f = rs.json_float
    names = mu_group_names()
    parts = [("name", json_str(rs.from_utf8_lossy(mu[0]))), ("group", f'"{names[mu[1]]}"'), ("origin_bone", str(mu[2])),
             ("insertion_bone", str(mu[3]))]
    parts += [(MU_FIELDS[k], f(mu[k], width)) for k in range(4, 10)]
    parts += [(MU_FIELDS[k], "[" + ",".join(f(x, width) for x in mu[k]) + "]") for k in (10, 11)]
    parts += [(MU_FIELDS[k], f(mu[k], width)) for k in range(12, 17)]
    return parts


def json_node_muscle(v, width):
    """A Muscle from a node (serde derive's rules), or None: its name a UTF-8 string, its group a unit variant, its
    bones u16s, its offsets glam arrays, the rest floats."""
    nodes = serde_struct(v, MU_FIELDS)
    if nodes is None:
        return None
    name = nodes[0].encode("utf-8") if isinstance(nodes[0], str) else None
    grp = serde_unit(nodes[1], mu_group_names())
    o, i = json_node_uint(nodes[2], 65535), json_node_uint(nodes[3], 65535)
    floats = [json_node_float(nodes[k], width) for k in (4, 5, 6, 7, 8, 9, 12, 13, 14, 15, 16)]
    offs = [json_node_floats(nodes[k], 3, width) for k in (10, 11)]
    if name is None or grp is None or o is None or i is None or None in floats or None in offs:
        return None
    return [name, grp, o, i] + floats[:6] + offs + floats[6:]


def muscle_json_rows(m, rng):
    """MuscleGroup's JSON (shared) and Muscle's in both tiers (`json::Muscle::…` / `json::Muscle64::…`): the writer,
    and the reader on each text written, reordered, as a sequence, with an unknown member, and refused (a missing or
    null field, an unknown group, an id past u16, a short offset)."""
    names = mu_group_names()
    for k, nm in enumerate(names):
        m.row("json::MuscleGroup::to_json", "A", [g.i(k)], [g.s(f'"{nm}"')])
    docs = [f'"{nm}"'.encode() for nm in names] + [f'{{"{nm}":null}}'.encode() for nm in names]
    docs += [b'"flexor"', b'"Bicep"', b"2", b"null", b'{"Rotator":1}', b"[]", b'""']
    for doc in docs:
        v = json_read_node(doc, lambda node, w: serde_unit(node, names), 32)
        m.row("json::MuscleGroup::from_json", "A", [g.sb(doc)], [g.err("Deserialize") if v is None else g.i(v)])
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        w = T.width
        for _ in range(30):
            mu = mu_draw(T, rng)
            parts = mu_json_text(mu, w)

            def obj(ps):
                return "{" + ",".join(f'"{k}":{v}' for k, v in ps) + "}"
            text = obj(parts)
            m.row(f"json::Muscle{d}::to_json", "A", mu_tokens(T, mu), [g.s(text)])
            docs = [text, obj(parts[::-1]), "[" + ",".join(v for _, v in parts) + "]",
                    obj(parts[:2] + [("x", "[1,{}]")] + parts[2:]), obj(parts[1:]),
                    obj(parts[:1] + [("group", '"Biceps"')] + parts[2:]),
                    obj(parts[:2] + [("origin_bone", "65536")] + parts[3:]),
                    obj(parts[:10] + [("origin_offset", "[1,2]")] + parts[11:]),
                    obj(parts[:12] + [("excitation", "null")] + parts[13:])]
            for doc in docs:
                rr = json_read_node(doc.encode(), json_node_muscle, w)
                m.row(f"json::Muscle{d}::from_json", "A", [g.sb(doc.encode())],
                      [g.err("Deserialize")] if rr is None else mu_tokens(T, rr))


def mu_value(mu, width):
    kind = "f32" if width == 32 else "f64"
    v3 = glam_name("Vec3", width)
    names = mu_group_names()
    fields = [("name", ("str", rs.from_utf8_lossy(mu[0]))), ("group", ("unit", names[mu[1]])),
              ("origin_bone", ("tuple", "BoneId", [("int", mu[2])])), ("insertion_bone", ("tuple", "BoneId", [("int", mu[3])]))]
    fields += [(MU_FIELDS[k], (kind, mu[k])) for k in range(4, 10)]
    fields += [(MU_FIELDS[k], ("tuple", v3, [(kind, x) for x in mu[k]])) for k in (10, 11)]
    fields += [(MU_FIELDS[k], (kind, mu[k])) for k in range(12, 17)]
    return ("struct", "Muscle", fields)


def muscle_debug_rows(both, rng):
    """MuscleGroup's Debug names (shared) and Muscle's derived Debug in both tiers."""
    for k, nm in enumerate(mu_group_names()):
        both("Debug<MuscleGroup>", [g.i(k)], ("unit", nm))
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        for _ in range(8):
            mu = mu_draw(T, rng)
            both(f"Debug<Muscle{d}>", mu_tokens(T, mu), mu_value(mu, T.width))


# ── fatigue (M4 part 2): rust-old/src/fatigue.rs, transcribed ──
# A state is a list in FatigueState's field order: resting (MR), active (MA), fatigued (MF), fatigue_rate (F),
# recovery_rate (R).

FS_FIELDS = ["resting", "active", "fatigued", "fatigue_rate", "recovery_rate"]


_FS_K = {}


def fs_k(T):
    """fatigue.rs's constants and with_rates' literal at the tier's width, read from the source once per tier (a session
    steps tens of thousands of times): RESTING, ACTIVE, FATIGUED, F0 and R0 (the default rates), L (RECRUITMENT_RATE),
    EPS (update's `1e-9`) and NINE (is_fatigued's `0.9`)."""
    if T.width not in _FS_K:
        d = {base.split("WITH_RATES_", 1)[1]: rs.decimal_to(val, T.width)
             for base, kind, val in preset_data("fatigue", "FatigueState", "with_rates") if kind == "f"}
        d["F0"] = mu_const("fatigue::FatigueState::DEFAULT_FATIGUE_RATE", T)
        d["R0"] = mu_const("fatigue::FatigueState::DEFAULT_RECOVERY_RATE", T)
        d["L"] = mu_const("fatigue::FatigueState::RECRUITMENT_RATE", T)
        d["EPS"] = rs.decimal_to("0.000000001", T.width)
        d["NINE"] = rs.decimal_to("0.9", T.width)
        _FS_K[T.width] = d
    return _FS_K[T.width]


def fs_with_rates(T, f, r):
    """`FatigueState::with_rates` (fatigue.rs:65): every unit resting, the rates as given (its literal, generated)."""
    k = fs_k(T)
    return [k["RESTING"], k["ACTIVE"], k["FATIGUED"], f, r]


def fs_fresh(T):
    """`FatigueState::fresh`: with_rates at the default rates."""
    k = fs_k(T)
    return fs_with_rates(T, k["F0"], k["R0"])


def fs_nn(x):
    """fatigue.rs's `non_negative`: NaN to 0, else `x.max(0.0)`."""
    return 0.0 if x != x else rmax(x, 0.0)


def fs_update(T, s, demand, dt):
    """`FatigueState::update` (fatigue.rs:95): (the new state, the regime taken: 1, 2, or 0 for a no-op dt, 3 for the
    degenerate reset)."""
    r = T.rnd
    if dt != dt or dt <= 0.0:
        return list(s), 0
    target = 0.0 if demand != demand else rclamp(demand, 0.0, 1.0)
    f, rr_ = fs_nn(s[3]), fs_nn(s[4])
    l = fs_k(T)["L"]
    mr, ma, mf = s[0], s[1], s[2]
    ma_new = r(r(ma + r(r(dt * l) * target)) / r(1.0 + r(dt * r(l + f))))
    mf_new = r(r(mf + r(r(dt * f) * ma_new)) / r(1.0 + r(dt * rr_)))
    mr_new = r(r(1.0 - ma_new) - mf_new)
    regime = 1
    if mr_new < 0.0:
        regime = 2
        a, rr, ll = r(dt * f), r(dt * rr_), r(dt * l)
        denom = r(r(1.0 + a) - r(r(r(ll * rr) * a) / r(r(1.0 + rr) * r(1.0 + ll))))
        ma_new = r(gl._div(r(ma + r(r(ll * r(mr + r(r(rr * mf) / r(1.0 + rr)))) / r(1.0 + ll))), denom))
        mf_new = r(r(mf + r(a * ma_new)) / r(1.0 + rr))
        mr_new = r(r(mr + r(rr * mf_new)) / r(1.0 + ll))
    mrc, mac, mfc = fs_nn(mr_new), fs_nn(ma_new), fs_nn(mf_new)
    total = r(r(mrc + mac) + mfc)
    if total > fs_k(T)["EPS"] and abs(total) != INF and total == total:
        return [r(mrc / total), r(mac / total), r(mfc / total), s[3], s[4]], regime
    fresh = fs_with_rates(T, s[3], s[4])
    return fresh, 3


def fs_capacity(T, s):
    """`FatigueState::capacity`: (MR + MA) clamped to [0, 1] (NaN passes through Rust's clamp)."""
    return rclamp(T.rnd(s[0] + s[1]), 0.0, 1.0)


def fs_tte(T, s, demand):
    """`FatigueState::time_to_exhaustion` (fatigue.rs:186): the closed form, ln correctly rounded."""
    r = T.rnd
    if demand != demand or demand <= 0.0:
        return INF
    target = rmin(demand, 1.0)
    f, rr_ = fs_nn(s[3]), fs_nn(s[4])
    if f <= 0.0:
        return INF
    mf_fail = r(1.0 - target)
    mf0 = rclamp(s[2], 0.0, 1.0)
    if mf0 >= mf_fail:
        return 0.0
    if rr_ <= 0.0:
        return r(gl._div(r(mf_fail - mf0), r(f * target)))  # F·TL may underflow to 0: +∞, as in Rust
    mf_inf = r(r(f * target) / rr_)
    if mf_inf <= mf_fail:
        return INF
    return r(T.log(r(r(mf_inf - mf0) / r(mf_inf - mf_fail))) / rr_)


def fs_tokens(T, s):
    return [T.tok(x) for x in s]


FS_RATES = ["0.009", "0.002", "0.05", "0.005", "0.01", "0.5", "10", "0.000001"]


def fs_draw(T, rng):
    """A state: fresh, part-fatigued pools summing to 1, heavily fatigued, or corrupted pools; rates the defaults, drawn
    ones, zero, negative, NaN or ∞."""
    r = T.rnd
    k = rng.int(0, 6)
    if k == 0:
        s = fs_fresh(T)
    elif k <= 2:
        a = r(rng.uniform(0, 1))
        b = r(rng.uniform(0, 1) * (1 - a))
        s = [r(1.0 - a - b), a, b] if rng.int(0, 1) else [a, b, r(1.0 - a - b)]
    elif k <= 4:
        mf = r(rng.uniform(0.3, 0.98))
        ma = r(rng.uniform(0, 1.0 - mf))
        s = [r(r(1.0 - mf) - ma), ma, mf]
    else:
        pool = [0.0, -0.0, 1.0, 0.5, -0.25, 2.0, NAN, INF, -INF, T.sub, r(1.0000001)]
        s = [pool[rng.int(0, len(pool) - 1)] for _ in range(3)]
    s = s[:3] + fs_fresh(T)[3:]
    j = rng.int(0, 5)
    if j == 1:
        s[3] = rs.decimal_to(FS_RATES[rng.int(0, len(FS_RATES) - 1)], T.width)
        s[4] = rs.decimal_to(FS_RATES[rng.int(0, len(FS_RATES) - 1)], T.width)
    elif j == 2:
        rate_specials = [0.0, -0.0, r(-0.01), NAN, INF]
        s[3 + rng.int(0, 1)] = rate_specials[rng.int(0, 4)]
    return s


def fs_demand(T, rng):
    r = T.rnd
    pool = [0.0, -0.0, r(-0.5), r(0.1), r(0.18), r(0.3), r(0.5), r(0.8), 1.0, r(1.5), NAN, INF, -INF]
    return pool[rng.int(0, len(pool) - 1)] if rng.int(0, 2) else r(rng.uniform(0, 1))


def fs_dt(T, rng):
    r = T.rnd
    pool = [r(1 / 240), r(0.001), r(0.01), r(0.1), 1.0, 10.0, 1000.0, 0.0, -0.0, r(-0.01), NAN, INF, T.sub]
    return pool[rng.int(0, len(pool) - 1)]


def fs_session(T, s, segments):
    """Runs segments of (demand, dt, steps, every) from s: the outputs (each recorded frame's pools: every `every`-th
    step and each segment's last), the final state and the regimes seen."""
    out, seen = [], set()
    for demand, dt, steps, every in segments:
        for k in range(1, steps + 1):
            s, reg = fs_update(T, s, demand, dt)
            seen.add(reg)
            if k % every == 0 or k == steps:
                out += [T.tok(x) for x in s[:3]]
    return out, s, seen


def fatigue_rows():
    """fatigue.rs (M4 part 2), both tiers (`FatigueState::…` / `FatigueState64::…`): fresh and with_rates; single
    updates from drawn, fatigued and corrupted states at demands below 0, past 1, NaN and ±∞ and dt from 1/240 s to
    1000 s, 0, negative, NaN, ∞ (each regime and the degenerate reset); sessions of up to 60,000 steps at the Rust tests'
    and drawn loads, the full state at chosen frames; capacity and is_fatigued; time_to_exhaustion over loads around
    R/(F + R), at and past 1, with R = 0, F = 0, R = ∞ and a capacity already below the load; reset. Class A: every
    frame bit for bit (the plan's class T trajectories, gated as A like the body's and the muscle's), ln correctly
    rounded."""
    m = g.Module("fatigue")
    rng = Rng(0x66617467)  # "fatg"
    regimes = {32: set(), 64: set()}
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        r = T.rnd
        m.row(f"FatigueState{d}::fresh", "A", [], fs_tokens(T, fs_fresh(T)))
        rates = [rs.decimal_to(x, T.width) for x in FS_RATES] + [0.0, -0.0, r(-0.01), NAN, INF]
        for i in range(0, len(rates), 2):
            for j in range(1, len(rates), 3):
                m.row(f"FatigueState{d}::with_rates", "A", [T.tok(rates[i]), T.tok(rates[j])],
                      fs_tokens(T, fs_with_rates(T, rates[i], rates[j])))
        for _ in range(1500):
            s = fs_draw(T, rng)
            demand, dt = fs_demand(T, rng), fs_dt(T, rng)
            ns, reg = fs_update(T, s, demand, dt)
            regimes[T.width].add(reg)
            m.row(f"FatigueState{d}::update", "A", fs_tokens(T, s) + [T.tok(demand), T.tok(dt)], fs_tokens(T, ns[:3]))
        # Regime 2's edge: a heavy load on a nearly spent resting pool, at steps that just tip MR below 0 and just don't.
        for _ in range(200):
            mf = r(rng.uniform(0.5, 0.95))
            ma = r(rng.uniform(0, 1.0 - mf))
            s = [r(r(1.0 - mf) - ma), ma, mf] + fs_fresh(T)[3:]
            demand = r(rng.uniform(0.6, 1.0))
            dt = r(10 ** rng.uniform(-3, 1))
            ns, reg = fs_update(T, s, demand, dt)
            regimes[T.width].add(reg)
            m.row(f"FatigueState{d}::update", "A", fs_tokens(T, s) + [T.tok(demand), T.tok(dt)], fs_tokens(T, ns[:3]))
        # Sessions: the Rust tests' (60 s at full load and its 600 s recovery, 0.7 for 10 s, 1 h at 10% in 0.1 s steps,
        # 0.3 then rest), every bench's, and drawn ones.
        dt01 = r(0.01)
        fixed = [
            (fs_fresh(T), [(1.0, dt01, 6000, 500), (0.0, dt01, 60000, 5000)]),
            (fs_fresh(T), [(r(0.7), dt01, 1000, 50)]),
            (fs_fresh(T), [(r(0.1), r(0.1), 36000, 3000)]),
            (fs_fresh(T), [(r(0.3), dt01, 100, 10), (0.0, dt01, 100, 10)]),
            (fs_fresh(T), [(r(0.8), r(0.001), 2000, 100)]),
            (fs_fresh(T), [(r(0.6), dt01, 1000, 100)]),
            (fs_fresh(T), [(1.0, r(1000.0), 3, 1)]),
            (fs_with_rates(T, r(0.05), r(0.002)), [(1.0, dt01, 3000, 300)]),
            (fs_with_rates(T, NAN, NAN), [(r(0.5), dt01, 50, 10)]),
        ]
        for load in (r(0.5), r(0.8)):
            fixed.append((fs_fresh(T), [(load, dt01, 12000, 400)]))
        for _ in range(40):
            segs = []
            for _ in range(rng.int(1, 3)):
                segs.append((fs_demand(T, rng), [r(1 / 240), r(0.01), r(0.1), r(0.5), 1.0][rng.int(0, 4)],
                             rng.int(1, 400), rng.int(1, 50)))
            fixed.append((fs_draw(T, rng), segs))
        for s0, segs in fixed:
            ins = fs_tokens(T, s0) + [g.v(len(segs))]
            for demand, dt, steps, every in segs:
                ins += [T.tok(demand), T.tok(dt), g.i(steps), g.i(every)]
            out, _, seen = fs_session(T, s0, segs)
            regimes[T.width] |= seen
            m.row(f"FatigueState{d}::session", "A", ins, out)
        for _ in range(300):
            s = fs_draw(T, rng)
            if rng.int(0, 2) == 0:
                s, _ = fs_update(T, s, fs_demand(T, rng), r(rng.uniform(0, 50)))
            cap = fs_capacity(T, s)
            m.row(f"FatigueState{d}::capacity", "A", fs_tokens(T, s), [T.tok(cap)])
            m.row(f"FatigueState{d}::is_fatigued", "A", fs_tokens(T, s),
                  [g.b(cap < fs_k(T)["NINE"])])
            m.row(f"FatigueState{d}::reset", "A", fs_tokens(T, s), fs_tokens(T, fs_with_rates(T, s[3], s[4])))
        for _ in range(500):
            s = fs_draw(T, rng)
            demand = fs_demand(T, rng)
            m.row(f"FatigueState{d}::time_to_exhaustion", "A", fs_tokens(T, s) + [T.tok(demand)],
                  [T.tok(fs_tte(T, s, demand))])
        # The sustainable limit R/(F + R) and its neighbours (MF∞ against 1 − TL), and R = 0, F = 0, R = ∞, a spent
        # state; loads past 1 too, which only a NaN MF with MF∞ = 0 tells from 1 (the cap at 1 gives ∞, no cap NaN).
        for f_, r_ in [(None, None), ("0.05", "0.002"), ("0.01", "0.0"), ("0.0", "0.002"), ("0.009", "0.009"),
                       ("0.009", None)]:
            s = fs_fresh(T)
            if f_ is not None:
                s = fs_with_rates(T, rs.decimal_to(f_, T.width), INF if r_ is None else rs.decimal_to(r_, T.width))
            f, rr_ = s[3], s[4]
            lim = r(rr_ / r(f + rr_)) if 0 < f + rr_ < INF else r(0.5)
            loads = [lim, T.next_up(lim), T.next_down(lim), T.next_up(T.next_up(lim)), r(0.15), r(0.2), r(0.5),
                     r(0.8), 1.0, T.next_down(1.0), T.next_up(1.0), r(1.5), INF]
            for mf0 in (0.0, r(0.2), r(0.6), NAN):
                s2 = list(s)
                s2[2] = mf0
                for load in loads:
                    m.row(f"FatigueState{d}::time_to_exhaustion", "A", fs_tokens(T, s2) + [T.tok(load)],
                          [T.tok(fs_tte(T, s2, load))])
    for w, seen in regimes.items():
        assert seen >= {0, 1, 2, 3}, (w, seen)
    return m


def fs_json_text(s, width):
    return [(FS_FIELDS[k], rs.json_float(s[k], width)) for k in range(5)]


def json_node_fatigue(v, width):
    nodes = serde_struct(v, FS_FIELDS)
    if nodes is None:
        return None
    vals = [json_node_float(n, width) for n in nodes]
    return None if None in vals else vals


def fatigue_json_rows(m, rng):
    """FatigueState's JSON in both tiers (`json::FatigueState::…` / `json::FatigueState64::…`): the writer, and the
    reader on each text written, reordered, as a sequence, with an unknown member, and refused (a missing field, a
    string, a null, a short sequence)."""
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        w = T.width
        for _ in range(25):
            s = fs_draw(T, rng)
            parts = fs_json_text(s, w)
            if any(v == "null" for _, v in parts):
                m.row(f"json::FatigueState{d}::to_json", "A", fs_tokens(T, s),
                      [g.s("{" + ",".join(f'"{k}":{v}' for k, v in parts) + "}")])
                continue

            def obj(ps):
                return "{" + ",".join(f'"{k}":{v}' for k, v in ps) + "}"
            text = obj(parts)
            m.row(f"json::FatigueState{d}::to_json", "A", fs_tokens(T, s), [g.s(text)])
            docs = [text, obj(parts[::-1]), "[" + ",".join(v for _, v in parts) + "]",
                    obj(parts[:2] + [("x", "[1,{}]")] + parts[2:]), obj(parts[1:]),
                    obj(parts[:2] + [("fatigued", '"0.5"')] + parts[3:]),
                    obj(parts[:4] + [("recovery_rate", "null")]),
                    "[" + ",".join(v for _, v in parts[:4]) + "]", "[]", "null"]
            for doc in docs:
                rr = json_read_node(doc.encode(), json_node_fatigue, w)
                m.row(f"json::FatigueState{d}::from_json", "A", [g.sb(doc.encode())],
                      [g.err("Deserialize")] if rr is None else fs_tokens(T, rr))


def fs_value(s, width):
    kind = "f32" if width == 32 else "f64"
    return ("struct", "FatigueState", [(FS_FIELDS[k], (kind, s[k])) for k in range(5)])


def fatigue_debug_rows(both, rng):
    """FatigueState's derived Debug in both tiers."""
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        for _ in range(8):
            s = fs_draw(T, rng)
            both(f"Debug<FatigueState{d}>", fs_tokens(T, s), fs_value(s, T.width))


# ── bioenergetics (M4 part 3): rust-old/src/bioenergetics.rs, transcribed, on rasayan's energy (ry_energy.py) ──
# A coupling is a list in MetabolicCoupling's field order, its `energy` flattened: phosphocreatine, glycogen, met,
# anaerobic_threshold (rasayan's BioenergyState), then body_mass_kg, fatigue_amplification, anaerobic_recovery_fraction.
# Every field is binary64 in both tiers (an f64 island); the fatigue state it drives is the tier's.

MC_FIELDS = ["energy", "body_mass_kg", "fatigue_amplification", "anaerobic_recovery_fraction"]
_MC_K = {}


def mc_k(T):
    """`MetabolicCoupling::default()`'s three literals (binary64), and the tier's clamp bounds `0.1` and `0.0005` and
    fatigue's default rates, read from the source once per tier."""
    if T.width not in _MC_K:
        d = {base.split("DEFAULT_", 1)[1]: rs.decimal_to(val, 64)
             for base, kind, val in preset_data("bioenergetics", "MetabolicCoupling", "default") if kind == "d"}
        d["CAP"] = rs.decimal_to("0.1", T.width)
        d["FLOOR"] = rs.decimal_to("0.0005", T.width)
        d["F0"], d["R0"] = fs_k(T)["F0"], fs_k(T)["R0"]
        _MC_K[T.width] = d
    return _MC_K[T.width]


def mc_default():
    """`MetabolicCoupling::default()`: rasayan's default energy state, 70 kg, amplification 3, fraction 0.3."""
    k = mc_k(T64)
    return list(ry.DEFAULT) + [k["BODY_MASS_KG"], k["FATIGUE_AMPLIFICATION"], k["ANAEROBIC_RECOVERY_FRACTION"]]


def mc_with_mass(mass):
    """`MetabolicCoupling::with_mass`: the default with the mass as given."""
    c = mc_default()
    c[4] = mass
    return c


def mc_tick(T, c, fs, power, dt):
    """`MetabolicCoupling::tick` (bioenergetics.rs:82): (the coupling, the fatigue state) after one tick. A dt that is
    not finite and positive or a power that is not finite changes nothing. `fatigue_multiplier as f32` is the tier's
    rounding (the f64 tier's is none), and the rates are scaled from fatigue's defaults at the tier's width."""
    if dt != dt or abs(dt) == INF or dt <= 0.0 or power != power or abs(power) == INF:
        return list(c), list(fs)
    r, k = T.rnd, mc_k(T)
    met = ry.met_from_power(power, c[4])
    e = ry.set_exertion(c[:4], met)
    e = ry.tick(e, dt / 60.0)
    avail = ry.energy_available(e)
    fm = ry.fatigue_rate_from_energy(avail, c[5])
    rm = ry.recovery_rate_modifier(ry.is_anaerobic(e), c[6])
    fr = rclamp(r(k["F0"] * r(fm)), 0.0, k["CAP"])
    rr = rmax(r(k["R0"] * r(rm)), k["FLOOR"])
    return e + c[4:], list(fs[:3]) + [fr, rr]


def mc_tokens(c):
    return [g.f(x) for x in c]


MC_POWERS = [0.0, -0.0, 50.0, 100.0, 300.0, 500.0, 900.0, 2000.0, -100.0, NAN, INF, -INF, 5e-324, 1e308]


def mc_draw(rng):
    """A coupling: the default, drawn reserves and exertion, or a corrupted energy state; masses, amplifications and
    fractions from Default's, drawn, and the edges each guard maps (zero, negative, NaN, ∞, huge)."""
    k = rng.int(0, 5)
    if k == 0:
        e = list(ry.DEFAULT)
    elif k <= 2:
        e = [rng.uniform(0, 1), rng.uniform(0, 1), [1.0, rng.uniform(1, 40)][rng.int(0, 1)],
             [6.0, rng.uniform(1, 20)][rng.int(0, 1)]]
    else:
        pool = [0.0, -0.0, 1.0, 0.5, -0.25, 2.0, NAN, INF, -INF, 5e-324, 1e308]
        e = [pool[rng.int(0, len(pool) - 1)] for _ in range(4)]
    masses = [70.0, 70.0, rng.uniform(0.01, 5000), 0.0, -1.0, NAN, INF, 1e-300]
    amps = [3.0, 3.0, 1.0, 0.5, 5.0, NAN, INF, 1e300, rng.uniform(0, 10)]
    fracs = [0.3, 0.3, 0.0, 1.0, -0.5, 2.0, NAN, rng.uniform(0, 1)]
    return e + [masses[rng.int(0, len(masses) - 1)], amps[rng.int(0, len(amps) - 1)],
                fracs[rng.int(0, len(fracs) - 1)]]


def mc_power(rng):
    return MC_POWERS[rng.int(0, len(MC_POWERS) - 1)] if rng.int(0, 2) == 0 else rng.uniform(0, 1500)


def mc_dt(T, rng):
    r = T.rnd
    pool = [r(1 / 240), r(1 / 60), r(0.01), r(0.1), 1.0, 60.0, 3600.0, 0.0, -0.0, r(-0.01), NAN, INF, T.sub]
    return pool[rng.int(0, len(pool) - 1)] if rng.int(0, 2) else r(rng.uniform(0.001, 2))


def mc_session(T, c, fs, segments):
    """Runs segments of (power, dt, demand, update?, steps, every): each step a tick, then the fatigue update at the
    demand when asked (bioenergetics.rs's tests' loop). The outputs: each recorded frame's phosphocreatine, glycogen
    and MET, then the fatigue state's five fields (every `every`-th step and each segment's last)."""
    out = []
    for power, dt, demand, upd, steps, every in segments:
        for k in range(1, steps + 1):
            c, fs = mc_tick(T, c, fs, power, dt)
            if upd:
                fs, _ = fs_update(T, fs, demand, dt)
            if k % every == 0 or k == steps:
                out += [g.f(x) for x in c[:3]] + fs_tokens(T, fs)
    return out


def bioenergetics_rows():
    """bioenergetics.rs (M4 part 3), both tiers (`MetabolicCoupling::…` / `MetabolicCoupling64::…`; the coupling is
    binary64 in both, the fatigue state the tier's): Default and with_mass; atp_demand and met_from_activity over
    powers and masses with each guard's edges; single ticks from drawn, depleted and corrupted couplings and fatigue
    states at powers and dt with NaN, ±∞, zero, negative and subnormal values; sessions (the Rust tests', a sprint, two
    hours of endurance, intervals, a 60 Hz minute, steps of a minute and an hour, drawn ones), every recorded frame.
    Class A: rasayan's exp_m1 correctly rounded (the plan's class T sessions, gated as A like fatigue's)."""
    m = g.Module("bioenergetics")
    rng = Rng(0x62696F65)  # "bioe"
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        r = T.rnd
        m.row(f"MetabolicCoupling{d}::default", "A", [], mc_tokens(mc_default()))
        for mass in [70.0, 1.0, 0.02, 5000.0, 0.0, -0.0, -70.0, NAN, INF, 5e-324]:
            m.row(f"MetabolicCoupling{d}::with_mass", "A", [g.f(mass)], mc_tokens(mc_with_mass(mass)))
        powers = MC_POWERS + [rng.uniform(0, 2000) for _ in range(20)]
        for pw in powers:
            m.row(f"MetabolicCoupling{d}::atp_demand", "A", [g.f(pw)], [g.f(ry.atp_demand_from_power(pw))])
        for mass in [70.0, 0.5, 120.0, 0.0, -1.0, NAN, INF, 1e-300, rng.uniform(1, 200)]:
            for pw in powers[::2]:
                m.row(f"MetabolicCoupling{d}::met_from_activity", "A", [g.f(mass), g.f(pw)],
                      [g.f(ry.met_from_power(pw, mass))])
        for _ in range(1500):
            c, fs = mc_draw(rng), fs_draw(T, rng)
            pw, dt = mc_power(rng), mc_dt(T, rng)
            c2, fs2 = mc_tick(T, c, fs, pw, dt)
            m.row(f"MetabolicCoupling{d}::tick", "A", mc_tokens(c) + fs_tokens(T, fs) + [g.f(pw), T.tok(dt)],
                  mc_tokens(c2[:4]) + fs_tokens(T, fs2))
        dt01, dt60 = r(0.1), r(1 / 60)
        anaerobic = ry.set_exertion(ry.DEFAULT, 10.0)
        for _ in range(100):
            anaerobic = ry.tick(anaerobic, 1.0)
        fixed = [
            # test_tick_modulates_fatigue_rates: a resting tick, then 600 of 500 W each followed by update(0.9, 0.1).
            (mc_default(), fs_fresh(T), [(0.0, dt01, 0.0, 0, 1, 1), (500.0, dt01, r(0.9), 1, 600, 50)]),
            # test_energy_depletes_under_exertion, and test_invalid_tick_is_noop's three no-ops.
            (mc_default(), fs_fresh(T), [(300.0, dt01, 0.0, 0, 600, 50)]),
            (mc_default(), fs_with_rates(T, r(0.02), r(0.004)),
             [(300.0, NAN, 0.0, 0, 1, 1), (300.0, -1.0, 0.0, 0, 1, 1), (NAN, dt01, 0.0, 0, 1, 1)]),
            # test_recovery_slowed_when_anaerobic: 100 one-minute ticks at 10 MET through rasayan, then a resting tick.
            (anaerobic + mc_default()[4:], fs_fresh(T), [(0.0, dt01, 0.0, 0, 1, 1)]),
            # A 30 s sprint at 60 Hz, full effort; two hours at 200 W in 0.1 s steps; five 30 s intervals; a 60 Hz
            # minute; steps of a minute and an hour.
            (mc_default(), fs_fresh(T), [(900.0, dt60, 1.0, 1, 1800, 60)]),
            (mc_default(), fs_fresh(T), [(200.0, dt01, r(0.3), 1, 72000, 6000)]),
            (mc_default(), fs_fresh(T), [(600.0 if k % 2 == 0 else 0.0, r(0.05), r(0.8) if k % 2 == 0 else 0.0, 1,
                                          600, 100) for k in range(10)]),
            (mc_with_mass(85.0), fs_fresh(T), [(100.0, dt60, r(0.2), 1, 3600, 600)]),
            (mc_default(), fs_fresh(T), [(300.0, 60.0, r(0.5), 1, 60, 10), (50.0, 3600.0, 0.0, 1, 4, 1)]),
        ]
        for _ in range(30):
            segs = []
            for _ in range(rng.int(1, 3)):
                segs.append((mc_power(rng), [r(1 / 240), dt60, r(0.01), dt01, r(0.5), 1.0, 30.0][rng.int(0, 6)],
                             fs_demand(T, rng), rng.int(0, 1), rng.int(1, 300), rng.int(1, 40)))
            fixed.append((mc_draw(rng), fs_draw(T, rng), segs))
        for c0, fs0, segs in fixed:
            ins = mc_tokens(c0) + fs_tokens(T, fs0) + [g.v(len(segs))]
            for pw, dt, demand, upd, steps, every in segs:
                ins += [g.f(pw), T.tok(dt), T.tok(demand), g.i(upd), g.i(steps), g.i(every)]
            m.row(f"MetabolicCoupling{d}::session", "A", ins, mc_session(T, c0, fs0, segs))
    return m


def mc_json_text(c):
    e = ",".join(f'"{k}":{rs.json_float(x, 64)}' for k, x in zip(ry.FIELDS, c[:4]))
    rest = ",".join(f'"{k}":{rs.json_float(x, 64)}' for k, x in zip(MC_FIELDS[1:], c[4:]))
    return "{" + f'"energy":{{{e}}},' + rest + "}"


def json_node_mc(v, width):
    """MetabolicCoupling from a document's node by serde derive's rules (its `energy` a BioenergyState by the same
    rules), every float binary64, or None."""
    nodes = serde_struct(v, MC_FIELDS)
    if nodes is None:
        return None
    en = serde_struct(nodes[0], ry.FIELDS)
    if en is None:
        return None
    vals = [json_node_float(x, 64) for x in list(en) + list(nodes[1:])]
    return None if any(x is None for x in vals) else vals


def bioenergetics_json_rows(m, rng):
    """MetabolicCoupling's JSON in both tiers (`json::MetabolicCoupling::…` / `…64::…`, binary64 text in both): the
    writer, and the reader on each text written, reordered, as a sequence, with `energy` as a sequence, with unknown
    members, and refused (a field missing outside and inside `energy`, a null, a string, `energy` a number, a short
    sequence, `[]`, `null`)."""
    for d in ("", "64"):
        for k in range(25):
            c = mc_default() if k == 0 else mc_draw(rng)
            text = mc_json_text(c)
            m.row(f"json::MetabolicCoupling{d}::to_json", "A", mc_tokens(c), [g.s(text)])
            if "null" in text:
                continue
            en = [(f, rs.json_float(x, 64)) for f, x in zip(ry.FIELDS, c[:4])]
            rest = [(f, rs.json_float(x, 64)) for f, x in zip(MC_FIELDS[1:], c[4:])]

            def obj(ps):
                return "{" + ",".join(f'"{f}":{v}' for f, v in ps) + "}"
            eo, es = obj(en), "[" + ",".join(v for _, v in en) + "]"
            docs = [text, obj(rest[::-1] + [("energy", obj(en[::-1]))]), "[" + ",".join([eo] + [v for _, v in rest]) + "]",
                    obj([("energy", es)] + rest), obj([("energy", obj(en[:2] + [("lactate", "1")] + en[2:]))] + rest
                                                       + [("extra", "{}")]),
                    obj(rest), obj([("energy", obj(en[1:]))] + rest), obj([("energy", eo)] + rest[:2] + [(rest[2][0], "null")]),
                    obj([("energy", eo), (rest[0][0], '"70"')] + rest[1:]), obj([("energy", "1.0")] + rest),
                    "[" + eo + "," + rest[0][1] + "]", "[]", "null"]
            for doc in docs:
                rr = json_read_node(doc.encode(), json_node_mc, 64)
                m.row(f"json::MetabolicCoupling{d}::from_json", "A", [g.sb(doc.encode())],
                      [g.err("Deserialize")] if rr is None else mc_tokens(rr))


def mc_value(c):
    return ("struct", "MetabolicCoupling",
            [("energy", ("struct", "BioenergyState", [(f, ("f64", x)) for f, x in zip(ry.FIELDS, c[:4])]))]
            + [(f, ("f64", x)) for f, x in zip(MC_FIELDS[1:], c[4:])])


def bioenergetics_debug_rows(both, rng):
    """MetabolicCoupling's derived Debug in both tiers (binary64 fields in both)."""
    for d in ("", "64"):
        for k in range(8):
            c = mc_default() if k == 0 else mc_draw(rng)
            both(f"Debug<MetabolicCoupling{d}>", mc_tokens(c), mc_value(c))


# ── gait (M5 part 1): rust-old/src/gait.rs, transcribed ──
# A cycle is (gait_type, cycle_duration_s, duty_factor, stride_length_m, [limb_phase_offsets]) and a gait is (name bytes,
# gait_type, speed_range.0, speed_range.1, cycle), floats at the tier's width. Every operation rounds to the tier as
# gait.rs's does, in its order: `rem_euclid` exact (rem_euclid above), `floor` / `ceil` exact, glam's scalar
# `try_normalize`, scale and add (glam.py, D15).

GAIT_PRESETS = ["human_walk", "human_run", "quadruped_walk", "quadruped_trot", "quadruped_canter", "quadruped_gallop"]
GA_CYCLE_FIELDS = ["gait_type", "cycle_duration_s", "duty_factor", "stride_length_m", "limb_phase_offsets"]
GA_FIELDS = ["name", "gait_type", "speed_range", "cycle"]
FP_FIELDS = ["limb_index", "ground_position", "contact_normal", "phase"]
U64_MAX = (1 << 64) - 1


def gait_enum_names(ty):
    """`GaitType`'s or `GaitPhase`'s variant names in declaration order, read from gait.rs."""
    body = rs.block(rs.module_src("gait"), rf"pub enum {ty}\b[^{{]*\{{")
    return re.findall(r"^\s*(\w+)\s*,", body[1:-1], re.M)


def ga_preset(T, ctor):
    """`Gait::<ctor>()` at tier T, from its literal: the name, the types, the speed range and the cycle, each float the
    nearest at the tier's width of its text."""
    src = rs.module_src("gait")
    return ga_fields(T, src, dict(ctor_literal(src, "Gait", ctor)))


def ga_fields(T, src, vals):
    """A gait from its literal's fields ({field: value text}), each float the nearest at T's width of its text."""
    def num(text):
        return rs.eval_const(text, lambda n: None, T.width)
    name = re.fullmatch(r'"([^"]*)"\.into\(\)', vals["name"]).group(1).encode()
    gt = enum_index(src, "GaitType", vals["gait_type"].split("::")[1])
    lo, hi = [num(x) for x in split_args(vals["speed_range"].strip()[1:-1])]
    cyc = dict(rs.struct_fields(rs.block(vals["cycle"], r"GaitCycle \{")))
    offs = [num(x) for x in split_args(re.fullmatch(r"vec!\[(.*)\]", cyc["limb_phase_offsets"]).group(1))]
    cgt = enum_index(src, "GaitType", cyc["gait_type"].split("::")[1])
    return (name, gt, lo, hi, (cgt, num(cyc["cycle_duration_s"]), num(cyc["duty_factor"]),
                               num(cyc["stride_length_m"]), offs))


def ga_cycle_speed(T, c):
    """`GaitCycle::speed` / `Gait::speed` (gait.rs:48, 206): 0 for a duration ≤ 0, else stride / duration."""
    if c[1] <= 0.0:
        return 0.0
    return T.rnd(gl._div(c[3], c[1]))


def ga_pos(T, gt, limb, t):
    """The private `limb_cycle_position` (gait.rs:151), or None."""
    c = gt[4]
    if limb < 0 or limb >= len(c[4]):
        return None
    dur = c[1]
    if not (math.isfinite(dur) and dur > 0.0 and math.isfinite(t)):
        return None
    cp = T.rnd(gl._div(t, dur))
    pos = rem_euclid(T, T.rnd(cp - c[4][limb]), 1.0)
    return 0.0 if pos >= 1.0 else pos


def ga_phase(T, gt, limb, t):
    """`Gait::limb_phase` (gait.rs:141): 1 (Swing) once the position reaches the duty factor, else 0 (Stance)."""
    pos = ga_pos(T, gt, limb, t)
    return 1 if pos is not None and pos >= gt[4][2] else 0


def ga_place(T, gt, t, origin, heading):
    """`Gait::foot_placements` (gait.rs:223): per limb (index, ground position, contact normal, phase)."""
    P = gl.Prec(T.width)
    r = T.rnd
    hn = gl.vec3_try_normalize(P, (heading[0], 0.0, heading[2]))
    if hn is None:
        hn = (1.0, 0.0, 0.0)
    lateral = (-hn[2], 0.0, hn[0])
    c = gt[4]
    half_stride = r(c[3] * 0.5)
    out = []
    for i in range(len(c[4])):
        phase = ga_phase(T, gt, i, t)
        pos = ga_pos(T, gt, i, t)
        if pos is None:
            out.append((i, tuple(origin), (0.0, 1.0, 0.0), phase))
            continue
        duty = c[2]
        if pos < duty:
            ft = -r(r(gl._div(pos, duty)) - 0.5)
        else:
            ft = r(r(gl._div(r(pos - duty), r(1.0 - duty))) - 0.5)
        fwd = gl.vec3_scale(P, hn, r(ft * half_stride))
        side = -1.0 if i % 2 == 0 else 1.0
        lat = gl.vec3_scale(P, lateral, r(side * r(0.1)))
        if phase == 0:
            height = 0.0
        else:
            sw = r(gl._div(r(pos - duty), r(1.0 - duty)))
            height = r(r(r(r(0.05) * 4.0) * sw) * r(1.0 - sw))
        ground = gl.vec3_add(P, gl.vec3_add(P, gl.vec3_add(P, tuple(origin), fwd), lat), (0.0, height, 0.0))
        out.append((i, ground, (0.0, 1.0, 0.0), phase))
    return out


def ga_arc(T, a, b):
    """The private `shortest_arc` (gait.rs:339)."""
    d = T.rnd(b - a)
    if d > -0.5 and d <= 0.5:
        return d
    return T.rnd(d - rceil(T.rnd(d - 0.5)))


def ga_wrap(T, x):
    """The private `wrap_unit` (gait.rs:350): `(0.0..1.0).contains(&x)` keeps x (−0 too)."""
    if 0.0 <= x < 1.0:
        return x
    w = T.rnd(x - rfloor(x))
    return 0.0 if w >= 1.0 else w


def ga_blend(T, a, b, t):
    """`Gait::blend` (gait.rs:299)."""
    r = T.rnd
    t = 0.0 if t != t else rclamp(t, 0.0, 1.0)
    inv = r(1.0 - t)
    oa, ob = a[4][4], b[4][4]
    offs = []
    for i in range(max(len(oa), len(ob))):
        av = oa[i] if i < len(oa) else 0.0
        bv = ob[i] if i < len(ob) else 0.0
        offs.append(ga_wrap(T, r(av + r(t * ga_arc(T, av, bv)))))
    gt = a[1] if t < 0.5 else b[1]

    def lerp(x, y):
        return r(r(inv * x) + r(t * y))
    return (b"blend(" + a[0] + b"," + b[0] + b")", gt, lerp(a[2], b[2]), lerp(a[3], b[3]),
            (gt, lerp(a[4][1], b[4][1]), lerp(a[4][2], b[4][2]), lerp(a[4][3], b[4][3]), offs))


def ga_cycle_tokens(T, c):
    return [g.i(c[0]), T.tok(c[1]), T.tok(c[2]), T.tok(c[3]), g.v(len(c[4]))] + [T.tok(o) for o in c[4]]


def ga_tokens(T, gt):
    """A gait as row tokens: its name, type, speed range, then its cycle's type, three floats, offset count and
    offsets."""
    return [g.sb(gt[0]), g.i(gt[1]), T.tok(gt[2]), T.tok(gt[3])] + ga_cycle_tokens(T, gt[4])


def ga_signed(n):
    """A usize as the harness's integer token: a value at or past 2^63 as its negative word."""
    return n - (1 << 64) if n >= 1 << 63 else n


def fp_tokens(T, p):
    return [g.i(ga_signed(p[0]))] + [T.tok(x) for x in p[1]] + [T.tok(x) for x in p[2]] + [g.i(p[3])]


GA_POOL = [1.0, 0.5, 0.7, 0.45, 0.0, -0.0, -1.0, NAN, INF, -INF, 1e-30, 1e30, 0.6, 0.35, 0.999, 1.5, 2.25, -0.25]


def ga_draw(T, rng, nmax=5):
    """A gait from pools with zeros, negatives, NaN, ±∞, tiny and huge values, offsets in and out of [0, 1)."""
    def pick(lo, hi):
        return T.rnd(GA_POOL[rng.int(0, len(GA_POOL) - 1)] if rng.int(0, 2) == 0 else rng.uniform(lo, hi))
    offs = [pick(0.0, 1.0) for _ in range(rng.int(0, nmax))]
    name = [b"g", b"", b"walk", "é中".encode(), b"a_b"][rng.int(0, 4)]
    cycle = (rng.int(0, 9), pick(0.2, 2.0), pick(0.05, 0.95), pick(0.1, 6.0), offs)
    return (name, rng.int(0, 9), pick(0.0, 5.0), pick(2.0, 15.0), cycle)


def ga_times(T, gt, rng):
    """Times for a gait: whole cycles and each limb's touchdown and lift-off over several cycles, each ±1 ulp; drawn
    ones; ±0, NaN, ±∞, tiny and huge."""
    c = gt[4]
    r = T.rnd
    out = [0.0, -0.0, NAN, INF, -INF, T.sub, -T.sub, r(1e30), r(-1e30), r(1e-30)]
    dur = c[1] if math.isfinite(c[1]) and c[1] > 0 else 1.0
    for k in (-3, -1, 0, 1, 2, 7):
        for edge in [0.0] + [o for o in c[4][:2]] + [r(o + c[2]) for o in c[4][:1]]:
            x = r(r(k + edge) * dur) if math.isfinite(edge) else r(k * dur)
            out += [x, T.next_up(x), T.next_down(x)]
    out += [r(rng.uniform(-5.0, 5.0) * dur) for _ in range(6)]
    return out


def gait_rows():
    """gait.rs (M5 part 1), both tiers (`Gait::…` / `Gait64::…`, `GaitCycle…`): the six presets; speed over every kind
    of duration and stride; limb_phase and the private limb_cycle_position at whole cycles, touchdowns and lift-offs
    ±1 ulp, negative, drawn and non-finite times, for every limb, a negative one and ones past the end, on the presets
    and drawn gaits (non-finite and non-positive durations and duty factors, offsets out of [0, 1)); foot_placements
    under axis, diagonal, tilted, vertical, zero, tiny and non-finite headings; blend of every pair of presets and of
    drawn gaits at t inside, at and past [0, 1], ±0 and NaN; the private shortest_arc and wrap_unit over a grid with the
    ties and wraps. Class A."""
    m = g.Module("gait")
    rng = Rng(0x67616974)  # "gait"
    gcrng = Rng(0x67637472)  # "gctr": its own stream, so part 1's rows stay as they were
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        r = T.rnd
        presets = [ga_preset(T, p) for p in GAIT_PRESETS]
        for ctor, gt in zip(GAIT_PRESETS, presets):
            m.row(f"Gait{d}::{ctor}", "A", [], ga_tokens(T, gt))
        cycles = [gt[4] for gt in presets]
        vals = [1.0, 0.0, -0.0, -1.0, NAN, INF, -INF, T.sub, T.max, 0.7, 1e-30]
        for dur in vals:
            for st in [1.4, 0.0, -0.0, NAN, INF, T.max, 2.5]:
                cycles.append((rng.int(0, 9), r(dur), r(0.5), r(st), [0.0]))
        for c in cycles:
            m.row(f"GaitCycle{d}::speed", "A", ga_cycle_tokens(T, c), [T.tok(ga_cycle_speed(T, c))])
        gaits = presets + [ga_draw(T, rng) for _ in range(40)]
        for gt in gaits[:10]:
            m.row(f"Gait{d}::speed", "A", ga_tokens(T, gt), [T.tok(ga_cycle_speed(T, gt[4]))])
        for k, gt in enumerate(gaits):
            n = len(gt[4][4])
            times = ga_times(T, gt, rng) if k < len(presets) else ga_times(T, gt, rng)[::6]
            for limb in list(range(n)) + [-1, n, n + 3]:
                for t in times:
                    ins = ga_tokens(T, gt) + [g.i(limb), T.tok(t)]
                    m.row(f"Gait{d}::limb_phase", "A", ins, [g.i(ga_phase(T, gt, limb, t))])
                    pos = ga_pos(T, gt, limb, t)
                    m.row(f"Gait{d}::limb_cycle_position", "A", ins, [g.NONE] if pos is None else [T.tok(pos)])
        headings = [(1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (-1.0, 0.0, 0.0), (1.0, 0.0, 1.0), (1.0, 0.8, 0.0),
                    (0.0, 1.0, 0.0), (0.0, 0.0, 0.0), (NAN, 0.0, 1.0), (INF, 0.0, 0.0), (T.sub, 0.0, T.sub),
                    (3.0, -2.0, -4.0), (T.max, 0.0, T.max)]
        origins = [(0.0, 0.0, 0.0), (1.5, 0.25, -2.0), (NAN, 0.0, 0.0)]
        for k, gt in enumerate(gaits):
            times = ga_times(T, gt, rng)[1::4] if k < len(presets) else ga_times(T, gt, rng)[::12]
            for t in times:
                for hd in headings[:3] if k >= len(presets) else headings:
                    for org in origins[:1] if k >= len(presets) else origins[:2]:
                        h3 = tuple(r(x) for x in hd)
                        o3 = tuple(r(x) for x in org)
                        ps = ga_place(T, gt, t, o3, h3)
                        ins = ga_tokens(T, gt) + [T.tok(t)] + [T.tok(x) for x in o3] + [T.tok(x) for x in h3]
                        out = [g.v(len(ps))]
                        for p in ps:
                            out += fp_tokens(T, p)
                        m.row(f"Gait{d}::foot_placements", "A", ins, out)
        ts = [0.0, 1.0, 0.5, 0.25, 0.75, -0.0, -0.5, 1.5, NAN, INF, -INF, T.sub, T.next_down(0.5), 0.3]
        for a in presets:
            for b in presets:
                for t in ts[:6] if a is not b else ts[:2]:
                    m.row(f"Gait{d}::blend", "A", ga_tokens(T, a) + ga_tokens(T, b) + [T.tok(r(t))],
                          ga_tokens(T, ga_blend(T, a, b, r(t))))
        for _ in range(60):
            a, b = ga_draw(T, rng), ga_draw(T, rng)
            t = r(ts[rng.int(0, len(ts) - 1)] if rng.int(0, 1) else rng.uniform(-0.2, 1.2))
            m.row(f"Gait{d}::blend", "A", ga_tokens(T, a) + ga_tokens(T, b) + [T.tok(t)], ga_tokens(T, ga_blend(T, a, b, t)))
        phases = [0.0, 0.25, 0.5, 0.75, 0.1, 0.3, 0.999, 1.0, -0.0, -0.25, -0.5, 2.25, -1e-9, 0.42, 0.12, NAN, INF, -INF,
                  T.next_down(1.0), T.sub, 1e30, -3.5]
        for a in phases:
            for b in phases:
                m.row(f"Gait{d}::shortest_arc", "A", [T.tok(r(a)), T.tok(r(b))], [T.tok(ga_arc(T, r(a), r(b)))])
        for x in phases + [r(rng.uniform(-10.0, 10.0)) for _ in range(30)] + [T.next_up(-T.sub), r(-1e-30)]:
            m.row(f"Gait{d}::wrap_unit", "A", [T.tok(r(x))], [T.tok(ga_wrap(T, r(x)))])
    gait_controller_rows(m, gcrng)
    return m


def ga_cycle_json(c, width):
    f = rs.json_float
    return ('{"gait_type":"' + gait_enum_names("GaitType")[c[0]] + '","cycle_duration_s":' + f(c[1], width)
            + ',"duty_factor":' + f(c[2], width) + ',"stride_length_m":' + f(c[3], width)
            + ',"limb_phase_offsets":[' + ",".join(f(o, width) for o in c[4]) + "]}")


def ga_json(gt, width):
    f = rs.json_float
    return ('{"name":' + json_str(rs.from_utf8_lossy(gt[0])) + ',"gait_type":"' + gait_enum_names("GaitType")[gt[1]]
            + '","speed_range":[' + f(gt[2], width) + "," + f(gt[3], width) + '],"cycle":' + ga_cycle_json(gt[4], width)
            + "}")


def fp_json(p, width):
    f = rs.json_float
    return ('{"limb_index":' + str(p[0]) + ',"ground_position":[' + ",".join(f(x, width) for x in p[1])
            + '],"contact_normal":[' + ",".join(f(x, width) for x in p[2]) + '],"phase":"'
            + gait_enum_names("GaitPhase")[p[3]] + '"}')


def json_node_ga_cycle(v, width):
    """A GaitCycle from a node (serde derive's rules), or None."""
    f = serde_struct(v, GA_CYCLE_FIELDS)
    if f is None or not isinstance(f[4], list):
        return None
    kind = serde_unit(f[0], gait_enum_names("GaitType"))
    nums = [json_node_float(x, width) for x in f[1:4]]
    offs = [json_node_float(x, width) for x in f[4]]
    if kind is None or any(x is None for x in nums + offs):
        return None
    return (kind, *nums, offs)


def json_node_ga(v, width):
    """A Gait from a node, or None: a UTF-8 name, a unit variant, `speed_range` exactly two numbers, a GaitCycle."""
    f = serde_struct(v, GA_FIELDS)
    if f is None or not isinstance(f[0], str):
        return None
    kind = serde_unit(f[1], gait_enum_names("GaitType"))
    rng_ = json_node_floats(f[2], 2, width)
    cyc = json_node_ga_cycle(f[3], width)
    if kind is None or rng_ is None or cyc is None:
        return None
    return (f[0].encode("utf-8"), kind, rng_[0], rng_[1], cyc)


def json_node_fp(v, width):
    """A FootPlacement from a node, or None: a u64 limb index, two glam vectors, a unit variant."""
    f = serde_struct(v, FP_FIELDS)
    if f is None:
        return None
    idx = json_node_uint(f[0], U64_MAX)
    gp, cn = json_node_floats(f[1], 3, width), json_node_floats(f[2], 3, width)
    ph = serde_unit(f[3], gait_enum_names("GaitPhase"))
    if idx is None or gp is None or cn is None or ph is None:
        return None
    return (idx, tuple(gp), tuple(cn), ph)


def gait_json_rows(m, rng):
    """gait's JSON (M5 part 1): GaitPhase and GaitType (both tiers share them), and in both tiers GaitCycle, Gait and
    FootPlacement (`json::Gait::…` / `json::Gait64::…`): the writers, and the readers on each text written, reordered,
    as a sequence, with an unknown member, and refused (a missing or null field, an unknown variant, a speed range of
    one or three numbers, an offset that is no number, a negative or fractional limb index)."""
    for ty in ("GaitPhase", "GaitType"):
        names = gait_enum_names(ty)
        for k, nm in enumerate(names):
            m.row(f"json::{ty}::to_json", "A", [g.i(k)], [g.s(f'"{nm}"')])
        for doc in [f'"{nm}"' for nm in names] + ['{"' + names[1] + '":null}', '"' + names[0].lower() + '"', "1",
                                                   "null", '{"' + names[0] + '":1}', '"Amble"', "[]"]:
            k = json_read_node(doc.encode(), lambda v, w: serde_unit(v, names), 32)
            m.row(f"json::{ty}::from_json", "A", [g.sb(doc.encode())], [g.err("Deserialize")] if k is None else [g.i(k)])
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        w = T.width
        gaits = [ga_preset(T, p) for p in GAIT_PRESETS] + [ga_draw(T, rng, 4) for _ in range(30)]
        for gt in gaits:
            c = gt[4]
            text = ga_cycle_json(c, w)
            m.row(f"json::GaitCycle{d}::to_json", "A", ga_cycle_tokens(T, c), [g.s(text)])
            parts = [text[1:-1].split(",", 4)[k] for k in range(4)]
            offs = text[1:-1].split(",", 4)[4]
            docs = [text, "{" + offs + "," + ",".join(parts[::-1]) + "}",
                    "[" + ",".join(p.split(":", 1)[1] for p in parts) + "," + offs.split(":", 1)[1] + "]",
                    "{" + ",".join(parts) + "}", "{" + ",".join(parts[:3]) + ',"z":{},' + parts[3] + "," + offs + "}",
                    "{" + ",".join(parts) + ',"limb_phase_offsets":[0.5,"x"]}',
                    "{" + ",".join(parts) + ',"limb_phase_offsets":null}',
                    '{"gait_type":"Amble",' + ",".join(parts[1:]) + "," + offs + "}"]
            for doc in docs:
                rr = json_read_node(doc.encode(), json_node_ga_cycle, w)
                m.row(f"json::GaitCycle{d}::from_json", "A", [g.sb(doc.encode())],
                      [g.err("Deserialize")] if rr is None else ga_cycle_tokens(T, rr))
            text = ga_json(gt, w)
            m.row(f"json::Gait{d}::to_json", "A", ga_tokens(T, gt), [g.s(text)])
            name = json_str(rs.from_utf8_lossy(gt[0]))
            ty = '"' + gait_enum_names("GaitType")[gt[1]] + '"'
            f = rs.json_float
            sr = "[" + f(gt[2], w) + "," + f(gt[3], w) + "]"
            cy = ga_cycle_json(c, w)
            docs = [text, f'{{"cycle":{cy},"speed_range":{sr},"gait_type":{ty},"name":{name}}}',
                    f"[{name},{ty},{sr},{cy}]", f'{{"name":{name},"gait_type":{ty},"speed_range":{sr}}}',
                    f'{{"name":{name},"gait_type":{ty},"speed_range":[1.0],"cycle":{cy}}}',
                    f'{{"name":{name},"gait_type":{ty},"speed_range":[1.0,2.0,3.0],"cycle":{cy}}}',
                    f'{{"name":{name},"gait_type":{ty},"speed_range":{{"0":1.0,"1":2.0}},"cycle":{cy}}}',
                    f'{{"name":7,"gait_type":{ty},"speed_range":{sr},"cycle":{cy}}}',
                    f'{{"q":null,"name":{name},"gait_type":{ty},"speed_range":[0,1e1],"cycle":{cy}}}']
            for doc in docs:
                rr = json_read_node(doc.encode(), json_node_ga, w)
                m.row(f"json::Gait{d}::from_json", "A", [g.sb(doc.encode())],
                      [g.err("Deserialize")] if rr is None else ga_tokens(T, rr))
        for k in range(30):
            gt = gaits[k % len(gaits)]
            t = T.rnd(rng.uniform(-2.0, 2.0))
            for p in ga_place(T, gt, t, (T.rnd(0.5), 0.0, T.rnd(-1.25)), (1.0, 0.0, T.rnd(0.3)))[:2]:
                text = fp_json(p, w)
                m.row(f"json::FootPlacement{d}::to_json", "A", fp_tokens(T, p), [g.s(text)])
                head, rest = text[1:-1].split(",", 1)
                vec = ",".join(f(x, w) for x in p[1])
                docs = [text, "{" + rest + "," + head + "}",
                        "[" + str(p[0]) + ",[" + vec + "],[0.0,1.0,0.0]," + text.rsplit(":", 1)[1][:-1] + "]",
                        '{"limb_index":-1,' + rest + "}", '{"limb_index":1.0,' + rest + "}",
                        '{"limb_index":18446744073709551615,' + rest + "}", '{"limb_index":18446744073709551616,' + rest + "}",
                        "{" + head + ',"ground_position":[1,2],' + rest.split(",", 3)[3] + "}",
                        "{" + head + "," + rest.rsplit(",", 1)[0] + ',"phase":"Flight"}',
                        "{" + head + "," + rest.rsplit(",", 1)[0] + ',"phase":"Hover"}']
                for doc in docs:
                    rr = json_read_node(doc.encode(), json_node_fp, w)
                    m.row(f"json::FootPlacement{d}::from_json", "A", [g.sb(doc.encode())],
                          [g.err("Deserialize")] if rr is None else fp_tokens(T, rr))


def ga_cycle_value(c, width):
    kind = "f32" if width == 32 else "f64"
    return ("struct", "GaitCycle", [("gait_type", ("unit", gait_enum_names("GaitType")[c[0]])),
                                    ("cycle_duration_s", (kind, c[1])), ("duty_factor", (kind, c[2])),
                                    ("stride_length_m", (kind, c[3])),
                                    ("limb_phase_offsets", ("list", [(kind, o) for o in c[4]]))])


def ga_value(gt, width):
    kind = "f32" if width == 32 else "f64"
    return ("struct", "Gait", [("name", ("str", rs.from_utf8_lossy(gt[0]))),
                               ("gait_type", ("unit", gait_enum_names("GaitType")[gt[1]])),
                               ("speed_range", ("tuple", "", [(kind, gt[2]), (kind, gt[3])])),
                               ("cycle", ga_cycle_value(gt[4], width))])


def fp_value(p, width):
    kind, vec = ("f32", "Vec3") if width == 32 else ("f64", "DVec3")
    return ("struct", "FootPlacement", [("limb_index", ("int", p[0])),
                                        ("ground_position", ("tuple", vec, [(kind, x) for x in p[1]])),
                                        ("contact_normal", ("tuple", vec, [(kind, x) for x in p[2]])),
                                        ("phase", ("unit", gait_enum_names("GaitPhase")[p[3]]))])


def gait_debug_rows(both, rng):
    """gait's Debug (M5 part 1): `GaitPhase` and `GaitType` (both tiers share them), and in both tiers `GaitCycle { … }`,
    `Gait { name: …, speed_range: (lo, hi), cycle: GaitCycle { … } }` and `FootPlacement { … }` (glam's `Vec3` /
    `DVec3`)."""
    for ty in ("GaitPhase", "GaitType"):
        for k, nm in enumerate(gait_enum_names(ty)):
            both(f"Debug<{ty}>", [g.i(k)], ("unit", nm))
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        gaits = [ga_preset(T, p) for p in GAIT_PRESETS] + [ga_draw(T, rng, 3) for _ in range(8)]
        for gt in gaits:
            both(f"Debug<GaitCycle{d}>", ga_cycle_tokens(T, gt[4]), ga_cycle_value(gt[4], T.width))
            both(f"Debug<Gait{d}>", ga_tokens(T, gt), ga_value(gt, T.width))
        for gt in gaits[:4]:
            for p in ga_place(T, gt, T.rnd(0.3), (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)):
                both(f"Debug<FootPlacement{d}>", fp_tokens(T, p), fp_value(p, T.width))
        p = (U64_MAX, (NAN, -0.0, INF), (0.0, 1.0, 0.0), 3)
        both(f"Debug<FootPlacement{d}>", fp_tokens(T, p), fp_value(p, T.width))


# ── the gait controller (M5 part 2): rust-old/src/gait.rs's GaitController, transcribed ──
# A controller is [entries, current_speed, transition_progress, transition_duration, previous, current], entries a list
# of (max_speed, gait). `new` sorts the entries with a stable sort keyed by `total_cmp` (Python's sorted is stable).

GC_FIELDS = ["gaits", "current_speed", "transition_progress", "transition_duration", "previous_gait_index",
             "current_gait_index"]
GC_PRESETS = ["bipedal_default", "quadrupedal_default"]


def total_key(T, x):
    """`total_cmp`'s key: the bits as a signed integer, every bit but the sign flipped when the sign is set."""
    if T.width == 32:
        b = bits32(x)
        return (b - (1 << 32)) ^ 0x7FFFFFFF if b >= 1 << 31 else b
    b = bits(x)
    return (b - (1 << 64)) ^ 0x7FFFFFFFFFFFFFFF if b >= 1 << 63 else b


def gc_new(T, entries, duration):
    """`GaitController::new` (gait.rs:376): sorted by `total_cmp` (stable), speed 0, progress 1, indices 0."""
    return [sorted(entries, key=lambda e: total_key(T, e[0])), 0.0, 1.0, duration, 0, 0]


def gc_preset(T, ctor):
    """`GaitController::<ctor>()` at T from its text: each local `let x = Gait { … }` literal, the vec's (speed, gait)
    pairs (a local, or a preset's call), the duration."""
    src = rs.module_src("gait")
    body = rs.fn_body(rs.block(src, r"impl GaitController \{"), ctor)
    local = {}
    for m in re.finditer(r"let (\w+) = Gait \{", body):
        local[m.group(1)] = ga_fields(T, src, dict(rs.struct_fields(rs.block(body[m.start():], r"Gait \{"))))
    args = split_args(rs.block(body, r"Self::new\(")[1:-1])
    pairs = [split_args(x.strip()[1:-1]) for x in
             split_args(re.fullmatch(r"vec!\[(.*)\]", " ".join(args[0].split())).group(1))]

    def num(text):
        return rs.eval_const(text, lambda n: None, T.width)
    entries = [(num(sp), local[gx] if gx in local else ga_preset(T, re.fullmatch(r"Gait::(\w+)\(\)", gx).group(1)))
               for sp, gx in pairs]
    return gc_new(T, entries, num(args[1]))


def gc_index(st, speed):
    """The private `gait_index_for_speed` (gait.rs:484)."""
    for i, (m, _) in enumerate(st[0]):
        if speed <= m:
            return i
    return max(len(st[0]) - 1, 0)


def gc_set_speed(T, st, speed):
    """`set_speed` (gait.rs:428)."""
    st[1] = speed
    n = gc_index(st, speed)
    if n != st[5]:
        st[4], st[5] = st[5], n
        st[2] = 0.0 if st[3] > 0.0 else 1.0


def gc_update(T, st, dt):
    """`update` (gait.rs:444): `(progress + dt / duration).min(1.0)`, or 1 for a duration not > 0."""
    if dt != dt or dt <= 0.0 or st[2] >= 1.0:
        return
    st[2] = rmin(T.rnd(st[2] + T.rnd(gl._div(dt, st[3]))), 1.0) if st[3] > 0.0 else 1.0


def gc_current(T, st):
    """`current_gait` (gait.rs:457): the gait, or None where 1.2.0 indexes past the gaits (it panics; the port refuses
    with InvalidGait)."""
    es, p, prev, cur = st[0], st[2], st[4], st[5]
    if not es:
        return ga_preset(T, "human_walk")
    if not 0 <= cur < len(es):
        return None
    if p >= 1.0 or prev == cur:
        return es[cur][1]
    if not 0 <= prev < len(es):
        return None
    return ga_blend(T, es[prev][1], es[cur][1], p)


def gc_transitioning(st):
    return 1 if st[2] < 1.0 and st[4] != st[5] else 0


def gc_tokens(T, st):
    """A controller as row tokens: the entry count, each entry's speed and gait, the speed, progress, duration and the
    two indices (a usize as the harness's integer)."""
    out = [g.v(len(st[0]))]
    for sp, gt in st[0]:
        out += [T.tok(sp)] + ga_tokens(T, gt)
    return out + [T.tok(st[1]), T.tok(st[2]), T.tok(st[3]), g.i(ga_signed(st[4])), g.i(ga_signed(st[5]))]


def gc_state(T, st):
    return [T.tok(st[1]), T.tok(st[2]), g.i(ga_signed(st[4])), g.i(ga_signed(st[5])), g.i(gc_transitioning(st))]


def gc_session(T, st, ops):
    """Runs ops on a copy of st: (0, speed) sets the speed; (1, dt, steps, every) updates steps times; (2, dv, dt, steps,
    every) ramps, each step setting current_speed + dv then updating by dt; (3,) reads the current gait. The state after
    a set, after every every-th step and a run's last, and each gait read (or InvalidGait)."""
    st = [list(st[0])] + st[1:]
    out = []
    for op in ops:
        if op[0] == 0:
            gc_set_speed(T, st, op[1])
            out += gc_state(T, st)
        elif op[0] == 1:
            for k in range(1, op[2] + 1):
                gc_update(T, st, op[1])
                if k % op[3] == 0 or k == op[2]:
                    out += gc_state(T, st)
        elif op[0] == 2:
            for k in range(1, op[3] + 1):
                gc_set_speed(T, st, T.rnd(st[1] + op[1]))
                gc_update(T, st, op[2])
                if k % op[4] == 0 or k == op[3]:
                    out += gc_state(T, st)
        else:
            gt = gc_current(T, st)
            out += [g.err("InvalidGait")] if gt is None else ga_tokens(T, gt)
    return out


def gc_op_tokens(T, ops):
    """A script as tokens: its op count, then five per op (kind, two floats, steps, every; unused ones 0)."""
    out = [g.v(len(ops))]
    for op in ops:
        o = list(op) + [0] * (5 - len(op))
        if o[0] == 0:
            o = [0, o[1], 0.0, 0, 0]
        elif o[0] == 1:
            o = [1, o[1], 0.0, o[2], o[3]]
        elif o[0] == 3:
            o = [3, 0.0, 0.0, 0, 0]
        out += [g.i(o[0]), T.tok(o[1]), T.tok(o[2]), g.i(o[3]), g.i(o[4])]
    return out


def gc_plain(T, name):
    """A small named gait (one limb), to tell entries apart in the sort's rows."""
    return (name.encode(), 0, 0.0, T.rnd(1.0), (0, T.rnd(1.0), T.rnd(0.5), T.rnd(1.0), [0.0]))


def gc_draw(T, rng, nmax=4):
    """A raw controller state: drawn entries (unsorted), speed, progress, duration and indices from pools with NaN,
    ±0, ±∞, and indices past the entries."""
    pool = [0.5, 2.0, 0.0, -0.0, 1.0, NAN, T.qnan_neg, INF, -INF, -1.0, 0.3, 1e-30, 15.0]

    def pick():
        return T.rnd(pool[rng.int(0, len(pool) - 1)] if rng.int(0, 1) else rng.uniform(0.0, 12.0))
    n = rng.int(0, nmax)
    es = [(pick(), ga_draw(T, rng, 3)) for _ in range(n)]
    idx = [0, 1, 2, 3, n, n + 2, U64_MAX]
    return [es, pick(), pick(), pick(), idx[rng.int(0, len(idx) - 1)] if n else 0, idx[rng.int(0, len(idx) - 1)]]


def gait_controller_rows(m, rng):
    """gait.rs's GaitController (M5 part 2), both tiers (`GaitController::…` / `GaitController64::…`): the two presets;
    `new` over drawn lists with tied, ±0, ±NaN, ±∞ and negative speeds (the stable sort); set_speed, update,
    is_transitioning, speed and current_gait from raw states (unsorted entries, NaN and non-positive progress and
    durations, indices past the entries); and sessions: the Rust tests' sequences, speed ramps up and down at 60 and
    240 Hz on both presets, transitions under durations 0, −1, NaN, ∞, 1e-30 and 10 s, and drawn scripts. Class A."""
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        r = T.rnd
        presets = {c: gc_preset(T, c) for c in GC_PRESETS}
        for c in GC_PRESETS:
            m.row(f"GaitController{d}::{c}", "A", [], gc_tokens(T, presets[c]))
        speeds = [1.0, 2.0, 2.0, 0.0, -0.0, NAN, T.qnan_neg, INF, -INF, -3.0, 0.5, 1e-30]
        for k in range(40):
            n = rng.int(0, 7)
            es = [(r(speeds[rng.int(0, len(speeds) - 1)] if rng.int(0, 2) else rng.uniform(0.0, 5.0)),
                   gc_plain(T, f"g{j}")) for j in range(n)]
            dur = r([0.3, 0.0, -1.0, NAN, INF][k % 5])
            ins = [T.tok(dur), g.v(n)]
            for sp, gt in es:
                ins += [T.tok(sp)] + ga_tokens(T, gt)
            m.row(f"GaitController{d}::new", "A", ins, gc_tokens(T, gc_new(T, es, dur)))
        states = [presets["bipedal_default"], presets["quadrupedal_default"]] + [gc_draw(T, rng) for _ in range(60)]
        vals = [0.0, -0.0, 0.5, 1.0, 1.5, 3.0, 9.9, 10.0, 20.0, -1.0, NAN, T.qnan_neg, INF, -INF, 0.016, T.sub]
        for st in states:
            for v in vals[:8] if len(states) > 2 and st is not states[0] and st is not states[1] else vals:
                v = r(v)
                s2 = [list(st[0])] + st[1:]
                gc_set_speed(T, s2, v)
                m.row(f"GaitController{d}::set_speed", "A", gc_tokens(T, st) + [T.tok(v)], gc_state(T, s2))
                s3 = [list(st[0])] + st[1:]
                gc_update(T, s3, v)
                m.row(f"GaitController{d}::update", "A", gc_tokens(T, st) + [T.tok(v)], gc_state(T, s3))
            m.row(f"GaitController{d}::is_transitioning", "A", gc_tokens(T, st), [g.b(gc_transitioning(st))])
            m.row(f"GaitController{d}::speed", "A", gc_tokens(T, st), [T.tok(st[1])])
            gt = gc_current(T, st)
            m.row(f"GaitController{d}::current_gait", "A", gc_tokens(T, st),
                  [g.err("InvalidGait")] if gt is None else ga_tokens(T, gt))
        bip, quad = presets["bipedal_default"], presets["quadrupedal_default"]
        walk_run = gc_new(T, [(r(2.0), ga_preset(T, "human_walk")), (r(10.0), ga_preset(T, "human_run"))], 0.0)
        sixty, two40 = r(1.0 / 60.0), r(1.0 / 240.0)
        sessions = [
            (bip, [(0, r(1.0)), (1, r(1.0), 1, 1), (3,)]),
            (bip, [(0, r(5.0)), (1, r(1.0), 1, 1), (3,)]),
            (bip, [(0, r(1.0)), (1, r(1.0), 1, 1), (3,), (0, r(5.0)), (3,), (1, r(0.15), 1, 1), (3,), (1, r(0.5), 1, 1),
                   (3,)]),
            (bip, [(0, r(5.0)), (1, r(0.1), 1, 1), (1, r(-1.0), 1, 1), (1, NAN, 1, 1), (3,)]),
            (walk_run, [(0, r(1.0)), (0, r(5.0)), (1, r(0.016), 1, 1), (3,)]),
            (bip, [(2, r(0.01), sixty, 1200, 20), (3,), (2, r(-0.01), sixty, 1300, 20), (3,)]),
            (quad, [(2, r(0.02), two40, 800, 16), (3,), (2, r(-0.03), two40, 600, 16), (3,)]),
            (quad, [(0, r(4.0)), (1, sixty, 9, 1), (3,), (0, r(12.0)), (3,), (1, sixty, 30, 3), (3,)]),
        ]
        for dur in [0.0, -1.0, NAN, INF, 1e-30, 10.0, -0.0]:
            c2 = gc_new(T, [(sp, gt) for sp, gt in quad[0]], r(dur))
            sessions.append((c2, [(0, r(3.0)), (3,), (1, sixty, 120, 30), (3,), (0, r(9.0)), (1, sixty, 700, 100), (3,)]))
        for _ in range(30):
            st = gc_draw(T, rng)
            ops = []
            for _ in range(rng.int(1, 6)):
                kind = rng.int(0, 3)
                if kind == 0:
                    ops.append((0, r(vals[rng.int(0, len(vals) - 1)])))
                elif kind == 1:
                    ops.append((1, r([sixty, two40, 0.1, 1.0, -0.5, NAN][rng.int(0, 5)]), rng.int(1, 40), rng.int(1, 9)))
                elif kind == 2:
                    ops.append((2, r(rng.uniform(-0.5, 0.5)), sixty, rng.int(1, 60), rng.int(1, 9)))
                else:
                    ops.append((3,))
            sessions.append((st, ops))
        for st, ops in sessions:
            m.row(f"GaitController{d}::session", "A", gc_tokens(T, st) + gc_op_tokens(T, ops), gc_session(T, st, ops))


def gc_json(st, width):
    f = rs.json_float
    return ('{"gaits":[' + ",".join("[" + f(sp, width) + "," + ga_json(gt, width) + "]" for sp, gt in st[0])
            + '],"current_speed":' + f(st[1], width) + ',"transition_progress":' + f(st[2], width)
            + ',"transition_duration":' + f(st[3], width) + ',"previous_gait_index":' + str(st[4])
            + ',"current_gait_index":' + str(st[5]) + "}")


def json_node_gc(v, width):
    """A GaitController from a node (serde derive's rules on its private fields), or None: each pair an array of a
    number and a Gait, nothing sorted or checked."""
    f = serde_struct(v, GC_FIELDS)
    if f is None or not isinstance(f[0], list):
        return None
    es = []
    for pr in f[0]:
        if not isinstance(pr, list) or len(pr) != 2:
            return None
        sp, gt = json_node_float(pr[0], width), json_node_ga(pr[1], width)
        if sp is None or gt is None:
            return None
        es.append((sp, gt))
    nums = [json_node_float(x, width) for x in f[1:4]]
    idx = [json_node_uint(x, U64_MAX) for x in f[4:6]]
    if None in nums or None in idx:
        return None
    return [es] + nums + idx


def gait_controller_json_rows(m, rng):
    """GaitController's JSON in both tiers (`json::GaitController::…` / `json::GaitController64::…`): the writer, and
    the reader on each text written, reordered, as a sequence, with an unknown member, a pair holding the walk, and
    refused (a pair of one, of three around a valid speed and gait, a pair as an object, a negative, fractional or 2^64 index, a missing field, `gaits` null)."""
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        w = T.width
        states = [gc_preset(T, c) for c in GC_PRESETS] + [gc_draw(T, rng, 2) for _ in range(14)]
        for st in states:
            text = gc_json(st, w)
            m.row(f"json::GaitController{d}::to_json", "A", gc_tokens(T, st), [g.s(text)])
            gs = text[len('{"gaits":'):text.index(',"current_speed"')]
            rest = text[text.index('"current_speed"'):-1]
            parts = rest.split(",")
            docs = [text, "{" + rest + ',"gaits":' + gs + "}",
                    "[" + gs + "," + ",".join(x.split(":", 1)[1] for x in parts) + "]",
                    '{"x":[1,{"y":2}],"gaits":' + gs + "," + rest + "}",
                    '{"gaits":[[0.5]],' + rest + "}", '{"gaits":[[0.5,1,2]],' + rest + "}",
                    '{"gaits":[[0.5,' + ga_json(ga_preset(T, "human_walk"), w) + ',7]],' + rest + "}",
                    '{"gaits":[[0.5,' + ga_json(ga_preset(T, "human_walk"), w) + ']],' + rest + "}",
                    '{"gaits":[{"0":0.5}],' + rest + "}", '{"gaits":null,' + rest + "}",
                    '{"gaits":' + gs + "," + ",".join(parts[:4]) + ',"current_gait_index":-1}',
                    '{"gaits":' + gs + "," + ",".join(parts[:4]) + ',"current_gait_index":1.5}',
                    '{"gaits":' + gs + "," + ",".join(parts[:4]) + ',"current_gait_index":18446744073709551615}',
                    '{"gaits":' + gs + "," + ",".join(parts[:4]) + ',"current_gait_index":18446744073709551616}',
                    '{"gaits":' + gs + "," + ",".join(parts[:4]) + "}"]
            for doc in docs:
                rr = json_read_node(doc.encode(), json_node_gc, w)
                m.row(f"json::GaitController{d}::from_json", "A", [g.sb(doc.encode())],
                      [g.err("Deserialize")] if rr is None else gc_tokens(T, rr))


def gc_value(st, width):
    kind = "f32" if width == 32 else "f64"
    return ("struct", "GaitController", [
        ("gaits", ("list", [("tuple", "", [(kind, sp), ga_value(gt, width)]) for sp, gt in st[0]])),
        ("current_speed", (kind, st[1])), ("transition_progress", (kind, st[2])),
        ("transition_duration", (kind, st[3])), ("previous_gait_index", ("int", st[4])),
        ("current_gait_index", ("int", st[5]))])


def gait_controller_debug_rows(both, rng):
    """GaitController's derived Debug in both tiers: the presets and drawn states, the pairs as tuples."""
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        for st in [gc_preset(T, c) for c in GC_PRESETS] + [gc_draw(T, rng, 2) for _ in range(6)]:
            both(f"Debug<GaitController{d}>", gc_tokens(T, st), gc_value(st, T.width))


# ── biomechanics (M5 part 3): rust-old/src/biomechanics.rs, with hisab 1.4's convex_hull_2d transcribed (D16) ──

def bm_lit(T, text):
    """A literal of biomechanics.rs at the tier's precision (D9 proves none double-rounds through binary64)."""
    return T.rnd(float(text))


def bm_finite(x):
    return x == x and not math.isinf(x)


def bm_com(T, P, masses, positions):
    """`center_of_mass` (biomechanics.rs:14): the zero vector for slices of different lengths or empty ones; the
    masses' `f32: Sum` (a fold from −0.0 in order); the zero vector when that is not positive (a NaN total is not); then
    Σ m·p from `Vec3::ZERO` (+0) in order (`f32 * Vec3`, `+=`), divided by the total (`Vec3 / f32`)."""
    if len(masses) != len(positions) or not masses:
        return (0.0, 0.0, 0.0)
    total = -0.0
    for m in masses:
        total = T.rnd(total + m)
    if total <= 0.0:
        return (0.0, 0.0, 0.0)
    com = (0.0, 0.0, 0.0)
    for m, p in zip(masses, positions):
        com = gl.vec3_add(P, com, gl.vec3_scale(P, p, m))
    return gl.vec3_div(P, com, total)


def bm_grf_per_limb(T, mass, gravity, duty, limbs):
    """`ground_reaction_force_per_limb` (biomechanics.rs:54): limb_count a u8 (ADR 002 row 8: saturated into 0 … 255);
    +0 for a NaN or non-positive duty factor or no limb; else m·g / (n·β), each step rounded."""
    n = min(max(limbs, 0), 255)
    if duty != duty or duty <= 0.0 or n == 0:
        return 0.0
    r = T.rnd
    return r(gl._div(r(mass * gravity), r(float(n) * duty)))


def bm_cot(T, energy, mass, distance):
    """`cost_of_transport` (biomechanics.rs:72): +0 for a non-positive mass or distance (NaN passes); else
    E / (m·d), the product able to underflow to 0."""
    if mass <= 0.0 or distance <= 0.0:
        return 0.0
    r = T.rnd
    return r(gl._div(energy, r(mass * distance)))


def bm_balance(T, com_x, lo, hi):
    """`balance_margin` (biomechanics.rs:82): (x − lo).min(hi − x), Rust's min (a NaN right operand gives the left)."""
    r = T.rnd
    return rmin(r(com_x - lo), r(hi - com_x))


def bm_hull(T, contacts):
    """`support_polygon` (biomechanics.rs:97): the contacts projected to (x, z), those with a NaN or ±∞ coordinate
    dropped (D11, ADR 002 row 11; y never enters), then hisab 1.4's `convex_hull_2d` (geo/collision.rs:22): fewer than
    2 points as they are; a sort on x then y (finite points only, so a total order: points equal but for a zero's sign
    keep their order, Python's sort being stable as the port's is); Andrew's monotone chain, popping while
    cross(o, a, b) = (a.x − o.x)·(b.y − o.y) − (a.y − o.y)·(b.x − o.x) <= 0, the lower hull then the upper one from
    `lower_len = len + 1`; the last point popped."""
    r = T.rnd
    pts = [(c[0], c[2]) for c in contacts if bm_finite(c[0]) and bm_finite(c[2])]
    if len(pts) < 2:
        return pts
    pts = sorted(pts)

    def cross(o, a, b):
        return r(r(r(a[0] - o[0]) * r(b[1] - o[1])) - r(r(a[1] - o[1]) * r(b[0] - o[0])))

    hull = []
    for p in pts:
        while len(hull) >= 2 and cross(hull[-2], hull[-1], p) <= 0.0:
            hull.pop()
        hull.append(p)
    lower_len = len(hull) + 1
    for p in reversed(pts):
        while len(hull) >= lower_len and cross(hull[-2], hull[-1], p) <= 0.0:
            hull.pop()
        hull.append(p)
    hull.pop()
    return hull


def bm_zmp(T, com, acc, gravity):
    """`zero_moment_point` (biomechanics.rs:118): denom = g + a.y; None when |denom| < 1e-8 (a NaN is not); else
    (c.x − c.y·a.x / denom, c.z − c.y·a.z / denom), left to right."""
    r = T.rnd
    denom = r(gravity + acc[1])
    if abs(denom) < bm_lit(T, "1e-8"):
        return None
    zx = r(com[0] - r(gl._div(r(com[1] * acc[0]), denom)))
    zz = r(com[2] - r(gl._div(r(com[1] * acc[2]), denom)))
    return (zx, zz)


def bm_signed_area(T, poly):
    """The private `polygon_signed_area` (biomechanics.rs:192): Σ (a.x·b.y − b.x·a.y) over the edges from +0, then
    · 0.5 (which can turn a tiny negative sum into −0)."""
    r = T.rnd
    n = len(poly)
    area = 0.0
    for k in range(n):
        a, b = poly[k], poly[(k + 1) % n]
        area = r(area + r(r(a[0] * b[1]) - r(b[0] * a[1])))
    return r(area * 0.5)


def bm_seg_dist(T, P, pt, a, b):
    """The private `point_to_segment_distance` (biomechanics.rs:206): |p − a| when |ab|² < 1e-10; else t =
    ((p − a)·ab / |ab|²) clamped to [0, 1] (NaN stays), the closest point a + t·ab, and |p − closest|."""
    ab = gl.vec2_sub(P, b, a)
    ab_sq = gl.vec2_dot(P, ab, ab)
    pa = gl.vec2_sub(P, pt, a)
    if ab_sq < bm_lit(T, "1e-10"):
        return gl.vec2_length(P, pa)
    t = rclamp(T.rnd(gl._div(gl.vec2_dot(P, pa, ab), ab_sq)), 0.0, 1.0)
    closest = gl.vec2_add(P, a, gl.vec2_scale(P, ab, t))
    return gl.vec2_length(P, gl.vec2_sub(P, pt, closest))


def bm_margin(T, P, pt, poly):
    """`stability_margin` (biomechanics.rs:142): −∞ for no vertex; −|p − v| for one, −distance to the segment for
    two; else the signed area's sign picks the inward normal (`>= 0.0`: the left one, (−e.y, e.x)), edges whose normal
    is shorter than 1e-10 are skipped, and the least signed distance from +∞ (Rust's min); when that is negative, minus
    the least distance to an edge (a fold from +∞ with Rust's min)."""
    n = len(poly)
    if n == 0:
        return -INF
    if n == 1:
        return -gl.vec2_length(P, gl.vec2_sub(P, pt, poly[0]))
    if n == 2:
        return -bm_seg_dist(T, P, pt, poly[0], poly[1])
    sa = bm_signed_area(T, poly)
    eps = bm_lit(T, "1e-10")
    md = INF
    for k in range(n):
        a, b = poly[k], poly[(k + 1) % n]
        e = gl.vec2_sub(P, b, a)
        normal = (-e[1], e[0]) if sa >= 0.0 else (e[1], -e[0])
        nl = gl.vec2_length(P, normal)
        if nl < eps:
            continue
        md = rmin(md, T.rnd(gl._div(gl.vec2_dot(P, gl.vec2_sub(P, pt, a), normal), nl)))
    if md < 0.0:
        out = INF
        for k in range(n):
            out = rmin(out, bm_seg_dist(T, P, pt, poly[k], poly[(k + 1) % n]))
        return -out
    return md


def bm_points(T, pts, width):
    """A sequence of points as row tokens: its length, then each point's coordinates."""
    out = [g.v(len(pts))]
    for p in pts:
        out += [T.tok(x) for x in p[:width]]
    return out


def bm_cloud(T, rng, n, kind):
    """n contact points: 0 uniform in a 2 m square (y drawn too), 1 on a small integer grid (duplicates and collinear
    runs), 2 near a circle (most on the hull), 3 from ±0 and a few values (signed-zero ties), 4 at the subnormal
    scale (cross products underflow), 5 near the largest finite (they overflow)."""
    r = T.rnd
    out = []
    for _ in range(n):
        if kind == 0:
            p = (rng.uniform(-1.0, 1.0), rng.uniform(0.0, 0.1), rng.uniform(-1.0, 1.0))
        elif kind == 1:
            p = (float(rng.int(-3, 3)), 0.0, float(rng.int(-3, 3)))
        elif kind == 2:
            a = rng.uniform(0.0, 6.283185307179586)
            rad = 1.0 if rng.int(0, 3) else rng.uniform(0.2, 1.0)
            p = (rad * math.cos(a), 0.0, rad * math.sin(a))
        elif kind == 3:
            vals = [0.0, -0.0, 1.0, -1.0, 0.5]
            p = (vals[rng.int(0, 4)], 0.0, vals[rng.int(0, 4)])
        elif kind == 4:
            p = (T.sub * rng.int(-6, 6), 0.0, T.sub * rng.int(-6, 6))
        else:
            p = (T.max * rng.uniform(-1.0, 1.0), 0.0, T.max * rng.uniform(-1.0, 1.0))
        out.append(tuple(r(x) for x in p))
    return out


def biomechanics_rows():
    """biomechanics.rs (M5 part 3), both tiers (`biomechanics::…` / `biomechanics64::…`): center_of_mass over the
    tests' and bench's inputs, slices of different lengths, totals at and below 0, NaN and ±∞ anywhere and drawn
    bodies; ground_reaction_force (and per limb, at 0 … 255 limbs and outside) and cost_of_transport over grids of
    specials, products that overflow and underflow; balance_margin over a grid; support_polygon over the tests' and
    bench's contacts, 0–2 points, duplicates, collinear runs, signed-zero ties, a NaN or ±∞ point at every position
    (D11) and drawn clouds of up to 64 points at every scale; zero_moment_point at and around |denom| = 1e-8;
    stability_margin on the tests' squares, 0–2 vertices, both windings, degenerate polygons, a −0 area, an edge just
    shorter and one longer than 1e-10 whose normal points out, drawn hulls and points inside, on and off them; the private polygon_signed_area and point_to_segment_distance. Class A."""
    m = g.Module("biomechanics")
    rng = Rng(0x62696f6d)  # "biom"
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        r = T.rnd
        P = gl.Prec(T.width)
        tok = T.tok

        def com_row(ms, ps):
            ms = [r(x) for x in ms]
            ps = [tuple(r(x) for x in p) for p in ps]
            ins = [g.v(len(ms))] + [tok(x) for x in ms] + bm_points(T, ps, 3)
            m.row(f"biomechanics{d}::center_of_mass", "A", ins, [tok(x) for x in bm_com(T, P, ms, ps)])

        z3 = (0.0, 0.0, 0.0)
        com_row([1.0, 1.0], [z3, (2.0, 0.0, 0.0)])
        com_row([3.0, 1.0], [z3, (4.0, 0.0, 0.0)])
        com_row([], [])
        com_row([5.0, 4.0, 3.0, 4.0, 3.0], [z3, (-0.1, -0.1, 0.0), (0.0, -0.45, 0.0), (0.1, -0.1, 0.0),
                                            (0.0, -0.45, 0.0)])
        com_row([r(1.0 + r(float(k) * r(0.1))) for k in range(100)],
                [(r(float(k) * r(0.1)), r(float(k) * r(0.05)), 0.0) for k in range(100)])
        p1, p2 = (1.0, 2.0, 3.0), (-4.0, 0.5, 2.0)
        for ms, ps in [([1.0], []), ([], [p1]), ([1.0, 2.0], [p1]), ([1.0], [p1, p2]), ([0.0], [p1]), ([-0.0], [p1]),
                       ([-0.0, -0.0], [p1, p2]), ([0.0, -0.0], [p1, p2]), ([-1.0, 0.5], [p1, p2]),
                       ([1.0, -1.0], [p1, p2]), ([-INF], [p1]), ([T.sub, -T.sub], [p1, p2]), ([NAN, 1.0], [p1, p2]),
                       ([1.0, NAN], [p1, p2]), ([1.0], [(NAN, 0.0, 1.0)]), ([INF], [p1]), ([INF, 1.0], [p1, p2]),
                       ([T.max, T.max], [p1, p2]), ([T.sub], [p1]), ([T.sub], [(T.max, 1.0, -0.0)]),
                       ([2.0, 3.0], [(INF, 0.0, 0.0), (-INF, 0.0, 0.0)]), ([1.0], [(-0.0, -0.0, -0.0)]),
                       ([2.0, -1.0], [p1, p2]), ([1.0, 1.0], [(T.max, 0.0, 0.0), (T.max, 0.0, 0.0)]),
                       ([0.5], [(-0.0, 0.0, -1.0)]), ([1e-30, 1e-30], [p1, p2])]:
            com_row(ms, ps)
        pool = [0.0, -0.0, -1.0, NAN, INF, -INF, T.sub, T.max, 1e-30]
        for _ in range(140):
            n = rng.int(1, 24)
            ms = [pool[rng.int(0, len(pool) - 1)] if rng.int(0, 11) == 0 else rng.uniform(0.01, 50.0)
                  for _ in range(n)]
            ps = [tuple(pool[rng.int(0, len(pool) - 1)] if rng.int(0, 19) == 0 else rng.uniform(-2.0, 2.0)
                        for _ in range(3)) for _ in range(n + (rng.int(-1, 1) if rng.int(0, 9) == 0 else 0))]
            com_row(ms, ps)

        masses = [70.0, 0.0, -0.0, -5.0, NAN, INF, T.max, T.sub, 1e-30]
        gravs = [9.81, 0.0, -9.81, NAN, INF, 1.62]
        duties = [0.6, 0.35, 0.0, -0.0, -0.1, NAN, INF, -INF, T.sub, 1.0, 1.5, T.max]
        for ma in masses:
            for gv in gravs:
                for du in duties:
                    ins = [tok(r(ma)), tok(r(gv)), tok(r(du))]
                    m.row(f"biomechanics{d}::ground_reaction_force", "A", ins,
                          [tok(bm_grf_per_limb(T, r(ma), r(gv), r(du), 1))])
        for ma in [70.0, NAN, T.max, 0.5]:
            for gv in [9.81, INF]:
                for du in [0.6, 0.35, 0.0, -0.0, NAN, T.sub, INF, 0.25]:
                    for n in [0, 1, 2, 3, 4, 6, 255, 256, 1000, -1, -255, I64_MAX]:
                        ins = [tok(r(ma)), tok(r(gv)), tok(r(du)), g.i(n)]
                        m.row(f"biomechanics{d}::ground_reaction_force_per_limb", "A", ins,
                              [tok(bm_grf_per_limb(T, r(ma), r(gv), r(du), n))])
        for e in [240.0, 0.0, -0.0, -100.0, NAN, INF, T.max]:
            for ma in [70.0, 0.0, -0.0, -1.0, NAN, INF, T.sub, 1e-30]:
                for di in [1.0, 0.0, -0.0, -1.0, NAN, INF, T.sub, 1e-30, T.max]:
                    ins = [tok(r(e)), tok(r(ma)), tok(r(di))]
                    m.row(f"biomechanics{d}::cost_of_transport", "A", ins, [tok(bm_cot(T, r(e), r(ma), r(di)))])
        vals = [0.5, 1.5, 0.0, -0.0, 1.0, -1.0, NAN, INF, -INF, T.sub]
        for x in vals:
            for lo in vals:
                for hi in vals:
                    m.row(f"biomechanics{d}::balance_margin", "A", [tok(r(x)), tok(r(lo)), tok(r(hi))],
                          [tok(bm_balance(T, r(x), r(lo), r(hi)))])

        def hull_row(cs):
            cs = [tuple(r(x) for x in c) for c in cs]
            m.row(f"biomechanics{d}::support_polygon", "A", bm_points(T, cs, 3), bm_points(T, bm_hull(T, cs), 2))
            return cs

        quad = [(-0.1, 0.0, -0.2), (0.1, 0.0, -0.2), (0.1, 0.0, 0.2), (-0.1, 0.0, 0.2)]
        boxed = [(-1.0, 0.0, -1.0), (1.0, 0.0, -1.0), (1.0, 0.0, 1.0), (-1.0, 0.0, 1.0), z3]
        a3, b3, c3 = (0.0, 0.0, 0.0), (1.0, 0.5, 1.0), (2.0, 0.0, 2.0)
        fixed = [[], [p1], [p1, p1], [p1, p2], [p2, p1], quad, boxed, list(reversed(quad)),
                 [a3, b3, c3], [c3, b3, a3], [b3, a3, c3, b3, a3], [(1.0, 0.0, 0.0), (1.0, 0.0, 2.0), (1.0, 0.0, 1.0)],
                 [(0.0, 0.0, 3.0), (2.0, 0.0, 3.0), (1.0, 0.0, 3.0)], [p1] * 5,
                 [(0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.0, 0.0, 2.0), (0.0, 0.0, 2.0), (1.0, 0.0, 0.0),
                  (2.0, 0.0, 1.0), (1.0, 0.0, 2.0), (0.0, 0.0, 1.0)],
                 [(0.0, 0.0, 0.0), (-0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)],
                 [(-0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)],
                 [(0.0, 0.0, -0.0), (0.0, 0.0, 0.0), (1.0, 0.0, 1.0), (1.0, 0.0, -1.0), (-0.0, 0.0, -0.0)],
                 [(1.0, 0.0, 1.0), (-0.0, 0.0, -0.0), (0.0, 0.0, 0.0), (-1.0, 0.0, 1.0)],
                 [(T.max, 0.0, 0.0), (-T.max, 0.0, 0.0), (0.0, 0.0, T.max), (0.0, 0.0, -T.max)],
                 [(T.max, 0.0, T.max), (-T.max, 0.0, -T.max), (T.max, 0.0, -T.max), (0.5, 0.0, 0.5)],
                 [(T.sub, 0.0, 0.0), (0.0, 0.0, T.sub), (-T.sub, 0.0, 0.0), (0.0, 0.0, -T.sub), (0.0, 0.0, 0.0)],
                 [(T.sub, 0.0, T.sub), (2.0 * T.sub, 0.0, 3.0 * T.sub), (1.0, 0.0, 1.0)]]
        big = 1.0
        while r(big * 2.0) != INF:
            big = r(big * 2.0)
        fixed += [[(-big, 0.0, big), (0.0, 0.0, -big), (big, 0.0, big)], [(big, 0.0, -big), (-big, 0.0, -big)],
                  [(-big, 0.0, big), (0.0, 0.0, -big), (big, 0.0, big), (0.0, 0.0, 0.0), (-big, 0.0, -big)]]
        for cs in fixed:
            hull_row(cs)
        bads = [(NAN, 0.0, 0.0), (0.0, 0.0, NAN), (INF, 0.0, 0.0), (0.0, 0.0, -INF), (-INF, 0.0, INF),
                (0.0, NAN, 0.0), (0.0, INF, 0.5), (T.qnan_neg, 0.0, 0.0)]
        for bad in bads:
            for at in range(len(boxed) + 1):
                hull_row(boxed[:at] + [bad] + boxed[at:])
            hull_row([bad])
            hull_row([bad, bad])
            hull_row([bad, p1])
            hull_row([p1, bad, p2])
        for kind in range(6):
            for n in [2, 3, 4, 5, 6, 8, 12, 16, 24, 33, 64]:
                for _ in range(3 if n <= 16 else 2):
                    cs = bm_cloud(T, rng, n, kind)
                    if rng.int(0, 5) == 0:
                        cs.insert(rng.int(0, n), bads[rng.int(0, len(bads) - 1)])
                    hull_row(cs)

        def zmp_row(c, a, gv):
            c, a, gv = tuple(r(x) for x in c), tuple(r(x) for x in a), r(gv)
            z = bm_zmp(T, c, a, gv)
            m.row(f"biomechanics{d}::zero_moment_point", "A", [tok(x) for x in c + a] + [tok(gv)],
                  [g.NONE] if z is None else [tok(z[0]), tok(z[1])])

        zmp_row((0.5, 1.0, 0.3), z3, 9.81)
        zmp_row((0.0, 1.0, 0.0), (2.0, 0.0, 0.0), 9.81)
        zmp_row((0.0, 1.0, 0.0), (0.0, -9.81, 0.0), 9.81)
        zmp_row((0.5, 1.0, 0.3), (0.5, 0.0, 0.0), 9.81)
        eps = bm_lit(T, "1e-8")
        for den in [eps, T.next_up(eps), T.next_down(eps), -eps, -T.next_down(eps), -T.next_up(eps), 0.0, -0.0,
                    T.sub, NAN, INF, -INF, 1.0, -1.0]:
            for gv in [0.0, -0.0]:
                zmp_row((0.25, 1.0, -0.5), (1.5, den, -2.0), gv)
        cpool = [0.0, -0.0, 1.0, -1.0, 0.9, NAN, INF, -INF, T.max, T.sub]
        for _ in range(240):
            pk = [cpool[rng.int(0, len(cpool) - 1)] if rng.int(0, 5) == 0 else rng.uniform(-3.0, 3.0)
                  for _ in range(7)]
            zmp_row(tuple(pk[0:3]), tuple(pk[3:6]), [9.81, 1.62, 0.0, -9.81, pk[6]][rng.int(0, 4)])

        def margin_row(pt, poly):
            pt = tuple(r(x) for x in pt)
            poly = [tuple(r(x) for x in v) for v in poly]
            m.row(f"biomechanics{d}::stability_margin", "A", [tok(pt[0]), tok(pt[1])] + bm_points(T, poly, 2),
                  [tok(bm_margin(T, P, pt, poly))])

        sq = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
        cw = list(reversed(sq))
        for pt in [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (2.0, 2.0), (3.0, 0.0), (0.5, 0.0), (0.3, 0.2), (-0.0, -0.0),
                   (1.0, 1.0), (-1.0, 0.5), (0.0, -3.0), (NAN, 0.0), (INF, 0.0), (0.0, -INF), (T.max, T.max),
                   (T.sub, -T.sub), (0.999, 0.999), (1.0001, 0.0)]:
            margin_row(pt, sq)
            margin_row(pt, cw)
        margin_row((0.0, 0.0), [])
        margin_row((NAN, 1.0), [])
        tri = [(0.0, 0.0), (4.0, 0.0), (0.0, 3.0)]
        seg = [(0.0, 0.0), (2.0, 0.0)]
        for pt in [(1.0, 1.0), (-1.0, 0.0), (3.0, 0.0), (1.0, -2.0), (0.0, 0.0), (2.0, 0.0), (5.0, 5.0), (NAN, 0.0),
                   (0.5, 0.5), (4.0, 3.0)]:
            margin_row(pt, [(1.0, 1.0)])
            margin_row(pt, seg)
            margin_row(pt, [(1.0, 1.0), (1.0, 1.0)])
            margin_row(pt, [(0.0, 0.0), (0.0, 0.00001)])
            margin_row(pt, tri)
            margin_row(pt, list(reversed(tri)))
            margin_row(pt, [(1.0, 1.0)] * 3)
            margin_row(pt, [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0)])
            margin_row(pt, [(0.0, 0.0), (0.0, 0.0), (4.0, 0.0), (0.0, 3.0)])
            margin_row(pt, [(0.0, 0.0), (1.0, 0.0), (2.0, -T.sub)])
            margin_row(pt, [(0.0, 0.0), (2.0, -T.sub), (1.0, 0.0)])
            margin_row(pt, [(0.0, 0.0), (NAN, 0.0), (0.0, 3.0)])
            margin_row(pt, [(0.0, 0.0), (INF, 0.0), (0.0, 3.0)])
            margin_row(pt, [(0.0, 0.0), (0.0, 1e-12), (4.0, 0.0), (0.0, 3.0)])
            margin_row(pt, [(0.0, 0.0), (0.0, 1e-9), (4.0, 0.0), (0.0, 3.0)])
        for _ in range(110):
            kind = rng.int(0, 5)
            hull = bm_hull(T, bm_cloud(T, rng, rng.int(3, 24), kind))
            if len(hull) < 3:
                continue
            if rng.int(0, 1):
                hull = list(reversed(hull))
            k0 = rng.int(0, len(hull) - 1)
            hull = hull[k0:] + hull[:k0]
            v0, v1 = hull[0], hull[1]
            sx = sum(v[0] for v in hull)
            sz = sum(v[1] for v in hull)
            pts = [v0, (r(0.5 * v0[0] + 0.5 * v1[0]), r(0.5 * v0[1] + 0.5 * v1[1])),
                   (r(sx / len(hull)), r(sz / len(hull))),
                   (rng.uniform(-1.5, 1.5), rng.uniform(-1.5, 1.5)), (rng.uniform(-9.0, 9.0), rng.uniform(-9.0, 9.0))]
            for pt in pts:
                margin_row(pt, hull)

        for poly in [[], [(1.0, 2.0)], seg, sq, cw, tri, [(0.0, 0.0), (1.0, 0.0), (2.0, -T.sub)],
                     [(0.0, 0.0), (2.0, -T.sub), (1.0, 0.0)], [(NAN, 0.0), (1.0, 1.0), (0.0, 1.0)],
                     [(T.max, T.max), (-T.max, T.max), (0.0, -T.max)], [(-0.0, -0.0), (-0.0, 1.0), (1.0, -0.0)]]:
            poly = [tuple(r(x) for x in v) for v in poly]
            m.row(f"biomechanics{d}::polygon_signed_area", "A", bm_points(T, poly, 2), [tok(bm_signed_area(T, poly))])
        spts = [(0.5, 1.0), (-1.0, 0.0), (3.0, 0.0), (0.0, 0.0), (2.0, 0.0), (1.0, -0.0), (NAN, 0.0), (INF, 1.0),
                (-0.0, -0.0), (T.max, 0.0)]
        segs = [((0.0, 0.0), (2.0, 0.0)), ((2.0, 0.0), (0.0, 0.0)), ((1.0, 1.0), (1.0, 1.0)),
                ((0.0, 0.0), (0.0, 0.00001)), ((0.0, 0.0), (0.0, 0.001)), ((-1.0, -1.0), (1.0, 1.0)),
                ((0.0, 0.0), (NAN, 0.0)), ((0.0, 0.0), (INF, 0.0)), ((T.max, 0.0), (-T.max, 0.0)),
                ((-0.0, 0.0), (0.0, 1.0))]
        for pt in spts:
            for a, b in segs:
                pt2, a2, b2 = tuple(r(x) for x in pt), tuple(r(x) for x in a), tuple(r(x) for x in b)
                m.row(f"biomechanics{d}::point_to_segment_distance", "A", [tok(x) for x in pt2 + a2 + b2],
                      [tok(bm_seg_dist(T, P, pt2, a2, b2))])
    return m


# ── bridge (M6 part 1): rust-old/src/bridge.rs, an f64 island (D1, ADR 005) ──

def br_lit(text):
    """A literal of bridge.rs at binary64, in both tiers (the island computes in f64; D9). The text must occur in the
    spec's library code, so a mistyped literal fails here rather than in a row."""
    if text not in rs.module_src("bridge"):
        raise SystemExit(f"gen: bridge: {text} is no literal of bridge.rs")
    return rs.decimal_to(text, 64)


def br_const(name):
    """`skin_radiation_loss`'s own consts, the values src/constants.cyr carries as `SHAR64_BRIDGE_…`."""
    return rs.const_values(64)[f"bridge::skin_radiation_loss::{name}"]


def br_unit(x):
    """`x.clamp(0.0, 1.0) as f64`: a NaN passes through and −0 stays −0 (port-parity.md §0.1); widening is exact."""
    return rclamp(x, 0.0, 1.0)


def br_spring(k, x, v):
    """`-k × x.clamp(0.0, 1.0) as f64 × v as f64` (bridge.rs:24, :34): the negation first, then left to right."""
    return (-br_lit(k) * br_unit(x)) * v


def br_box(m, ln, w, dp):
    """`bone_to_box_inertia` (bridge.rs:43): m/12, the three squares (powi 2), then m/12 × each sum."""
    m12 = m / br_lit("12.0")
    l2, w2, d2 = powi(T64, ln, 2), powi(T64, w, 2), powi(T64, dp, 2)
    return [m12 * (l2 + d2), m12 * (w2 + d2), m12 * (l2 + w2)]


def br_cylinder(m, ln, rad):
    """`bone_to_cylinder_inertia` (bridge.rs:58): Ixx = m/12 × (3r² + h²), Iyy = m/2 × r², Izz = Ixx."""
    r2, h2 = powi(T64, rad, 2), powi(T64, ln, 2)
    ixx = (m / br_lit("12.0")) * ((br_lit("3.0") * r2) + h2)
    return [ixx, (m / br_lit("2.0")) * r2, ixx]


def br_limb_force(m, n, gv):
    """`body_to_limb_force` (bridge.rs:82): the u8 limb count saturated into 0 … 255 (ADR 002 row 8), 0 for no limb,
    else (m × g) / n."""
    n = min(max(n, 0), 255)
    return 0.0 if n == 0 else (m * gv) / float(n)


def br_bmr(m):
    """`body_mass_to_bmr` (bridge.rs:113): 0 for m <= 0 (NaN is not), else 3.5 × m^0.75, pow correctly rounded."""
    return 0.0 if m <= 0.0 else br_lit("3.5") * mpfr_ref.pow(m, br_lit("0.75"))


def br_bsa(m, h):
    """`body_surface_area` (bridge.rs:124): 0 unless both are positive (NaN passes), else
    (0.007184 × m^0.425) × (h × 100)^0.725."""
    if m <= 0.0 or h <= 0.0:
        return 0.0
    h_cm = h * br_lit("100.0")
    return (br_lit("0.007184") * mpfr_ref.pow(m, br_lit("0.425"))) * mpfr_ref.pow(h_cm, br_lit("0.725"))


def br_radiation(a, ts, te):
    """`skin_radiation_loss` (bridge.rs:137): 0 unless all three are positive (NaN passes), else
    ((ε × σ) × A) × (Ts⁴ − Te⁴), powi 4 in __powidf2's order."""
    if a <= 0.0 or ts <= 0.0 or te <= 0.0:
        return 0.0
    k = br_const("SKIN_EMISSIVITY") * br_const("STEFAN_BOLTZMANN")
    return (k * a) * (powi(T64, ts, 4) - powi(T64, te, 4))


def br_activation_heat(act, f):
    """`muscle_activation_heat` (bridge.rs:158): (0.15 × act.clamp(0, 1)) × |F|."""
    return (br_lit("0.15") * br_unit(act)) * abs(f)


def br_youngs(dn):
    """`bone_density_to_youngs_modulus` (bridge.rs:170): 0 for ρ <= 0, else 3790e6 × (ρ/1000)³ (powi 3)."""
    if dn <= 0.0:
        return 0.0
    return br_lit("3790.0e6") * powi(T64, dn / br_lit("1000.0"), 3)


def br_yield(dn):
    """`bone_density_to_yield_strength`'s port, which departs from bridge.rs:183 (ADR 002 row 24): 0 for ρ <= 0, else
    Carter & Hayes's 68e6 × (ρ/1000)², in place of 137e6 × (ρ/1000)^1.88, a fit for the ash density."""
    if dn <= 0.0:
        return 0.0
    rho = dn / br_lit("1000.0")
    return 68.0e6 * (rho * rho)


def br_tendon(f, a):
    """`muscle_force_to_tendon_stress` (bridge.rs:196): 0 for A <= 0 (NaN passes), else |F| / A."""
    return 0.0 if a <= 0.0 else abs(f) / a


def bridge_rows():
    """bridge.rs (M6 part 1), both tiers (`bridge::…` / `bridge64::…`): each of the 15 conversions over its tests'
    inputs, its parameters' specials (±0, ±1, the least subnormal and normal, the largest finite, ±∞, NaN of either
    sign), the clamp's edges, products that overflow binary64 (f64 tier) and differences of infinities, the u8 limb
    count at 0 … 255 and outside, and drawn values. An f32 parameter is the tier's float, an f64 one binary64 in both;
    every result is binary64. Class A: powf correctly rounded, powi in __powidf2's order."""
    m = g.Module("bridge")
    rng = Rng(0x62726964)  # "brid"
    F = g.f
    for T in TIERS:
        d = "" if T.width == 32 else "64"
        r = T.rnd
        tok = T.tok
        sp = T.specials()

        def row(fn, ins, outs):
            m.row(f"bridge{d}::{fn}", "A", ins, [F(y) for y in outs])

        units = sp + [r(x) for x in (0.25, 0.75, 1.5, -0.25, 1e-30)] + [T.next_down(1.0), T.next_up(1.0)]
        angles = sp + [r(x) for x in (0.1, -0.1, 3.0, -3.14159, 1e30, 1e-30)]
        for fn, k in (("joint_to_constraint_torque", "100.0"), ("joint_to_damping_torque", "10.0")):
            for s in units:
                for a in angles:
                    row(fn, [tok(s), tok(a)], [br_spring(k, s, a)])
            for _ in range(60):
                s, a = r(rng.uniform(-0.2, 1.2)), r(rng.uniform(-4.0, 4.0))
                row(fn, [tok(s), tok(a)], [br_spring(k, s, a)])

        def box(ms, ls, ws, ds):
            ms, ls, ws, ds = r(ms), r(ls), r(ws), r(ds)
            row("bone_to_box_inertia", [tok(ms), tok(ls), tok(ws), tok(ds)], br_box(ms, ls, ws, ds))

        base = (2.0, 0.5, 0.05, 0.05)
        box(1.0, 1.0, 1.0, 1.0)
        for k in range(4):
            for x in sp + [1e20, 1e-20]:
                box(*[x if j == k else base[j] for j in range(4)])
        small = [1.0, -0.0, NAN, INF, T.max]
        for a in small:
            for b in small:
                for c in small:
                    for e in small:
                        box(a, b, c, e)
        for _ in range(100):
            box(rng.log_uniform(-2, 3), rng.uniform(0.01, 1.0), rng.uniform(0.001, 0.2), rng.uniform(0.001, 0.2))

        def cyl(ms, ls, rs_):
            ms, ls, rs_ = r(ms), r(ls), r(rs_)
            row("bone_to_cylinder_inertia", [tok(ms), tok(ls), tok(rs_)], br_cylinder(ms, ls, rs_))

        base = (2.0, 0.5, 0.03)
        cyl(1.0, 1.0, 0.1)
        for k in range(3):
            for x in sp + [1e20, 1e-20]:
                cyl(*[x if j == k else base[j] for j in range(3)])
        for a in small:
            for b in small:
                for c in small:
                    cyl(a, b, c)
        for _ in range(100):
            cyl(rng.log_uniform(-2, 3), rng.uniform(0.01, 1.0), rng.uniform(0.001, 0.1))

        forces = sp + [r(x) for x in (1000.0, -1000.0, 686.7, 100.0, 0.04, 5000.0, 1e30)]
        for f in forces:
            for a in forces:
                row("muscle_to_joint_torque", [tok(f), tok(a)], [f * a])
        for _ in range(60):
            f, a = r(rng.uniform(-5000.0, 5000.0)), r(rng.uniform(-0.1, 0.1))
            row("muscle_to_joint_torque", [tok(f), tok(a)], [f * a])

        for ma in [r(x) for x in (70.0, 0.0, -0.0, -5.0, 1e-30, 0.025)] + [NAN, INF, -INF, T.max, T.sub]:
            for gv in [r(x) for x in (9.81, 0.0, -9.81, 1.62)] + [NAN, INF, T.max]:
                for n in (0, 1, 2, 3, 4, 6, 8, 255, 256, 1000, -1, -255, I64_MAX, -I64_MAX - 1):
                    row("body_to_limb_force", [tok(ma), g.i(n), tok(gv)], [br_limb_force(ma, n, gv)])

        ones = sp + [r(x) for x in (686.7, -686.7, 100.0, -250.0, 1e30, 1e-30)]
        ones += [r(rng.uniform(-2000.0, 2000.0)) for _ in range(40)]
        for x in ones:
            row("grf_to_force_vector", [tok(x)], [0.0, abs(x), 0.0])
            row("muscle_power_to_heat", [tok(x)], [abs(x) * br_lit("3.0")])

        masses = sp + [r(x) for x in (70.0, 0.025, 5000.0, 10000.0, 0.001, 62.5, 1e-30, 1e30)]
        masses += [r(rng.log_uniform(-3, 4)) for _ in range(40)]
        for x in masses:
            row("body_mass_to_bmr", [tok(x)], [br_bmr(x)])
        heights = sp + [r(x) for x in (1.75, 0.3, 2.1, 0.01, 1e-30, 1e30)]
        for x in masses[:26]:
            for h in heights:
                row("body_surface_area", [tok(x), tok(h)], [br_bsa(x, h)])
        for _ in range(60):
            x, h = r(rng.log_uniform(0, 2.3)), r(rng.uniform(0.5, 2.2))
            row("body_surface_area", [tok(x), tok(h)], [br_bsa(x, h)])

        big = sys.float_info.max
        areas = [1.85, 0.0, -0.0, -1.0, 2.0, NAN, INF, big, 5e-324, 1e-300]
        temps = [310.0, 293.0, 0.0, -0.0, -1.0, 273.15, NAN, INF, big, 5e-324, 1e80, 1e-80]
        for a in areas:
            for ts in temps:
                for te in temps:
                    row("skin_radiation_loss", [F(a), F(ts), F(te)], [br_radiation(a, ts, te)])
        for _ in range(60):
            a, ts, te = rng.uniform(0.5, 2.5), rng.uniform(250.0, 320.0), rng.uniform(250.0, 320.0)
            row("skin_radiation_loss", [F(a), F(ts), F(te)], [br_radiation(a, ts, te)])

        for act in units:
            for f in sp + [r(x) for x in (1000.0, -1000.0, 5000.0)]:
                row("muscle_activation_heat", [tok(act), tok(f)], [br_activation_heat(act, f)])
        for _ in range(60):
            act, f = r(rng.uniform(-0.2, 1.2)), r(rng.uniform(0.0, 6000.0))
            row("muscle_activation_heat", [tok(act), tok(f)], [br_activation_heat(act, f)])

        dens = sp + [r(x) for x in (1800.0, 1000.0, 500.0, 2000.0, 1e-30, 1e30)]
        dens += [r(rng.uniform(100.0, 2200.0)) for _ in range(40)] + [r(rng.log_uniform(-30, 30)) for _ in range(20)]
        if T.width == 64:
            dens += [1e100, 1e103, 1e104, 1e300, 1e-100, 1e-300]
        for x in dens:
            row("bone_density_to_youngs_modulus", [tok(x)], [br_youngs(x)])
            row("bone_density_to_yield_strength", [tok(x)], [br_yield(x)])

        cross = [rs.decimal_to("50e-6", 64), 0.0, -0.0, -1.0, 1.0, NAN, INF, big, 5e-324, 1e-300, 2.2e-308]
        for f in sp + [r(x) for x in (1000.0, -1000.0, 1e30)]:
            for a in cross:
                row("muscle_force_to_tendon_stress", [tok(f), F(a)], [br_tendon(f, a)])
        for _ in range(60):
            f, a = r(rng.uniform(-5000.0, 5000.0)), rng.log_uniform(-6, -3)
            row("muscle_force_to_tendon_stress", [tok(f), F(a)], [br_tendon(f, a)])
    return m


# ── soorat (M6 part 2a): rust-old/src/integration/soorat.rs, the structures and their builders ──

SO_ORIGIN = (0.0, 0.0, 0.0)


def so_segments(P, bones, wt):
    """`SkeletonVisualization::from_skeleton` (soorat.rs:55): per bone in storage order, through its world matrix when
    it has one (`transform_point3`), the origin and the point `length` along `bone_direction` (+Y when None); the origin
    twice for a bone with no transform; each with the bone's name and mass."""
    out = []
    for b in bones:
        k = wt_slot(wt, b[0])
        if k is None:
            st = en = SO_ORIGIN
        else:
            mat = wt[0][k]
            d = sk_bone_direction(P, bones, b[0])
            d = (0.0, 1.0, 0.0) if d is None else d
            st = gl.mat4_transform_point3(P, mat, SO_ORIGIN)
            en = gl.mat4_transform_point3(P, mat, gl.vec3_scale(P, d, b[3]))
        out.append((st, en, b[1], b[4]))
    return out


def so_segment_tokens(T, segs):
    out = [g.v(len(segs))]
    for st, en, name, mass in segs:
        out += [T.tok(x) for x in tuple(st) + tuple(en)] + [g.sb(name), T.tok(mass)]
    return out


def bone_id_sat(x):
    """A stored BoneId field read as the port reads it (ADR 002 row 8, as reviewed at P(-1) part 2): saturated into
    0 … 65535. (A query's id parameter is not: outside the range it names nothing.)"""
    return max(0, min(65535, x))


def so_joints(wt, joints):
    """`add_joints` (soorat.rs:88): per (type, child bone), the child's world position (the origin when it has none),
    the type's name and degrees of freedom; None (the port's refusal, ADR 002 row 15) when a type is no member. A
    joint's child is a stored BoneId, read saturated."""
    names = jt_names()
    if any(not 0 <= t < len(names) for t, _ in joints):
        return None
    out = []
    for t, child in joints:
        p = wt_position(wt, bone_id_sat(child))
        out.append((SO_ORIGIN if p is None else p, names[t].encode(), JT_DOF[t]))
    return out


def so_joint_tokens(T, js):
    if js is None:
        return [g.err("InvalidJoint")]
    out = [g.v(len(js))]
    for p, name, dof in js:
        out += [T.tok(x) for x in p] + [g.sb(name), g.i(dof)]
    return out


def so_attach(P, wt, bone, off):
    """`from_muscles`' `attach` (soorat.rs:143): the bone's world matrix applied to the offset, or the origin. The
    muscle's bone is a stored BoneId, read saturated."""
    k = wt_slot(wt, bone_id_sat(bone))
    return SO_ORIGIN if k is None else gl.mat4_transform_point3(P, wt[0][k], off)


def so_muscles(P, wt, muscles):
    """`MuscleOverlay::from_muscles` (soorat.rs:139): per muscle, both attachments in world space, its activation, its
    group's name and maximum force; None (the port's refusal) when a group is no member."""
    groups = mu_group_names()
    if any(not 0 <= mu[1] < len(groups) for mu in muscles):
        return None
    return [(so_attach(P, wt, mu[2], mu[10]), so_attach(P, wt, mu[3], mu[11]), mu[6], groups[mu[1]].encode(), mu[4])
            for mu in muscles]


def so_muscle_tokens(T, ms):
    if ms is None:
        return [g.err("ComputationError")]
    out = [g.v(len(ms))]
    for o, i, act, grp, mf in ms:
        out += [T.tok(x) for x in tuple(o) + tuple(i)] + [T.tok(act), g.sb(grp), T.tok(mf)]
    return out


def so_gait_tokens(T, gt):
    """`GaitCycleVisualization::from_gait` (soorat.rs:199): the gait's type name, the cycle's duration and stride,
    `Gait::speed`, and (index, offset, the cycle's duty factor) per offset; InvalidGait for a type that is no member."""
    names = gait_enum_names("GaitType")
    if not 0 <= gt[1] < len(names):
        return [g.err("InvalidGait")]
    c = gt[4]
    out = [g.s(names[gt[1]]), T.tok(c[1]), T.tok(c[3]), T.tok(ga_cycle_speed(T, c)), g.v(len(c[4]))]
    for k, o in enumerate(c[4]):
        out += [g.i(k), T.tok(o), T.tok(c[2])]
    return out


def so_leg(T):
    """soorat.rs's test fixture `leg()`: pelvis, femur 0.1 m out and 0.1 m down, tibia 0.45 m below it."""
    r = T.rnd
    Z, I = (0.0, 0.0, 0.0), gl.IDENTITY
    return (b"leg", [(0, b"pelvis", None, r(0.2), r(10.0), Z, I),
                     (1, b"femur", 0, r(0.45), r(4.0), (r(0.1), r(-0.1), 0.0), I),
                     (2, b"tibia", 1, r(0.4), r(3.0), (0.0, r(-0.45), 0.0), I)])


def so_bench_muscles(T):
    """benchmarks.rs's 19 flexors: bone i − 1 to bone i, 500 N, 0.1 m, attachments (0.01, 0.05, 0) and (0.01, 0.02,
    0)."""
    r = T.rnd
    out = []
    for i in range(1, 20):
        mu = mu_new(T, b"m", i - 1, i, 0, r(500.0), r(0.1))
        mu[10], mu[11] = (r(0.01), r(0.05), 0.0), (r(0.01), r(0.02), 0.0)
        out.append(mu)
    return out


def soorat_rows():
    """integration/soorat.rs (M6 part 2a), both tiers (`soorat::…` / `soorat64::…`): from_skeleton over the
    kinematics cases (the tests' skeletons, drawn ones of every mode, the bench's chains, rotated and NaN roots), every
    BodyPlan's allometric skeleton at three masses, the tests' leg, and one skeleton over another's transforms (bones
    with none); add_joints of drawn joints (every type, children with and without transforms, a type that is no
    member); from_muscles of the bench's 19 flexors, the tests' quad and drawn muscles (bones with no transform, NaN
    and ∞ offsets, a group that is no member); from_gait of the six presets and drawn gaits (a type that is no member);
    from_body_plan of every member and of values that are none. Class A: glam's scalar path (D15)."""
    m = g.Module("soorat")
    rng = Rng(0x736F6F72)  # "soor"
    mam = al_preset("mammalian")
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        r = T.rnd
        cases = fk_cases(T, P, rng)
        for plan in range(len(bp_names())):
            for mass in (0.5, 70.0, 5000.0):
                name, bones = allometric_skeleton_model(T, mass, plan, mam)
                cases.append((name, bones, [], SO_ORIGIN, gl.IDENTITY))
        lname, lbones = so_leg(T)
        cases.append((lname, lbones, [], (0.0, r(1.0), 0.0), gl.IDENTITY))
        bench = fk_chain(T, 20)
        cases.append((bench[0], bench[1], [], SO_ORIGIN, gl.IDENTITY))
        for case in cases:
            name, bones, pose, pos, rot = case
            wt = fk_model(P, bones, pose, pos, rot)
            ins = fk_in_tokens(T, case)
            m.row(f"soorat{d}::from_skeleton", "A", ins + [g.v(0)], so_segment_tokens(T, so_segments(P, bones, wt)))
            if len(bones) > 30 and name != b"bench":
                continue
            ids = [b[0] for b in bones] + [len(wt[1]), 65535, -1]
            for _ in range(2):
                joints = []
                for _ in range(rng.int(0, 5)):
                    t = rng.int(0, 5) if rng.int(0, 11) else (6, -1, 99)[rng.int(0, 2)]
                    joints.append((t, ids[rng.int(0, len(ids) - 1)]))
                jt = [g.v(len(joints))] + [x for t, c in joints for x in (g.i(t), g.i(c))]
                m.row(f"soorat{d}::add_joints", "A", ins + jt, so_joint_tokens(T, so_joints(wt, joints)))
            if name == b"bench":
                muscle_sets = [so_bench_muscles(T)]
            elif name == b"leg":
                quad = mu_new(T, b"quad", 1, 2, 1, r(5000.0), r(0.3))
                quad[10], quad[11] = (0.0, r(-0.1), r(0.05)), (0.0, r(-0.05), r(0.04))
                muscle_sets = [[quad]]
            else:
                muscle_sets = [[mu_draw(T, rng) for _ in range(rng.int(0, 4))]]
                if rng.int(0, 7) == 0 and muscle_sets[0]:
                    muscle_sets[0][-1][1] = (6, -1)[rng.int(0, 1)]
            for ms in muscle_sets:
                mt = [g.v(len(ms))] + [x for mu in ms for x in mu_tokens(T, mu)]
                m.row(f"soorat{d}::from_muscles", "A", ins + mt, so_muscle_tokens(T, so_muscles(P, wt, ms)))
        # One skeleton's segments over another's transforms: a bone dropped, or a stranger (bones with none).
        for k in range(0, len(cases) - 1, 3):
            name, bones, pose, pos, rot = cases[k]
            other = cases[k + 1][1] if k % 2 else bones[:-1]
            if len(other) > 30 or len(bones) > 30:
                continue
            wt = fk_model(P, other, pose, pos, rot)
            ins = fk_in_tokens(T, (name, other, pose, pos, rot)) + [g.v(1)] + sk_skeleton_tokens(T, name, bones)
            m.row(f"soorat{d}::from_skeleton", "A", ins, so_segment_tokens(T, so_segments(P, bones, wt)))
        gaits = [ga_preset(T, c) for c in ("human_walk", "human_run", "quadruped_walk", "quadruped_trot",
                                            "quadruped_canter", "quadruped_gallop")]
        gaits += [ga_draw(T, rng, 8) for _ in range(40)]
        gaits += [(gt[0], bad) + tuple(gt[2:]) for gt, bad in zip(gaits[:3], (10, -1, 99))]
        for gt in gaits:
            m.row(f"soorat{d}::from_gait", "A", ga_tokens(T, gt), so_gait_tokens(T, gt))
        names = bp_names()
        limbs, jcount = bp_table("limb_count"), bp_table("typical_joint_count")
        fly, swim = bp_matches("can_fly"), bp_matches("can_swim")
        for k in range(-1, len(names) + 2):
            if 0 <= k < len(names):
                out = [g.s(names[k]), g.i(limbs[k]), g.b(k in fly), g.b(k in swim), g.i(jcount[k])]
            else:
                out = [g.err("InvalidSkeleton")]
            m.row(f"soorat{d}::from_body_plan", "A", [g.i(k)], out)
    return m


# ── soorat's text (M6 part 2b): serde's derive and the derived Debug of the eight structures ──
# Values: a segment (start, end, name bytes, mass), a joint marker (position, type name bytes, dof), a skeleton
# visualization (segments, markers), a muscle marker (origin, insertion, activation, group bytes, max force), an
# overlay (markers), a track (limb index, phase offset, duty factor), a gait cycle visualization (type bytes, duration,
# stride length, speed, tracks), a body plan visualization (plan bytes, limb count, can fly, can swim, joint count).

SO_TYPES = ["BoneSegment", "JointViz", "SkeletonVisualization", "MuscleViz", "MuscleOverlay", "LimbTrack",
            "GaitCycleVisualization", "BodyPlanVisualization"]


def so_fields(ty):
    """A soorat struct's field names in declaration order, read from soorat.rs."""
    body = rs.block(rs.module_src("integration/soorat"), rf"pub struct {ty}\b[^{{]*\{{")
    return re.findall(r"pub (\w+)\s*:", body)


def so_jarr3(v, w):
    return "[" + ",".join(rs.json_float(x, w) for x in v) + "]"


def so_jstr(b):
    return json_str(rs.from_utf8_lossy(b))


def so_jbool(b):
    return "true" if b else "false"


def so_parts(ty, v, w):
    """[(field, its JSON text)] of value v of type ty, in field order, as serde's derive writes them."""
    f = rs.json_float
    if ty == "BoneSegment":
        vals = [so_jarr3(v[0], w), so_jarr3(v[1], w), so_jstr(v[2]), f(v[3], w)]
    elif ty == "JointViz":
        vals = [so_jarr3(v[0], w), so_jstr(v[1]), str(v[2])]
    elif ty == "SkeletonVisualization":
        vals = ["[" + ",".join(so_json("BoneSegment", s, w) for s in v[0]) + "]",
                "[" + ",".join(so_json("JointViz", j, w) for j in v[1]) + "]"]
    elif ty == "MuscleViz":
        vals = [so_jarr3(v[0], w), so_jarr3(v[1], w), f(v[2], w), so_jstr(v[3]), f(v[4], w)]
    elif ty == "MuscleOverlay":
        vals = ["[" + ",".join(so_json("MuscleViz", m, w) for m in v[0]) + "]"]
    elif ty == "LimbTrack":
        vals = [str(v[0]), f(v[1], w), f(v[2], w)]
    elif ty == "GaitCycleVisualization":
        vals = [so_jstr(v[0]), f(v[1], w), f(v[2], w), f(v[3], w),
                "[" + ",".join(so_json("LimbTrack", t, w) for t in v[4]) + "]"]
    else:
        vals = [so_jstr(v[0]), str(v[1]), so_jbool(v[2]), so_jbool(v[3]), str(v[4])]
    return list(zip(so_fields(ty), vals))


def so_json(ty, v, w):
    return "{" + ",".join(f'"{k}":{x}' for k, x in so_parts(ty, v, w)) + "}"


def so_rd_str(node):
    return node.encode("utf-8") if isinstance(node, str) else None


def so_rd_list(node, ty, w):
    if not isinstance(node, list):
        return None
    out = [so_read(ty, e, w) for e in node]
    return None if any(x is None for x in out) else out


def so_read(ty, v, w):
    """A value of type ty from a document's node by serde's derive (a struct as a map or a sequence; `[f32; 3]` exactly
    three numbers; a String UTF-8; u8, u16 and usize integers in range; a bool true or false), or None."""
    f = serde_struct(v, so_fields(ty))
    if f is None:
        return None
    num = lambda x: json_node_float(x, w)  # noqa: E731
    if ty == "BoneSegment":
        out = (json_node_floats(f[0], 3, w), json_node_floats(f[1], 3, w), so_rd_str(f[2]), num(f[3]))
    elif ty == "JointViz":
        out = (json_node_floats(f[0], 3, w), so_rd_str(f[1]), json_node_uint(f[2], 255))
    elif ty == "SkeletonVisualization":
        out = (so_rd_list(f[0], "BoneSegment", w), so_rd_list(f[1], "JointViz", w))
    elif ty == "MuscleViz":
        out = (json_node_floats(f[0], 3, w), json_node_floats(f[1], 3, w), num(f[2]), so_rd_str(f[3]), num(f[4]))
    elif ty == "MuscleOverlay":
        out = (so_rd_list(f[0], "MuscleViz", w),)
    elif ty == "LimbTrack":
        out = (json_node_uint(f[0], U64_MAX), num(f[1]), num(f[2]))
    elif ty == "GaitCycleVisualization":
        out = (so_rd_str(f[0]), num(f[1]), num(f[2]), num(f[3]), so_rd_list(f[4], "LimbTrack", w))
    else:
        out = (so_rd_str(f[0]), json_node_uint(f[1], 255), f[2] if isinstance(f[2], bool) else None,
               f[3] if isinstance(f[3], bool) else None, json_node_uint(f[4], 65535))
    return None if any(x is None for x in out) else out


def so_tokens(ty, T, v):
    """A value as row tokens, in field order (each `[f32; 3]` as three floats, a Vec as its count then its elements)."""
    t = T.tok
    if ty == "BoneSegment":
        return [t(x) for x in tuple(v[0]) + tuple(v[1])] + [g.sb(v[2]), t(v[3])]
    if ty == "JointViz":
        return [t(x) for x in v[0]] + [g.sb(v[1]), g.i(v[2])]
    if ty == "SkeletonVisualization":
        return ([g.v(len(v[0]))] + [x for s in v[0] for x in so_tokens("BoneSegment", T, s)] + [g.v(len(v[1]))]
                + [x for j in v[1] for x in so_tokens("JointViz", T, j)])
    if ty == "MuscleViz":
        return [t(x) for x in tuple(v[0]) + tuple(v[1])] + [t(v[2]), g.sb(v[3]), t(v[4])]
    if ty == "MuscleOverlay":
        return [g.v(len(v[0]))] + [x for m in v[0] for x in so_tokens("MuscleViz", T, m)]
    if ty == "LimbTrack":
        return [g.i(ga_signed(v[0])), t(v[1]), t(v[2])]
    if ty == "GaitCycleVisualization":
        return ([g.sb(v[0]), t(v[1]), t(v[2]), t(v[3]), g.v(len(v[4]))]
                + [x for k in v[4] for x in so_tokens("LimbTrack", T, k)])
    return [g.sb(v[0]), g.i(v[1]), g.b(v[2]), g.b(v[3]), g.i(v[4])]


def so_value(ty, v, w):
    """The derived Debug's model of a value (rustsrc.debug_render): `[f32; 3]` a list, a String quoted, the integers
    and bools plain, the struct's own name in both tiers."""
    kind = "f32" if w == 32 else "f64"
    arr = lambda x: ("list", [(kind, c) for c in x])  # noqa: E731
    s = lambda b: ("str", rs.from_utf8_lossy(b))  # noqa: E731
    if ty == "BoneSegment":
        vals = [arr(v[0]), arr(v[1]), s(v[2]), (kind, v[3])]
    elif ty == "JointViz":
        vals = [arr(v[0]), s(v[1]), ("int", v[2])]
    elif ty == "SkeletonVisualization":
        vals = [("list", [so_value("BoneSegment", x, w) for x in v[0]]),
                ("list", [so_value("JointViz", x, w) for x in v[1]])]
    elif ty == "MuscleViz":
        vals = [arr(v[0]), arr(v[1]), (kind, v[2]), s(v[3]), (kind, v[4])]
    elif ty == "MuscleOverlay":
        vals = [("list", [so_value("MuscleViz", x, w) for x in v[0]])]
    elif ty == "LimbTrack":
        vals = [("int", v[0]), (kind, v[1]), (kind, v[2])]
    elif ty == "GaitCycleVisualization":
        vals = [s(v[0]), (kind, v[1]), (kind, v[2]), (kind, v[3]), ("list", [so_value("LimbTrack", x, w) for x in v[4]])]
    else:
        vals = [s(v[0]), ("int", v[1]), ("bool", v[2]), ("bool", v[3]), ("int", v[4])]
    return ("struct", ty, list(zip(so_fields(ty), vals)))


SO_NAMES = [b"femur", b"", "é中".encode(), b'a "b" \\ c', b"tab\tnl\n\x01", b"\xff\xfe", "😀".encode(), b"Hinge"]


def so_draws(T, P, rng):
    """{type: [values]}: the builders' outputs on the tests' leg and the bench's skeleton, the gait presets and every
    body plan, and drawn values with ±0, NaN, ±∞, subnormals and the largest finite, every kind of name (escapes,
    controls, bytes that are not UTF-8, astral characters), integers at their edges."""
    r = T.rnd
    pool = [0.0, -0.0, 1.0, -1.5, NAN, INF, -INF, T.sub, T.max, r(0.1), r(1e-30), r(70.0)]

    def fl():
        return pool[rng.int(0, len(pool) - 1)] if rng.int(0, 2) == 0 else r(rng.uniform(-5.0, 5.0))

    def v3():
        return (fl(), fl(), fl())

    def nm():
        return SO_NAMES[rng.int(0, len(SO_NAMES) - 1)]
    lname, lbones = so_leg(T)
    lwt = fk_model(P, lbones, [], (0.0, r(1.0), 0.0), gl.IDENTITY)
    bname, bbones = fk_chain(T, 20)
    bwt = fk_model(P, bbones, [], (0.0, 0.0, 0.0), gl.IDENTITY)
    lsegs, bsegs = so_segments(P, lbones, lwt), so_segments(P, bbones, bwt)
    ljs = so_joints(lwt, [(1, 2), (0, 99), (4, 0)])
    quad = mu_new(T, b"quad", 1, 2, 1, r(5000.0), r(0.3))
    quad[10], quad[11] = (0.0, r(-0.1), r(0.05)), (0.0, r(-0.05), r(0.04))
    segs = lsegs + [(v3(), v3(), nm(), fl()) for _ in range(10)]
    jvs = ljs + [(v3(), nm(), (0, 1, 2, 3, 255)[rng.int(0, 4)]) for _ in range(8)]
    mvs = so_muscles(P, lwt, [quad]) + so_muscles(P, bwt, so_bench_muscles(T))[:3]
    mvs += [(v3(), v3(), fl(), nm(), fl()) for _ in range(8)]
    lts = [(k, fl(), fl()) for k in range(4)] + [(U64_MAX, 0.5, 0.25), (1 << 63, -0.0, NAN), (7, INF, T.sub)]
    skvs = [(lsegs, ljs), (bsegs[:6], []), ([], []), ([], jvs[3:5])]
    skvs += [([segs[rng.int(0, len(segs) - 1)] for _ in range(rng.int(0, 3))],
              [jvs[rng.int(0, len(jvs) - 1)] for _ in range(rng.int(0, 2))]) for _ in range(6)]
    mos = [(mvs[:1],), (mvs[1:4],), ([],)] + [([mvs[rng.int(0, len(mvs) - 1)] for _ in range(rng.int(0, 3))],)
                                              for _ in range(5)]
    gaits = [ga_preset(T, c) for c in ("human_walk", "quadruped_trot", "quadruped_gallop")]
    gaits += [ga_draw(T, rng, 4) for _ in range(5)]
    gnames = gait_enum_names("GaitType")
    gcvs = [(gnames[gt[1]].encode(), gt[4][1], gt[4][3], ga_cycle_speed(T, gt[4]),
             [(k, o, gt[4][2]) for k, o in enumerate(gt[4][4])]) for gt in gaits]
    gcvs += [(nm(), fl(), fl(), fl(), lts[rng.int(0, 3):rng.int(4, 7)]) for _ in range(4)] + [(b"", 0.0, 0.0, 0.0, [])]
    names, limbs, jcount = bp_names(), bp_table("limb_count"), bp_table("typical_joint_count")
    fly, swim = bp_matches("can_fly"), bp_matches("can_swim")
    bpvs = [(n.encode(), limbs[k], k in fly, k in swim, jcount[k]) for k, n in enumerate(names)]
    bpvs += [(nm(), (0, 255, 6)[k % 3], k % 2 == 0, k % 3 == 0, (0, 65535, 300)[k % 3]) for k in range(4)]
    return {"BoneSegment": segs, "JointViz": jvs, "SkeletonVisualization": skvs, "MuscleViz": mvs,
            "MuscleOverlay": mos, "LimbTrack": lts, "GaitCycleVisualization": gcvs, "BodyPlanVisualization": bpvs}


def so_docs(ty, v, w):
    """Documents to read for a written value: its text, its keys reversed, the sequence form, an unknown member, a
    field missing, a field null, the first field of the wrong kind, and the type's own refusals and edges."""
    parts = so_parts(ty, v, w)
    obj = lambda ps: "{" + ",".join(f'"{k}":{x}' for k, x in ps) + "}"  # noqa: E731
    docs = [obj(parts), obj(parts[::-1]), "[" + ",".join(x for _, x in parts) + "]",
            obj(parts[:1] + [("zz", '[1,{"a":null}]')] + parts[1:]), obj(parts[1:]),
            obj(parts[:-1] + [(parts[-1][0], "null")]), obj([(parts[0][0], "true")] + parts[1:]),
            "[" + ",".join(x for _, x in parts[:-1]) + "]"]
    alt = {
        "BoneSegment": [("start", "[1,2]"), ("end", "[1,2,3,4]"), ("start", '[1,"2",3]'), ("name", "7"),
                        ("name", '"\\u00e9\\n"'), ("mass", '"1.0"'), ("mass", "1e400"), ("start", "[0,-0,5e-324]")],
        "JointViz": [("dof", "256"), ("dof", "-1"), ("dof", "1.0"), ("dof", "255"), ("joint_type", '"\\u0041"'),
                     ("position", "[]")],
        "SkeletonVisualization": [("bones", "{}"), ("joints", '[{"position":[0,0,0],"joint_type":"Ball"}]'),
                                  ("bones", "[[[0,0,0],[0,1,0],\"x\",1.0]]"), ("joints", "[]")],
        "MuscleViz": [("activation", "null"), ("group", '"Flexor"'), ("origin", "[0,0]"), ("max_force", "500")],
        "MuscleOverlay": [("muscles", "[1]"), ("muscles", "[]"), ("muscles", "null")],
        "LimbTrack": [("limb_index", "18446744073709551615"), ("limb_index", "18446744073709551616"),
                      ("limb_index", "-1"), ("limb_index", "1.5"), ("phase_offset", "-0.0")],
        "GaitCycleVisualization": [("gait_type", "1"), ("limb_tracks", '[{"limb_index":0,"phase_offset":0.5}]'),
                                   ("limb_tracks", "[[2,0.5,0.6]]"), ("speed", "-1e-45")],
        "BodyPlanVisualization": [("limb_count", "256"), ("joint_count", "65536"), ("joint_count", "65535"),
                                  ("can_fly", "1"), ("can_swim", '"true"'), ("can_fly", "null"), ("limb_count", "0")],
    }[ty]
    for k, x in alt:
        docs.append(obj([(f, x if f == k else y) for f, y in parts]))
    return [d.encode() for d in docs] + [obj(parts)[:-1].encode() + b',"name":"\xff"}']


def soorat_json_rows(m, rng):
    """soorat's JSON (M6 part 2b), both tiers (`json::BoneSegment::…` / `json::BoneSegment64::…`, …): each of the eight
    structures written, and read on each text written and its variants (so_docs)."""
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        w = T.width
        draws = so_draws(T, P, rng)
        for ty in SO_TYPES:
            for v in draws[ty]:
                m.row(f"json::{ty}{d}::to_json", "A", so_tokens(ty, T, v), [g.s(so_json(ty, v, w))])
                for doc in so_docs(ty, v, w):
                    rr = json_read_node(doc, lambda node, width: so_read(ty, node, width), w)
                    m.row(f"json::{ty}{d}::from_json", "A", [g.sb(doc)],
                          [g.err("Deserialize")] if rr is None else so_tokens(ty, T, rr))


def soorat_debug_rows(both, rng):
    """soorat's derived Debug (M6 part 2b), both tiers (`Debug<BoneSegment>` / `Debug<BoneSegment64>`, …): each value
    so_draws gives, `{:?}` and `{:#?}`."""
    for T in TIERS:
        P = gl.Prec(T.width)
        d = "" if T.width == 32 else "64"
        draws = so_draws(T, P, rng)
        for ty in SO_TYPES:
            for v in draws[ty]:
                both(f"Debug<{ty}{d}>", so_tokens(ty, T, v), so_value(ty, v, T.width))


# ── the example (M7 part 1): rust-old/examples/basic.rs's output, from the reference models ──

def example_leg(T):
    """rust-old/examples/basic.rs's leg in one tier's reference models: the skeleton, the knee, the quadriceps' forces,
    the walk, fatigue's endurance at 50 % MVC, and two-bone IK placing the foot, with the posed body's center of mass
    and knee. Every float is the tier's: rounded as its code rounds it, the transcendentals correctly rounded at its
    precision."""
    P = gl.Prec(T.width)
    r = T.rnd
    ident = gl.IDENTITY
    bones = [(0, b"pelvis", None, r(0.2), r(10.0), (0.0, 0.0, 0.0), ident),
             (1, b"femur_l", 0, r(0.45), r(8.0), (r(-0.1), r(-0.1), 0.0), ident),
             (2, b"tibia_l", 1, r(0.4), r(5.0), (0.0, r(-0.45), 0.0), ident)]
    v = {"bones": len(bones), "mass": sk_total_mass(T, bones)}
    knee = joint_preset(T, "human_knee", 1, 2)
    kind = jt_names().index(knee[1].split("::")[-1]) if isinstance(knee[1], str) else knee[1]
    v["knee"] = f"{jt_names()[kind]}, {JT_DOF[kind]} DOF"
    quad = mu_new(T, b"quadriceps", 1, 2, mu_group_names().index("Extensor"), r(5000.0), r(0.3))
    quad[6] = mu_unit_clamp(r(0.8))
    v["force"] = mu_force_at(T, quad, r(0.3), 0.0)
    v["shortening"] = mu_force_at(T, quad, r(0.3), r(-3.0))
    walk = ga_preset(T, "human_walk")
    phases = gait_enum_names("GaitPhase")
    v["speed"] = ga_cycle_speed(T, walk[4])
    v["phase0"] = phases[ga_phase(T, walk, 0, 0.0)]
    v["phase08"] = phases[ga_phase(T, walk, 0, r(0.8))]
    v["endurance"] = fs_tte(T, fs_fresh(T), r(0.5))
    if sk_validate(bones) is not None:
        raise SystemExit("gen: example: basic.rs's skeleton does not validate")
    hip = r(1.0)
    target = (r(-0.1), r(r(hip - r(0.1)) - r(0.7)), r(0.3))
    pole = (r(-0.1), hip, r(1.0))
    root = (0.0, hip, 0.0)
    ids, joints = ik_from_skeleton(bones, 1, 2)
    pose = ik_solve_two_bone(T, P, bones, ids, joints, target, pole, root, ident)
    if pose is None:
        raise SystemExit("gen: example: basic.rs's target is out of reach")
    wt = fk_model(P, bones, pose, root, ident)
    v["com"] = world_com_model(T, P, bones, wt)
    v["knee_pos"] = wt_position(wt, 2)
    return v


def example_basic():
    """docs/examples/basic.expected: what rust-old/examples/basic.rs prints, line for line, each value from the f32
    tier's reference models (example_leg: the tier 2.0.0 ships, every float rounded as 1.2.0's f32 code rounds it, the
    transcendentals correctly rounded), each float formatted as Rust's `{:.N}` writes it. docs/examples/basic.cyr must
    print exactly this on every target."""
    v = example_leg(T32)
    return "\n".join([
        f"Skeleton: human ({v['bones']} bones, {rust_fixed(v['mass'], 1)} kg)",
        f"Knee: {v['knee']}",
        f"Quadriceps force at rest length: {rust_fixed(v['force'], 0)} N",
        f"Quadriceps force while shortening: {rust_fixed(v['shortening'], 0)} N",
        f"Walk speed: {rust_fixed(v['speed'], 2)} m/s",
        f"Limb phase at t=0.0: {v['phase0']}",
        f"Limb phase at t=0.8: {v['phase08']}",
        f"Endurance at 50% MVC: {rust_fixed(v['endurance'], 0)} s",
        "Center of mass: [" + ", ".join(rust_fixed(x, 3) for x in v["com"]) + "]",
        "Knee after IK: [" + ", ".join(rust_fixed(x, 3) for x in v["knee_pos"]) + "]"]) + "\n"


def example_dual():
    """docs/examples/dual.expected: docs/examples/dual.cyr's two blocks (M8), basic.rs's leg (example_leg) in the f32
    tier and then in the f64 tier, each float as Rust's `{:?}` writes it at its tier's width (rustsrc.debug_float: the
    shortest text that reads back to the same float). dual.cyr takes both tiers from the [lib.dual] bundle in one
    program and must print exactly this on every target."""
    out = []
    for T, head in ((T32, "f32 tier (shar_*):"), (T64, "f64 tier (shar64_*):")):
        v = example_leg(T)

        def d(x, width=T.width):
            return rs.debug_float(x, width)

        out += [head,
                f"  Skeleton: {v['bones']} bones, {d(v['mass'])} kg",
                f"  Quadriceps force at rest length: {d(v['force'])} N",
                f"  Quadriceps force while shortening: {d(v['shortening'])} N",
                f"  Walk speed: {d(v['speed'])} m/s",
                f"  Limb phase at t=0.8: {v['phase08']}",
                f"  Endurance at 50% MVC: {d(v['endurance'])} s",
                "  Center of mass: [" + ", ".join(d(x) for x in v["com"]) + "]",
                "  Knee after IK: [" + ", ".join(d(x) for x in v["knee_pos"]) + "]"]
    return "\n".join(out) + "\n"

MODULES = [("constants", constants), ("math", math_rows), ("error", error_rows), ("logging", logging_rows),
           ("json", json_rows), ("debug", debug_rows), ("vecmath", vecmath_rows), ("skeleton", skeleton_rows),
           ("joint", joint_rows), ("pose", pose_rows), ("preset", preset_rows), ("allometry", allometry_rows),
           ("morphology", morphology_rows), ("kinematics", kinematics_rows), ("body", body_rows), ("ik", ik_rows),
           ("muscle", muscle_rows), ("fatigue", fatigue_rows), ("bioenergetics", bioenergetics_rows),
           ("gait", gait_rows), ("biomechanics", biomechanics_rows),
           ("bridge", bridge_rows), ("soorat", soorat_rows)]


def outputs():
    """{relative path: text} of every generated file."""
    bad = rs.double_rounding_literals()
    if bad:
        raise SystemExit(f"gen: D9: literals that double-round through binary64 need bit patterns: {bad}")
    out = {}
    for name, build in MODULES:
        mod = build()
        out[f"tests/golden/{name}.tsv"] = mod.render(MPFR, REGENERATE)
    out["src/constants.cyr"] = constants_data()
    for module in MODULE_DATA:
        out[f"src/{module}_data.cyr"] = module_data(module)
    out["tests/parity_const.cyr"] = parity_const()
    out["docs/examples/basic.expected"] = example_basic()
    out["docs/examples/dual.expected"] = example_dual()
    out["tests/golden/modules.txt"] = (
        "# sharira golden corpus: one module per line; tests/parity.tcyr replays each\n"
        + "".join(f"{name}\n" for name, _ in MODULES))
    return out


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def read_digests():
    if not DIGESTS.exists():
        return {}
    d = {}
    for line in DIGESTS.read_text().splitlines():
        if line and not line.startswith("#"):
            h, path = line.split(None, 1)
            d[path] = h
    return d


def write_digests(files):
    lines = ["# sha256 of each generated golden file (D2: the corpus is not committed; gen.py --check requires these).",
             f"# MPFR {MPFR}; regenerate after a reviewed change: python3 -I -B scripts/oracle/gen.py --digests ."]
    lines += [f"{digest(text)}  {path}" for path, text in sorted(files.items()) if path.startswith("tests/golden/")]
    DIGESTS.write_text("\n".join(lines) + "\n")


def main(argv):
    if len(argv) < 2 or argv[1] not in ("--write", "--check", "--digests"):
        print(__doc__)
        return 2
    mpfr_ref.self_checks()
    ry.self_check()
    # rasayan's energy model (bioenergetics' rows): the pinned rasayan text, checked when ../rasayan is checked out.
    print(f"gen: rasayan's energy model {ry.spec_status(ROOT)}")
    files = outputs()
    if argv[1] == "--write":
        for path, text in files.items():
            p = ROOT / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        print(f"gen: wrote {len(files)} files")
        return 0
    if argv[1] == "--digests":
        write_digests(files)
        print(f"gen: wrote {DIGESTS.relative_to(ROOT)}")
        return 0
    want = read_digests()
    bad = 0
    for path, text in sorted(files.items()):
        if path.startswith("tests/golden/"):
            if want.get(path) != digest(text):
                print(f"gen --check: {path}: digest differs from scripts/oracle/digests.txt")
                bad += 1
        elif not (ROOT / path).exists() or (ROOT / path).read_text() != text:
            print(f"gen --check: {path} is not current")
            bad += 1
    stale = set(want) - set(files)
    for path in sorted(stale):
        print(f"gen --check: digests.txt lists {path}, which gen.py no longer writes")
        bad += 1
    rows = sum(t.count("\n") - 5 for p, t in files.items() if p.endswith(".tsv"))
    print(f"gen --check: {len(files)} files, {rows} golden rows, {bad} differences")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
