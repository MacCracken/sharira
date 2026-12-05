# 002 — API divergences from Rust 1.2.0

**Status**: Accepted
**Date**: 2026-12-02

## Context

The Cyrius API follows the Rust API, but some Rust shapes have no Cyrius equivalent:
- `: f32` return types and `f32` constants (refused at 6.7.18);
- glam's `Vec3` / `Quat` / `Mat4` returned by value, and `pub use hisab`;
- `String` error payloads, owned `Vec`s and `String`s, `Option` fields and returns;
- `#[non_exhaustive]` enums as return types.

Some spec behaviour is also wrong and must not be copied (port plan D11):
- `support_polygon` is unspecified on a non-finite contact point;
- `GaitController::current_gait` clones, where the backlog asked for a borrow.

Separately, glam's operation order differs by target (D15).

The Rust code is frozen (ADR 001), so every such difference is made in the port only. Each one is named here, so that
the parity harness can still compare the function rather than exempt it.

## Decision

Each row differs from the spec on purpose; its last column says how the golden corpus still compares it. Rows 1–17
are the port plan's §4.3 list. Further rows are appended one per function family as the port finds them, with
**As built** notes as modules land. Anything that moves results noticeably goes to the maintainer first, and the
decision is quoted here.

| # | Rust 1.2.0 | Cyrius 2.0.0 (f32 tier) / 2.1.0 (f64 tier) | Golden comparison |
|---|---|---|---|
| 1 | f32 parameters, state and returns | **f32 tier**: the same types, except that a function returns its f32 as bits in an `i64` (Cyrius refuses `: f32` returns); a caller binds it with `var r: f32 = shar_…(…)`. The f64 islands (allometry, bridge, bioenergetics) stay f64. **f64 tier**: `shar64_*` with f64 throughout (ADR 005) | each tier against its reference (classes A–T); 1.2.0's modelled bits as class F |
| 2 | glam `Vec3` / `Quat` / `Mat4` by value; `pub use hisab` | `SharVec3` / `SharQuat` / `SharMat4` value structs passed by pointer, results through out pointers; no hisab re-export (ADR 006) | component-wise |
| 3 | `ShariraError`: `InvalidSkeleton`, `InvalidJoint`, `InvalidGait`, `BoneNotFound`, `ComputationError`, `IKError`, each with a `String`, and thiserror's Display text; the derived Debug, Clone, PartialEq and Eq | `SHAR_ERR_*` codes, append-only, in variant order (1–6), plus Cyrius-only `SHAR_ERR_OUT_OF_MEMORY`, `SHAR_ERR_DESERIALIZE`, `SHAR_ERR_BUFFER_TOO_SMALL` and `SHAR_ERR_ALREADY_INITIALIZED` (7–10; the last is `logging::InitError`) (D7). A fallible function's `Result` carries the code, and its failure site writes the Display text as a level-gated sakshi event. The value itself ports as the record `SharError` (a code and a text borrowed from the caller, as jantu's `JntError`): `shar_error_new`, `_eq`, `_display` (thiserror's text) and `_debug` (`{:?}` / `{:#?}`), writing into caller buffers; `shar_error_name` / `_message` per code. A text that is not UTF-8 reads as `String::from_utf8_lossy` reads it. *(Amended at M1a part 1: D7 had codes only, which could not port `error_display` or the public value.)* | the code, class A; the Display and Debug texts, class A (`tests/golden/error.tsv`) |
| 4 | methods on types; `impl Default for T`; preset constructors (`Gait::human_walk`, `GaitCycle::quadruped_gallop`, `GaitController::bipedal_default`, …) | free functions `shar_<type>_<method>(p, …)` taking `p: *T`; `shar_<type>_default(out)` and `shar_<type>_<preset>(out)`, filled from data generated from the source literals | per function, by its class |
| 5 | `Vec`-owning types (`Skeleton`, `Body`, `Pose`, `WorldTransforms`, `IKChain`, `GaitCycle`, `Gait`, `GaitController`, `Morphology`, the soorat structures) and `String` names | freelist-owned record arrays with `shar_<type>_drop`, built into caller storage; names copied into the owner's string arena; growth fallible (`SHAR_ERR_OUT_OF_MEMORY`) (D8) | element-wise; names as bytes, class A |
| 6 | `parent: Option<BoneId>`; `Option<AxisLimit>` fields; `IKTarget`'s `Option<Quat>` / `Option<Vec3>`; `Pose`'s `Vec<Option<Quat>>`; `Option` returns (`bone_direction`, `position`, `rotation`, `try_normalize`, `from_skeleton`, the solvers, `zero_moment_point`) | `−1` for no parent; a presence flag beside each optional field; presence plus out-pointer for returns | presence and index, class A; the value by its class |
| 7 | `Vec<FootPlacement>`, `Vec<Vec2>` (the hull), soorat builders returning owned structs | caller buffer plus count, or an owned array (D8). *(As built, M5 part 1: `shar_gait_foot_placements(g, t, origin, heading, out, cap)` writes the first `cap` placements and returns the limb count, allocating nothing. M5 part 3: `shar_support_polygon(contacts, n, out, cap)` writes the first `cap` vertices and returns `Ok(count)`: at most n while the hull's turns stay finite, and up to 2n − 1 near the largest finite coordinates, where an overflowing turn is NaN and pops nothing, as in 1.2.0; its scratch comes from the work-table pool, so after the first call at a size it allocates nothing, and `Err(SHAR_ERR_OUT_OF_MEMORY)` when it can't be had.)* | element-wise |
| 8 | `usize` / `u8` / `u16` / `u32` parameters and fields (`BoneId`, `limb_index`, `dof`, `joint_count`) | i64; the Rust type's range is the domain, and a value outside it saturates into it (D9). *(As built, M5 part 3: `ground_reaction_force_per_limb`'s `limb_count: u8` saturates into 0 … 255; a slice is a pointer and its count, a count of 0 or less the empty slice. M6 part 1: `bridge::body_to_limb_force`'s `limb_count: u8` the same, so a count past 255 gives 255 limbs and one below 0 none.)* | rows at 0, the maximum and just outside |
| 9 | glam's operation order, which differs between its SSE2 (x86_64), NEON (aarch64) and scalar paths | glam's scalar path on every target (D15, ADR 006) | the reference follows the scalar path; class F reports the SSE2 differences |
| 10 | `Quat::slerp` through glam's `acos_approx` | **f32 tier**: unchanged. **f64 tier**: glam's own f64 `slerp`, `acos(clamp(x, −1, 1))` on the correctly rounded `acos` (glam `src/f64/math.rs:116`); the hand-written helper pair `_shar_acos_approx` / `_shar64_acos_approx` in `src/mathx.cyr`, not a divergence from glam (D15, ADR 006) | each tier against its reference |
| 11 | `support_polygon` with a NaN or ±inf contact point: `sort_unstable_by(partial_cmp…unwrap_or(Equal))` has no total order, so the hull is unspecified, and since Rust 1.81 the sort may panic | non-finite points are dropped before the hull (D11). *(As built, M5 part 3: a contact is dropped when its x or z, the ground-plane point the hull sorts, is NaN or ±∞; its y never enters the hull, so a non-finite y is kept as 1.2.0 keeps it. The finite points are sorted stably (UPSTREAM(L11)), so of points equal but for a zero's sign the first in input order is the one a vertex carries, which 1.2.0's unstable sort leaves unspecified.)* | rows with NaN / −NaN / ±inf at every position, alone, paired and among others, class A on the vertices and their count |
| 12 | `GaitController::current_gait` clones the current or blended gait | returns a pointer to the current gait, or blends into caller storage while a transition runs (D11). *(As built, M5 part 2: `shar_gait_controller_current_gait(c, scratch)` returns `Ok` of the controller's own gait, borrowed, or of `scratch` holding the blend (or the human walk for a controller with no gaits); every call writes `scratch`, an empty gait when unused, so the caller drops it after each call.)* | the gait, field by field |
| 13 | 1.x JSON documents (serde_json's f32 text, glam's arrays) | **f32 tier**: byte-compatible both ways. **f64 tier**: read as the nearest f64 of the decimal text, written as f64 text (D6, ADR 004) | reader and writer rows, class A |
| 14 | the `logging` feature's `EnvFilter` directives in `SHARIRA_LOG`; `init` / `try_init` install a global subscriber once; 5 `#[instrument]` spans | a comma-separated list of level words (a name in any ASCII case, or 0–5) and `sharira` / `sharira=` / `sharira=<word>` items, the last `sharira` item winning over the last word, no item at all OFF; anything else (another target, a module, a span or field directive, a misspelled level, a blank, bytes that are not UTF-8) refused with one warning, and `warn` applies (mastishk's and rasayan's grammar; D12). Rust reads 53 of the 139 forms as directives the port doesn't carry (a misspelled level is a target there, so the crate goes silent). `shar_log_try_init` returns `Err(SHAR_ERR_ALREADY_INITIALIZED)` after the first install; `shar_log_init` ignores it. The spans are not carried (sakshi's span calls never test the level). *(Built at M1a part 2.)* | `tests/golden/logging.tsv`, class A (140 rows); `logging_xcheck.py` against Rust's filter as rasayan recorded it: the 59 forms the grammar reads give Rust's level |
| 15 | `#[non_exhaustive]` unit enums (`GaitPhase`, `GaitType`, `JointType`, `MuscleGroup`, `BodyPlan`) | integer enums with `SHAR_` members and explicit, never-renumbered values, shared by both tiers; a function returns one as an i64 (Cyrius enums cannot be a return type). A value that is no member, which Rust cannot pass: a property gives −1 or false, a writer returns −1 writing nothing, and a builder refuses it (`shar_allometric_skeleton`: `Err(SHAR_ERR_INVALID_SKELETON)`, out untouched; M2b part 2) | class A |
| 16 | `derive(Debug)` on 35 types; `derive(PartialEq)` on 15 | `shar_<type>_debug(sb, alternate)`; `shar_<type>_eq` (D13) | class A |
| 17 | `bioenergetics` on rasayan 1.2 (Rust): `MetabolicCoupling.energy` is `rasayan::energy::BioenergyState`; the subscriber's `EnvFilter` drops rasayan's own events (`rasayan::energy`) under `SHARIRA_LOG=sharira=<level>` | `[lib.bio]` on rasayan 2.0.1 (Cyrius): the field is an `RyBioenergyState`, driven through rasayan's `ry_*` functions (D17). *(As built, M4 part 3: `[lib.bio]` is `[lib]` plus `src/bioenergetics.cyr` and its address helpers, rasayan's bundle ahead of it. The field is a `SharBioenergyState`, sharira's declaration of rasayan's `RyBioenergyState` (the same four f64 fields, checked through rasayan's functions), and `shar_metabolic_coupling_energy` hands rasayan its address untyped, so the bundle names no rasayan type and `cyrius distlib` checks it alone. Both libraries gate their events on sakshi's one process-wide level, so a TRACE level for sharira lets rasayan's `set_exertion` and `bioenergy_tick` through too, before `bioenergetics tick`, as Rust's bare `trace` does; Rust's `sharira=trace` would drop them.)* | the tick's state and sessions, class A at 0 ulp (the plan's class T); `tests/bioenergetics.tcyr` counts the three events |
| 18 | glam's `Mat4::col(index)` panics for an index past 3 | `shar_mat4_col(out, m, i)` returns 0 and leaves `out` as it was for any i outside 0 … 3, and 1 otherwise (no aborts in library code); 1.2.0 passes 0 … 3 only (M1b part 2) | the `Mat4::col` rows at 0 … 3, 4 and −1 |
| 19 | `Body::new(skeleton)` and `Body::set_pose(pose)` take their argument by value (moved) | `shar_body_new(out, skeleton)` and `shar_body_set_pose(b, pose)` move the record and its storage into the body and leave the caller's record empty, so dropping it again is harmless (M2c part 2). *(As built, M5 part 1: the `Gait { cycle, … }` literal is `shar_gait_new(out, name, n, gait_type, min, max, cycle)`, which moves the cycle's offsets in the same way.)* | the body's skeleton and pose, class A |
| 20 | `GaitController::new(gaits, transition_duration)` takes a `Vec<(f32, Gait)>` and sorts it by speed (`sort_by` on `total_cmp`, stable) | `shar_gait_controller_new(out, transition_duration)` makes the empty controller and `shar_gait_controller_add(c, max_speed, gait)` moves each pair in, in the Vec's order, at its place in a stable insertion sort on `total_cmp`'s key, which ends in the order 1.2.0's sort gives (UPSTREAM(L11)); every gait is added before the first `set_speed` (M5 part 2) | the controller after `new`, every entry in order, class A |
| 21 | `GaitController::current_gait` indexes its gaits with the stored indices, which serde reads unchecked, so a document's index past the gaits makes it panic | `Err(SHAR_ERR_INVALID_GAIT)` (1.2.0's `InvalidGait`), scratch left empty; the reader keeps the document's state as serde does (M5 part 2) | `current_gait` rows with the current or previous index past the gaits, and at u64::MAX |
| 22 | `[f64; 3]` returned by value (`bridge::bone_to_box_inertia`, `bone_to_cylinder_inertia`, `grf_to_force_vector`) | the function writes out[0 … 2] of the caller's `out: *f64` and returns 0, leaving the slots after the third as they were; every input is a scalar, so out aliases nothing (M6 part 1) | each element, class A; the harness checks the fourth slot is untouched |

## Consequences

- **Positive**
  - Every difference is named, with how it is still compared, so no row is exempted silently.
  - Consumers get one migration list (`docs/guides/migration-2.0.md`, M7) drawn from this table.
  - The 1.2.0 backlog's API item (row 12) and a spec defect (row 11) are fixed in the major release.
- **Negative**
  - The 2.0 API differs from 1.x in shape: free functions, codes, out-pointers, owned arrays with `_drop`, and
    bits-in-an-`i64` returns. Consumers migrate.
- **Neutral**
  - Row 1's `i64` return shape becomes an ordinary typed return if Cyrius accepts `: f32` returns (port plan L6);
    typed wrappers would then be added beside the `i64` forms.
  - Row 2 changes again if sharira moves onto a hisab f32 value-type tier (port plan L8).

## Alternatives considered

- **Mirror Rust's shapes literally**, e.g. vectors returned by value into fields, a `Vec` of pointers to allocated
  structs, and error strings. Rejected: each fights the language (port plan §1.2) or the bump heap, and a struct
  returned into a field miscompiles at 6.7.18.
- **Leave differences undocumented and exempt their rows.** Rejected: a row that is not compared is not checked.
