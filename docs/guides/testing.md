# Testing Guide

## Running Tests

```bash
# Default (no features)
cargo test

# All features (soorat-compat, bioenergetics, logging)
cargo test --all-features

# No optional features (what most consumers build)
cargo test --no-default-features

# Specific module
cargo test --all-features skeleton::
cargo test --all-features muscle::
cargo test --all-features ik::
cargo test --all-features fatigue::
```

## Test Categories

| Category | Count | Location |
|----------|-------|----------|
| Unit tests (gait) | 33 | `src/gait.rs` |
| Unit tests (muscle) | 22 | `src/muscle.rs` |
| Unit tests (ik) | 21 | `src/ik.rs` |
| Unit tests (fatigue) | 19 | `src/fatigue.rs` |
| Unit tests (bridge) | 19 | `src/bridge.rs` |
| Unit tests (biomechanics) | 19 | `src/biomechanics.rs` |
| Unit tests (joint) | 14 | `src/joint.rs` |
| Unit tests (allometry) | 14 | `src/allometry.rs` |
| Unit tests (skeleton) | 12 | `src/skeleton.rs` |
| Unit tests (morphology) | 11 | `src/morphology.rs` |
| Unit tests (soorat) | 10 | `src/integration/soorat.rs` (`soorat-compat`) |
| Unit tests (body) | 10 | `src/body.rs` |
| Unit tests (kinematics) | 9 | `src/kinematics.rs` |
| Unit tests (pose) | 8 | `src/pose.rs` |
| Unit tests (bioenergetics) | 7 | `src/bioenergetics.rs` (`bioenergetics`) |
| Unit tests (preset) | 6 | `src/preset.rs` |
| Unit tests (logging) | 1 | `src/logging.rs` (`logging`) |
| Unit tests (error) | 1 | `src/error.rs` |
| Integration tests | 6 | `tests/integration.rs` |
| Doc tests | 2 | `src/fatigue.rs`, `src/logging.rs` (`logging`) |
| **Total (`--all-features`)** | **244** | |

`cargo test --no-default-features` runs 218 unit + 6 integration + 1 doc test;
CI runs both configurations.

## Coverage

Target: 80%+ line coverage.

```bash
# Generate coverage report (requires cargo-llvm-cov)
make coverage

# Or directly
cargo llvm-cov --all-features --html --output-dir coverage/
```

Coverage configuration is in `codecov.yml` (80% project target).

## Benchmarks

```bash
# Run benchmarks with CSV history
make bench

# Or directly
./scripts/bench-history.sh

# Just criterion (no history tracking)
cargo bench --bench benchmarks
```

Results:
- `bench-history.csv` — timestamped benchmark results

### Benchmark groups (8 groups, 35 benchmarks)

Run with `--all-features` (the script does this) so the `soorat-compat` benches are included.

| Group | Benchmarks |
|-------|-----------|
| skeleton | total_mass, find_bone, chain_to_root, children, get_bone, validate, bone_direction (100 bones) |
| muscle | current_force, force_at_with_velocity, activation_update |
| biomech | center_of_mass_100, ground_reaction_force, support_polygon_4, zero_moment_point, stability_margin, balance_margin_1d |
| gaits | limb_phase, speed, blend, controller_update, foot_placements_4_limbs |
| kinematics | fk_biped_20, fk_chain_100, pose_blend_20, body_update_20, world_center_of_mass_100 |
| ik | ik_two_bone, ik_fabrik_5_bone, ik_fabrik_5_bone_oriented (each asserts the solve succeeds) |
| dynamics | fatigue_update, fatigue_time_to_exhaustion, allometric_skeleton_biped_70kg, apply_morphology_20 |
| integration | soorat_skeleton_viz_20, soorat_muscle_overlay_19 (`soorat-compat`) |

`bench-history.csv` columns: `timestamp,commit,branch,benchmark,estimate_ns`. A
commit suffixed `-dirty` was measured on uncommitted changes; `pre-564770e-run1/2`
are two early runs recorded before the CSV format existed; `4f6d306-criterion0.8`
is the 1.1.0 baseline re-measured under the criterion 0.8 harness (with a valid
`ik_two_bone` chain) for like-for-like comparison with 1.2.0. Compare runs under the
same criterion version — `std::hint::black_box` (0.8) and criterion 0.5's
`black_box` give different numbers for a few nanosecond-scale benches.

## Testing Patterns

### Approximate equality

Use small epsilons for f32 physics comparisons:

```rust
assert!((value - expected).abs() < 0.01);
// or for Vec3:
assert!((pos - expected_pos).length() < 1e-4);
```

### Serde roundtrip

All serializable types should have roundtrip tests:

```rust
let json = serde_json::to_string(&value).expect("serialize");
let restored: Type = serde_json::from_str(&json).expect("deserialize");
```

### Mathematical property tests

Verify known physics properties:

```rust
// Conservation: MR + MA + MF = 1.0 (fatigue compartments)
// Hill model: force = 0 at zero activation
// FK: identity pose preserves local transforms
// IK: solve then FK should reach target (two-bone, FABRIK, −Y limbs, rotated roots)
// Fatigue: closed-form endurance time matches simulation within 5%
// Gait: footfall order derived from limb_phase matches the documented sequence
// Allometry: larger mass → larger bones
// Stability: CoM inside polygon → positive margin
```

### Edge case tests

Always test boundary conditions:

```rust
// Zero mass, zero length, zero activation
// Empty skeleton, empty polygon
// Division guards (zero duty factor, zero area)
// Free fall (ZMP undefined)
// Unreachable IK target
```

## Local CI

```bash
make check   # fmt + clippy + test + audit
```

This matches what CI runs, minus the platform matrix and coverage upload.
