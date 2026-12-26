# Benchmarks: Rust 1.2.0 against the Cyrius port

The Rust column is sharira 1.2.0's own record (`rust-old/benchmarks.md`, criterion, 2026-12-02, commit `4f6d306`),
copied as text: no Rust is built or run for this file (ADR 001). Each Cyrius twin lands with its module (port plan §9)
in `tests/<module>.bcyr`, which `scripts/gen_f64.py` transforms into `tests/f64/` so the f64 tier is measured by the
same code. Speed is measured, never gated; a claim of a speedup carries its numbers here and in the CHANGELOG.

**Method.** `taskset -c 3 cyrius bench <file>` on one core. A bench runs its operation 10⁶ times over 1,024 varied
inputs, folds every result into a sum so nothing is dropped, and is read against a floor: the same loop with no call.
This machine's core clock changes between bursts by up to 2× (M1b part 2 found it: the same loop read 118 and 250 ns
minutes apart), so a figure is the minimum of three runs, the full-clock one, and a speedup is measured as an A/B of
both forms in one run, alternating, eight passes. Probe P9 (`port-parity.md` §6) measured the primitives and the FK
and IK skeletons before their modules existed.

**The 2.0.0 record (M7 part 3, 2026-12-05).** The release took the whole suite again together: both tiers, three
times on one core of a quiet machine (load average 1.0–1.3, one process busy on another core), `fk_biped_20` at
4.06–4.09 µs throughout; each figure the minimum of the three. Across the 35 twins the f32 tier took a median 10.4×
Rust's time, from level (`zero_moment_point`, 14 ns) to 33× (the 100-bone world center of mass), as each module's
notes below explain. The tables now hold the 2.1.1 record, taken the same way (below). The notes keep the figures of
the part that measured them first.

**The 2.1.0 baseline (P(-1), 2026-12-05).** 2.1.0 changed no line of `src/` or of a bench since 2.0.0, so the tables
stand. The P(-1) pass took the whole suite again, both tiers, three times on core 3 (load average 1.0), as its
baseline. Every one of the 137 benches agrees with itself within 5 % across the three runs. Every minimum sits 3–9 %
above the record above, and so does the control, `fk_biped_20`, at 4.24 µs. The machine ran slower that day; nothing
changed, and the record still describes the code. A speedup the audit finds is proven, as the method says, by an A/B
of both forms in one run.

**The P(-1) speedups (part 4a, 2026-12-05;** `port-parity.md` **§49).** Seven bit-identical changes, each an A/B of
HEAD's form against the new one in one run, five passes alternating on core 3, minima in ns per call. Three benches
are new, so that a change shows where it acts: `muscle_force_at_stretched` (the bench muscle at 0.36 m, where the
passive curve runs, shortening at 2 lengths/s), `fk_chain_100_posed` (every joint set, so FK reads every pose slot) and
`soorat_skeleton_viz_100` (the visualization at 100 bones). The 2.1.1 record below took the whole suite again.

| Bench | f32 before → after | f64 before → after | The change |
|---|---|---|---|
| muscle_current_force | 124 → 92 (−25.8 %) | 91 → 86 (−5.5 %) | the midpoint test as a bit test; e⁴ − 1 a constant; `cos` skipped at zero pennation |
| muscle_force_at_with_velocity | 123 → 92 (−25.2 %) | 88 → 81 (−8.0 %) | the same |
| muscle_force_at_stretched | 264 → 153 (−42.0 %) | 182 → 132 (−27.5 %) | the same; the passive curve's second `exp` gone |
| fatigue_time_to_exhaustion | 120 → 108 (−10.0 %) | 104 → 104 (level) | the midpoint test, in its `ln` |
| fk_chain_100_posed | 22,393 → 20,609 (−8.0 %) | 24,706 → 21,085 (−14.7 %) | a pose slot copied by words |
| center_of_mass_100 | 1,860 → 1,082 (−41.8 %) | 1,844 → 1,076 (−41.6 %) | the sums in locals |
| foot_placements_4_limbs | 575 → 504 (−12.3 %) | 626 → 560 (−10.5 %) | the shared cycle position once |
| soorat_skeleton_viz_20 | 8,110 → 5,812 (−28.3 %) | 9,161 → 6,825 (−25.5 %) | the child sums in one pass |
| soorat_skeleton_viz_100 | 105,361 → 38,373 (−63.6 %) | 107,398 → 40,683 (−62.1 %) | the same: linear where it was quadratic |

