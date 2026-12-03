"""glam 0.29.3's scalar path, transcribed: the reference order for sharira's 3D math (port plan D15, ADR 006).

    python3 -I -B scripts/oracle/glam.py        # the self-checks, at both precisions

sharira 1.2.0 computes every vector, quaternion and matrix through glam 0.29.3 (via hisab 1.4). glam has scalar, SSE2,
NEON and wasm32 paths that order their arithmetic differently; the port's spec is the portable **scalar path**
(D15): `src/f32/vec3.rs`, `src/f32/vec2.rs`, `src/f32/scalar/{vec4,quat,mat4}.rs`, `src/f32/mat3.rs`, `src/euler.rs`
and `src/f32/math.rs` for the f32 tier; the f64 tier's `DVec3` / `DQuat` / `DMat3` / `DMat4` come from the same
templates in `src/f64/`, with one difference that matters here: `math::acos_approx` is a polynomial for f32 and the
real `acos(clamp(x, -1, 1))` for f64 (`src/f64/math.rs:116`), so `DQuat::slerp` takes the true arc cosine.

Each function below transcribes one glam function, cited by file and line in glam-0.29.3 (the cargo registry copy,
read as text), with every operation rounded in the source's order at the precision `P` carries: `P.r` rounds a binary64
value to binary32 (the f32 tier) or leaves it (the f64 tier). A binary32 `+ − × ÷ √` computed in binary64 and rounded
once is the binary32 result exactly (53 ≥ 2·24 + 2). The transcendentals glam calls go through `P`'s hooks: the
reference (`Prec(32)` / `Prec(64)`) uses MPFR's correctly rounded functions (ADR 003); `libm_model.py` passes glibc's
to model Rust 1.2.0's own bits (class F). glam's SSE2 path, which 1.2.0 runs on x86_64, is glam_sse2.py (class F's
model of the operation order; M1b part 3b).

Vectors are tuples: Vec2 (x, y), Vec3 (x, y, z), Vec4 (x, y, z, w), Quat (x, y, z, w), Mat3 and Mat4 as tuples of
columns (`x_axis`, `y_axis`, …). Python's `-x` is IEEE negation (the sign bit flips, −0 included), as Rust's `Neg`.
Nothing here runs Rust (ADR 001). Stdlib plus mpfr_ref.py.
"""
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
_here = Path(__file__).resolve().parent


sys.path.insert(0, str(_here))
import mpfr_ref  # noqa: E402
import rustsrc  # noqa: E402

NAN = math.nan
INF = math.inf


def _div(x, y):
    """IEEE binary64 x / y: Python raises on a zero divisor, where IEEE gives ±inf (or NaN for 0/0 and NaN/0)."""
    if y == 0:
        if x != x or x == 0:
            return NAN
        return math.copysign(INF, x) * math.copysign(1.0, y)
    return x / y


def _sqrt64(x):
    """IEEE sqrt in binary64 (Python's math.sqrt is correctly rounded), with NaN for x < 0 and the specials."""
    if x != x or x < 0:
        return NAN
    if x == INF:
        return INF
    return math.sqrt(x) if x != 0 else x


