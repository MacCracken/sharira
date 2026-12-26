# Migrating from sharira 1.x (Rust) to 2.x (Cyrius)

sharira 2.0.0 is the Cyrius port of the Rust crate 1.2.0: the same modules, functions, formulas and JSON, with every
result correctly rounded and the same bits on every target. It keeps 1.2.0's types: bones, joints, muscles, poses,
gaits and every vector are f32, and allometry, the bridges and the bioenergetics coupling compute in f64 as before
(ADR 005). Since 2.1.0 an f64 version of everything (`shar64_*`) sits beside it; the
[precision guide](precision.md) says when to take it. Moving from 1.x, start with the f32 tier: it is 1.2.0's
contract. Rust users who don't move stay on crates.io sharira 1.2.x, which is frozen.

This guide covers what changes in your code. The full list of differences, with how each is tested, is
[ADR 002](../adr/002-port-api-divergences.md); the numbers 2.0.0 gives where 1.2.0's differ are
[ADR 005](../adr/005-two-precision-tiers-f32-first.md)'s class F (1) report.

## Depending on it

```toml
[deps]
stdlib = ["log", "sakshi", "bayan", "result", "ganita", "math", "string", "atomic", "io", "str", "float_text", "fmt",
    "freelist", "sort"]

[deps.sharira]
git = "https://github.com/MacCracken/sharira.git"
tag = "2.2.0"
modules = ["dist/sharira.cyr"]
```

The stdlib leaves are the bundle's (`dist/sharira.deps`), and they need cyrius 6.7.23 or later. 1.2.0's Cargo features
become bundles:

| Rust feature | Cyrius |
|---|---|
| *(default)* | `dist/sharira.cyr`, the `[lib]` bundle |
| `soorat-compat` | in `dist/sharira.cyr`: with `dce = true` in your manifest, a program that never calls the soorat builders carries none of their code (checked: the binary is byte-identical without them) |
| `logging` | in every bundle: `shar_log_init()` reads `SHARIRA_LOG` |
| `bioenergetics` | `dist/sharira-bio.cyr`, on rasayan 2.1.0: declare `[deps.rasayan]` (tag 2.1.0, `dist/rasayan.cyr`) before sharira |

The f64 tier, which 1.2.0 never had, has the same two bundles, `dist/sharira-f64.cyr` and `dist/sharira-bio64.cyr`.
`dist/sharira-dual.cyr` carries both tiers.

