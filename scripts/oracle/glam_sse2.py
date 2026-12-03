"""glam 0.29.3's SSE2 path, transcribed: what sharira 1.2.0 runs on x86_64, for class F (port plan §0.4, §3.1, §6.1).

    python3 -I -B scripts/oracle/glam_sse2.py        # the self-checks

The port follows glam's portable scalar path (D15, glam.py). sharira 1.2.0 on x86_64 builds glam with its default
features, so there `Vec4`, `Quat` and `Mat4` are `__m128` types and their methods are `src/f32/sse2/{vec4,quat,mat4}.rs`
over the helpers in `src/sse2.rs`. This module transcribes, lane by lane, every SSE2 function that 1.2.0's library
calls reach, cited by file and line in glam-0.29.3 (the cargo registry copy, read as text), so that class F (1) can say
where 1.2.0's x86_64 bits differ from the port's. Nothing here runs Rust (ADR 001), and nothing here is a reference:
the reference is glam.py's scalar path.

**The lane model.** An `__m128` is a tuple of four binary32 values (Python floats). `_mm_add_ps`, `_mm_sub_ps`,
`_mm_mul_ps`, `_mm_div_ps` and `_mm_sqrt_ps` are IEEE binary32 per lane, which is P.r of the binary64 result (exact:
53 ≥ 2·24 + 2); Rust leaves MXCSR at its default, so there is no flush-to-zero and no denormals-are-zero.
`_mm_and_ps` / `_mm_or_ps` / `_mm_xor_ps` / `_mm_andnot_ps` act on the lanes' bits, and `_mm_cmple_ps` gives all-ones
or zero (zero when either lane is NaN). `_mm_shuffle_ps(a, b, imm)` takes lanes 0 and 1 from a and 2 and 3 from b, by
imm's 2-bit fields from the low end. `m128_mul_add` is a multiply then an add: glam fuses it only with its `fast-math`
feature, which 1.2.0 does not enable.

**What differs from the scalar path** (the functions below; `REPLACES` maps glam.py's names to them):
- `Vec4::dot` sums as (x·x' + z·z') + (y·y' + w·w') (sse2.rs:52), where the scalar path sums left to right; `length`,
  `length_recip` and `normalize` take that sum, and `normalize` divides each lane by the length (vec4.rs:532) where
  the scalar path multiplies by its reciprocal. `Quat::dot` and `Quat::normalize` are Vec4's.
- `Quat * Quat` is rtm's `quat_mul` (quat.rs:727): the same 16 products, summed as two pairs of pairs.
- `Quat::slerp`'s far branch (quat.rs:660) takes its three sines from `m128_sin` (sse2.rs:193, DirectXMath's 11-degree
  polynomial with its own range reduction), not from `f32::sin`, and divides by sin θ where the scalar path multiplies
  by its reciprocal. The near branch is `lerp_impl` (quat.rs:618), the scalar text over the SSE2 `normalize`.
- `Quat * Vec3` goes through `mul_vec3a` (quat.rs:788) and `Vec3A::cross` (vec3a.rs:229); every lane computes the
  scalar path's expression in its order, so it should agree everywhere. It is transcribed so P4 measures that.
- `Quat::conjugate` / `inverse` flip three sign bits with `_mm_xor_ps` (quat.rs:448), as the scalar path's `-x` does.
- `Mat4 * Mat4` and `Mat4::transform_point3` (mat4.rs:1238, 1151) splat each component and work column-wise in the
  scalar path's order; transcribed for the same reason.

**What is the same text or the same arithmetic** (glam.py's functions serve both paths): `Vec2`, `Vec3` and `Mat3` have
no SIMD form; the `Quat` constructors (`from_axis_angle`, `from_rotation_x/y/z`, `from_euler`, `from_mat3`) compute
in scalars and build with `from_xyzw` / `from_array`; `to_euler` goes through the scalar `Mat3::from_quat`;
`Mat4::from_rotation_translation` builds its columns from scalars (mat4.rs:184); `Mat4::col`, `Vec4::truncate` and
`Vec4::new` move lanes; `Vec4` `+` and `× f32` are lane-wise; `is_finite` compares |x| < ∞ per lane, the same verdict.
`Quat::lerp` (quat.rs:635, a sign-mask bias) has its own SSE2 form, but 1.2.0 never calls it: `slerp` calls
`lerp_impl` directly.

**NaN.** x86 gives a NaN of its own sign and payload, which bit operations could carry into a number. None reaches one
here: `m128_sin` and `m128_round` return a NaN for a NaN, and `conjugate` keeps it a NaN. Class F compares NaN with NaN
as equal, as class A does. The model runs on any host. Stdlib, mpfr_ref.py, rustsrc.py and glam.py.
"""
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
_here = Path(__file__).resolve().parent
sys.path.insert(0, str(_here))
import glam as gl  # noqa: E402
import mpfr_ref  # noqa: E402
import rustsrc  # noqa: E402

