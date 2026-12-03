<!-- Draft for cyrius: appended to docs/development/issues/2026-12-02-generics-refuse-f32-type-argument.md (jantu's draft, jantu/docs/development/issues/, to be filed first) -->

## A second consumer: sharira (2026-12-02, cyrius 6.7.18), and a function defined differently at each precision

sharira (Rust 1.2.0 → Cyrius 2.0.0, physiology; ledger L5) has the same plan as jantu: 2.0.0 ships an f32 tier with
1.2.0's types, and 2.1.0 a generated f64 tier (its ADR 005). Its `sharira/scripts/gen_f64.py` is jantu's transform,
with one extension. sharira 1.2.0 computes allometry's power laws, the bridges and the bioenergetics coupling in f64.
So the f32 tier has f64 islands, and the transform must leave them alone: an island calls the f64 tier's own names,
which no rule renames.

Still refused on 6.7.18, with this message in full:

```text
error:<source>:2:62: unknown type 'f32' as a type argument (a type argument is a struct, i8/i16/i32/i64, f64, or a
type parameter in scope)
```

**One thing for the design.** A port of glam can't be one generic body, because glam defines `slerp` differently at
each precision. f32 `Quat::slerp` uses `acos_approx`, a 7-degree polynomial (DirectXMath's `XMScalarAcos`), and f64
`DQuat::slerp` uses the true `acos` (glam `src/f64/math.rs:116`). sharira's transform keeps a table of hand-written
f64 twins for such functions (`EXCEPTIONS`, with `slerp` joining at M1b). Generics over `f32` would need the same
escape: a per-type specialization, or a `T`-dependent constant or function, so that one source can still say
"the polynomial at f32, the true function at f64".

**Ask.** As jantu's, with a way to specialize one function for one type argument.
