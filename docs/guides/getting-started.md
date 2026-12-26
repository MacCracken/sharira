# Using sharira

sharira defines bodies: bones, joints, muscles, poses, gaits and their biomechanics. This guide shows the common tasks
in Cyrius. [`docs/examples/basic.cyr`](../examples/basic.cyr) is a complete program; coming from the Rust crate, read
the [migration guide](migration-2.0.md) first.

## Install

```toml
[deps]
stdlib = ["log", "sakshi", "bayan", "result", "ganita", "math", "string", "atomic", "io", "str", "float_text", "fmt",
    "freelist", "sort"]

[deps.sharira]
git = "https://github.com/MacCracken/sharira.git"
tag = "2.2.0"
modules = ["dist/sharira.cyr"]

[build]
dce = true          # a program carries only the functions it calls
```

It needs cyrius 6.7.23 or later. `cyrius deps` vendors it; your sources call `shar_*` with no include. For the
bioenergetics coupling, take `dist/sharira-bio.cyr` instead and declare rasayan 2.1.0 (`dist/rasayan.cyr`) before it.
For the f64 tier take `dist/sharira-f64.cyr` (or `dist/sharira-bio64.cyr`), and for both tiers in one program
`dist/sharira-dual.cyr` ([Precision](#precision), below).

## Two rules first

**Bind every f32 result to a typed f32.** A function returning an f32 returns its bits in an i64:

```cyrius
var mass: f32 = shar_skeleton_total_mass(&skeleton);
```

**Structures go into storage you own, and what owns memory has a `_drop`.** Builders write through an out pointer and
return a `Result` (`var t, e = …; if (t == Err) { … }`); `shar_<type>_drop` frees what a structure owns and can be
called twice.

## A skeleton and its world transforms

```cyrius
var skeleton: SharSkeleton;
var t, e = shar_skeleton_new(&skeleton, "leg", 3);
var b: SharBone;
var at: SharVec3;
shar_bone_new(&b, 0, "pelvis", 6, f32_from(0.2), f32_from(10.0), SHAR_BONE_NONE);
var t0, e0 = shar_skeleton_add_bone(&skeleton, &b);       # copies the bone and its name
shar_bone_new(&b, 1, "femur", 5, f32_from(0.45), f32_from(4.0), 0);
shar_vec3_new(&at, f32_from(0.1), f32_from(-0.1), f32_from(0.0));
shar_bone_with_position(&b, &at);
var t1, e1 = shar_skeleton_add_bone(&skeleton, &b);
shar_bone_new(&b, 2, "tibia", 5, f32_from(0.4), f32_from(3.0), 1);
shar_vec3_new(&at, f32_from(0.0), f32_from(-0.45), f32_from(0.0));
shar_bone_with_position(&b, &at);
var t2, e2 = shar_skeleton_add_bone(&skeleton, &b);
var tv, ev = shar_skeleton_validate(&skeleton);           # ids, parent order, cycles, finite values

var pose: SharPose;
var tp, ep = shar_pose_rest(&pose, 3);
var wt: SharWorldTransforms;
shar_world_transforms_init(&wt);                          # set up once, reuse every frame
var root: SharVec3;
var rot: SharQuat;
shar_vec3_zero(&root);
shar_quat_identity(&rot);
var tf, ef = shar_forward_kinematics(&wt, &skeleton, &pose, &root, &rot);
var knee: SharVec3;
if (shar_world_transforms_position(&knee, &wt, 1) == 1) { … }
```

A bone's ID equal to its index makes lookups O(1). FK allocates only when a skeleton outgrows the transforms.

## Inverse kinematics

On the leg above, the knee and the ankle reach for a goal. A chain from the skeleton may not exist, and a solve may
find the goal out of reach, so each says so:

```cyrius
var goal: SharVec3;
var pole: SharVec3;
shar_vec3_new(&goal, f32_from(0.3), f32_from(-0.7), f32_from(0.2));
shar_vec3_new(&pole, f32_from(0.0), f32_from(0.0), f32_from(1.0));    # the knee bends toward +z
var chain: SharIKChain;
var tc, found = shar_ik_chain_from_skeleton(&chain, &skeleton, 1, 2);   # Ok(1), or Ok(0): no such chain
if (is_ok(tc) == 1 && found == 1) {
    var target: SharIKTarget;
    shar_ik_target_new(&target, &goal, 0, &pole);          # no orientation; a pole the knee bends toward
    var ts, solved = shar_solve_two_bone(&pose, &chain, &target, &skeleton, &root, &rot);   # Ok(0): out of reach
    var tf2, solved2 = shar_solve_fabrik(&pose, &chain, &target, &skeleton, &root, &rot, 10, f32_from(0.001));
    shar_ik_chain_drop(&chain);
}
shar_world_transforms_drop(&wt);
shar_pose_drop(&pose);
```

Both solvers write a pose (set up with `shar_pose_rest`) and allocate nothing once their scratch has grown. On
`Ok(0)` a chain or pose is left as it was, so drop only what was built.

## A body

`SharBody` holds a skeleton (moved in), its pose, joints and muscles, and caches FK and the center of mass:

```cyrius
var body: SharBody;
var tb, eb = shar_body_new(&body, &skeleton);              # skeleton is now empty
var kj: SharJoint;
shar_joint_human_knee(&kj, 1, 2);
var tj, ej = shar_body_add_joint(&body, &kj);
var tu, eu = shar_body_update(&body, &root, &rot);
var com: SharVec3;
if (shar_body_center_of_mass(&com, &body) == 1) { … }
var tk, clamped = shar_body_constrain_pose(&body);         # joints' limits on the pose
shar_body_drop(&body);
```

## Muscles and fatigue

```cyrius
var quad: SharMuscle;
shar_muscle_new(&quad, "quadriceps", 10, 1, 2, SHAR_MUSCLE_GROUP_EXTENSOR, f32_from(5000.0), f32_from(0.3));
shar_muscle_set_excitation(&quad, f32_from(1.0));
shar_muscle_update_activation(&quad, f32_from(0.016));    # first-order activation dynamics
var f: f32 = shar_muscle_force_at(&quad, f32_from(0.3), f32_from(-3.0));   # Hill: length, velocity

var fatigue: SharFatigueState;
shar_fatigue_state_fresh(&fatigue);
shar_fatigue_state_update(&fatigue, f32_from(0.5), f32_from(0.016));
var hold: f32 = shar_fatigue_state_time_to_exhaustion(&fatigue, f32_from(0.5));
```

## Gaits

```cyrius
var walk: SharGait;
var tw, ew = shar_gait_human_walk(&walk);
var phase = shar_gait_limb_phase(&walk, 0, f32_from(0.8));           # SHAR_GAIT_PHASE_SWING
var c: SharGaitController;
var tc, ec = shar_gait_controller_bipedal_default(&c);
shar_gait_controller_set_speed(&c, f32_from(3.0));
shar_gait_controller_update(&c, f32_from(0.016));
var scratch: SharGait;
var tg, g = shar_gait_controller_current_gait(&c, &scratch);  # the controller's gait, or the blend in scratch
shar_gait_drop(&scratch);
shar_gait_controller_drop(&c);
```

## Balance

`shar_center_of_mass`, `shar_ground_reaction_force(_per_limb)`, `shar_cost_of_transport`, `shar_support_polygon`
(the convex hull of ground contacts, into your array), `shar_zero_moment_point` and `shar_stability_margin`.

## Scaling and variation

`shar_allometric_skeleton(&out, mass_kg, SHAR_BODY_PLAN_QUADRUPED, &params)` builds a skeleton from a body mass
(`shar_allometric_params_mammalian(&params)` or `_avian`). Allometry computes in f64, as 1.2.0 does, so `mass_kg` is an
f64: pass `70.1`, not `f32_from(70.1)`, which is the binary32 nearest it. `shar_apply_morphology(&out, &skeleton,
&morph)` scales a skeleton by a morphology (`shar_morphology_heavy`, `_random(seed, variance)`, …).

## Visualization for soorat

`shar_skeleton_visualization_from_skeleton`, `_add_joints`, `shar_muscle_overlay_from_muscles`,
`shar_gait_cycle_visualization_from_gait` and `shar_body_plan_visualization_from_body_plan` build soorat's data
structures; each has JSON and Debug, and DCE drops them from a program that never calls them.

## JSON, Debug and equality

Every type reads and writes serde_json's text, byte-compatible with 1.x, and writes Rust's `{:?}` / `{:#?}`, into a
buffer you own:

```cyrius
var hdr[24];
var buf[4096];
var sb = shar_sb_on(&hdr, &buf, 4096);       # never grows, never allocates
var n = shar_gait_to_json(sb, &walk);
var copy: SharGait;
var tr, er = shar_gait_from_json(&buf, n, &copy);   # SHAR_ERR_DESERIALIZE for what serde refuses
if (is_ok(tr) == 1) { shar_gait_drop(&copy); }      # a refused read leaves copy as it was
shar_gait_drop(&walk);
```

`shar_<type>_eq` is the derived `PartialEq`: floats by IEEE `==`.

## Errors and logging

Nothing in the library aborts. A failure is a `SHAR_ERR_*` code (`shar_error_name(code)`, `shar_error_message(code)`)
and, for the detail, a log event. `shar_log_init()` reads `SHARIRA_LOG` (`warn` by default; `sharira=debug`,
`trace`, `off`, …) and sets the level of sakshi, which every AGNOS library on sakshi shares.

## Memory and threads

Owned structures take their storage from the freelist and give it back in `_drop`; text writers never allocate. The
hot paths (FK, the body update, both IK solvers, gait and fatigue updates, muscle force) allocate nothing per call.
The library's shared state is the log level and the IK scratch pool (claimed by atomic compare-and-swap), so separate
structures can be used from separate threads; one structure is not internally locked.

## Precision

Everything above is the f32 tier, 1.2.0's types; allometry, the bridges and the bioenergetics coupling compute in f64
as 1.2.0 does. Since 2.1.0 the f64 tier runs every function in binary64. Its names carry `64` (`shar64_*`,
`Shar64Skeleton`, `SHAR64_*` floats), it takes and returns plain f64, and the enums, error codes and logging are the
f32 tier's:

```cyrius
var skeleton: Shar64Skeleton;
var t, e = shar64_skeleton_new(&skeleton, "leg", 3);
var b: Shar64Bone;
shar64_bone_new(&b, 0, "pelvis", 6, 0.2, 10.0, SHAR_BONE_NONE);
var t0, e0 = shar64_skeleton_add_bone(&skeleton, &b);
var mass: f64 = shar64_skeleton_total_mass(&skeleton);
```

Every result is correctly rounded and the same on every target, in either tier. Simulations that run for days of
simulated time, step fatigue at frame rate, or solve IK below about 10⁻⁷ m want the f64 tier; the
[precision guide](precision.md) gives the measurements, and shows how to keep a long clock on the f32 tier.
[`docs/examples/dual.cyr`](../examples/dual.cyr) builds the same leg in both.