class Prec:
    """One precision's rounding, constants and transcendental hooks (glam's `math` module)."""

    def __init__(self, width, sin=None, cos=None, atan2=None, acos=None):
        self.width = width
        if width == 32:
            self.r = mpfr_ref.f32
            self.eps = 2.0 ** -23                       # f32::EPSILON
            self.pi = mpfr_ref.from_bits32(0x40490FDB)  # core::f32::consts::PI
            self.sin = sin or mpfr_ref.sinf
            self.cos = cos or mpfr_ref.cosf
            self.atan2 = atan2 or mpfr_ref.atan2f
            self.acos = acos or mpfr_ref.acosf
            # acos_approx's literals (f32/math.rs:17-24), the nearest binary32 of each decimal text, as rustc rounds
            # them (never through binary64 first: rustsrc.decimal_to, MPFR's mpfr_set_str at 24 bits).
            self.acos_c = [rustsrc.decimal_to(t, 32) for t in (
                "-0.0012624911", "0.00667009", "0.017088126", "0.03089188", "0.050174303", "0.08897899",
                "0.2145988", "1.5707963")]
        else:
            self.r = lambda x: x
            self.eps = 2.0 ** -52                       # f64::EPSILON
            self.pi = math.pi
            self.sin = sin or mpfr_ref.sin
            self.cos = cos or mpfr_ref.cos
            self.atan2 = atan2 or mpfr_ref.atan2
            self.acos = acos or mpfr_ref.acos

    # glam's `math::sqrt` (f32/math.rs:177, f32::sqrt; f64 likewise): IEEE.
    def sqrt(self, x):
        return self.r(_sqrt64(x))

    # glam's `math::sin_cos` (f32/math.rs:167, f32::sin_cos = (sin, cos)).
    def sin_cos(self, x):
        return self.sin(x), self.cos(x)

    def acos_approx(self, v):
        """glam's `math::acos_approx`. f32 (f32/math.rs:3-33): DirectXMath's 7-degree minimax polynomial, each step
        rounded to binary32. f64 (f64/math.rs:116): `acos(clamp(v, -1, 1))`, the true arc cosine."""
        if self.width == 64:
            c = v
            if c < -1.0:
                c = -1.0
            if c > 1.0:
                c = 1.0
            return self.acos(c)
        r = self.r
        nonnegative = v >= 0.0
        x = abs(v)
        omx = r(1.0 - x)
        if omx < 0.0:
            omx = 0.0
        root = self.sqrt(omx)
        c = self.acos_c
        result = r(c[0] * x)
        result = r(result + c[1])
        result = r(result * x)
        result = r(result - c[2])
        result = r(result * x)
        result = r(result + c[3])
        result = r(result * x)
        result = r(result - c[4])
        result = r(result * x)
        result = r(result + c[5])
        result = r(result * x)
        result = r(result - c[6])
        result = r(result * x)
        result = r(result + c[7])
        result = r(result * root)
        return result if nonnegative else r(self.pi - result)


# ── Vec2 (f32/vec2.rs) ──

def vec2_add(P, a, b):
    """vec2.rs:1280 `Add`: component-wise."""
    return (P.r(a[0] + b[0]), P.r(a[1] + b[1]))


def vec2_sub(P, a, b):
    """vec2.rs:1415 `Sub`: component-wise."""
    return (P.r(a[0] - b[0]), P.r(a[1] - b[1]))


def vec2_scale(P, a, s):
    """vec2.rs:1195 `Vec2 * f32` and vec2.rs:1245 `f32 * Vec2` (s·x: IEEE multiplication commutes, so one model)."""
    return (P.r(a[0] * s), P.r(a[1] * s))


def vec2_dot(P, a, b):
    """vec2.rs `dot`: (x·x') + (y·y')."""
    r = P.r
    return r(r(a[0] * b[0]) + r(a[1] * b[1]))


def vec2_length(P, a):
    """vec2.rs `length`: sqrt(dot(self, self))."""
    return P.sqrt(vec2_dot(P, a, a))


def vec2_perp_dot(P, a, b):
    """vec2.rs `perp_dot`: (x·y') − (y·x')."""
    r = P.r
    return r(r(a[0] * b[1]) - r(a[1] * b[0]))


# ── Vec3 (f32/vec3.rs) ──

def vec3_add(P, a, b):
    return tuple(P.r(x + y) for x, y in zip(a, b))


def vec3_sub(P, a, b):
    return tuple(P.r(x - y) for x, y in zip(a, b))


def vec3_scale(P, a, s):
    """`Vec3 * f32`, component-wise."""
    return tuple(P.r(x * s) for x in a)


def vec3_neg(a):
    """vec3.rs:1806 `Neg`: each sign bit flips (−0 included)."""
    return tuple(-x for x in a)


def vec3_mul(P, a, b):
    """vec3.rs:1190 `Vec3 * Vec3`: component-wise."""
    return tuple(P.r(x * y) for x, y in zip(a, b))