_f32 = mpfr_ref.f32
_bits = mpfr_ref.f32_bits
_val = mpfr_ref.from_bits32
_ONES = 0xFFFFFFFF


def _lit(text):
    """A Rust f32 literal's value: the nearest binary32 of its decimal text (rustsrc.decimal_to, as rustc rounds)."""
    return rustsrc.decimal_to(text.replace("_", ""), 32)


# sse2.rs:21-38, the constants m128_sin and m128_round use (the f32x4 arrays are splats or coefficient lists).
_PS_SIGN = 0x80000000                                   # PS_SIGN_MASK, PS_NEGATIVE_ZERO
_PS_INV_SIGN = 0x7FFFFFFF                               # PS_INV_SIGN_MASK = !0x8000_0000
_PS_NO_FRACTION = _lit("8388608.0")                     # 2^23
_PS_PI = _val(0x40490FDB)                               # core::f32::consts::PI
_PS_HALF_PI = _val(0x3FC90FDB)                          # core::f32::consts::FRAC_PI_2
_PS_TWO_PI = _val(0x40C90FDB)                           # core::f32::consts::TAU
_PS_RECIPROCAL_TWO_PI = _lit("0.159_154_94")
_PS_SIN_COEFFICIENTS0 = tuple(_lit(t) for t in ("-0.16666667", "0.008_333_331", "-0.00019840874", "2.752_556_2e-6"))
_PS_SIN_COEFFICIENTS1 = tuple(_lit(t) for t in ("-2.388_985_9e-8", "-0.16665852", "0.008_313_95", "-0.000_185_246_7"))


# ── the lane operations ──

def _add(a, b):
    return tuple(_f32(x + y) for x, y in zip(a, b))


def _sub(a, b):
    return tuple(_f32(x - y) for x, y in zip(a, b))


def _mul(a, b):
    return tuple(_f32(x * y) for x, y in zip(a, b))


def _div(a, b):
    return tuple(_f32(gl._div(x, y)) for x, y in zip(a, b))


def _sqrt(a):
    return tuple(_f32(gl._sqrt64(x)) for x in a)


def _bitwise(a, b, op):
    return tuple(_val(op(_bits(x), _bits(y)) & _ONES) for x, y in zip(a, b))


def _and(a, b):
    return _bitwise(a, b, lambda x, y: x & y)


def _or(a, b):
    return _bitwise(a, b, lambda x, y: x | y)


def _xor(a, b):
    return _bitwise(a, b, lambda x, y: x ^ y)


def _andnot(a, b):
    """`_mm_andnot_ps(a, b)`: (not a) and b."""
    return _bitwise(a, b, lambda x, y: ~x & y)


def _cmple(a, b):
    """`_mm_cmple_ps`: all ones where a ≤ b, else zero (NaN compares false)."""
    return tuple(_val(_ONES if x <= y else 0) for x, y in zip(a, b))


def _splat(x):
    return (x, x, x, x)


def _mask(m):
    return _splat(_val(m))


def _shuffle(a, b, imm):
    """`_mm_shuffle_ps(a, b, imm)`: (a[imm₀], a[imm₁], b[imm₂], b[imm₃]), imm's 2-bit fields from the low end."""
    return (a[imm & 3], a[(imm >> 2) & 3], b[(imm >> 4) & 3], b[(imm >> 6) & 3])


def _need32(P):
    if P.width != 32:
        raise ValueError("glam's SSE2 path is f32 only: its f64 types are scalar on every target")


# ── src/sse2.rs ──

