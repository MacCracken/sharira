<!-- Draft for cyrius: appended to docs/development/issues/2026-11-11-no-stable-sort.md -->

## Also needed: sharira (2026-12-02, cyrius 6.7.18): a stable sort whose ties are part of the API

sharira (Rust 1.2.0 → Cyrius 2.0.0, physiology; ledger L11) sorts once, in `GaitController::new`:

```rust
pub fn new(mut gaits: Vec<(f32, Gait)>, transition_duration: f32) -> Self {
    gaits.sort_by(|a, b| a.0.total_cmp(&b.0));   // stable: equal speeds keep the caller's order
```

The controller picks a gait by index into the sorted list. When two gaits share a top speed, the caller's order
decides which comes first, and so which gait runs at that speed. `vec_sort_by` (introsort) would decide it by the
algorithm instead.

The list is short (a handful of gaits), so sharira's stand-in is a stable insertion sort on `total_cmp`'s key (M5),
a few lines. Unlike pravash's tie-heavy particle sorts, this case needs no speed, only the guarantee.

**Ask.** As pravash's, a stable sort over raw words with a caller's key. sharira also needs a total-order float key
(`f32_total_cmp`, asked for in `issues/2026-11-11-f64-min-max-drop-nan-only-as-first-operand.md`, sharira's section).