def vec3_div(P, a, s):
    """vec3.rs:1102 `Vec3 / f32`: each component divided (not multiplied by 1/s)."""
    return tuple(P.r(_div(x, s)) for x in a)


def vec3_is_finite(a):
    """vec3.rs:420 `is_finite`: every component finite."""
    return all(math.isfinite(x) for x in a)


def vec3_sum(P, vs):
    """vec3.rs:1765 `Sum`: `fold(ZERO, add)`, seeded with +0 (where `f32`'s own Sum starts from −0.0)."""
    acc = (0.0, 0.0, 0.0)
    for v in vs:
        acc = vec3_add(P, acc, v)
    return acc


def vec3_dot(P, a, b):
    """vec3.rs:203 `dot`: ((x·x') + (y·y')) + (z·z')."""
    r = P.r
    return r(r(r(a[0] * b[0]) + r(a[1] * b[1])) + r(a[2] * b[2]))


def vec3_cross(P, a, b):
    """vec3.rs:217 `cross`: (y·z' − y'·z, z·x' − z'·x, x·y' − x'·y)."""
    r = P.r
    return (r(r(a[1] * b[2]) - r(b[1] * a[2])),
            r(r(a[2] * b[0]) - r(b[2] * a[0])),
            r(r(a[0] * b[1]) - r(b[0] * a[1])))


def vec3_length(P, a):
    """vec3.rs:451 `length`: sqrt(dot(self, self))."""
    return P.sqrt(vec3_dot(P, a, a))


def vec3_length_recip(P, a):
    """vec3.rs:470 `length_recip`: 1 / length (f32::recip; 1/0 is +inf, as IEEE division, where Python raises)."""
    return P.r(_div(1.0, vec3_length(P, a)))


def vec3_normalize(P, a):
    """vec3.rs:523 `normalize`: self · length_recip (not self / length)."""
    return vec3_scale(P, a, vec3_length_recip(P, a))


def vec3_try_normalize(P, a):
    """vec3.rs:538 `try_normalize`: Some(self · rcp) when rcp is finite and > 0, else None."""
    rcp = vec3_length_recip(P, a)
    if math.isfinite(rcp) and rcp > 0.0:
        return vec3_scale(P, a, rcp)
    return None


def vec3_normalize_or_zero(P, a):
    """vec3.rs:573 `normalize_or_zero` → `normalize_or(ZERO)`: the same test as try_normalize, else (0, 0, 0)."""
    n = vec3_try_normalize(P, a)
    return n if n is not None else (0.0, 0.0, 0.0)


# ── Vec4 (f32/scalar/vec4.rs) ──

def vec4_add(P, a, b):
    return tuple(P.r(x + y) for x, y in zip(a, b))


def vec4_scale(P, a, s):
    return tuple(P.r(x * s) for x in a)


def vec4_dot(P, a, b):
    """scalar/vec4.rs:222 `dot`: (((x·x') + (y·y')) + (z·z')) + (w·w')."""
    r = P.r
    return r(r(r(r(a[0] * b[0]) + r(a[1] * b[1])) + r(a[2] * b[2])) + r(a[3] * b[3]))


def vec4_length(P, a):
    return P.sqrt(vec4_dot(P, a, a))


def vec4_length_recip(P, a):
    """scalar/vec4.rs:524 `length_recip`: 1 / length."""
    return P.r(_div(1.0, vec4_length(P, a)))


def vec4_normalize(P, a):
    """scalar/vec4.rs:579 `normalize`: self · length_recip."""
    return vec4_scale(P, a, vec4_length_recip(P, a))


def vec4_is_finite(a):
    """scalar/vec4.rs:464 `is_finite`: every component finite."""
    return all(math.isfinite(x) for x in a)


def vec4_truncate(a):
    """`Vec4::truncate` / `xyz`: the first three components, exact."""
    return (a[0], a[1], a[2])