def dot3_in_x(lhs, rhs):
    """sse2.rs:42: x·x' + y·y', then + z·z' (`_mm_add_ss`, lane 0; the other lanes are unused)."""
    p = _mul(lhs, rhs)
    y2 = _shuffle(p, p, 0b00_00_00_01)
    z2 = _shuffle(p, p, 0b00_00_00_10)
    x2y2 = (_f32(p[0] + y2[0]),) + p[1:]
    return (_f32(x2y2[0] + z2[0]),) + x2y2[1:]


def dot4_in_x(lhs, rhs):
    """sse2.rs:52: (x·x' + z·z') + (y·y' + w·w') in lane 0."""
    p = _mul(lhs, rhs)
    z2_w2_0_0 = _shuffle(p, p, 0b00_00_11_10)
    x2z2_y2w2_0_0 = _add(p, z2_w2_0_0)
    y2w2_0_0_0 = _shuffle(x2z2_y2w2_0_0, x2z2_y2w2_0_0, 0b00_00_00_01)
    return _add(x2z2_y2w2_0_0, y2w2_0_0_0)


def dot3_into_m128(lhs, rhs):
    """sse2.rs:66: dot3_in_x, splat."""
    d = dot3_in_x(lhs, rhs)
    return _shuffle(d, d, 0b00_00_00_00)


def dot4_into_m128(lhs, rhs):
    """sse2.rs:77: dot4_in_x, splat."""
    d = dot4_in_x(lhs, rhs)
    return _shuffle(d, d, 0b00_00_00_00)


def m128_mul_add(a, b, c):
    """sse2.rs:128, without `fast-math`: a·b, then + c."""
    return _add(_mul(a, b), c)


def m128_neg_mul_sub(a, b, c):
    """sse2.rs:143: c − a·b."""
    return _sub(c, _mul(a, b))


def m128_round(v):
    """sse2.rs:148, DirectXMath's `XMVectorRound`: ±2^23 added and taken away (ties to even) where |v| ≤ 2^23, v
    itself elsewhere (and for NaN)."""
    sign = _and(v, _mask(_PS_SIGN))
    s_magic = _or(_splat(_PS_NO_FRACTION), sign)
    r1 = _add(v, s_magic)
    r1 = _sub(r1, s_magic)
    r2 = _and(v, _mask(_PS_INV_SIGN))
    mask = _cmple(r2, _splat(_PS_NO_FRACTION))
    r2 = _andnot(mask, v)
    r1 = _and(r1, mask)
    return _xor(r1, r2)


def m128_mod_angles(angles):
    """sse2.rs:182, `XMVectorModAngles`: angles − 2π·round(angles · (1/2π))."""
    v = _mul(angles, _splat(_PS_RECIPROCAL_TWO_PI))
    v = m128_round(v)
    return m128_neg_mul_sub(_splat(_PS_TWO_PI), v, angles)


def m128_sin(v):
    """sse2.rs:193, `XMVectorSin`: reduce to [−π, π], reflect into [−π/2, π/2], and an 11-degree odd polynomial."""
    x = m128_mod_angles(v)
    sign = _and(x, _mask(_PS_SIGN))
    c = _or(_splat(_PS_PI), sign)
    absx = _andnot(sign, x)
    rflx = _sub(c, x)
    comp = _cmple(absx, _splat(_PS_HALF_PI))
    select0 = _and(comp, x)
    select1 = _andnot(comp, rflx)
    x = _or(select0, select1)
    x2 = _mul(x, x)
    sc0, sc1 = _PS_SIN_COEFFICIENTS0, _PS_SIN_COEFFICIENTS1
    v_constants_b = _splat(sc1[0])
    result = m128_mul_add(v_constants_b, x2, _splat(sc0[3]))
    result = m128_mul_add(result, x2, _splat(sc0[2]))
    result = m128_mul_add(result, x2, _splat(sc0[1]))
    result = m128_mul_add(result, x2, _splat(sc0[0]))
    result = m128_mul_add(result, x2, _splat(1.0))
    return _mul(result, x)


# ── src/f32/sse2/vec4.rs ──

def vec4_dot(P, a, b):
    """vec4.rs:214 `dot`: dot4 (sse2.rs:72)."""
    _need32(P)
    return dot4_in_x(a, b)[0]