The midpoint test is most of the f32 tier's gain on the muscle: alone, it took `muscle_current_force` 10.6 % lower.
That is why the f64 tier, whose primitives have no midpoint test, gains less there. FK at rest, the world center of
mass and the soorat overlay are level within noise. The f64 tier's slot is 32 bytes, so the word copy saves more
there. `gait_controller_update` reads 7 against 6 ns in the f32 tier, level in the f64 tier, with its code untouched:
it follows `foot_placements` in the file and moved. Two candidates measured nothing and were reverted:
`to_euler` computing only the matrix entries it reads (+0.6 %), and the joint clamp's ∞ computed only for a NaN bound.

**The 2.1.1 record (P(-1) part 4c, 2026-12-06).** Every figure in this file's tables was taken again for the release, on
the released code. That is all 143 benches (137, and the three new ones in both tiers), three passes on core 3, load
average 0.8–1.0, with `fk_biped_20` at 4.05–4.13 µs: the 2.0.0 record's clock. Each figure is the minimum of the
three. The passes agree within 7.4 %, but for one slow pass of `soorat_skeleton_viz_20`. Across the 35 twins the f32
tier now takes a median 9.8× Rust's time, from level (`zero_moment_point`) to 32× (the 100-bone world center of mass).
Against the 2.0.0 record:
- **faster**, from the P(-1) changes:
  - `center_of_mass_100` −42 % in both tiers;
  - the muscle's force −24 % and −25 % (f64 −4 % and −7 %);
  - `soorat_skeleton_viz_20` −22 % (f64 −18 %);
  - `pose_blend_20` −17 % (f64 −14 %);
  - `foot_placements_4_limbs` −12 % (f64 −10 %);
  - `bone_direction` −9 %;
  - in the f32 tier, where the binary32 midpoint test went: the transcendental vector operations −11 % to −18 %,
    `fatigue_time_to_exhaustion` −9 % and the IK solvers −4 % to −6 %;
- **slower**, the cost left of part 2a's BoneId repair (ADR 002 row 8) after part 4c wrote its saturations inline:
  - `skeleton_chain_to_root_100` +6 % (f64 +7 %);
  - `skeleton_children_100` +6 %;
  - `skeleton_get_bone_100` 11 → 12 ns;
  - with calls, the saturations had cost 23–35 % (`port-parity.md` §51);
- **slower, from code layout:** `soorat_muscle_overlay_19` +5.4 % (f64 +3.1 %). Tag 2.1.0's tree against this one,
  alternating, gives +5.7 %. Neither the allocation hook nor the saturations explain it: each was measured alone,
  with the hook cut to a plain call and with the saturations written out (§50, §51);
- every other row within 3 %, except five that differ by one nanosecond at 14–31 ns (3–7 %) and `Mat4 * Mat4` in the
  f64 tier, 116 → 110 (−5 %).

The three new benches:

| Benchmark | f32 tier (ns) | f64 tier (ns) |
|---|---|---|
| muscle_force_at_stretched | 153 | 131 |
| fk_chain_100_posed | 20,422 | 21,287 |
| soorat_skeleton_viz_100 | 37,905 | 39,371 |

**The move to cyrius 6.7.24 (2.2.0, 2026-12-24;** `port-parity.md` **§53).** Tag 2.1.2 built by cyrius 6.7.18 against
2.2.0 built by 6.7.24, every bench, run in turn on one host, 12 rounds, the minimum of each. The host was busy (load
average 20 to 30), so these figures are higher than the 2.1.1 record's, which the tables below still hold; read the
ratio. Over the 124 benches that are not a loop's own floor, 2.2.0 takes 0.60 of the time (geometric mean), and none is
slower. Part of that is the compiler's and the stdlib's: floats kept in registers within an expression, `memcpy` by
words, and inlined small functions. The rest is what 2.2.0 changed to use them: formulas written as single expressions,
and the stdlib's functions in place of the vendored ones.

