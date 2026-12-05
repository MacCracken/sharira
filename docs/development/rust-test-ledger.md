# Rust-test ledger

> **Generated** by `python3 -I -B scripts/rust_test_ledger.py .`; `--check` gates it (port plan §6.2). Every
> test of the frozen Rust spec (`rust-old/`, sharira 1.2.0) ports to a Cyrius test whose doc comment names it
> (`# rust <file>: <test>`), at its module's milestone: its unit and integration tests by fn name, its doc tests as
> `doc <item>`. Nothing is deferred: a test not ported yet is one whose milestone hasn't come, or one a later part
> of its milestone ports (listed below). The golden corpus (`tests/golden/`) checks every ported function on its
> grid besides. The example (`rust-old/examples/basic.rs`) ports at M7 as `docs/examples/basic.cyr`.

**244 Rust tests** (242 unit and integration, 2 doc): 243 ported, 1 at a later part of their milestone; none left.

| Rust file | Tests | Doc tests | Ported | Due, unported | Later part | Later (milestone) |
|---|---:|---:|---:|---:|---:|---|
| `src/allometry.rs` | 14 | 0 | 14 | 0 | 0 | — |
| `src/bioenergetics.rs` | 7 | 0 | 7 | 0 | 0 | — |
| `src/biomechanics.rs` | 19 | 0 | 19 | 0 | 0 | — |
| `src/body.rs` | 10 | 0 | 10 | 0 | 0 | — |
| `src/bridge.rs` | 19 | 0 | 19 | 0 | 0 | — |
| `src/error.rs` | 1 | 0 | 1 | 0 | 0 | — |
| `src/fatigue.rs` | 19 | 1 | 20 | 0 | 0 | — |
| `src/gait.rs` | 33 | 0 | 33 | 0 | 0 | — |
| `src/ik.rs` | 21 | 0 | 21 | 0 | 0 | — |
| `src/integration/soorat.rs` | 10 | 0 | 9 | 0 | 1 | — |
| `src/joint.rs` | 14 | 0 | 14 | 0 | 0 | — |
| `src/kinematics.rs` | 9 | 0 | 9 | 0 | 0 | — |
| `src/logging.rs` | 1 | 1 | 2 | 0 | 0 | — |
| `src/morphology.rs` | 11 | 0 | 11 | 0 | 0 | — |
| `src/muscle.rs` | 22 | 0 | 22 | 0 | 0 | — |
| `src/pose.rs` | 8 | 0 | 8 | 0 | 0 | — |
| `src/preset.rs` | 6 | 0 | 6 | 0 | 0 | — |
| `src/skeleton.rs` | 12 | 0 | 12 | 0 | 0 | — |
| `tests/integration.rs` | 6 | 0 | 6 | 0 | 0 | — |
| **Total** | **242** | **2** | **243** | **0** | **1** | |

## Due at a later part of their milestone

| Rust test | Ported at |
|---|---|
| `src/integration/soorat.rs` `body_plan_serializes` | M6 part 2b (with the JSON) |

## Where each is ported

