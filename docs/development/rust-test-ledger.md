# Rust-test ledger

> **Generated** by `python3 -I -B scripts/rust_test_ledger.py .`; `--check` gates it (port plan §6.2). Every
> test of the frozen Rust spec (`rust-old/`, sharira 1.2.0) ports to a Cyrius test whose doc comment names it
> (`# rust <file>: <test>`), at its module's milestone: its unit and integration tests by fn name, its doc tests as
> `doc <item>`. Nothing is deferred: a test not ported yet is one whose milestone hasn't come, or one a later part
> of its milestone ports (listed below). The golden corpus (`tests/golden/`) checks every ported function on its
> grid besides. The example (`rust-old/examples/basic.rs`) ports at M7 as `docs/examples/basic.cyr`.

**244 Rust tests** (242 unit and integration, 2 doc): 1 ported, 2 at a later part of their milestone; 35 at M2a, 31 at M2b, 19 at M2c, 21 at M3, 50 at M4, 56 at M5, 29 at M6.

| Rust file | Tests | Doc tests | Ported | Due, unported | Later part | Later (milestone) |
|---|---:|---:|---:|---:|---:|---|
| `src/allometry.rs` | 14 | 0 | 0 | 0 | 0 | 14 (M2b) |
| `src/bioenergetics.rs` | 7 | 0 | 0 | 0 | 0 | 7 (M4) |
| `src/biomechanics.rs` | 19 | 0 | 0 | 0 | 0 | 19 (M5) |
| `src/body.rs` | 10 | 0 | 0 | 0 | 0 | 10 (M2c) |
| `src/bridge.rs` | 19 | 0 | 0 | 0 | 0 | 19 (M6) |
| `src/error.rs` | 1 | 0 | 1 | 0 | 0 | — |
| `src/fatigue.rs` | 19 | 1 | 0 | 0 | 0 | 20 (M4) |
| `src/gait.rs` | 33 | 0 | 0 | 0 | 0 | 33 (M5) |
| `src/ik.rs` | 21 | 0 | 0 | 0 | 0 | 21 (M3) |
| `src/integration/soorat.rs` | 10 | 0 | 0 | 0 | 0 | 10 (M6) |
| `src/joint.rs` | 14 | 0 | 0 | 0 | 0 | 14 (M2a) |
| `src/kinematics.rs` | 9 | 0 | 0 | 0 | 0 | 9 (M2c) |
| `src/logging.rs` | 1 | 1 | 0 | 0 | 2 | — |
| `src/morphology.rs` | 11 | 0 | 0 | 0 | 0 | 11 (M2b) |
| `src/muscle.rs` | 22 | 0 | 0 | 0 | 0 | 22 (M4) |
| `src/pose.rs` | 8 | 0 | 0 | 0 | 0 | 8 (M2a) |
| `src/preset.rs` | 6 | 0 | 0 | 0 | 0 | 6 (M2b) |
| `src/skeleton.rs` | 12 | 0 | 0 | 0 | 0 | 12 (M2a) |
| `tests/integration.rs` | 6 | 0 | 0 | 0 | 0 | 1 (M2a), 1 (M4), 4 (M5) |
| **Total** | **242** | **2** | **1** | **0** | **2** | |

## Due at a later part of their milestone

| Rust test | Ported at |
|---|---|
| `src/logging.rs` `doc try_init` | M1a part 2 |
| `src/logging.rs` `repeated_init_does_not_panic` | M1a part 2 |

## Where each is ported

| Rust test | Cyrius test |
|---|---|
| `src/error.rs` `error_display` | `tests/error.tcyr` `error_display` |
