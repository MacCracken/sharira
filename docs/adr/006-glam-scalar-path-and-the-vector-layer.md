# 006 — glam's scalar path, and owning the vector layer

**Status**: Accepted
**Date**: 2026-12-02

## Context

Every geometric result in sharira 1.2.0 — forward kinematics, both IK solvers, joint clamping through Euler angles,
pose blending, foot placements, centers of mass, the soorat segments — is computed by **glam 0.29.3**, which sharira
reaches through hisab 1.4 (Rust).

**glam has no single operation order.** hisab builds it with default features, so:
- on x86_64, `Quat`, `Vec4` and `Mat4` are SSE2 types: `Quat * Vec3` goes through `mul_vec3a`, and `Quat * Quat`
  through shuffles and sign masks;
- on aarch64 they take the NEON path;
- elsewhere, and for `Vec3` always, the scalar path.

These paths sum in different orders, so 1.2.0's bits already differ by target. glam's f64 types (`DQuat`, `DMat4`,
`DVec3`) are scalar only.

sharira calls about 25 glam operations:
- `Vec3`: `length`, `dot`, `cross`, `normalize`, `try_normalize`, `normalize_or_zero`, arithmetic;
- `Vec2` in the hull and ZMP;
- `Quat`: `from_axis_angle`, `from_euler(XYZ)`, `to_euler(XYZ)`, `from_mat3`, `inverse`, `slerp`, `Quat * Quat`,
  `Quat * Vec3`;
- `Mat4`: `from_rotation_translation`, `col`, `truncate`, `transform_point3`, `Mat4 * Mat4`; and `Mat3::from_cols`.

It also calls one hisab routine, `geo::convex_hull_2d` (Andrew's monotone chain).

`slerp` is defined through glam's `acos_approx`, a 7-degree polynomial (DirectXMath's `XMScalarAcos`), not the true
`acos`.

**The Cyrius hisab (3.5.0) cannot stand in for glam:**
- it is **f64-only**, so it cannot carry the f32 tier (ADR 005);
- its `HVec3`, `HQuat` and `Mat4` are **heap handles** (24, 32 and 128 bytes per value). Even the `_into` forms take
  handles, and the FK and IK hot paths must allocate nothing (port plan D8);
- its quaternion constructors call the stdlib's `f64_sin` / `f64_cos`, which are within 1 ulp but **not correctly
  rounded** (ADR 003);
- its hardened algorithms (scaled lengths, exact cross products, certified inverses) are good numerics, but they
  define **different operation orders** from glam's.

**Two language facts** from probe P0 (6.7.18):
- `&p.f` is refused for a field;
- a typed pointer plus an integer steps by the pointee's size. So a pointer to a nested field (a bone's rotation)
  cannot be written directly, and a hand-built one goes wrong silently.

## Decision

1. **glam 0.29.3's portable scalar path is the spec** for every vector, quaternion and matrix operation sharira calls:
   `src/f32/vec3.rs`, `src/f32/scalar/{quat,vec4,mat4}.rs`, `src/f32/mat3.rs` and `src/euler.rs`. The f64 tier follows
   `src/f64/{dvec3,dquat,dmat3,dmat4}.rs`, which share the order, so `gen_f64.py` stays a type substitution.