| Bench | f32 tier (ns) | | f64 tier (ns) | |
|---|---|---|---|---|
| skeleton_total_mass_100 | 996 → 662 | 0.67 | 1,051 → 717 | 0.68 |
| skeleton_find_bone_100 | 1,763 → 952 | 0.54 | 1,870 → 953 | 0.51 |
| skeleton_chain_to_root_100 | 3,487 → 2,393 | 0.69 | 3,540 → 2,433 | 0.69 |
| skeleton_children_100 | 1,054 → 692 | 0.66 | 1,133 → 736 | 0.65 |
| skeleton_get_bone_100 | 25 → 16 | 0.64 | 26 → 17 | 0.65 |
| skeleton_validate_100 | 12,560 → 7,378 | 0.59 | 14,555 → 8,148 | 0.56 |
| skeleton_bone_direction_100 | 1,192 → 822 | 0.69 | 1,167 → 807 | 0.69 |
| muscle_current_force | 196 → 125 | 0.64 | 177 → 124 | 0.70 |
| muscle_force_at_with_velocity | 184 → 122 | 0.66 | 170 → 120 | 0.71 |
| muscle_activation_update | 47 → 30 | 0.64 | 49 → 32 | 0.65 |
| center_of_mass_100 | 2,145 → 1,434 | 0.67 | 1,640 → 1,436 | 0.88 |
| ground_reaction_force | 22 → 11 | 0.50 | 24 → 15 | 0.62 |
| support_polygon_4 | 1,166 → 523 | 0.45 | 1,242 → 587 | 0.47 |
| zero_moment_point | 25 → 14 | 0.56 | 25 → 13 | 0.52 |
| stability_margin | 491 → 290 | 0.59 | 384 → 251 | 0.65 |
| balance_margin_1d | 18 → 9 | 0.50 | 12 → 7 | 0.58 |
| gait_limb_phase | 92 → 61 | 0.66 | 55 → 30 | 0.55 |
| gait_speed | 18 → 13 | 0.72 | 12 → 8 | 0.67 |
| gait_blend | 966 → 435 | 0.45 | 578 → 326 | 0.56 |
| gait_controller_update | 16 → 10 | 0.62 | 9 → 9 | 1.00 |
| foot_placements_4_limbs | 1,096 → 726 | 0.66 | 770 → 593 | 0.77 |
| fk_biped_20 | 9,610 → 5,210 | 0.54 | 5,318 → 2,916 | 0.55 |
| fk_chain_100 | 46,708 → 24,624 | 0.53 | 27,357 → 14,182 | 0.52 |
| pose_blend_20 | 15,625 → 11,391 | 0.73 | 21,099 → 13,023 | 0.62 |
| body_update_20 | 11,543 → 6,103 | 0.53 | 7,165 → 4,113 | 0.57 |
| world_center_of_mass_100 | 5,434 → 4,148 | 0.76 | 3,635 → 2,583 | 0.71 |
| ik_two_bone | 9,637 → 5,504 | 0.57 | 5,938 → 3,405 | 0.57 |
| ik_fabrik_5_bone | 18,104 → 10,492 | 0.58 | 11,389 → 6,649 | 0.58 |
| ik_fabrik_5_bone_oriented | 22,311 → 13,170 | 0.59 | 14,778 → 9,235 | 0.62 |
| fatigue_update | 256 → 125 | 0.49 | 198 → 98 | 0.49 |
| fatigue_time_to_exhaustion | 215 → 136 | 0.63 | 145 → 104 | 0.72 |
| allometric_skeleton_biped_70kg | 19,565 → 7,289 | 0.37 | 23,899 → 7,080 | 0.30 |
| apply_morphology_20 | 22,929 → 6,792 | 0.30 | 21,810 → 5,075 | 0.23 |
| soorat_skeleton_viz_20 | 13,844 → 7,223 | 0.52 | 15,397 → 7,496 | 0.49 |
| soorat_muscle_overlay_19 | 11,114 → 5,179 | 0.47 | 13,071 → 5,297 | 0.41 |
| muscle_force_at_stretched | 301 → 194 | 0.65 | 263 → 186 | 0.71 |
| fk_chain_100_posed | 48,199 → 26,014 | 0.54 | 29,693 → 15,255 | 0.51 |
| soorat_skeleton_viz_100 | 84,782 → 35,243 | 0.42 | 88,421 → 36,455 | 0.41 |
| allometry_predict_8 | 2,285 → 1,312 | 0.57 | 2,246 → 1,327 | 0.59 |
| metabolic_coupling_tick | 421 → 265 | 0.63 | 421 → 260 | 0.62 |
| metabolic_coupling_tick_fatigue | 709 → 392 | 0.55 | 695 → 411 | 0.59 |
| bridge_body_surface_area | 538 → 320 | 0.59 | 372 → 272 | 0.73 |
| `Quat::mul` | 98 → 54 | 0.55 | 96 → 56 | 0.58 |
| `Quat::rotate` | 102 → 57 | 0.56 | 113 → 61 | 0.54 |
| `Quat::slerp` | 732 → 456 | 0.62 | 909 → 552 | 0.61 |
| `Quat::from_euler` | 895 → 560 | 0.63 | 748 → 521 | 0.70 |
| `Quat::to_euler` | 793 → 504 | 0.64 | 741 → 497 | 0.67 |
| `Mat3::from_quat` | 87 → 54 | 0.62 | 91 → 60 | 0.66 |
| `Mat4::mul` | 270 → 130 | 0.48 | 266 → 136 | 0.51 |