def vec4_length(P, a):
    """vec4.rs:452 `length`: √ of dot4_in_x."""
    _need32(P)
    return _sqrt(dot4_in_x(a, a))[0]


def vec4_length_recip(P, a):
    """vec4.rs:474 `length_recip`: 1 / √dot4."""
    _need32(P)
    return _div(_splat(1.0), _sqrt(dot4_in_x(a, a)))[0]


def vec4_normalize(P, a):
    """vec4.rs:532 `normalize`: each lane ÷ √dot4 (the scalar path multiplies by 1 / length)."""
    _need32(P)
    length = _sqrt(dot4_into_m128(a, a))
    return _div(a, length)


# ── src/f32/sse2/vec3a.rs ──

def vec3a_cross(a, b):
    """vec3a.rs:229 `cross`: (a.zxy · b − b.zxy · a).zxy, lanes 0–2 (lane 3 is unused)."""
    lhszxy = _shuffle(a, a, 0b01_01_00_10)
    rhszxy = _shuffle(b, b, 0b01_01_00_10)
    lhszxy_rhs = _mul(lhszxy, b)
    rhszxy_lhs = _mul(rhszxy, a)
    sub = _sub(lhszxy_rhs, rhszxy_lhs)
    return _shuffle(sub, sub, 0b01_01_00_10)


# ── src/f32/sse2/quat.rs (`Quat::dot`, `normalize`, `Add`, `Mul<f32>` go through Vec4) ──

def quat_conjugate(q):
    """quat.rs:448: xor with (−0, −0, −0, +0)."""
    return _xor(q, (-0.0, -0.0, -0.0, 0.0))


def quat_inverse(q):
    """quat.rs:464 `inverse`: the conjugate."""
    return quat_conjugate(q)


def quat_dot(P, a, b):
    """quat.rs:473 `dot`: Vec4's."""
    return vec4_dot(P, a, b)


def quat_normalize(P, q):
    """quat.rs:514 `normalize`: Vec4's."""
    return vec4_normalize(P, q)


def quat_mul_quat(P, a, b):
    """quat.rs:727 `mul_quat`, rtm's `quat_mul`. Lane by lane it is
    x = (w0x1 + x0w1) + (y0z1 − z0y1),  y = (w0y1 − x0z1) + (y0w1 + z0x1),
    z = (w0z1 + x0y1) + (−y0x1 + z0w1), w = (w0w1 − x0x1) + (−y0y1 − z0z1)."""
    _need32(P)
    control_wzyx = (1.0, -1.0, 1.0, -1.0)
    control_zwxy = (1.0, 1.0, -1.0, -1.0)
    control_yxwz = (-1.0, 1.0, 1.0, -1.0)
    lhs, rhs = a, b
    r_xxxx = _shuffle(lhs, lhs, 0b00_00_00_00)
    r_yyyy = _shuffle(lhs, lhs, 0b01_01_01_01)
    r_zzzz = _shuffle(lhs, lhs, 0b10_10_10_10)
    r_wwww = _shuffle(lhs, lhs, 0b11_11_11_11)
    lxrw_lyrw_lzrw_lwrw = _mul(r_wwww, rhs)
    l_wzyx = _shuffle(rhs, rhs, 0b00_01_10_11)
    lwrx_lzrx_lyrx_lxrx = _mul(r_xxxx, l_wzyx)
    l_zwxy = _shuffle(l_wzyx, l_wzyx, 0b10_11_00_01)
    lwrx_nlzrx_lyrx_nlxrx = _mul(lwrx_lzrx_lyrx_lxrx, control_wzyx)
    lzry_lwry_lxry_lyry = _mul(r_yyyy, l_zwxy)
    l_yxwz = _shuffle(l_zwxy, l_zwxy, 0b00_01_10_11)
    lzry_lwry_nlxry_nlyry = _mul(lzry_lwry_lxry_lyry, control_zwxy)
    lyrz_lxrz_lwrz_lzrz = _mul(r_zzzz, l_yxwz)
    result0 = _add(lxrw_lyrw_lzrw_lwrw, lwrx_nlzrx_lyrx_nlxrx)
    nlyrz_lxrz_lwrz_wlzrz = _mul(lyrz_lxrz_lwrz_lzrz, control_yxwz)
    result1 = _add(lzry_lwry_nlxry_nlyry, nlyrz_lxrz_lwrz_wlzrz)
    return _add(result0, result1)


