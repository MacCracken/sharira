<!-- Draft for cyrius: appended to docs/development/proposals/2026-12-02-inline-fixed-array-struct-fields.md -->

## Another user: sharira (2026-12-02, cyrius 6.7.18): glam's matrices and the soorat bridge

sharira (Rust 1.2.0 → Cyrius 2.0.0, physiology; ledger L9) has two array shapes:
- **glam's matrices.** `Mat4` is 16 f32, column-major; `Mat3` is 9. sharira's vector layer (`src/vecmath.cyr`, M1b)
  declares `SharMat4` as four `SharVec4` columns, as soorat's `SrM4` does. Most of FK's time is the `Mat4` product
  (111 ns of a bone's ~170, probe P9), written out as 64 named-field multiplications;
- **the soorat bridge.** Five `[f32; 3]` fields in its visualization records (`BoneSegment.start` / `.end`,
  `JointViz.position`, `MuscleViz.origin` / `.insertion`), each three named fields in the port. serde writes each as a
  3-element JSON array, and `Mat4` as a flat 16-element one, so the JSON writers flatten the named fields again (port
  plan D6).

Both stand-ins sit in the proposal's table, but sharira adds two observations:
- **The nested-struct stand-in still hits the open field-store bug, with f32 fields.** sharira's probe P0
  (`sharira/scripts/probes/p0_lang.cyr`) stores `l.u = p0_half(l.v)` for a 12-byte struct of three f32: `l.u.x` comes
  back 4.0, the argument, instead of 2.0. That is a third size after impetus's 24 bytes and mastishk's 16
  (`issues/2026-11-09-field-store-of-struct-call-copies-a-field-argument.md`).
- **Rule 7 gives an array field an address, and a nested struct field needs one too.** `&s.f` for an array field is
  "the one exception to D3 (b)". sharira's bones hold their rotation as a nested `SharQuat`, and reach it only through
  generated `: *T` helpers, because the refusal's `&x + offset` is wrong for a `*T`
  (`issues/2026-12-02-field-offset-advice-is-wrong-for-a-typed-pointer.md`, sharira's draft). An exception for a
  nested struct field, decided alongside rule 7, would cover both.

**Ask.** The proposal's stage 1 at element type f32 (4-byte stride, packed), which sharira would use as `f32[16]` and
`f32[3]`. It needs neither `T[N][M]` nor `s.f[i].x`.