## The 35 Rust benches

| Benchmark | Rust 1.2.0 (ns) | Cyrius f32 tier | Cyrius f64 tier | Module (milestone) |
|---|---|---|---|---|
| skeleton_total_mass_100 | 45 | 443 | 443 | skeleton (M2a) |
| skeleton_find_bone_100 | 28 | 700 | 705 | skeleton (M2a) |
| skeleton_chain_to_root_100 | 372 | 1,443 | 1,452 | skeleton (M2a) |
| skeleton_children_100 | 66 | 441 | 441 | skeleton (M2a) |
| skeleton_get_bone_100 | 0 | 12 | 12 | skeleton (M2a) |
| skeleton_validate_100 | 513 | 5,506 | 5,492 | skeleton (M2a) |
| skeleton_bone_direction_100 | 55 | 515 | 515 | skeleton (M2a) |
| muscle_current_force | 8 | 93 | 86 | muscle (M4) |
| muscle_force_at_with_velocity | 6 | 91 | 82 | muscle (M4) |
| muscle_activation_update | 12 | 21 | 21 | muscle (M4) |
| center_of_mass_100 | 138 | 1,071 | 1,070 | biomechanics (M5) |
| ground_reaction_force | 1 | 13 | 15 | biomechanics (M5) |
| support_polygon_4 | 45 | 607 | 842 | biomechanics (M5) |
| zero_moment_point | 14 | 14 | 17 | biomechanics (M5) |
| stability_margin | 14 | 240 | 235 | biomechanics (M5) |
| balance_margin_1d | 1 | 9 | 9 | biomechanics (M5) |
| gait_limb_phase | 4 | 39 | 39 | gait (M5) |
| gait_speed | 0 | 8 | 9 | gait (M5) |
| gait_blend | 61 | 380 | 423 | gait (M5) |
| gait_controller_update | 0 | 6 | 6 | gait (M5) |
| foot_placements_4_limbs | 48 | 484 | 557 | gait (M5) |
| fk_biped_20 | 317 | 4,049 | 4,043 | kinematics (M2c) |
| fk_chain_100 | 1,431 | 19,862 | 19,762 | kinematics (M2c) |
| pose_blend_20 | 422 | 7,751 | 9,480 | pose (M2a) |
| body_update_20 | 354 | 4,586 | 4,582 | body (M2c) |
| world_center_of_mass_100 | 80 | 2,567 | 2,749 | kinematics (M2c) |
| ik_two_bone | 444 | 4,194 | 4,426 | ik (M3) |
| ik_fabrik_5_bone | 945 | 7,774 | 8,284 | ik (M3) |
| ik_fabrik_5_bone_oriented | 1,100 | 9,948 | 10,392 | ik (M3) |
| fatigue_update | 29 | 135 | 141 | fatigue (M4) |
| fatigue_time_to_exhaustion | 8 | 108 | 105 | fatigue (M4) |
| allometric_skeleton_biped_70kg | 804 | 7,663 | 9,761 | allometry (M2b) |
| apply_morphology_20 | 764 | 9,791 | 13,264 | morphology (M2b) |
| soorat_skeleton_viz_20 | 840 | 5,804 | 6,605 | soorat (M6) |
| soorat_muscle_overlay_19 | 671 | 4,681 | 5,666 | soorat (M6) |

