<!-- Draft for cyrius: appended to docs/development/proposals/2026-12-02-exact-f64-fmod-and-rem-euclid.md (after jantu's section, which is drafted and not yet filed) -->

## A third consumer: sharira (2026-12-02), `rem_euclid(1.0)` at both precisions

sharira (Rust 1.2.0 → Cyrius 2.0.0, physiology; ledger L2) calls `rem_euclid(1.0)` in `Gait::limb_cycle_position`,
a limb's position in the stride cycle, for every limb every frame. Its tests call it 4 more times, for the phase lag
between limbs and the lift-off times. 1.2.0 is f32, so the f32 tier needs the binary32 remainder and 2.1.0's f64 tier
the binary64 one.

**Stand-in** (`sharira/src/mathx.cyr`). `_shar_fmod_core` is hisab 3.5.0's exact `f64_fmod`, by way of mastishk and
jantu. `_shar_fmod` widens, takes the binary64 remainder and narrows, which is exact. `_shar_rem_euclid` is core's line.

**Measured** (probe P2, `sharira/docs/development/port-parity.md` §6). 10⁶ seeded pairs per precision hash identically to
Rust's `rem_euclid` evaluated on Python's exact `math.fmod`, on x86_64 ELF, aarch64 and PE. The pairs are raw bit
patterns and near-integers (k, k ± 1 ulp, k + 0.25, k − 0.25, k − 0.75), mostly against 1.0. 94,329 of the binary32
results and 113,095 of the binary64 results are exactly |y|: the rounding edge in rule 5 (`rem_euclid(−1e-20, 24) =
24.0`), checked on three targets.

**For Interactions: a second strict-range caller.** sharira 1.2.0's `limb_cycle_position` is the caller rule 5
describes, with its own comment:

```rust
// rem_euclid keeps negative times in [0, 1); fract() does not.
// The result can round up to exactly 1.0 for tiny negative inputs.
let pos = (cycle_pos - offset).rem_euclid(1.0);
Some(if pos >= 1.0 { 0.0 } else { pos })
```

It is reachable in binary32. With an offset of 0.25 and `cycle_pos` one ulp below it, the difference is −2⁻²⁶, and
`−2⁻²⁶ + 1.0` rounds to exactly 1.0. jantu's `wrap_24` and sharira's gait each add the same compare after the call.

**Ask.** The proposal as written, plus the f32 forms jantu asked for. sharira's rem_euclid rows and P2's digests are
the conversion check.