def quat_mul_vec3a(P, q, v):
    """quat.rs:788 `mul_vec3a`: v·(w·w − b·b) + b·((v·b)·2), then + (b × v)·(w·2), with b the quaternion's lanes
    (dot3 and the cross read lanes 0–2 only)."""
    _need32(P)
    two = _splat(2.0)
    w = _shuffle(q, q, 0b11_11_11_11)
    b = q
    b2 = dot3_into_m128(b, b)
    return _add(_add(_mul(v, _sub(_mul(w, w), b2)), _mul(b, _mul(dot3_into_m128(v, b), two))),
                _mul(vec3a_cross(b, v), _mul(w, two)))


def quat_mul_vec3(P, q, v):
    """quat.rs:711 `mul_vec3` (`Quat * Vec3`, quat.rs:923): `mul_vec3a` of the Vec3A (x, y, z, z) (`From<Vec3>`,
    vec3a.rs:1866, is `Vec3A::new`, vec3a.rs:89; lane 3 is unused), its xyz."""
    r = quat_mul_vec3a(P, q, (v[0], v[1], v[2], v[2]))
    return (r[0], r[1], r[2])


def quat_neg(P, q):
    """quat.rs:931 `Neg`: self · −1.0 (`Mul<f32>`, quat.rs:867: Vec4's, a lane-wise product)."""
    return _mul(q, _splat(-1.0))


def _lerp_impl(P, a, end, s):
    """quat.rs:618 `lerp_impl`: (a·(1 − s) + end·s).normalize(), the products and sum lane-wise, Vec4's SSE2
    normalize."""
    return quat_normalize(P, _add(_mul(a, _splat(_f32(1.0 - s))), _mul(end, _splat(s))))


def quat_slerp(P, a, end, s):
    """quat.rs:660 `slerp`: the shorter arc (end · −1 when the dot4 is negative); above 1 − EPSILON, `lerp_impl`; else
    θ = acos_approx(dot) (math.rs, shared with the scalar path), the lanes θ·(1 − s, s, 1, 0) through m128_sin, and
    (a·sin θ(1 − s) + end·sin θs) ÷ sin θ, lane-wise."""
    _need32(P)
    dot = quat_dot(P, a, end)
    if dot < 0.0:
        end = quat_neg(P, end)
        dot = -dot
    if dot > _f32(1.0 - P.eps):
        return _lerp_impl(P, a, end, s)
    theta = P.acos_approx(dot)
    x = _f32(1.0 - s)
    y = s
    z = 1.0
    tmp = _mul(_splat(theta), (x, y, z, 0.0))   # _mm_set_ps(0.0, z, y, x): lanes x, y, z, 0
    tmp = m128_sin(tmp)
    scale1 = _shuffle(tmp, tmp, 0b00_00_00_00)
    scale2 = _shuffle(tmp, tmp, 0b01_01_01_01)
    theta_sin = _shuffle(tmp, tmp, 0b10_10_10_10)
    return _div(_add(_mul(a, scale1), _mul(end, scale2)), theta_sin)


def slerp_branch(P, a, end, dot_fn):
    """Which branch `slerp` takes with the given dot: 'lerp' or 'sin' (for the per-branch counts)."""
    dot = dot_fn(P, a, end)
    if dot < 0.0:
        dot = -dot
    return "lerp" if dot > _f32(1.0 - P.eps) else "sin"


# ── src/f32/sse2/mat4.rs (columns x_axis … w_axis, each a Vec4) ──

def mat4_mul_vec4(P, m, v):
    """mat4.rs:1227 `mul_vec4`: x_axis·xxxx, + y_axis·yyyy, + z_axis·zzzz, + w_axis·wwww, lane-wise."""
    _need32(P)
    res = _mul(m[0], _splat(v[0]))
    res = _add(res, _mul(m[1], _splat(v[1])))
    res = _add(res, _mul(m[2], _splat(v[2])))
    return _add(res, _mul(m[3], _splat(v[3])))