**The skeleton (M2a part 1a, 2026-12-03).** `tests/skeleton.bcyr` and its transformed twin build `build_skeleton(100)`
as 1.2.0's benches do (a root, then `bone_1` … `bone_99`, each the child of the one before) and time the same calls;
each figure is the minimum of three runs, in ns per call. They sit 4–28× above Rust's, in the band the port plan
expected for scalar Cyrius (§9): every field read and float operation goes through memory, and each call costs about
3 ns. `validate` (12×) makes about a dozen calls per bone (the id saturation, the two non-negativity tests, seven
finiteness tests), and `find_bone` (28×) compares names byte by byte through `memeq`. Rust's `chain_to_root` and
`children` allocate their `Vec`, where the port writes into a caller's buffer. No speedup is claimed; the numbers
are the baseline later parts measure against.

**The pose (M2a part 3, 2026-12-03).** `tests/pose.bcyr` builds 1.2.0's two 20-joint poses and blends them at t = ½,
dropping each result as Rust's blend drops its new `Pose` (minimum of three runs). The 25× is `slerp`: twenty calls,
each with three correctly rounded sines (`sinf` at 70–160 ns, P9), where 1.2.0's x86_64 `slerp` evaluates glam's
`m128_sin` polynomial (port-parity.md §16). The f64 tier adds the correctly rounded `acos` that glam's f64 `slerp`
takes. No speedup is claimed: the cost is the accuracy the port chose (ADR 003).

**The allometric skeleton (M2b part 2, 2026-12-03).** `tests/allometry.bcyr` builds 1.2.0's 70 kg biped under the
mammalian preset and drops it, as Rust drops its returned `Skeleton` (minimum of three runs). Of the 8.3 µs, the name's
`{:.1}` takes 220 ns and the three pows 470 ns. The fifteen `add_bone`s take 5.4 µs, about 360 ns a bone, and 244 ns
of that is the bone's two 68-byte record copies through the stdlib's `memcpy`, a byte loop (30 ns as nine word
copies; cyrius's open `memcpy` issue, where sharira's numbers went). The f64 tier's records are 104 bytes, hence its
2.3 µs more. No stand-in is carried; no speedup is claimed.

**The morphology (M2b part 3, 2026-12-03).** `tests/morphology.bcyr` applies the heavy build to 1.2.0's
`build_skeleton(20)` and drops the result (minimum of three runs). It is `allometric_skeleton`'s cost again: twenty
`add_bone`s, about 360 ns each in the f32 tier, most of it the two record copies through the stdlib's byte-loop
`memcpy`, plus the array's growth to 32 records. No speedup is claimed.

**Forward kinematics (M2c part 1, 2026-12-03).** `tests/kinematics.bcyr` runs FK of 1.2.0's `build_skeleton(20)` and
`(100)` at rest, the root at the origin, into one reused `WorldTransforms`, where Rust returns a new one per call (D8:
after the first call nothing allocates), and the center of mass over the 100-bone transforms (minimum of three runs, on
a quiet machine; a compile elsewhere had pushed earlier runs 10% up). FK is about 210 ns a bone, 13–15× Rust's, in the
band P9 predicted (12×): a quaternion product, a matrix from it and a matrix product, each a call through memory. Two
changes, measured A/B in this part: the center of mass reads each matrix's `w_axis` in place instead of copying it out
through `col(3)` (bitwise the same), 4.69 → 2.97 µs; both loops index the bone records directly instead of through the
bounds-checked accessor, FK 4.68 → 4.41 µs for 20 bones (minimum of four alternating runs each).

**The body (M2c part 2, 2026-12-03).** `tests/body.bcyr` updates a body on 1.2.0's `build_skeleton(20)` at the origin;
the body recomputes into the transforms it keeps, where Rust's update builds new ones each call. Measured while other
builds ran elsewhere, so `fk_biped_20` ran in the same runs as a control: it gave 4.30 µs against 4.25 µs quiet, within
1.5%. The update is FK (4.3 µs) plus the center of mass over 20 bones (0.6 µs): 14× Rust's 354 ns.

**The two-bone solver (M3 part 2, 2026-12-03).** `tests/ik.bcyr` solves 1.2.0's bench arm into one reused pose, the
geometry's scratch from the pool, where Rust returns a new pose each call. The 11× is mostly transcendentals: two
shortest arcs (`acos` and `sin_cos` each) and two Euler clamps (two `atan2`, an `asin` and three `sin_cos` each), all
correctly rounded, plus the geometry's walks. `fk_biped_20` ran beside it as a control, 3% above its quiet figure.

