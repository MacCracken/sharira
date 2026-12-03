<!-- Draft for cyrius: appended to docs/development/issues/2026-11-11-f64-min-max-drop-nan-only-as-first-operand.md (after jantu's section, which is drafted and not yet filed) -->

## Also needed: sharira (2026-12-02, cyrius 6.7.18), at f32, with `total_cmp`

sharira (Rust 1.2.0 → Cyrius 2.0.0, physiology; ledger L3) is f32 with f64 islands, and its 2.1.0 adds a generated
f64 tier, so it needs the whole surface at both precisions. 1.2.0's library code calls:
- `f32::min` 6 times, `f32::max` 6 and `f32::clamp` 11, every `clamp` with literal bounds (0..1, 0..0.1, 0..0.5);
- `AxisLimit::clamp`, its own joint-limit clamp, written `angle.max(lo).min(hi)`. A NaN limit there is a NaN second
  operand, the case where `f64_max` and `f64_min` differ from Rust;
- `is_nan` 18 times and `is_finite` 11, mostly as guards: `if x.is_nan() { 0.0 } else { x.max(0.0) }`;
- one saturating float → unsigned cast: allometry's `(bone_count as f32 * 0.4).max(1.0) as u16`;
- one `total_cmp`, in `GaitController::new`'s `sort_by(|a, b| a.0.total_cmp(&b.0))`.

**Measured** (`sharira/docs/development/port-parity.md` §0 and §2: shadow lines on the golden `math` rows, and probe
P1):
- `f64_max` and `f64_min` each differ from Rust on 45 of their 624 rows: exactly the rows with a NaN second operand;
- `f64_clamp` agrees on all 272;
- `f64_to` for `as u16` truncates but doesn't saturate: `f64_to(70000.0)` is 70000 and `f64_to(-3.5)` is −3, where
  Rust gives 65535 and 0.

**Stand-ins** (`sharira/src/mathx.cyr`): `_shar_is_nan`, `_is_finite`, `_max`, `_min`, `_clamp` and `_to_u16`, each with
a `_shar64_` twin, in the forms rasayan, mastishk and jantu proved; `total_cmp`'s key arrives with the gait controller.
The f64 forms are one more private copy after theirs, and the f32 forms the second after jantu's.

**Ask.** The surface this issue asks for, at f32 as well, as jantu's section asks, plus **`f32_total_cmp` /
`f64_total_cmp`**: Rust's total order on the bit patterns (−NaN < −∞ < … < −0 < +0 < … < +∞ < +NaN), which a sort
needs to be deterministic when a NaN or a signed zero is among the keys.