# ── Quat (f32/scalar/quat.rs; `Add`, `Mul<f32>`, `dot`, `length`, `normalize` go through Vec4) ──

IDENTITY = (0.0, 0.0, 0.0, 1.0)


def quat_from_axis_angle(P, axis, angle):
    """scalar/quat.rs:136: (s, c) = sin_cos(angle · 0.5); (axis · s, c)."""
    s, c = P.sin_cos(P.r(angle * 0.5))
    v = vec3_scale(P, axis, s)
    return (v[0], v[1], v[2], c)


def quat_from_rotation_x(P, angle):
    """scalar/quat.rs:160: (s, 0, 0, c) with (s, c) = sin_cos(angle · 0.5)."""
    s, c = P.sin_cos(P.r(angle * 0.5))
    return (s, 0.0, 0.0, c)


def quat_from_rotation_y(P, angle):
    s, c = P.sin_cos(P.r(angle * 0.5))
    return (0.0, s, 0.0, c)


def quat_from_rotation_z(P, angle):
    s, c = P.sin_cos(P.r(angle * 0.5))
    return (0.0, 0.0, s, c)


def quat_from_euler_xyz(P, x, y, z):
    """euler.rs `impl_quat_from_euler` for EulerRot::XYZ (initial axis X, parity even, not repeated, static frame:
    i, j, k = 0, 1, 2): the y angle negated (parity even), half angles, three sin_cos, the four products, then
    a[i] = cj·sc − sj·cs, a[j] = (cj·ss + sj·cc)·(−1), a[k] = cj·cs − sj·sc, a[3] = cj·cc + sj·ss."""
    r = P.r
    ti, tj, th = r(x * 0.5), r((-y) * 0.5), r(z * 0.5)
    si, ci = P.sin_cos(ti)
    sj, cj = P.sin_cos(tj)
    sh, ch = P.sin_cos(th)
    cc, cs, sc, ss = r(ci * ch), r(ci * sh), r(si * ch), r(si * sh)
    parity = -1.0
    ai = r(r(cj * sc) - r(sj * cs))
    aj = r(r(r(cj * ss) + r(sj * cc)) * parity)
    ak = r(r(cj * cs) - r(sj * sc))
    a3 = r(r(cj * cc) + r(sj * ss))
    return (ai, aj, ak, a3)


def mat3_from_quat(P, q):
    """f32/mat3.rs:204 `from_quat`: the doubled components, nine products, then the columns
    (1 − (yy + zz), xy + wz, xz − wy), (xy − wz, 1 − (xx + zz), yz + wx), (xz + wy, yz − wx, 1 − (xx + yy))."""
    r = P.r
    x, y, z, w = q
    x2, y2, z2 = r(x + x), r(y + y), r(z + z)
    xx, xy, xz = r(x * x2), r(x * y2), r(x * z2)
    yy, yz, zz = r(y * y2), r(y * z2), r(z * z2)
    wx, wy, wz = r(w * x2), r(w * y2), r(w * z2)
    return ((r(1.0 - r(yy + zz)), r(xy + wz), r(xz - wy)),
            (r(xy - wz), r(1.0 - r(xx + zz)), r(yz + wx)),
            (r(xz + wy), r(yz - wx), r(1.0 - r(xx + yy))))


def mat3_to_euler_xyz(P, m):
    """euler.rs `impl_mat3_to_euler` for XYZ (i, j, k = 0, 1, 2; not repeated): cy = sqrt(m[i][i]² + m[j][i]²);
    above 16·EPSILON, (atan2(m[k][j], m[k][k]), atan2(−m[k][i], cy), atan2(m[j][i], m[i][i])), else
    (atan2(−m[j][k], m[j][j]), atan2(−m[k][i], cy), 0); then all three negated (parity even). `m[c][r]` is column c,
    row r (`self.col(c)[r]`)."""
    r = P.r
    cy = P.sqrt(r(r(m[0][0] * m[0][0]) + r(m[1][0] * m[1][0])))
    if cy > 16.0 * P.eps:
        ex = P.atan2(m[2][1], m[2][2])
        ey = P.atan2(-m[2][0], cy)
        ez = P.atan2(m[1][0], m[0][0])
    else:
        ex = P.atan2(-m[1][2], m[1][1])
        ey = P.atan2(-m[2][0], cy)
        ez = 0.0
    return (-ex, -ey, -ez)