**FABRIK (M3 part 3, 2026-12-03).** `tests/ik.bcyr` runs FABRIK on 1.2.0's `build_skeleton(5)`, ten rounds at 0.001,
into one reused pose, its positions and geometry on pool scratch. It covers the knee-limited chain and the free chain
with an orientation `rot_z(−0.8)`. Of the 9–10×, the five `to_pose` aims and clamps (an `acos`, a `sin_cos`, two
`atan2`, an `asin` and three `sin_cos` each, all correctly rounded) are most; the passes themselves are arithmetic.
Measured with `fk_biped_20` alongside as a control, 2.4% above its quiet figure.

**The muscle (M4 part 1, 2026-12-03).** `tests/muscle.bcyr` builds 1.2.0's bench muscle (a 1000 N flexor of rest
length 0.3 m) and times the same calls: the force at 0.25 m at activation 0.8, isometric and shortening at
2 lengths/s, and the activation stepped by 1 ms toward an excitation of 0.8 (minimum of three runs, `fk_biped_20`
alongside as a control, 3% above its quiet figure). A force is an `exp` and a `cos`, both correctly rounded, where
Rust's libm takes a few ns for each; that is nearly all of the 134 ns. The f32 tier is the slower one because a binary32
primitive tests the binary64 value for a midpoint before it rounds (P9). The activation step is a division and four
operations, 22 ns, about 2× Rust's 12 ns. No speedup is claimed.

**Fatigue (M4 part 2, 2026-12-03).** `tests/fatigue.bcyr` steps a fresh state by 1 ms at a demand of 0.8, the state
carried from call to call as Criterion's closure carries it, and takes the endurance time at 0.6 of a state stepped
1000 times by 10 ms at 0.6 first (minimum of three runs, on a quiet machine: `fk_biped_20` alongside read 4.21 µs). The
second regime starts at step 28,820 and takes 97 % of the million steps: two dozen operations, six of them divisions,
on top of the first regime's. The step is 5× Rust's 29 ns: each of the five `non_negative` calls is a call to
`_shar_max` as well, and every operation goes through memory. The endurance time is one correctly rounded `ln`
(binary32 at 72–162 ns, P9), nearly all of its 126 ns; the f64 tier's `ln` is cheaper, as P9 found. No speedup is
claimed.

**The gaits (M5 part 1, 2026-12-04).** `tests/gait.bcyr` times 1.2.0's four gait benches: the human walk's limb 0 at
0.75 s, the walk's speed, the walk blended with the run at 0.5 (a new gait each call, dropped after, as Rust's is), and
the trot's four placements at 0.5 s from the origin heading +X, into the caller's array where Rust collects a Vec
(minimum of three runs, quiet: `fk_biped_20` alongside at 4.36 µs, 2.6% above its quiet figure). The phase is 11×
Rust's 4 ns, close to FK's 13×: the cycle position's exact `rem_euclid` (port plan §10, L2) is near half of it. `speed` is
one division; Rust's inlines to nothing measurable. The blend's 6.5× is mostly its two allocations and frees from
the freelist (the arena's 1,024-byte chunk for `blend(walk,run)` and the offsets), where Rust's allocator serves a
String and a Vec. The placements, 12×, compute each limb's position once where 1.2.0 computes it twice (the same pure
function, every bit the same), which took the bench from 1,595 to 1,276 ns measured under the same outside load. No
other speedup is claimed.

**The controller (M5 part 2, 2026-12-04).** `gait_controller_update` sets the bipedal default to 3 m/s and updates it by
16 ms a call, the state carried from call to call: the 0.3 s transition completes within the first calls, and every
later one returns at the progress test, as Rust's does. Rust's measures 0 ns (inlined to nothing); the port's 7 ns is
the call, the field reads and the NaN and progress tests (minimum of three runs, quiet: `fk_biped_20` alongside at
4.36 µs).