| Rust test | Cyrius test |
|---|---|
| `src/allometry.rs` `allometric_skeleton_biped` | `tests/allometry.tcyr` `generated` |
| `src/allometry.rs` `allometric_skeleton_quadruped` | `tests/allometry.tcyr` `generated` |
| `src/allometry.rs` `avian_params_differ_from_mammalian` | `tests/allometry.tcyr` `kleiber_and_birds` |
| `src/allometry.rs` `generated_skeletons_are_valid` | `tests/allometry.tcyr` `every_plan` |
| `src/allometry.rs` `heart_rate_decreases_with_mass` | `tests/allometry.tcyr` `rates` |
| `src/allometry.rs` `invalid_mass_yields_zero_not_nan` | `tests/allometry.tcyr` `invalid_skeleton_masses` |
| `src/allometry.rs` `mammalian_bone_length_scales` | `tests/allometry.tcyr` `sizes` |
| `src/allometry.rs` `metabolic_rate_matches_kleiber` | `tests/allometry.tcyr` `kleiber_and_birds` |
| `src/allometry.rs` `muscle_force_scales_sublinearly` | `tests/allometry.tcyr` `sizes` |
| `src/allometry.rs` `scale_skeleton_doubles_size` | `tests/allometry.tcyr` `scaling` |
| `src/allometry.rs` `scale_skeleton_preserves_hierarchy` | `tests/allometry.tcyr` `scaling` |
| `src/allometry.rs` `stride_frequency_decreases_with_mass` | `tests/allometry.tcyr` `rates` |
| `src/allometry.rs` `walking_speed_reasonable` | `tests/allometry.tcyr` `rates` |
| `src/allometry.rs` `zero_mass_returns_zero` | `tests/allometry.tcyr` `invalid_masses` |
| `src/bioenergetics.rs` `test_atp_demand_scales_with_power` | `tests/bioenergetics.tcyr` `basics` |
| `src/bioenergetics.rs` `test_default_metabolic_coupling` | `tests/bioenergetics.tcyr` `basics` |
| `src/bioenergetics.rs` `test_energy_depletes_under_exertion` | `tests/bioenergetics.tcyr` `ticks` |
| `src/bioenergetics.rs` `test_invalid_tick_is_noop` | `tests/bioenergetics.tcyr` `ticks` |
| `src/bioenergetics.rs` `test_met_from_activity` | `tests/bioenergetics.tcyr` `basics` |
| `src/bioenergetics.rs` `test_recovery_slowed_when_anaerobic` | `tests/bioenergetics.tcyr` `ticks` |
| `src/bioenergetics.rs` `test_tick_modulates_fatigue_rates` | `tests/bioenergetics.tcyr` `ticks` |
| `src/biomechanics.rs` `balance_stable` | `tests/biomechanics.tcyr` `forces` |
| `src/biomechanics.rs` `balance_unstable` | `tests/biomechanics.tcyr` `forces` |
| `src/biomechanics.rs` `com_empty_returns_zero` | `tests/biomechanics.tcyr` `mass_center` |
| `src/biomechanics.rs` `com_two_equal_masses` | `tests/biomechanics.tcyr` `mass_center` |
| `src/biomechanics.rs` `com_weighted` | `tests/biomechanics.tcyr` `mass_center` |
| `src/biomechanics.rs` `cot_walking` | `tests/biomechanics.tcyr` `forces` |
| `src/biomechanics.rs` `grf_per_limb_shares_load` | `tests/biomechanics.tcyr` `forces` |
| `src/biomechanics.rs` `grf_walking` | `tests/biomechanics.tcyr` `forces` |
| `src/biomechanics.rs` `stability_margin_centered` | `tests/biomechanics.tcyr` `stability` |
| `src/biomechanics.rs` `stability_margin_empty_polygon` | `tests/biomechanics.tcyr` `stability` |
| `src/biomechanics.rs` `stability_margin_on_edge` | `tests/biomechanics.tcyr` `stability` |
| `src/biomechanics.rs` `stability_margin_outside` | `tests/biomechanics.tcyr` `stability` |
| `src/biomechanics.rs` `stability_margin_outside_is_euclidean` | `tests/biomechanics.tcyr` `stability` |
| `src/biomechanics.rs` `support_polygon_empty` | `tests/biomechanics.tcyr` `polygons` |
| `src/biomechanics.rs` `support_polygon_quad` | `tests/biomechanics.tcyr` `polygons` |
| `src/biomechanics.rs` `support_polygon_with_interior_points` | `tests/biomechanics.tcyr` `polygons` |
| `src/biomechanics.rs` `zmp_freefall_returns_none` | `tests/biomechanics.tcyr` `zmp` |
| `src/biomechanics.rs` `zmp_stationary` | `tests/biomechanics.tcyr` `zmp` |
| `src/biomechanics.rs` `zmp_with_acceleration` | `tests/biomechanics.tcyr` `zmp` |
| `src/body.rs` `add_joint_and_muscle` | `tests/body.tcyr` `joints_and_muscles` |
| `src/body.rs` `bone_positions_match_fk` | `tests/body.tcyr` `positions` |
| `src/body.rs` `com_is_weighted_average` | `tests/body.tcyr` `positions` |
| `src/body.rs` `constrain_pose_clamps_violations` | `tests/body.tcyr` `constraints` |
| `src/body.rs` `constrain_pose_no_op_when_valid` | `tests/body.tcyr` `constraints` |
| `src/body.rs` `new_body_not_updated` | `tests/body.tcyr` `updates` |
| `src/body.rs` `pose_changes_bone_positions` | `tests/body.tcyr` `positions` |
| `src/body.rs` `pose_mut_invalidates` | `tests/body.tcyr` `positions` |
| `src/body.rs` `set_pose_invalidates` | `tests/body.tcyr` `updates` |
| `src/body.rs` `update_computes_transforms` | `tests/body.tcyr` `updates` |
| `src/bridge.rs` `activation_heat` | `tests/bridge.tcyr` `heat` |
| `src/bridge.rs` `bmr_human` | `tests/bridge.tcyr` `heat` |
| `src/bridge.rs` `bmr_zero` | `tests/bridge.tcyr` `heat` |
| `src/bridge.rs` `bone_yield_cortical` | `tests/bridge.tcyr` `materials` |
| `src/bridge.rs` `bone_youngs_cortical` | `tests/bridge.tcyr` `materials` |
| `src/bridge.rs` `box_inertia_cube` | `tests/bridge.tcyr` `inertias` |
| `src/bridge.rs` `box_inertia_long_axis_is_y` | `tests/bridge.tcyr` `inertias` |
| `src/bridge.rs` `bsa_human` | `tests/bridge.tcyr` `heat` |
| `src/bridge.rs` `constraint_torque_spring` | `tests/bridge.tcyr` `torques` |
| `src/bridge.rs` `cylinder_inertia` | `tests/bridge.tcyr` `inertias` |
| `src/bridge.rs` `damping_torque` | `tests/bridge.tcyr` `torques` |
| `src/bridge.rs` `grf_vector` | `tests/bridge.tcyr` `inertias` |
| `src/bridge.rs` `limb_force_biped` | `tests/bridge.tcyr` `torques` |
| `src/bridge.rs` `limb_force_zero_limbs` | `tests/bridge.tcyr` `torques` |
| `src/bridge.rs` `muscle_heat` | `tests/bridge.tcyr` `heat` |
| `src/bridge.rs` `muscle_torque` | `tests/bridge.tcyr` `torques` |
| `src/bridge.rs` `radiation_positive` | `tests/bridge.tcyr` `heat` |
| `src/bridge.rs` `tendon_stress` | `tests/bridge.tcyr` `materials` |
| `src/bridge.rs` `tendon_stress_zero_area` | `tests/bridge.tcyr` `materials` |
| `src/error.rs` `error_display` | `tests/error.tcyr` `error_display` |
| `src/fatigue.rs` `active_pool_tracks_target_load` | `tests/fatigue.tcyr` `stepping` |
| `src/fatigue.rs` `conservation` | `tests/fatigue.tcyr` `stepping` |
| `src/fatigue.rs` `custom_rates` | `tests/fatigue.tcyr` `capacity` |
| `src/fatigue.rs` `doc FatigueState` | `tests/fatigue.tcyr` `doc_fatigue_state` |
| `src/fatigue.rs` `fresh_state_full_capacity` | `tests/fatigue.tcyr` `capacity` |
| `src/fatigue.rs` `higher_activation_fatigues_faster` | `tests/fatigue.tcyr` `capacity` |
| `src/fatigue.rs` `is_fatigued_threshold` | `tests/fatigue.tcyr` `capacity` |
| `src/fatigue.rs` `large_dt_stable` | `tests/fatigue.tcyr` `stepping` |
| `src/fatigue.rs` `light_load_is_sustainable` | `tests/fatigue.tcyr` `stepping` |
| `src/fatigue.rs` `nan_inputs_are_ignored` | `tests/fatigue.tcyr` `stepping` |
| `src/fatigue.rs` `negative_dt_no_change` | `tests/fatigue.tcyr` `stepping` |
| `src/fatigue.rs` `recovery_at_rest` | `tests/fatigue.tcyr` `capacity` |
| `src/fatigue.rs` `reset_restores_fresh` | `tests/fatigue.tcyr` `capacity` |
| `src/fatigue.rs` `serde_roundtrip` | `tests/fatigue.tcyr` `text` |
| `src/fatigue.rs` `sustained_effort_reduces_capacity` | `tests/fatigue.tcyr` `capacity` |
| `src/fatigue.rs` `time_to_exhaustion_edge_cases` | `tests/fatigue.tcyr` `endurance` |
| `src/fatigue.rs` `time_to_exhaustion_follows_endurance_curve` | `tests/fatigue.tcyr` `endurance` |
| `src/fatigue.rs` `time_to_exhaustion_matches_simulation` | `tests/fatigue.tcyr` `endurance` |
| `src/fatigue.rs` `time_to_exhaustion_zero_demand` | `tests/fatigue.tcyr` `endurance` |
| `src/fatigue.rs` `zero_dt_no_change` | `tests/fatigue.tcyr` `stepping` |
| `src/gait.rs` `all_presets_valid` | `tests/gait.tcyr` `presets` |
| `src/gait.rs` `bipedal_default_preset` | `tests/gait.tcyr` `presetting` |
| `src/gait.rs` `blend_different_limb_counts` | `tests/gait.tcyr` `blending` |
| `src/gait.rs` `blend_endpoints` | `tests/gait.tcyr` `blending` |
| `src/gait.rs` `blend_midpoint` | `tests/gait.tcyr` `blending` |
| `src/gait.rs` `blend_phase_offsets_take_shortest_arc` | `tests/gait.tcyr` `blending` |
| `src/gait.rs` `canter_right_lead_sequence` | `tests/gait.tcyr` `footfalls` |
| `src/gait.rs` `canter_speed` | `tests/gait.tcyr` `presets` |
| `src/gait.rs` `controller_current_gait_blended` | `tests/gait.tcyr` `controlling` |
| `src/gait.rs` `controller_ignores_invalid_dt` | `tests/gait.tcyr` `presetting` |
| `src/gait.rs` `controller_selects_run_at_high_speed` | `tests/gait.tcyr` `controlling` |
| `src/gait.rs` `controller_selects_walk_at_low_speed` | `tests/gait.tcyr` `controlling` |
| `src/gait.rs` `controller_transitions_smoothly` | `tests/gait.tcyr` `controlling` |
| `src/gait.rs` `controller_update_completes_transition` | `tests/gait.tcyr` `controlling` |
| `src/gait.rs` `controller_zero_duration_switches_instantly` | `tests/gait.tcyr` `presetting` |
| `src/gait.rs` `foot_placements_count` | `tests/gait.tcyr` `placements` |
| `src/gait.rs` `foot_placements_stance_on_ground` | `tests/gait.tcyr` `placements` |
| `src/gait.rs` `foot_placements_stay_on_ground_plane_for_tilted_heading` | `tests/gait.tcyr` `placements` |
| `src/gait.rs` `foot_placements_swing_elevated` | `tests/gait.tcyr` `placements` |
| `src/gait.rs` `gallop_faster_than_canter` | `tests/gait.tcyr` `presets` |
| `src/gait.rs` `gallop_four_beat` | `tests/gait.tcyr` `presets` |
| `src/gait.rs` `gallop_transverse_sequence` | `tests/gait.tcyr` `footfalls` |
| `src/gait.rs` `human_walk_speed` | `tests/gait.tcyr` `presets` |
| `src/gait.rs` `left_right_offset` | `tests/gait.tcyr` `phases` |
| `src/gait.rs` `limb_phase_handles_negative_time_and_bad_duration` | `tests/gait.tcyr` `phases` |
| `src/gait.rs` `offsets_are_touchdown_times` | `tests/gait.tcyr` `footfalls` |
| `src/gait.rs` `phase_helpers_wrap_any_input` | `tests/gait.tcyr` `blending` |
| `src/gait.rs` `quadruped_four_limbs` | `tests/gait.tcyr` `presets` |
| `src/gait.rs` `quadruped_walk_is_lateral_sequence` | `tests/gait.tcyr` `footfalls` |
| `src/gait.rs` `quadrupedal_default_preset` | `tests/gait.tcyr` `presetting` |
| `src/gait.rs` `run_faster_than_walk` | `tests/gait.tcyr` `presets` |
| `src/gait.rs` `stance_and_swing_alternate` | `tests/gait.tcyr` `phases` |
| `src/gait.rs` `trot_diagonal_pairs` | `tests/gait.tcyr` `presets` |
| `src/ik.rs` `chain_from_skeleton` | `tests/ik.tcyr` `chains` |
| `src/ik.rs` `chain_from_skeleton_invalid` | `tests/ik.tcyr` `chains` |
| `src/ik.rs` `chain_total_length` | `tests/ik.tcyr` `chains` |
| `src/ik.rs` `fabrik_converges_within_iterations` | `tests/ik.tcyr` `fabrik_basics` |
| `src/ik.rs` `fabrik_downward_leg_under_rotated_root` | `tests/ik.tcyr` `fabrik_leg_and_allometric` |
| `src/ik.rs` `fabrik_fk_round_trip` | `tests/ik.tcyr` `fabrik_basics` |
| `src/ik.rs` `fabrik_on_allometric_skeleton` | `tests/ik.tcyr` `fabrik_leg_and_allometric` |
| `src/ik.rs` `fabrik_orientation_constraint` | `tests/ik.tcyr` `fabrik_edges` |
| `src/ik.rs` `fabrik_reaches_target` | `tests/ik.tcyr` `fabrik_basics` |
| `src/ik.rs` `fabrik_respects_joint_limits` | `tests/ik.tcyr` `fabrik_edges` |
| `src/ik.rs` `fabrik_unreachable` | `tests/ik.tcyr` `fabrik_basics` |
| `src/ik.rs` `from_skeleton_terminates_on_cycle` | `tests/ik.tcyr` `chains` |
| `src/ik.rs` `malformed_chains_do_not_panic` | `tests/ik.tcyr` `fabrik_edges` |
| `src/ik.rs` `two_bone_downward_leg_under_rotated_root` | `tests/ik.tcyr` `two_bone_leg_and_limits` |
| `src/ik.rs` `two_bone_fk_round_trip` | `tests/ik.tcyr` `two_bone_basics` |
| `src/ik.rs` `two_bone_pole_vector_sets_bend_side` | `tests/ik.tcyr` `two_bone_poles` |
| `src/ik.rs` `two_bone_reaches_target` | `tests/ik.tcyr` `two_bone_basics` |
| `src/ik.rs` `two_bone_unreachable` | `tests/ik.tcyr` `two_bone_basics` |
| `src/ik.rs` `two_bone_with_joint_limits` | `tests/ik.tcyr` `two_bone_leg_and_limits` |
| `src/ik.rs` `two_bone_with_pole_vector` | `tests/ik.tcyr` `two_bone_poles` |
| `src/ik.rs` `two_bone_wrong_chain_length` | `tests/ik.tcyr` `two_bone_basics` |
| `src/integration/soorat.rs` `body_plan_aquatic` | `tests/soorat.tcyr` `body_plans` |
| `src/integration/soorat.rs` `body_plan_avian` | `tests/soorat.tcyr` `body_plans` |
| `src/integration/soorat.rs` `body_plan_biped` | `tests/soorat.tcyr` `body_plans` |
| `src/integration/soorat.rs` `gait_cycle_human_walk` | `tests/soorat.tcyr` `gaits` |
| `src/integration/soorat.rs` `gait_cycle_quadruped_trot` | `tests/soorat.tcyr` `gaits` |
| `src/integration/soorat.rs` `muscle_overlay_manual` | `tests/soorat.tcyr` `manual` |
| `src/integration/soorat.rs` `muscle_overlay_uses_attachment_offsets` | `tests/soorat.tcyr` `muscles` |
| `src/integration/soorat.rs` `skeleton_viz_manual` | `tests/soorat.tcyr` `manual` |
| `src/integration/soorat.rs` `skeleton_viz_segments_span_each_bone` | `tests/soorat.tcyr` `segments` |
| `src/joint.rs` `axis_clamp_never_panics` | `tests/joint.tcyr` `axis_limits` |
| `src/joint.rs` `axis_limit_clamp` | `tests/joint.tcyr` `axis_limits` |
| `src/joint.rs` `axis_range` | `tests/joint.tcyr` `axis_limits` |
| `src/joint.rs` `clamp_rotation_exceeds_limits` | `tests/joint.tcyr` `clamping` |
| `src/joint.rs` `clamp_rotation_within_limits` | `tests/joint.tcyr` `clamping` |
| `src/joint.rs` `fixed_joint_allows_no_rotation` | `tests/joint.tcyr` `joints` |
| `src/joint.rs` `free_limits_no_clamping` | `tests/joint.tcyr` `clamping` |
| `src/joint.rs` `hinge_limits` | `tests/joint.tcyr` `types_and_presets` |
| `src/joint.rs` `joint_clamp_delegates_to_limits` | `tests/joint.tcyr` `joints` |
| `src/joint.rs` `joint_dof` | `tests/joint.tcyr` `types_and_presets` |
| `src/joint.rs` `knee_is_hinge` | `tests/joint.tcyr` `types_and_presets` |
| `src/joint.rs` `shoulder_is_ball` | `tests/joint.tcyr` `types_and_presets` |
| `src/joint.rs` `violation_positive_outside_limits` | `tests/joint.tcyr` `violations` |
| `src/joint.rs` `violation_zero_within_limits` | `tests/joint.tcyr` `violations` |
| `src/kinematics.rs` `empty_skeleton_produces_empty_transforms` | `tests/kinematics.tcyr` `rest_and_offset` |
| `src/kinematics.rs` `parent_stored_after_child_is_treated_as_root` | `tests/kinematics.tcyr` `sparse_and_unordered` |
| `src/kinematics.rs` `pose_rotation_affects_children` | `tests/kinematics.tcyr` `rotations` |
| `src/kinematics.rs` `rest_pose_preserves_local_transforms` | `tests/kinematics.tcyr` `rest_and_offset` |
| `src/kinematics.rs` `root_offset_shifts_all_bones` | `tests/kinematics.tcyr` `rest_and_offset` |
| `src/kinematics.rs` `root_rotation_rotates_entire_skeleton` | `tests/kinematics.tcyr` `rotations` |
| `src/kinematics.rs` `rotation_extraction` | `tests/kinematics.tcyr` `rotations` |
| `src/kinematics.rs` `sparse_ids_resolve_parents` | `tests/kinematics.tcyr` `sparse_and_unordered` |
| `src/kinematics.rs` `world_com_at_rest` | `tests/kinematics.tcyr` `center_of_mass` |
| `src/logging.rs` `doc try_init` | `tests/logging.tcyr` `doc_try_init` |
| `src/logging.rs` `repeated_init_does_not_panic` | `tests/logging.tcyr` `repeated_init_does_not_panic` |
| `src/morphology.rs` `compact_shorter_bones` | `tests/morphology.tcyr` `builds` |
| `src/morphology.rs` `heavy_increases_mass` | `tests/morphology.tcyr` `builds` |
| `src/morphology.rs` `identity_preserves_skeleton` | `tests/morphology.tcyr` `identity_and_hierarchy` |
| `src/morphology.rs` `lean_decreases_mass` | `tests/morphology.tcyr` `builds` |
| `src/morphology.rs` `per_bone_override` | `tests/morphology.tcyr` `overrides` |
| `src/morphology.rs` `preserves_hierarchy` | `tests/morphology.tcyr` `identity_and_hierarchy` |
| `src/morphology.rs` `presets_have_names` | `tests/morphology.tcyr` `names_and_clone` |
| `src/morphology.rs` `random_bounded` | `tests/morphology.tcyr` `randoms` |
| `src/morphology.rs` `random_produces_variation` | `tests/morphology.tcyr` `randoms` |
| `src/morphology.rs` `tall_increases_lengths` | `tests/morphology.tcyr` `builds` |
| `src/morphology.rs` `zero_variance_is_identity` | `tests/morphology.tcyr` `randoms` |
| `src/muscle.rs` `activation_clamps` | `tests/muscle.tcyr` `activation` |
| `src/muscle.rs` `activation_dynamics_deactivation_slower` | `tests/muscle.tcyr` `activation` |
| `src/muscle.rs` `activation_dynamics_reaches_excitation` | `tests/muscle.tcyr` `activation` |
| `src/muscle.rs` `activation_dynamics_stable_large_dt` | `tests/muscle.tcyr` `activation` |
| `src/muscle.rs` `active_force_decreases_when_stretched` | `tests/muscle.tcyr` `forces` |
| `src/muscle.rs` `flexor_extensor_antagonist` | `tests/muscle.tcyr` `antagonists` |
| `src/muscle.rs` `force_velocity_continuous_and_monotonic` | `tests/muscle.tcyr` `velocity` |
| `src/muscle.rs` `force_velocity_lengthening_increases_force` | `tests/muscle.tcyr` `velocity` |
| `src/muscle.rs` `force_velocity_never_negative` | `tests/muscle.tcyr` `velocity` |
| `src/muscle.rs` `force_velocity_shortening_reduces_force` | `tests/muscle.tcyr` `velocity` |
| `src/muscle.rs` `max_force_at_rest_length` | `tests/muscle.tcyr` `forces` |
| `src/muscle.rs` `moment_arm_perpendicular` | `tests/muscle.tcyr` `geometry` |
| `src/muscle.rs` `moment_arm_zero_when_aligned` | `tests/muscle.tcyr` `geometry` |
| `src/muscle.rs` `nan_inputs_do_not_poison_state` | `tests/muscle.tcyr` `activation` |
| `src/muscle.rs` `passive_tension_when_stretched` | `tests/muscle.tcyr` `forces` |
| `src/muscle.rs` `pennation_reduces_force` | `tests/muscle.tcyr` `forces` |
| `src/muscle.rs` `same_group_not_antagonist` | `tests/muscle.tcyr` `antagonists` |
| `src/muscle.rs` `tendon_force_increases_with_stretch` | `tests/muscle.tcyr` `tendon` |
| `src/muscle.rs` `tendon_force_linear_region_is_finite_and_continuous` | `tests/muscle.tcyr` `tendon` |
| `src/muscle.rs` `tendon_force_slack` | `tests/muscle.tcyr` `tendon` |
| `src/muscle.rs` `with_attachments_builder` | `tests/muscle.tcyr` `geometry` |
| `src/muscle.rs` `zero_activation_no_force` | `tests/muscle.tcyr` `forces` |
| `src/pose.rs` `auto_resize_on_set` | `tests/pose.tcyr` `joints` |
| `src/pose.rs` `blend_endpoints` | `tests/pose.tcyr` `blending` |
| `src/pose.rs` `blend_midpoint` | `tests/pose.tcyr` `blending` |
| `src/pose.rs` `clear_joint` | `tests/pose.tcyr` `joints` |
| `src/pose.rs` `get_out_of_bounds_returns_identity` | `tests/pose.tcyr` `rest_poses` |
| `src/pose.rs` `get_unset_returns_identity` | `tests/pose.tcyr` `rest_poses` |
| `src/pose.rs` `rest_pose_is_identity` | `tests/pose.tcyr` `rest_poses` |
| `src/pose.rs` `set_and_get_joint` | `tests/pose.tcyr` `joints` |
| `src/preset.rs` `bipedal_two_legs` | `tests/preset.tcyr` `limbs` |
| `src/preset.rs` `bird_can_fly` | `tests/preset.tcyr` `movement` |
| `src/preset.rs` `fish_can_swim` | `tests/preset.tcyr` `movement` |
| `src/preset.rs` `hexapod_six_legs` | `tests/preset.tcyr` `limbs` |
| `src/preset.rs` `snake_many_joints` | `tests/preset.tcyr` `joint_counts` |
| `src/preset.rs` `snake_no_limbs` | `tests/preset.tcyr` `limbs` |
| `src/skeleton.rs` `bone_count` | `tests/skeleton.tcyr` `lookups` |
| `src/skeleton.rs` `bone_direction_follows_geometry` | `tests/skeleton.tcyr` `directions` |
| `src/skeleton.rs` `chain_to_root` | `tests/skeleton.tcyr` `chains` |
| `src/skeleton.rs` `chain_to_root_terminates_on_cycle` | `tests/skeleton.tcyr` `cycles` |
| `src/skeleton.rs` `find_bone_by_name` | `tests/skeleton.tcyr` `lookups` |
| `src/skeleton.rs` `get_bone_with_sparse_ids_falls_back_to_scan` | `tests/skeleton.tcyr` `chains` |
| `src/skeleton.rs` `root_chain_is_self` | `tests/skeleton.tcyr` `chains` |
| `src/skeleton.rs` `single_root` | `tests/skeleton.tcyr` `lookups` |
| `src/skeleton.rs` `spine_has_children` | `tests/skeleton.tcyr` `lookups` |
| `src/skeleton.rs` `total_mass` | `tests/skeleton.tcyr` `lookups` |
| `src/skeleton.rs` `validate_accepts_well_formed` | `tests/skeleton.tcyr` `validation` |
| `src/skeleton.rs` `validate_rejects_malformed` | `tests/skeleton.tcyr` `validation` |
| `tests/integration.rs` `biomechanics_edge_cases` | `tests/biomechanics.tcyr` `edge_cases` |
| `tests/integration.rs` `chain_to_root_traversal` | `tests/skeleton.tcyr` `integration_chain` |
| `tests/integration.rs` `full_body_assembly` | `tests/biomechanics.tcyr` `assembly` |
| `tests/integration.rs` `gait_presets_valid` | `tests/gait.tcyr` `integration` |
| `tests/integration.rs` `muscle_force_curve` | `tests/muscle.tcyr` `force_curve` |
| `tests/integration.rs` `serde_roundtrip` | `tests/gait.tcyr` `integration` |