def quat_to_euler_xyz(P, q):
    """euler.rs `impl_quat_to_euler`: Mat3::from_quat, then the Mat3 extraction."""
    return mat3_to_euler_xyz(P, mat3_from_quat(P, q))


def quat_from_mat3(P, m):
    """scalar/quat.rs:267 `from_mat3` → `from_rotation_axes` (quat.rs:198, DirectXMath's XMQuaternionRotationMatrix):
    four branches on m22 and the diagonal sums, one sqrt and a 0.5/sqrt scale each."""
    r = P.r
    (m00, m01, m02), (m10, m11, m12), (m20, m21, m22) = m
    if m22 <= 0.0:
        dif10 = r(m11 - m00)
        omm22 = r(1.0 - m22)
        if dif10 <= 0.0:
            four_xsq = r(omm22 - dif10)
            inv4x = r(0.5 / P.sqrt(four_xsq))
            return (r(four_xsq * inv4x), r(r(m01 + m10) * inv4x), r(r(m02 + m20) * inv4x), r(r(m12 - m21) * inv4x))
        four_ysq = r(omm22 + dif10)
        inv4y = r(0.5 / P.sqrt(four_ysq))
        return (r(r(m01 + m10) * inv4y), r(four_ysq * inv4y), r(r(m12 + m21) * inv4y), r(r(m20 - m02) * inv4y))
    sum10 = r(m11 + m00)
    opm22 = r(1.0 + m22)
    if sum10 <= 0.0:
        four_zsq = r(opm22 - sum10)
        inv4z = r(0.5 / P.sqrt(four_zsq))
        return (r(r(m02 + m20) * inv4z), r(r(m12 + m21) * inv4z), r(four_zsq * inv4z), r(r(m01 - m10) * inv4z))
    four_wsq = r(opm22 + sum10)
    inv4w = r(0.5 / P.sqrt(four_wsq))
    return (r(r(m12 - m21) * inv4w), r(r(m20 - m02) * inv4w), r(r(m01 - m10) * inv4w), r(four_wsq * inv4w))


def quat_conjugate(q):
    """scalar/quat.rs:448: (−x, −y, −z, w)."""
    return (-q[0], -q[1], -q[2], q[3])


def quat_inverse(q):
    """scalar/quat.rs:468 `inverse`: the conjugate (a unit quaternion is assumed)."""
    return quat_conjugate(q)


def quat_dot(P, a, b):
    """scalar/quat.rs:477 `dot`: Vec4's."""
    return vec4_dot(P, a, b)


def quat_is_finite(q):
    """scalar/quat.rs:526 `is_finite`: Vec4's."""
    return vec4_is_finite(q)


def quat_normalize(P, q):
    """scalar/quat.rs:518 `normalize`: Vec4's."""
    return vec4_normalize(P, q)


def quat_neg(P, q):
    """`Neg for Quat` (scalar/quat.rs:883): self · −1.0."""
    return vec4_scale(P, q, -1.0)


def quat_mul_quat(P, a, b):
    """scalar/quat.rs:718 `mul_quat` (`Quat * Quat`)."""
    r = P.r
    x0, y0, z0, w0 = a
    x1, y1, z1, w1 = b
    return (r(r(r(r(w0 * x1) + r(x0 * w1)) + r(y0 * z1)) - r(z0 * y1)),
            r(r(r(r(w0 * y1) - r(x0 * z1)) + r(y0 * w1)) + r(z0 * x1)),
            r(r(r(r(w0 * z1) + r(x0 * y1)) - r(y0 * x1)) + r(z0 * w1)),
            r(r(r(r(w0 * w1) - r(x0 * x1)) - r(y0 * y1)) - r(z0 * z1)))