def mat4_mul_mat4(P, a, b):
    """mat4.rs:1238 `mul_mat4`: each column of the product is a · (that column of b)."""
    return tuple(mat4_mul_vec4(P, a, b[i]) for i in range(4))


def mat4_transform_point3(P, m, p):
    """mat4.rs:1151 `transform_point3`: x_axis·x, then y_axis·y + res, z_axis·z + res, w_axis + res (`Vec4 * f32` is
    a splat product, vec4.rs:1167), the xyz."""
    _need32(P)
    res = _mul(m[0], _splat(p[0]))
    res = _add(_mul(m[1], _splat(p[1])), res)
    res = _add(_mul(m[2], _splat(p[2])), res)
    res = _add(m[3], res)
    return (res[0], res[1], res[2])


# glam.py's functions this module replaces in 1.2.0's x86_64 model; every other glam.py function is that path's too.
REPLACES = {
    "vec4_dot": vec4_dot, "vec4_length": vec4_length, "vec4_length_recip": vec4_length_recip,
    "vec4_normalize": vec4_normalize, "quat_conjugate": quat_conjugate, "quat_inverse": quat_inverse,
    "quat_dot": quat_dot, "quat_normalize": quat_normalize, "quat_neg": quat_neg, "quat_mul_quat": quat_mul_quat,
    "quat_mul_vec3": quat_mul_vec3, "quat_slerp": quat_slerp, "mat4_mul_vec4": mat4_mul_vec4,
    "mat4_mul_mat4": mat4_mul_mat4, "mat4_transform_point3": mat4_transform_point3,
}


# ── self-checks ──

def _ulps(x, y):
    def o(b):
        return -(b & 0x7FFFFFFF) if b & 0x80000000 else b
    return abs(o(_bits(x)) - o(_bits(y)))


def _rng(seed):
    s = seed

    def draw():
        nonlocal s
        s ^= s >> 12
        s ^= (s << 25) & ((1 << 64) - 1)
        s ^= s >> 27
        return (s * 0x2545F4914F6CDD1D) & ((1 << 64) - 1)
    return lambda: _f32((draw() >> 11) * 2.0 ** -53 * 4.0 - 2.0)