There is no `pub use hisab`: sharira carries its own vector layer (`SharVec3`, `SharQuat`, `SharMat4`, …, glam
0.29.3's scalar path, ADR 006).

## The rules that change every call

**An f32 comes back as its bits in an i64.** Cyrius took no `f32` return type when the API was written (it does since
6.7.23, and 3.0 will use it), so every function that returns an f32 returns its bits. Bind the result to a typed local,
always:

```cyrius
var mass: f32 = shar_skeleton_total_mass(&skeleton);    # right
var bad = shar_skeleton_total_mass(&skeleton);          # wrong: an integer holding float bits
var worse: f64 = shar_skeleton_total_mass(&skeleton);   # wrong: the bits read as an f64, silently
```

Literals into f32 parameters go through `f32_from(…)` or a typed local: `f32_from(0.8)`. The f64 islands keep
1.2.0's f64 parameters, so they take an f64 literal as it is: `shar_allometric_skeleton(&out, 70.0, …)`. An f32
given there widens, and `f32_from(70.1)` is not 70.1.

**Names carry the library's prefix** (D4):

| Rust | Cyrius |
|---|---|
| `Skeleton::new`, `skeleton.total_mass()` | `shar_skeleton_new(&out, …)`, `shar_skeleton_total_mass(&skeleton)` |
| a free function, `solve_two_bone(…)` | `shar_solve_two_bone(…)` |
| `Skeleton`, `IKTarget` | `SharSkeleton`, `SharIKTarget` |
| `GaitType::Walk`, `MuscleGroup::Extensor` | `SHAR_GAIT_TYPE_WALK`, `SHAR_MUSCLE_GROUP_EXTENSOR` |
| `ShariraError::InvalidSkeleton` | `SHAR_ERR_INVALID_SKELETON` |
| a `pub const` | its generated `SHAR_<MODULE>_<NAME>` |

**Methods take their receiver by pointer, and structures are built into storage you own.** A function that makes a
structure writes it into an out pointer: `shar_gait_human_walk(&walk)`, `shar_vec3_new(&v, x, y, z)`. Vectors,
quaternions and matrices are passed by pointer and returned through out pointers, which may alias an input
(`shar_vec3_add(&a, &a, &b)` is fine).

**What owns memory has a `_drop`.** Skeletons, poses, bodies, world transforms, IK chains, gaits, the gait controller,
morphologies and the soorat structures own arrays and names. Drop each when done (`shar_skeleton_drop(&s)`); dropping
twice is harmless. Growth that can't be had returns `SHAR_ERR_OUT_OF_MEMORY` and leaves the structure as it was:
nothing in the library aborts.

**Errors are values.** A function that can fail returns a value-form `Result`:

```cyrius
var t, e = shar_skeleton_validate(&skeleton);
if (t == Err) { … }                    # e is a SHAR_ERR_* code: shar_error_name(e) is "InvalidSkeleton" or "BoneNotFound"
```

The detail Rust put in the error's `String` goes to a level-gated log event instead.

**`Option` becomes a flag.** A function that returned `Option<T>` returns 1 with its out pointer written, or 0 with it
untouched (`shar_body_center_of_mass(&com, &body)`); one that could also fail returns `Ok(1)` / `Ok(0)` / `Err(code)`
(`shar_solve_two_bone`). An `Option<BoneId>` parent is `SHAR_BONE_NONE` (−1); an optional field has a presence flag
beside it (`has_pole_vector`).

**Text is a pointer and a length.** A name is `(name, name_len)`. A record you fill yourself (a `SharBone`, a
`SharJoint`) borrows its name; the structure you add it to copies it. JSON and Debug write into a buffer you own:

```cyrius
var hdr[24];
var buf[4096];
var sb = shar_sb_on(&hdr, &buf, 4096);
var n = shar_skeleton_to_json(sb, &skeleton);            # serde_json's text, byte for byte
var t, e = shar_skeleton_from_json(&buf, n, &copy);      # serde's reader, into owned storage
shar_skeleton_debug(sb, &skeleton, 1, 0);                # {:#?}
```

## What else differs (ADR 002)

| 1.2.0 | 2.0.0 |
|---|---|
| `Body::new(skeleton)`, `Body::set_pose(pose)` move their argument | `shar_body_new(&body, &skeleton)` and `shar_body_set_pose(&body, &pose)` move it too, leaving yours empty (dropping it again is harmless) |
| `Vec<FootPlacement>`, the hull's `Vec<Vec2>` | written into your array: `shar_gait_foot_placements(…, out, cap)` returns the limb count; `shar_support_polygon(contacts, n, out, cap)` returns `Ok(count)`, at most 2n − 1 |
| `GaitController::new(Vec<(f32, Gait)>, …)` | `shar_gait_controller_new(&c, duration)`, then `shar_gait_controller_add(&c, max_speed, &gait)` per pair, in the Vec's order |
| `GaitController::current_gait()` clones | `shar_gait_controller_current_gait(&c, &scratch)` returns the controller's own gait or the blend in `scratch` |
| `u8` / `u16` / `usize` arguments | i64, saturated into the Rust type's range (a limb count of 300 is 255) |
| a `#[non_exhaustive]` enum value Rust can't hold | refused: a builder returns an error, a property −1 or 0, a writer writes nothing |
| `support_polygon` with a NaN or ±∞ contact (unspecified; may panic) | that contact is dropped before the hull |
| `SHARIRA_LOG`'s `EnvFilter` directives | level words and `sharira=<level>`; anything else is refused with one warning and `warn` applies |
| `[f32; 3]` fields (soorat) | three fields, `start_x`, `start_y`, `start_z`; the JSON is still an array |
| `[f64; 3]` returns (the bridges) | written into your three f64 slots |
| `bone_density_to_yield_strength`: 137 ρ^1.88 MPa | since 2.2.0, 68 ρ² MPa (Carter & Hayes), about half: 1.2.0 gave the apparent density to a fit for the ash density (ADR 002 row 24) |
| `derive(Debug)`, `derive(PartialEq)` | `shar_<type>_debug(sb, &x, alternate, 0)`, `shar_<type>_eq(&a, &b)` |

## The numbers

Every float operation rounds as 1.2.0's f32 code rounds it, and every transcendental (`exp`, `ln`, `sin`, `cos`,
`acos`, `atan2`, `pow`) is correctly rounded, so a result is the same on x86_64, aarch64 and Windows. 1.2.0 called the
host's libm, and on x86_64 glam computed `Quat` and `Mat4` products in SSE2 order. Measured over the whole test corpus
(ADR 005), 97.28 % of 1.2.0's results are 2.0.0's bit for bit; the rest differ by the last bits of a float, from a
glibc misrounding, the SSE2 order or serde_json's rounding of a number it reads. (2.2.0 adds the bone strength,
above.) A verdict changes only at a decision edge (IK's reach test, the pose blend's identity threshold), on a
skeleton at f32's overflow limit or on a JSON number at f64's. JSON written by 1.x reads in 2.0.0, and 2.0.0 writes
the same text for the same values. Three things in a member the type does not have, which 1.2.0 skips, make 2.2.0
refuse the document: a text that is not UTF-8, a lone surrogate escape, and more than 512 levels of nesting (ADR 004).

The f64 tier has no 1.x counterpart. It runs the same formulas in binary64 (`Shar64Skeleton`, `shar64_*`, plain f64
arguments and results) and writes serde_json's f64 text, so its JSON is not 1.x's. A 1.x document reads into it as the
nearest f64 of each number.

## Side by side

From `rust-old/examples/basic.rs` and [`docs/examples/basic.cyr`](../examples/basic.cyr):

```rust
let mut quad = Muscle::new("quadriceps", BoneId(1), BoneId(2), MuscleGroup::Extensor, 5000.0, 0.3);
quad.set_activation(0.8);
let force = quad.current_force(0.3);
let walk = Gait::human_walk();
println!("Walk speed: {:.2} m/s", walk.speed());
```

```cyrius
var quad: SharMuscle;
shar_muscle_new(&quad, "quadriceps", 10, 1, 2, SHAR_MUSCLE_GROUP_EXTENSOR, f32_from(5000.0), f32_from(0.3));
shar_muscle_set_activation(&quad, f32_from(0.8));
var force: f32 = shar_muscle_current_force(&quad, f32_from(0.3));
var walk: SharGait;
var t, e = shar_gait_human_walk(&walk);
var speed: f32 = shar_gait_speed(&walk);
…
shar_gait_drop(&walk);
```
