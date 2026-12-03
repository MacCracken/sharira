# Benchmarks: Rust 1.2.0 against the Cyrius port

The Rust column is sharira 1.2.0's own record (`rust-old/benchmarks.md`, criterion, 2026-12-02, commit `4f6d306`),
copied as text: no Rust is built or run for this file (ADR 001). Each Cyrius twin lands with its module (port plan §9)
in `tests/<module>.bcyr`, which `scripts/gen_f64.py` transforms into `tests/f64/` so the f64 tier is measured by the
same code. Speed is measured, never gated; a claim of a speedup carries its numbers here and in the CHANGELOG.

**Method.** `taskset -c 3 cyrius bench <file>` on one core, two runs agreeing within 2 ns, the later one recorded. A
bench runs its operation 10⁶ times over 1,024 varied inputs, folds every result into a sum so nothing is dropped, and
is read against a floor: the same loop with no call. Probe P9 (`port-parity.md` §6) measured the primitives and the
FK and IK skeletons the same way before their modules existed.

## The 35 Rust benches

| Benchmark | Rust 1.2.0 (ns) | Cyrius f32 tier | Cyrius f64 tier | Module (milestone) |
|---|---|---|---|---|
| skeleton_total_mass_100 | 45 | — | — | skeleton (M2a) |
| skeleton_find_bone_100 | 28 | — | — | skeleton (M2a) |
| skeleton_chain_to_root_100 | 372 | — | — | skeleton (M2a) |
| skeleton_children_100 | 66 | — | — | skeleton (M2a) |
| skeleton_get_bone_100 | 0 | — | — | skeleton (M2a) |
| skeleton_validate_100 | 513 | — | — | skeleton (M2a) |
| skeleton_bone_direction_100 | 55 | — | — | skeleton (M2a) |
| muscle_current_force | 8 | — | — | muscle (M4) |
| muscle_force_at_with_velocity | 6 | — | — | muscle (M4) |
| muscle_activation_update | 12 | — | — | muscle (M4) |
| center_of_mass_100 | 138 | — | — | biomechanics (M5) |
| ground_reaction_force | 1 | — | — | biomechanics (M5) |
| support_polygon_4 | 45 | — | — | biomechanics (M5) |
| zero_moment_point | 14 | — | — | biomechanics (M5) |
| stability_margin | 14 | — | — | biomechanics (M5) |
| balance_margin_1d | 1 | — | — | biomechanics (M5) |
| gait_limb_phase | 4 | — | — | gait (M5) |
| gait_speed | 0 | — | — | gait (M5) |
| gait_blend | 61 | — | — | gait (M5) |
| gait_controller_update | 0 | — | — | gait (M5) |
| foot_placements_4_limbs | 48 | — | — | gait (M5) |
| fk_biped_20 | 317 | — | — | kinematics (M2c) |
| fk_chain_100 | 1,431 | — | — | kinematics (M2c) |
| pose_blend_20 | 422 | — | — | pose (M2a) |
| body_update_20 | 354 | — | — | body (M2c) |
| world_center_of_mass_100 | 80 | — | — | kinematics (M2c) |
| ik_two_bone | 444 | — | — | ik (M3) |
| ik_fabrik_5_bone | 945 | — | — | ik (M3) |
| ik_fabrik_5_bone_oriented | 1,100 | — | — | ik (M3) |
| fatigue_update | 29 | — | — | fatigue (M4) |
| fatigue_time_to_exhaustion | 8 | — | — | fatigue (M4) |
| allometric_skeleton_biped_70kg | 804 | — | — | allometry (M2b) |
| apply_morphology_20 | 764 | — | — | morphology (M2b) |
| soorat_skeleton_viz_20 | 840 | — | — | soorat (M6) |
| soorat_muscle_overlay_19 | 671 | — | — | soorat (M6) |

## Cyrius only: the vector layer (M1b)

glam's operations have no bench in sharira 1.2.0; in Rust they inline into their callers, so there is no Rust figure
to set beside these. `tests/vecmath.bcyr`, 2026-12-02 (M1b part 1), in ns per call including the loop:

| Operation | f32 tier | f64 tier | Above the floor (f32) |
|---|---|---|---|
| the floor: two records' addresses and x loads | 23 | 23 | — |
| `Vec3::add` | 36 | 36 | 13 |
| `Vec3::dot` | 35 | 35 | 12 |
| `Vec3::cross` | 47 | 46 | 24 |
| `Vec3::length` | 42 | 41 | 19 |
| `Vec3::normalize` | 55 | 50 | 32 |
| `Vec3::try_normalize` | 62 | 63 | 39 |
| `Vec3::normalize_or_zero` | 61 | 59 | 38 |

**Bit-identical speedups.** The normalizations write glam's `dot` and `length_recip` out in one body instead of nesting
four calls, with the same bits (all 35,238 `vecmath` rows unchanged): `normalize` 79 → 53 ns, `try_normalize`
88 → 62 ns (95 → 62 ns at f64), `length` 48 → 42 ns.

**What the numbers are.** Each Cyrius float operation costs about 11 instructions, every operand moved between a
general register and XMM (P9's disassembly, port plan §3.4), and every function call about 3 ns. glam's operations are
a handful of instructions each once inlined. Part 4 measures the `f32v4` column product for `Mat4 * Mat4`, the cost
that dominates FK.