def self_checks():
    P = gl.Prec(32)
    r = P.r
    # glam's own test of m128_sin (sse2.rs:238-259): a from −π to π in steps of π/8192, accumulated in f32, against
    # `a.sin()` (here MPFR's correctly rounded sinf), `abs_diff_eq` at 1e-6.
    tol = _lit("1e-6")
    step = r(_PS_PI / 8192.0)
    a, n = -_PS_PI, 0
    while a <= _PS_PI:
        got = m128_sin(_splat(a))
        want = mpfr_ref.sinf(a)
        assert all(r(abs(r(g - want))) <= tol for g in got), (a, got, want)
        a = r(a + step)
        n += 1
    assert n >= 16385, n                 # every step from −π to π (f32 accumulation takes 16,386)
    # m128_round: ties to even below 2^23, v itself above it and for the specials; −0 becomes +0 (−0 + −2^23 − −2^23).
    for v, want in ((0.5, 0.0), (1.5, 2.0), (2.5, 2.0), (-2.5, -2.0), (-0.3, 0.0), (8388609.0, 8388609.0),
                    (1e30, r(1e30)), (math.inf, math.inf), (-math.inf, -math.inf)):
        got = m128_round(_splat(r(v)))[0]
        assert got == want and math.copysign(1.0, got) == math.copysign(1.0, want), (v, got)
    assert _bits(m128_round(_splat(-0.0))[0]) == 0
    assert math.isnan(m128_round(_splat(math.nan))[0]) and math.isnan(m128_sin(_splat(math.nan))[0])
    # dot4's pairs: (1, 1, −1, 1)·(1, 2⁻²⁴, 1, 2⁻²⁴). Left to right, 1 + 2⁻²⁴ ties to 1, so 2⁻²⁴; SSE2 adds (1 − 1) and
    # (2⁻²⁴ + 2⁻²⁴): 2⁻²³.
    u, v = (1.0, 1.0, -1.0, 1.0), (1.0, 2.0 ** -24, 1.0, 2.0 ** -24)
    assert gl.vec4_dot(P, u, v) == 2.0 ** -24 and vec4_dot(P, u, v) == 2.0 ** -23
    # mul_quat's lanes are the closed forms in its docstring, and they group differently from the scalar path's: lane
    # x of (0, 1, 1, 1)·(1, −2⁻²⁴, 2⁻²⁴, 0) is ((1 + 0) + 2⁻²⁴) + 2⁻²⁴ = 1 left to right, 1 + (2⁻²⁴ + 2⁻²⁴) here.
    qa, qb = (0.0, 1.0, 1.0, 1.0), (1.0, -2.0 ** -24, 2.0 ** -24, 0.0)
    assert gl.quat_mul_quat(P, qa, qb)[0] == 1.0 and quat_mul_quat(P, qa, qb)[0] == r(1.0 + 2.0 ** -23)
    rnd = _rng(0x5EED_55E2)
    for _ in range(2000):
        x0, y0, z0, w0, x1, y1, z1, w1 = (rnd() for _ in range(8))
        want = (r(r(r(w0 * x1) + r(x0 * w1)) + r(r(y0 * z1) - r(z0 * y1))),
                r(r(r(w0 * y1) - r(x0 * z1)) + r(r(y0 * w1) + r(z0 * x1))),
                r(r(r(w0 * z1) + r(x0 * y1)) + r(-r(y0 * x1) + r(z0 * w1))),
                r(r(r(w0 * w1) - r(x0 * x1)) + r(-r(y0 * y1) - r(z0 * z1))))
        assert quat_mul_quat(P, (x0, y0, z0, w0), (x1, y1, z1, w1)) == want
    # Quat * Vec3, Mat4 * Mat4 and transform_point3 compute the scalar path's expressions lane by lane: equal bits.
    for _ in range(2000):
        q = gl.quat_normalize(P, tuple(rnd() for _ in range(4)))
        p = tuple(rnd() for _ in range(3))
        assert quat_mul_vec3(P, q, p) == gl.quat_mul_vec3(P, q, p), (q, p)
        m1 = gl.mat4_from_rotation_translation(P, q, p)
        m2 = tuple(tuple(rnd() for _ in range(4)) for _ in range(4))
        assert mat4_mul_mat4(P, m1, m2) == gl.mat4_mul_mat4(P, m1, m2)
        assert mat4_transform_point3(P, m2, p) == gl.mat4_transform_point3(P, m2, p)
        assert quat_inverse(q) == gl.quat_inverse(q)
    # normalize divides: some small integer vectors already differ from the scalar path's product, by one ulp at most.
    diff = 0
    for i in range(1, 12):
        for j in range(0, 12):
            w4 = (float(i), float(j), 1.0, 2.0)
            s2, sc = vec4_normalize(P, w4), gl.vec4_normalize(P, w4)
            assert all(_ulps(x, y) <= 1 for x, y in zip(s2, sc)), (w4, s2, sc)
            diff += s2 != sc
    assert diff > 0
    # slerp: its ends and its middle, within m128_sin's error of the scalar path's.
    ax = gl.vec3_normalize(P, (r(0.3), r(-0.4), r(0.5)))
    q1, q2 = gl.quat_from_axis_angle(P, ax, r(0.4)), gl.quat_from_axis_angle(P, ax, r(2.0))
    for s in (0.0, 0.25, 0.5, 1.0):
        got, want = quat_slerp(P, q1, q2, s), gl.quat_slerp(P, q1, q2, s)
        assert all(abs(g - w) <= 4e-6 for g, w in zip(got, want)), (s, got, want)
    assert all(_ulps(g, w) <= 1 for g, w in zip(quat_slerp(P, q1, q1, 0.5), gl.quat_slerp(P, q1, q1, 0.5)))
    assert slerp_branch(P, q1, q1, quat_dot) == "lerp" and slerp_branch(P, q1, q2, quat_dot) == "sin"
    for name in REPLACES:
        assert hasattr(gl, name), name
    try:
        vec4_dot(gl.Prec(64), u, v)
    except ValueError:
        pass
    else:
        raise AssertionError("the f64 tier has no SSE2 path")


if __name__ == "__main__":
    self_checks()
    print(f"glam_sse2: self-checks pass (glam 0.29.3's SSE2 path at binary32, MPFR {mpfr_ref.VERSION})")