**Biomechanics (M5 part 3, 2026-12-04; taken again quiet at M6 part 1, 2026-12-05).** `tests/biomechanics.bcyr`
times 1.2.0's six biomechanics benches on their inputs: the 100 masses `1 + 0.1·i` at `(0.1·i, 0.05·i, 0)`, 70 kg at a
duty factor of 0.6, the quad test's four feet (into the caller's array, where Rust collects a Vec), the ZMP of
(0.5, 1, 0.3) under (0.5, 0, 0), the point (0.3, 0.2) in the square of side 2, and 0.5 between 0 and 1. The figures are
the minimum of three runs on a quiet machine (load average 0.2–0.6), `fk_biped_20` alongside at 4.05–4.11 µs. The
center of mass, the forces and the hull sit 13× above Rust's and the margin 17×, the band of the other modules: every
field read and float operation goes through memory, a call costs about 3 ns, and the hull's 4-point case is mostly its
scratch claim (two atomic operations), its filter and sort calls, and the stdlib's byte-at-a-time `memcpy` for each
point it moves (the f64 tier's points are twice the bytes, so its hull is 39 % slower). The ZMP matches Rust's 14 ns.
M5 part 3 first took these under another session's load (the control at 10.2–17.0 µs) and recorded them 2.3–2.6×
higher, as the control predicted. No speedup is claimed.

**The soorat structures (M6 part 2a, 2026-12-05).** `tests/soorat.bcyr` builds 1.2.0's two bench inputs:
`build_skeleton(20)` at rest, the root at the origin, and its visualization; and the overlay of 19 flexors, bone i − 1
to bone i, attached at (0.01, 0.05, 0) and (0.01, 0.02, 0). As in Rust, each call builds a new structure (an owned array
and a 1 KiB arena chunk from the freelist), which is then dropped. Minimum of three runs, load average about 2
(`fk_biped_20` alongside at 4.22–4.25 µs): 7,794 and 4,688 ns (f64 8,534 and 5,774), 9.3× and 7.0× Rust's. The first
form copied each bone's world matrix out of the transforms, as `WorldTransforms::matrix` returns a copy, with the
stdlib's byte-at-a-time `memcpy`; reading it in place gives the same bits and took the two from 10,418 and 9,044 ns (f64
13,629 and 14,656, taken under more load): an attachment costs 145 ns with the copy and 39 ns without, an A/B of both
forms alternating, eight passes. The skeleton's remaining cost is mostly `bone_direction`'s scan of every bone for
children, per bone, as 1.2.0's is.

## Cyrius only: the bridges (M6)

`tests/bridge.bcyr` and its transformed twin, 2026-12-05 (M6 part 1). 1.2.0 has no bridge bench.
`bridge_body_surface_area` is Du Bois at 70 kg and 1.75 m (two correctly rounded binary64 powers),
`bridge_skin_radiation_loss` 1.85 m² of skin at 310 K in a 293 K room (two fourth powers by squaring, five products and
a difference), and
`bridge_bone_to_box_inertia` a 2 kg bone of 0.5 × 0.05 × 0.05 m into the caller's three slots. The bridges compute in
binary64 in both tiers (an f32 parameter is widened first), so the tiers run nearly the same code. Minimum of three
runs on a quiet machine, `fk_biped_20` alongside at 4.02–4.15 µs. The surface area is its two `pow` calls, as
allometry's predictors are (about 130 ns each).

| Benchmark | f32 tier (ns) | f64 tier (ns) |
|---|---|---|
| bridge_body_surface_area | 265 | 267 |
| bridge_skin_radiation_loss | 27 | 27 |
| bridge_bone_to_box_inertia | 36 | 36 |

## Cyrius only: the bioenergetics coupling (M4)

`tests/bioenergetics.bcyr` and its transformed twin, 2026-12-03 (M4 part 3, `[lib.bio]` on rasayan 2.0.1): the default
coupling and a fresh fatigue state ticked at 300 W in 1/60 s steps, the state carried from call to call, alone and
with fatigue's update at 0.5 after each tick, as 1.2.0's tests drive the pair. 1.2.0 has no bench for the coupling.
Minimum of three runs on a quiet machine, `fk_biped_20` alongside at 4.26 µs. The coupling is binary64 in both tiers,
so the tiers run nearly the same code; the tick is arithmetic and calls (rasayan's exertion, guards and series step,
the energy left, the two multipliers), with no transcendental at this step size.

| Benchmark | f32 tier (ns) | f64 tier (ns) |
|---|---|---|
| metabolic_coupling_tick | 170 | 179 |
| metabolic_coupling_tick_fatigue | 310 | 333 |

## Cyrius only: the allometric predictors (M2b)

`tests/allometry.bcyr` and its transformed twin, 2026-12-03 (M2b part 1): `allometry_predict_8`, the eight predictors
of the mammalian preset at 70 kg, folded into a sum. 1.2.0 has no predictor bench. Each predictor is a correctly
rounded binary64 pow and a product, an f64 island in both tiers, so the tiers run the same code.