def quat_mul_vec3(P, q, v):
    """scalar/quat.rs:697 `mul_vec3` (`Quat * Vec3`): v·(w·w − b·b) + b·((v·b)·2) + (b × v)·(w·2), b = (x, y, z)."""
    r = P.r
    w = q[3]
    b = (q[0], q[1], q[2])
    b2 = vec3_dot(P, b, b)
    t1 = vec3_scale(P, v, r(r(w * w) - b2))
    t2 = vec3_scale(P, b, r(vec3_dot(P, v, b) * 2.0))
    t3 = vec3_scale(P, vec3_cross(P, b, v), r(w * 2.0))
    return vec3_add(P, vec3_add(P, t1, t2), t3)


def quat_slerp(P, a, end, s):
    """scalar/quat.rs:659 `slerp`: the shorter arc (end negated, as `-end` = end · −1, when dot < 0); above
    1 − EPSILON, `lerp_impl` (quat.rs:623: (a·(1 − s) + end·s).normalize()); else θ = acos_approx(dot) and
    ((a·sin(θ(1 − s))) + (end·sin(θs))) · (1 / sin θ)."""
    r = P.r
    dot = quat_dot(P, a, end)
    if dot < 0.0:
        end = quat_neg(P, end)
        dot = -dot
    if dot > r(1.0 - P.eps):
        return quat_normalize(P, vec4_add(P, vec4_scale(P, a, r(1.0 - s)), vec4_scale(P, end, s)))
    theta = P.acos_approx(dot)
    scale1 = P.sin(r(theta * r(1.0 - s)))
    scale2 = P.sin(r(theta * s))
    theta_sin = P.sin(theta)
    return vec4_scale(P, vec4_add(P, vec4_scale(P, a, scale1), vec4_scale(P, end, scale2)), r(1.0 / theta_sin))


# ── Mat4 (f32/scalar/mat4.rs), columns x_axis … w_axis ──

def mat4_from_rotation_translation(P, q, t):
    """scalar/mat4.rs:247: `quat_to_axes` (mat4.rs:193, the same products as Mat3::from_quat, with w = 0) and the
    translation column (t, 1)."""
    m = mat3_from_quat(P, q)
    return ((m[0][0], m[0][1], m[0][2], 0.0), (m[1][0], m[1][1], m[1][2], 0.0), (m[2][0], m[2][1], m[2][2], 0.0),
            (t[0], t[1], t[2], 1.0))


def mat4_col(m, i):
    return m[i]


def mat4_mul_vec4(P, m, v):
    """scalar/mat4.rs:1126 `mul_vec4`: ((x_axis·x + y_axis·y) + z_axis·z) + w_axis·w, per component."""
    res = vec4_scale(P, m[0], v[0])
    res = vec4_add(P, res, vec4_scale(P, m[1], v[1]))
    res = vec4_add(P, res, vec4_scale(P, m[2], v[2]))
    return vec4_add(P, res, vec4_scale(P, m[3], v[3]))


def mat4_mul_mat4(P, a, b):
    """scalar/mat4.rs:1137 `mul_mat4` (`Mat4 * Mat4`): each column of the product is a · (that column of b)."""
    return tuple(mat4_mul_vec4(P, a, b[i]) for i in range(4))


def mat4_transform_point3(P, m, p):
    """scalar/mat4.rs:1064 `transform_point3`: x_axis·x, then y_axis·y + res, z_axis·z + res, w_axis + res, the xyz.
    (Each `a + res` equals `res + a` exactly: IEEE addition commutes.)"""
    res = vec4_scale(P, m[0], p[0])
    res = vec4_add(P, vec4_scale(P, m[1], p[1]), res)
    res = vec4_add(P, vec4_scale(P, m[2], p[2]), res)
    res = vec4_add(P, m[3], res)
    return vec4_truncate(res)


def mat3_from_cols(c0, c1, c2):
    """f32/mat3.rs:86 `from_cols`: the columns as given."""
    return (c0, c1, c2)


