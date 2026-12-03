<!-- Draft for cyrius: appended to docs/development/issues/2026-11-11-inline-refuses-small-numeric-helpers.md (after jantu's section, which is drafted and not yet filed) -->

## Also measured: sharira (2026-12-02, cyrius 6.7.18): no out-pointer vector helper can inline

sharira (Rust 1.2.0 → Cyrius 2.0.0, physiology; probe P9, `sharira/scripts/probes/p9_cost.bcyr`) writes glam's vector,
quaternion and matrix operations as out-pointer helpers over packed f32 records:

```cyrius
fn _shar_v3_add(out: *SharVec3, a: *SharVec3, b: *SharVec3) { … }   # every input read before any output written
```

The out-pointer form is the safe one. A struct returned by value goes through the hidden return pointer, and stored
into a field it meets the open field-store miscompile (`issues/2026-11-09-field-store-of-struct-call-copies-a-field-argument.md`).
But each such helper has three parameters, at least two of them `*T`, so `#inline` refuses all of them on both counts.
P9 mapped what `#inline` does take: one `return` expression of at most 32 tokens, at most 2 parameters, none of them
`*T`.

**Measured** (`taskset -c 3`, x86_64, 10⁶ calls; the loop floor is 2–3 ns):

| Helper | ns |
|---|---|
| `x * x + y`, a plain fn | 5 |
| the same with `#inline` (accepted) | 2, the floor |
| `vec3 add (out, a, b)`, a plain fn (refused: 3 parameters, `*T`) | 6 |
| `vec3 add (acc, a)`, a plain fn (refused: `*T`) | 6 |
| `_shar_clamp`, Rust's NaN-semantic clamp (refused: 3 parameters, a `var`, two `if`s) | 7 |

So a call costs about 3 ns. For sharira that's small: forward kinematics makes three helper calls per bone, about
10 ns of a bone's 173. The arithmetic is the rest (sharira's section of
`issues/2026-11-11-struct-values-and-f64v4-lanes-cost-in-pair-loops.md`).

**Ask.** As pravash's and ushma's, plus a `*T` parameter and up to three parameters for a body of straight-line field
loads and stores (`out.x = a.x + b.x; out.y = …; out.z = …;`), the shape of a vector helper. For sharira it ranks below
the float codegen.