| Benchmark | f32 tier (ns) | f64 tier (ns) |
|---|---|---|
| allometry_predict_8 | 1,104 | 1,094 |

## Cyrius only: the vector layer (M1b)

glam's operations have no bench in sharira 1.2.0; in Rust they inline into their callers, so there is no Rust figure
to set beside these. `tests/vecmath.bcyr` and its transformed twin, 2026-12-02 (M1b part 2), in ns per call including
the loop, each the minimum of three runs:

| Operation | f32 tier | f64 tier | Above the floor (f32) |
|---|---|---|---|
| the Vec3 loop's floor: two records' addresses and loads | 9 | 9 | — |
| `Vec3::add` | 14 | 14 | 5 |
| `Vec3::dot` | 14 | 14 | 5 |
| `Vec3::cross` | 18 | 18 | 9 |
| `Vec3::length` | 18 | 16 | 9 |
| `Vec3::normalize` | 26 | 23 | 17 |
| `Vec3::try_normalize` | 31 | 33 | 22 |
| `Vec3::normalize_or_zero` | 31 | 32 | 22 |
| the Quat and Mat4 loop's floor: six records' addresses and three loads | 24 | 24 | — |
| `Quat * Quat` | 45 | 44 | 21 |
| `Quat * Vec3` (`rotate`) | 52 | 52 | 28 |
| `Quat::from_axis_angle` (one `sin_cos`) | 152 | 135 | 128 |
| `Quat::from_euler` (three `sin_cos`) | 417 | 375 | 393 |
| `Quat::to_euler` (three `atan2`) | 410 | 384 | 386 |
| `Quat::slerp` (`acos_approx`, three `sin`) | 367 | 436 | 343 |
| `Quat::from_mat3` | 49 | 46 | 25 |
| `Mat3::from_quat` | 45 | 45 | 21 |
| `Mat4::from_rotation_translation` | 49 | 48 | 25 |
| `Mat4 * Mat4` | 116 | 110 | 92 |
| `Mat4::transform_point3` | 39 | 39 | 15 |

The transcendental operations cost what their correctly rounded primitives cost (P9: 72–162 ns each at binary32,
45–141 at binary64); binary32 pays for the midpoint test on top of the binary64 value. The f64 tier's `slerp` takes
the correctly rounded `acos` where the f32 tier evaluates glam's polynomial. `Mat4 * Mat4` costs what P9 measured at
M0 (111 ns above the floor).

**Bit-identical speedups.** The normalizations write glam's `dot` and `length_recip` out in one body instead of nesting
four calls, with the same bits (every `vecmath` row unchanged): `normalize` 38 → 23 ns a call (A/B, M1b part 2). Part
1's first figures for it (79 → 53 ns, loop included) were taken at the lower clock. A second rewrite, reaching
`Mat4 * Mat4`'s columns through the layout helpers instead of two-level field paths (`a.x_axis.x`), was slower (167
against 118 ns in the A/B) and was not kept.

**What the numbers are.** At cyrius 6.7.18 each float operation cost about 11 instructions, every operand moved between
a general register and XMM (P9's disassembly, port plan §3.4); since 6.7.23 that is so only at a statement's edges.
Every function call costs about 3 ns. glam's operations are
a handful of instructions each once inlined.

**`Mat4 * Mat4` on `f32v4` lanes (M1b part 4, not kept).** glam's column-major product sums each lane as the scalar
path does, so packed lanes give the same bits. `scripts/probes/p9_f32v4.bcyr` times four forms over 1,024 transforms
in eight alternating windows of 10⁶ products each (`taskset -c 3`, 2026-12-03). All four agree bit for bit on
1,052,672 products:

| Form | ns per product |
|---|---|
| scalar (`shar_mat4_mul`, kept) | 105–108 |
| `f32v_mul` + `f32v_add`, 4 lanes per column | 302–306 |
| `f32v_mul` + `f32v_fmadd` (mulps then addps) | 273–276 |
| 16-lane `f32v_mul` + `f32v_add`, all columns at once | 714 |

Building the packed operands (four stores per splat, every builtin through memory) cost more than the packed
arithmetic saved. The numbers went to cyrius's issue on lane costs (port-parity.md §17), which 6.7.23 answered on x86: a
fifth form, on typed `f32v4` locals, takes 3 to 33 % less than the scalar one there (§53). It is still not taken.