# ── self-checks ──

def _close(a, b, tol):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def self_checks():
    for P in (Prec(32), Prec(64)):
        tol = 1e-5 if P.width == 32 else 1e-13
        r = P.r
        ax = vec3_normalize(P, (r(0.3), r(-0.4), r(0.5)))
        q = quat_from_axis_angle(P, ax, r(1.2))
        assert abs(vec4_length(P, q) - 1.0) <= 4 * P.eps, q
        # Exact zeros, and Rust's signed zeros from to_euler(IDENTITY): (−0, +0, −0) (the derivation in the docs).
        assert quat_from_rotation_x(P, 0.0) == IDENTITY
        e = quat_to_euler_xyz(P, IDENTITY)
        assert [math.copysign(1.0, v) for v in e] == [-1.0, 1.0, -1.0] and e == (0.0, 0.0, 0.0), e
        # A quarter turn about Z takes X to Y.
        v = quat_mul_vec3(P, quat_from_rotation_z(P, r(math.pi / 2)), (1.0, 0.0, 0.0))
        assert _close(v, (0.0, 1.0, 0.0), tol), v
        # Euler round trip inside (−π/2, π/2).
        for angles in ((0.3, -0.2, 1.1), (-1.0, 0.7, -0.4), (0.0, 1.2, 0.0)):
            a = tuple(r(t) for t in angles)
            back = quat_to_euler_xyz(P, quat_from_euler_xyz(P, *a))
            assert _close(back, a, 10 * tol), (a, back)
        # from_euler(x, 0, 0) is from_rotation_x(x) up to the sign of zero.
        assert _close(quat_from_euler_xyz(P, r(0.8), 0.0, 0.0), quat_from_rotation_x(P, r(0.8)), tol)
        # Mat3 round trip: from_mat3(from_quat(q)) = ±q.
        back = quat_from_mat3(P, mat3_from_quat(P, q))
        assert _close(back, q, tol) or _close(back, quat_neg(P, q), tol), (q, back)
        # The quaternion product composes rotations; q · q⁻¹ is the identity.
        p = quat_mul_quat(P, q, quat_inverse(q))
        assert _close(p, IDENTITY, tol), p
        # Mat4: transform_point3 = rotate, then translate.
        t = (r(1.5), r(-2.0), r(0.25))
        m = mat4_from_rotation_translation(P, q, t)
        pt = (r(0.7), r(0.1), r(-0.3))
        want = vec3_add(P, quat_mul_vec3(P, q, pt), t)
        assert _close(mat4_transform_point3(P, m, pt), want, 10 * tol)
        mm = mat4_mul_mat4(P, m, m)
        assert _close(mat4_transform_point3(P, mm, pt), mat4_transform_point3(P, m, mat4_transform_point3(P, m, pt)),
                      100 * tol)
        # slerp's ends, and its lerp branch.
        q2 = quat_from_axis_angle(P, ax, r(2.0))
        assert _close(quat_slerp(P, q, q2, 0.0), q, 10 * tol) and _close(quat_slerp(P, q, q2, 1.0), q2, 10 * tol)
        assert _close(quat_slerp(P, q, q, 0.5), q, tol)
        # acos_approx: f32's polynomial is within a few f32 ulps of acos; f64's is acos itself.
        for x in (-1.0, -0.5, 0.0, 0.3, 0.99, 1.0):
            xx = r(x)
            got, exact = P.acos_approx(xx), math.acos(xx)
            assert abs(got - exact) <= (2e-6 if P.width == 32 else 0.0), (x, got, exact)
        # try_normalize refuses the zero vector, normalize_or_zero gives zero.
        assert vec3_try_normalize(P, (0.0, 0.0, 0.0)) is None
        assert vec3_normalize_or_zero(P, (0.0, 0.0, 0.0)) == (0.0, 0.0, 0.0)


if __name__ == "__main__":
    self_checks()
    print(f"glam: self-checks pass at binary32 and binary64 (MPFR {mpfr_ref.VERSION})")