2. **sharira owns `src/vecmath.cyr`**: `SharVec2`, `SharVec3`, `SharVec4`, `SharQuat`, `SharMat3` and `SharMat4` value structs.
   - Each operation is passed by pointer, writes its result through an out pointer, and reads every input before
     writing (soorat's `math.cyr` convention).
   - Each function cites the glam file and line it transcribes. `scripts/oracle/glam.py` transcribes the same lines
     for the Python model.
   - Probe P4 checks the two bit for bit over 10⁶ seeded inputs per operation on three targets, before any module
     uses them (M1b).
3. **Transcendentals inside glam** become the correctly rounded ones of ADR 003: `sin_cos` → `sincos`,
   `atan2` → `atan2`, `sqrt` → the correctly rounded `sqrt`.
4. **`slerp`**:
   - **f32 tier:** keeps glam's `acos_approx`, transcribed as the polynomial it is (class B), because it is the
     function's definition in 1.2.0.
   - **f64 tier:** glam's own f64 definition: `acos_approx` is `acos(clamp(x, −1, 1))` at f64 (glam
     `src/f64/math.rs:116`), the true arc cosine, here the correctly rounded one. So the f64 tier's `slerp` is glam's
     `DQuat::slerp`, not a divergence; it is a hand-written exception in `gen_f64.py` only because the transform
     cannot turn the f32 polynomial into it (ADR 002 row 10). *(Amended 2026-12-02, M0 part 2b: found while
     transcribing glam for `scripts/oracle/glam.py`.)* *(As built, M1b part 1: the exception is a helper pair,
     `_shar_acos_approx` / `_shar64_acos_approx` in `src/mathx.cyr`, hand-written for both tiers like every other
     helper there. `slerp` in `src/vecmath.cyr` calls `_shar_acos_approx`, which the transform renames, so the f64
     tier's `slerp` is generated like every other function and `gen_f64.py` keeps no exception table.)*
   - Probe P4 measures `acos_approx` against the correctly rounded `acosf` over every f32 in [−1, 1]. *(Measured, M1b
     part 3a: at most 3 ulp apart, 1 ulp on 91.5% of the 2,130,706,434 arguments, absolute error at most 2⁻²¹ rad;
     port-parity.md §15. The f32 tier keeps the polynomial.)*
5. **`convex_hull_2d` is transcribed** from hisab 1.4 into `src/biomechanics.cyr`, on finite points only (ADR 002
   row 11). On finite points any correct sort gives the same hull, so its unstable sort is no longer a hazard.
6. **Class F models the SSE2 order.** `scripts/oracle/libm_model.py` transcribes glam's SSE2 order for the operations
   where it differs, so ADR 005's class F report names every row where x86_64 1.2.0 differs from the reference
   because of glam's order rather than libm. *(As built, M1b part 3b: in its own module,
   `scripts/oracle/glam_sse2.py`, beside glam.py; libm_model.py keeps glibc's half. Of the operations 1.2.0 calls,
   the SSE2 path changes `Quat::dot` and `normalize`, `Quat * Quat` and `slerp` (whose sines come from glam's
   `m128_sin` polynomial); `Quat * Vec3` and the Mat4 products compute the scalar expression in every lane.
   `scripts/probes/p4_sse2.py` gives each operation's disagreement rate over P4's inputs, port-parity.md §16.)*
7. **Field addresses come only from generated helpers.** `scripts/oracle/layout.py` computes every struct's field
   offsets for both tiers and writes `src/layout_data.cyr` with `_shar_<type>_<field>_at(p)` helpers. A layout test in
   every gate checks each offset by writing through the field and reading at the offset. *(As built, M1b part 1:
   three files, so that each bundle takes each helper once: the f32 tier's structs in `src/layout_data.cyr`, their
   twins in `src/f64/layout_data.cyr` (which the f64 bundle takes in its place), and the structs of the shared files
   (`SharError`) in `src/layout_shared_data.cyr`, which both take; a layout test for each tier.)*
8. **hisab stays the intended home** (CLAUDE.md, "own the stack"). Request **L8** asks hisab for an f32, value-type,
   glam-ordered tier with correctly rounded trigonometry; sharira moves onto it when it ships, and deletes
   `vecmath.cyr`. At 2.1.0 the f64 tier may add `HVec3` / `HQuat` conversions if a consumer asks. *(2026-12-24: hisab
   3.6.0 ships it, `vecglam`, both precisions in glam's scalar order. sharira 2.2.0 keeps `vecmath.cyr`: `SharVec3` …
   `SharMat4` and their functions are its public API, and every consumer would gain a dependency. The move is for
   3.0.)*

## Consequences

- **Positive**
  - FK, IK, joint clamping and every quaternion give the same bits on every target, with one definition for both
    tiers.
  - The hot paths allocate nothing, and work on value structs embedded in the owning records.
  - The vector layer is proven in isolation (M1b) before any module depends on it.
- **Negative**
  - sharira owns about 25 vector operations it did not own in Rust, plus their Python twins and a layout generator,
    until L8 ships.
  - 2.0.0 drops `pub use hisab`; a consumer that used hisab's glam types through sharira must name its own.
  - Scalar code against glam's SSE2 costs speed in FK and body updates. This is measured, not gated; a SIMD path is
    allowed only where it is bit-identical to the scalar order.
- **Neutral**
  - The x86_64 SSE2 differences become a measured class F list rather than a failure.

## Alternatives considered

- **glam's SSE2 path as the spec.** Rejected: it is x86-only, aarch64 1.2.0 builds don't run it, and it has no f64
  twin to generate from.
- **Depend on hisab 3.5 for the vector layer.** Rejected: it has no f32, it allocates on the heap per value, and its
  sine and cosine are not correctly rounded, so class C rows could not be gated at 0 ulp.
- **Return vectors by value** (`fn shar_quat_mul(a, b): SharQuat`). Rejected: a struct-returning call stored into a
  field miscompiles at 6.7.18 (I/2026-11-09-field-store-of-struct-call-copies-a-field-argument), and the FK loop does
  exactly that. *(Cyrius 6.7.19 repaired it. The out pointers stay: a struct result goes through memory either way, and
  they are the public form.)*
- **Cyrius operator overloading** (`ShQuat_mul` behind `a * b`). Rejected: it hides the operation order and returns
  structs by value.
- **The correctly rounded `acos` in the f32 tier's `slerp` too.** Deferred to P4's measurement. It would change
  `pose_blend`'s bits for no measured need.
