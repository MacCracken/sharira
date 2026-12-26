# sharira Rust → Cyrius port plan

> **Plan of record** for porting sharira to Cyrius. The maintainer accepted D1–D17 (§0.2) on 2026-12-02, and
> [ADR 001](../adr/001-cyrius-port-rust-spec-accuracy-reference.md) records them. Rust **1.2.0** (tag `1.2.0`,
> `9543df3`) is the final Rust release. **Everything ports**: every module, feature, test, benchmark and the example.
>
> **Two references, two jobs.**
> - **Functionality** comes from Rust 1.2.0 in `rust-old/`, read as text. It is the functional spec: which
>   functions, types, constants, defaults, guards, check orders, events and tests exist.
> - **Correct values** come from accuracy. Each golden value is the spec's formula evaluated in the spec's operation
>   order with correctly rounded primitives (MPFR through Python). No golden value is "what Rust printed".
>
> **No Rust anywhere in the tooling, from day one.** Nothing compiles, runs or links the Rust crate, and no oracle
> is written in Rust. Every generator, model, ledger and probe reference is Python: the standard library plus MPFR
> through ctypes. rasayan ([ADR 0005](../../../rasayan/docs/adr/0005-accuracy-is-the-reference.md)) and pramana
> ([ADR 010](../../../pramana/docs/decisions/010-python-proof-rust-tooling-removed.md)) reached this end state
> partway through their ports. mastishk and jantu ([plan](../../../jantu/docs/development/jantu-port-plan.md),
> accepted 2026-12-02) start there, and so does sharira.
>
> **Two precisions, f32 first (D1)**, as the maintainer decided for jantu on 2026-12-02 ("support both but
> lean into matching rust for time being").
> - **2.0.0 is the f32 tier.** It keeps 1.2.0's types, including its f64 islands, and rounds every operation and
>   every transcendental correctly to its precision.
> - **2.1.0 adds the f64 tier** (`shar64_*`), generated from the same source.
>
> **Status:** planned and accepted 2026-12-02 (D1–D17, ADR 001). **Next:** M0 (§5), starting with step 0, the
> maintainer's freeze checks.

| Thing | Value | Source |
|---|---|---|
| Rust source (spec) | sharira **1.2.0** (`9543df3`, tagged)<br>• **2,617** library code lines (no tests, comments or blanks) in 20 files<br>• **157** public functions and methods<br>• 29 public structs; 6 public enums (five unit-only; `ShariraError` carries a `String`)<br>• 4 public constants; **30** serde types<br>• derives: `Debug` 35, `PartialEq` 15, `Copy` 8<br>• Features: `soorat-compat`, `bioenergetics`, `logging` (default: none) | `Cargo.toml`, `src/`, the counts in §4.1 |
| Rust health, 2026-12-01 (rustc 1.100) | **236 unit, 6 integration and 2 doc tests** with all features (218 + 6 + 1 without). `fmt --check`, clippy `-D warnings` (both feature sets), rustdoc `-D warnings`, `cargo audit` and `cargo deny` all clean | the 1.2.0 release run, `docs/guides/testing.md` |
| Correctness baseline | the **1.2.0** P(-1) audit:<br>• IK targets checked by an FK round trip (pole frames, −Y legs, rotated parents, FABRIK orientation)<br>• the Xia & Frey-Law 2008 fatigue model and its closed-form endurance<br>• Hildebrand footfall timing<br>• no panics on inverted or NaN limits; no hangs on parent cycles<br>• soorat segments along `bone_direction`; the box-inertia axes<br>• `Skeleton::validate`, `bone_direction`, `ground_reaction_force_per_limb` | `CHANGELOG.md` 1.2.0 |
| Rust's math | **f32 with f64 islands.** 262 `f32` against 104 `f64` annotations; allometry, bridge and bioenergetics compute in f64.<br>**3D math is glam 0.29.3** (through hisab 1.4): `Vec2`, `Vec3`, `Quat`, `Mat3`, `Mat4`. On x86_64 glam runs SSE2 for `Quat` / `Vec4` / `Mat4`, on aarch64 NEON, elsewhere scalar, so 1.2.0's bits already differ by target.<br>Library call sites:<br>• transcendentals: `exp` 6 (muscle), `cos` 1 (pennation), `acos` 2 (IK, joint violation), `ln` 1 (fatigue endurance), `powf` 6 (f64: bridge 4 and allometry's `scale`; f32: allometry's limb offset `mass_f.powf(0.33)`), `sqrt` 1, `powi` 10<br>• inside glam: `sin_cos` (`from_axis_angle` 2, `from_euler` 1), `atan2` + `sqrt` (`to_euler` 2), `sqrt` (`length` 8, `normalize` 5, `try_normalize` 6, `normalize_or_zero` 6, `from_mat3` 1), and the 7-degree polynomial `acos_approx` (`slerp` 1)<br>• NaN-sensitive: `clamp` / `max` / `min` 19 / 12 / 7; `is_nan` 18, `is_finite` 15, `abs` 15<br>• other: `rem_euclid`, `floor`, `ceil` 1 each (gait); `to_radians` 2, `to_degrees` 1; float `.sum()` 6 and one `fold`; `sort_by(total_cmp)` 1; `sort_unstable_by(partial_cmp)` 1 (inside hisab's `convex_hull_2d`)<br>• casts: `as f64` 26, `as f32` 11, `as usize` 5, `as u32` 2, `as u16` 1<br>No `mul_add` and no `exp_m1` | `grep` of non-test `src/`, glam 0.29.3 source |
| Rust benchmark record | **35 criterion benches**, recorded 2026-12-02T00:29:30Z on the code tagged 1.2.0 (`bench-history.csv`, label `4f6d306-dirty`).<br>• `fk_chain_100` 1,431 ns, `ik_fabrik_5_bone` 945 ns, `ik_two_bone` 444 ns, `body_update_20` 354 ns<br>• `gait_blend` 61 ns, `fatigue_update` 29 ns, `muscle_current_force` 8 ns<br>• five report 0–1 ns: criterion measured an inlined constant | `bench-history.csv`, `benchmarks.md` |
| Cyrius toolchain | **6.7.18** (installed; `~/.cyrius/current`) | `cyrius/VERSION` |
| Cyrius libraries | **stdlib:** math, alloc, freelist, atomic, result, tagged, str, fmt, io, **bayan** (JSON), **sakshi** + log.<br>**Vendored:**<br>• correctly rounded `exp`, `ln`, `pow`, `sin`, `cos`, `sincos`, `acos`, `atan2` (kimiya 2.0.1's at the port, 2.0.2's since 2.1.2; the same closure pramana and soorat vendor), narrowed to binary32 by soorat's `crf32.cyr` method<br>• NaN-semantic `min` / `max` / `clamp` (rasayan's `mathx.cyr`, soorat's f32 helpers)<br>• the shortest-digit f32 and f64 printer (`fmtf.cyr`)<br>**Optional:** rasayan **2.0.1** (Cyrius, f64, `ry_*`) for `bioenergetics` | sibling `cyrius.cyml` files |
| Dependents | • **bhava 2.1.0** (Rust, on crates.io): optional `physiology` → `sharira = "1"`, `default-features = false`. It uses `bridge::body_mass_to_bmr` and the 10 `GaitType` variants (`src/physiology.rs`). Its Cyrius port (bhava 3.0.0, 2026-12-11) pins the Cyrius library (2.1.1, then 2.1.2) under the same feature and calls the same two (D14).<br>• **impetus 2.0.0** (Cyrius) deferred its sharira bridge "until a Cyrius consumer exists" (impetus plan).<br>• rasayan's roadmap lists sharira's move onto rasayan 2.0.<br>• soorat (Cyrius 1.2.0) and jantu take no sharira type.<br>• crates.io lists **bhava and kiran** as reverse dependencies (checked 2026-12-02); kiran has no local repo.<br>• The zugot recipe (`marketplace/sharira.cyml`) still names 1.1.0.<br>**No Cyrius consumer on 2026-12-02**; bhava's port is the first | `~/Repos/*/Cargo.toml`, `cyrius.cyml`, port plans |
| Upstream it depends on | **hisab 1.4** (Rust): glam 0.29.3 and `geo::convex_hull_2d`; its Cyrius successor, hisab 3.5.0, is f64-only (D16).<br>**rasayan 1.2** (optional): `energy`; its Cyrius successor is rasayan 2.0.1 (D17) | `Cargo.toml`, `Cargo.lock` |
| Target | sharira **2.0.0** (f32 tier), then **2.1.0** (f64 tier), Cyrius | this document |

---

## 0. Decisions

### 0.1 Already decided (maintainer), or carried from the sibling ports

- **sharira ports to Cyrius like the other AGNOS libraries.** Rust 1.2.0 is the last Rust release.
- **Rust is the functional spec, and accuracy is the reference.** The maintainer: "rust is the functionality parity
  while we want accuracy".
  - `rust-old/` is read as text. It is never compiled, run, linked or edited, and the maintainer deletes it after 2.0.
  - Golden values come from correctly rounded evaluation (MPFR), never from Rust output.
- **No Rust in the tooling.** The maintainer: oracles are "not in rust … we do not want to make it a additional
  dependency".
  - The tooling is Python: the standard library plus MPFR (`libmpfr.so.6`) through ctypes, as rasayan's, mastishk's
    and jantu's `scripts/oracle/`.
  - No Python packages, no `Cargo.lock` to track, no Rust toolchain to pin.
- **Everything ports.** A Rust feature leaves the 2.0 scope only for a reason written against the language review
  (§1.2): a capability 6.7.18 lacks, a measured cost, or nothing to test against.
- **The spec is frozen.** Where 1.2.0 is wrong, the port does it right and an ADR 002 row records the divergence
  (rasayan P2). There is no Rust 2.0.
- **Correctly rounded primitives** at each tier's precision, giving the same bits on x86_64 ELF, x86_64 PE and aarch64.
- **The range-edge sweep happens inside each milestone**, not as a library-wide audit afterwards (rasayan P3).
- **Upstream requests never block the port.** Each gap gets three things: a local stand-in marked `UPSTREAM(Ln)`, a
  row in the ledger (§10), and a drafted issue in `docs/development/issues/`.
- **Performance is measured, not gated.** Every criterion bench gets a Cyrius twin. The Rust column is 1.2.0's
  recorded run, because nothing re-runs Rust.
- **Three targets at every milestone**, run one at a time: x86_64 ELF, x86_64 PE (wine) and aarch64 (qemu).
- **The maintainer does all git.** Each verified milestone part ends with a summary and a request to commit.

### 0.2 Accepted 2026-12-02 (the maintainer: "Accept D1–D17"; ADR 001)

D2–D14 follow jantu's accepted decisions wherever sharira does not differ. D15–D17 are new to sharira.

| # | Question | Decision | Not chosen |
|---|---|---|---|
| D1 | **Precision.** 1.2.0 is f32 with f64 islands, and Cyrius 6.7.18 supports both precisions (jantu §0.3, probed again here, §1.2). | **Both precisions, f32 first** (§0.3).<br>• **2.0.0, the f32 tier:** 1.2.0's types, the f64 islands included. Every operation and transcendental is correctly rounded to the precision it runs in.<br>• **2.1.0, the f64 tier:** generated from the f32 source by `scripts/gen_f64.py`. | **f64 only** (mastishk's D1): matches hisab 3.5 and rasayan 2.0, but changes every type that kiran and bhava exchange.<br>**f32 only:** keeps f32 drift in long FK chains and long gait clocks (§3.2), with no way out. |
| D2 | **The golden corpus in git** | **Generated, not committed** (pramana ADR 010, jantu D2).<br>• `gen.py` writes `tests/golden/` before `cyrius test`.<br>• `scripts/oracle/digests.txt` (one sha256 per file) is committed.<br>• MPFR is the only reference, so the digests are the same on every host. | Commit the corpus. rasayan's is 44 MB in git, plus a copy per regeneration. |
| D3 | **How many independent models** | **Two implementations plus the tests:**<br>• the Python model in `gen.py`: one model with a precision switch, written from the Rust text before the Cyrius module<br>• the Cyrius port<br>Guards against a misreading both share:<br>• every Rust test, ported<br>• the reference scenarios (§6.2)<br>• `mpfr_ref.py --check`, which re-evaluates every class C and T row<br>• **two invariants checked in both models:** every IK solution is run back through FK, and every quaternion stays unit to its precision's bound | A third full model (rasayan's `validate.py`): roughly doubles the Python work. |
| D4 | **Names.** Cyrius has one global namespace, and the last duplicate definition wins. | **f32 tier:**<br>• `shar_*` functions, `Shar*` structs, `_shar_*` private helpers, `SHAR_*` float constants<br>• methods become `shar_<type>_<method>(p, …)`<br>**f64 tier:** `shar64_*`, `Shar64*`, `_shar64_*`, `SHAR64_*`.<br>**Shared by both tiers:** enum members, error codes and integer constants, as `SHAR_*`.<br>**`shar_`, `Shar`, `SHAR_`** (so the `64` forms too) **are unused** in every `*.cyr` and `*.cyml` under `~/Repos` (checked 2026-12-02). | `sr_` / `Sr*` / `SR_`: **soorat's** (`sr_mul_mat4`, `SrSkeleton`).<br>`shr_` / `Shr*`: shravan's.<br>`sh_`: too short to stay unique. |
| D5 | **Bundles and features** | **2.0.0:**<br>• `[lib]`: the shared modules plus the f32 tier, `soorat` and `logging` included, with `dce = true`, so a consumer that never calls the soorat builders carries none of them<br>• `[lib.bio]`: `[lib]` plus `src/bioenergetics.cyr`, with rasayan as an optional `[deps.rasayan]` behind `[features] bioenergetics` (selah's optional-dependency pattern, rasayan P5)<br>**2.1.0:** `[lib.f64]`, `[lib.bio64]` and `[lib.dual]` (both tiers, shared modules once).<br>`std` has no Cyrius counterpart. | A `[lib.soorat]` profile per tier: more profiles where DCE already gives the same opt-out. |
| D6 | **JSON** (30 serde types) | **Hand codecs** (rasayan P7, jantu D6).<br>• **Readers** on bayan's value tree with serde's derive semantics. They take any number text, as the nearest binary32 or binary64.<br>• **Writers** on `str_builder` with the vendored `fmtf.cyr`.<br>• **The f32 tier writes serde_json's f32 text**, byte-identical to 1.2.0 both ways; the f64 tier writes f64 text.<br>**glam's serde shapes are kept:** `Vec3` `[x,y,z]`, `Vec2` `[x,y]`, `Quat` `[x,y,z,w]`, plus:<br>• `BoneId` is a bare number<br>• `Option` is `null`<br>• `speed_range` is `[lo,hi]`<br>• `Pose` is its `Vec<Option<Quat>>` *(as built, M2a part 3: under its field, `{"joint_rotations":[…]}`, as the derive writes it)*<br>• `GaitController`'s gaits are `[[speed,{…}],…]`<br>• unit enums are variant names<br>• `MetabolicCoupling.energy` goes through rasayan 2.0.1's `ry_bioenergy_state_to_json` / `_from_json` | `#derive(Serialize)`: writes f32 widened (`0.10000000149011612`) and has open High-severity decoder bugs (I/2026-11-07-derive-serialize-…). |
| D7 | **Errors** | `SHAR_ERR_*` codes, append-only and shared by both tiers.<br>• First the six `ShariraError` variants, then `SHAR_ERR_OUT_OF_MEMORY`, `SHAR_ERR_DESERIALIZE`, `SHAR_ERR_BUFFER_TOO_SMALL` and `SHAR_ERR_ALREADY_INITIALIZED`.<br>• `shar_error_name` / `shar_error_message`.<br>• *Amended at M1a part 1 (ADR 002 row 3):* the value `ShariraError` ports as the record `SharError` (code and borrowed text) with Display, Debug and `_eq`, as jantu's does.<br>• The `String` payload's detail (which bone, which parent) goes into a level-gated sakshi event (rasayan ADR 0002 row 1).<br>• Display text is not compared. | A "last error detail" string: no sibling precedent, and not thread-safe. |
| D8 | **Memory.** Unlike jantu, sharira **owns collections**:<br>• `Skeleton` (bones, names), `Body` (skeleton, pose, joints, muscles), `Pose` (`Vec<Option<Quat>>`)<br>• `WorldTransforms` (`Vec<Mat4>`, `Vec<u32>` index), `IKChain`, `GaitCycle` (`Vec<f32>`), `Gait` (name)<br>• `GaitController` (`Vec<(f32, Gait)>`), `Morphology`, the soorat structures<br>The IK solvers build per-call scratch (`ChainGeometry`). | • **Owned arrays** are freelist-owned, growable arrays of fixed-stride records with `shar_<type>_drop`, built into caller storage. Growth is fallible (`SHAR_ERR_OUT_OF_MEMORY`) and never aborts; no stdlib `vec`, which aborts and keeps its outgrown buffer (I/2026-11-11-vec-keeps-…).<br>• **Names** are bytes copied into the owner's string arena.<br>• **Hot paths allocate nothing per call:** FK, `Body::update`, both IK solvers, gait and fatigue updates, muscle force. `WorldTransforms` is caller-owned and reused. IK scratch comes from the shared work-table pool (kimiya ADR 0007, pramana D11), sized by chain length.<br>• **Probe P5** proves zero heap growth.<br>*(As built, M3 part 1: the work-table pool is `src/owned.cyr`'s `_shar_scratch_take` / `_shar_scratch_give`, kimiya's ADR 0007 on the freelist: 8 grow-only buffers claimed by an atomic compare-and-swap, an overflow block freed on return; IK's geometry holds one slot per call.)*<br>*(As built, M2c part 1: `SharWorldTransforms` is set up once with `shar_world_transforms_init` and reused; `shar_forward_kinematics` reserves both arrays up front and allocates only when a skeleton outgrows them; the index holds one word an entry.)*<br>*(As built, M2a part 1a: ADR 007. `src/owned.cyr`, shared by both tiers, gives `SharArray`, a freelist-owned record array growing from 8 by doubling, and `SharArena`, chunks of names whose bytes never move, so a record holds a plain pointer; queries allocate nothing, `validate`'s seen set being a stack bit set.)* | Returning `alloc`'d pointers: they leak under the bump heap. Module-level scratch (soorat's): not reentrant across threads. |
| D9 | **Numbers** | **f32-tier literals** are the nearest binary32 of their decimal text, as rustc rounds them. `rustsrc.py` checks every literal against MPFR at 24 bits, and `gen.py` writes the bit pattern for any that would double-round.<br>**f64 literals** are the binary64 of their text.<br>**Rust's f32 constants:**<br>• `PI`: `0x40490FDB`<br>• `f32::INFINITY` as bits<br>• `to_radians`: `x · (PI / 180)` with core's f32 constant<br>• `to_degrees`: `x · 57.2957795130823208767981548141051703_f32`<br>Each is transcribed as core defines it, not as an algebraic equivalent.<br>Cyrius has no exponent literal (`1e-6` is `0.000001`).<br>**Integer types** (`BoneId` / `usize`, `u8` dof, `u16` joint count, `u32`) become i64, saturated into the Rust range, so every function stays total. | Using f64 literal values in the f32 tier: breaks bit parity with 1.2.0. |
| D10 | **Platforms** | Cyrius 6.7.18 targets: x86_64 Linux ELF, Windows PE, macOS and aarch64, plus a bare-metal ELF target and AGNOS userspace. It has **no WASM target**.<br>Both tiers are gated on the three standard targets. Probe P10 records whether `[lib]` builds for bare metal and AGNOS userspace.<br>1.2.0 is `std`-only, so nothing is lost; WASM becomes an L-row only if kiran asks. | Holding the port for a WASM backend. |
| D11 | **The 1.2.0 backlog** (`roadmap.md`) and spec defects | 2.0.0 is a major release, so **API and defect fixes land in it** as ADR 002 rows:<br>• **`support_polygon` with a non-finite contact point.** Rust's `sort_unstable_by(partial_cmp…)` then has no total order, so the hull is unspecified, and since Rust 1.81 the sort may panic. The port drops non-finite points first, with rows at every position.<br>• **`GaitController::current_gait`** returns a pointer, which is the backlog's "without cloning" by construction.<br>**Model changes wait for 2.2**, after the f64 tier: hinge-aware IK, FABRIK pole vectors, segment centers of mass, DOF enforcement, Thelen activation-dependent time constants and length-dependent pennation. No new physics in 2.0 or 2.1. | Everything in a later release (two breaking releases).<br>Model changes in 2.0: mixes new physics into the parity proof. |
| D12 | **Logging.** 1.2.0 installs a `tracing-subscriber` with `SHARIRA_LOG` and emits 10 `trace!` events and 1 `warn!` (the parent-cycle guard). | `shar_log_init()` and `shar_log_try_init(): Result`, shared by both tiers, on sakshi + `lib/log.cyr`.<br>• The 11 events keep their Rust target names and are level-gated (rasayan ADR 0002 row 7).<br>• `SHARIRA_LOG` takes level names and `sharira=<level>`; other `EnvFilter` syntax is refused with a warning (rasayan ADR 0002 row 8). | Dropping the events: the cycle warning is a safety signal. |
| D13 | **`Debug`, `PartialEq`** (35 and 15 derives) | `shar_<type>_debug(sb, alternate)` on `fmtf.cyr`'s Debug form, with Rust's f32 Debug text in the f32 tier. `PartialEq` derives become `shar_<type>_eq`. Both are written in each module's part beside its JSON codecs (pramana D12, jantu D13). | Dropping `Debug`, leaving JSON as the only inspection format. |
| D14 | **Rust users meanwhile** | bhava 2.x on crates.io keeps sharira 1.x for its Rust consumers (secureyeoman stays on bhava 2.x), and bhava's Cyrius port uses 2.x. M0 step 0 confirms 1.2.0 is on crates.io and moves the zugot recipe to 1.2.0. A deprecation notice for 1.2.x follows 2.0.0; 1.2.x is never yanked, because bhava 2.x's `physiology` feature resolves `sharira = "1"`. | A Rust 1.2.x with D11's fixes first: delays the port for a Rust release. |
| D15 | **Whose operation order is glam's?** glam 0.29.3 has scalar, SSE2, NEON and wasm32 paths that sum in different orders (§0.4). | **glam's portable scalar path is the spec** for every vector, quaternion and matrix operation sharira calls:<br>• `src/f32/vec3.rs`, `src/f32/scalar/{quat,vec4,mat4}.rs`, `mat3.rs`, `euler.rs`<br>• for the f64 tier, `src/f64/{dvec3,dquat,dmat3,dmat4}.rs`, which are scalar and share the order, so the transform stays mechanical<br>Class F (§6.1) models the SSE2 path to report where x86_64 1.2.0 differs.<br>**`slerp`'s `acos_approx`** is transcribed as glam's in the f32 tier: it is the function's definition. The f64 tier follows glam's own f64 `slerp`: glam's f64 `acos_approx` is `acos(clamp(x, −1, 1))` (`src/f64/math.rs:116`), here on the correctly rounded `acos`. It is a hand-written exception in `gen_f64.py` (the transform cannot turn the polynomial into it), not a divergence (ADR 002 row 10). P4 measures it. | The SSE2 path as the spec: x86-only, and no f64 twin.<br>The correctly rounded `acos` in the f32 tier too: changes `pose_blend`'s bits for no measured need (P4 decides if it should). *(P4, M1b part 3a: the polynomial is within 3 ulp, 2⁻²¹ rad, of the correctly rounded `acosf` over every f32 in [−1, 1]; no need measured, so the alternative is not taken.)* |
| D16 | **hisab.** The Cyrius hisab 3.5.0 is the AGNOS math library, but:<br>• it is **f64-only**<br>• its `HVec3` / `HQuat` / `Mat4` are **heap handles** (24 / 32 / 128 bytes per value), with `_into` forms that take handles<br>• its quaternion constructors call the stdlib `f64_sin` / `f64_cos` (≤ 1 ulp, not correctly rounded)<br>• its hardened algorithms (scaled lengths, exact cross products) define different operation orders from glam's | **hisab is not a 2.0 dependency** (kimiya ADR 0003, pramana ADR 008).<br>• sharira owns `src/vecmath.cyr`: the ~25 glam operations 1.2.0 calls, transcribed from the scalar path (D15), as value structs passed by pointer with out pointers (soorat's `math.cyr` convention).<br>• hisab 1.4's `convex_hull_2d` (Andrew's monotone chain, 40 lines) is transcribed into `biomechanics.cyr`.<br>• `pub use hisab` is not carried.<br>• Request **L8**: an f32, value-type, glam-ordered tier in hisab. sharira switches when it ships.<br>• At 2.1.0 the f64 tier may add `HVec3` / `HQuat` conversions if a consumer asks. | **Depend on hisab 3.5 for the f64 tier:** heap allocation in the FK hot path, no f32 tier, and hisab's sin / cos are not correctly rounded, so class C rows could not be 0 ulp. |
| D17 | **rasayan** under `bioenergetics` | **rasayan 2.0.1 by tag**, optional (`[deps.rasayan]`, `[lib.bio]`).<br>• `MetabolicCoupling` calls `ry_bioenergy_state_set_exertion` / `_tick` / `_energy_available` / `_is_anaerobic`, `ry_met_from_power`, `ry_atp_demand_from_power`, `ry_fatigue_rate_from_energy` and `ry_recovery_rate_modifier`.<br>• Its f64 → f32 narrowing (`fatigue_multiplier as f32`) is transcribed as Rust's cast.<br>• The Python model reads rasayan 1.2.0's `energy.rs` as text (`rasayan/rust-old/src/energy.rs`, or the crates.io source). rasayan's own port gates those functions at 0 ulp against the same accuracy reference, so both agree by construction; P12 checks it. | Vendoring rasayan's energy functions: duplicates a maintained library. |

### 0.3 D1 in detail: two precisions, f32 first

**What Cyrius 6.7.18's `f32` can do.** jantu's plan (§0.3) probed it on 2026-12-02:
- f32 is a first-class scalar: locals, parameters, globals and fields, packed at 4 bytes.
- Single-precision `+ − × ÷` and comparisons are bit-identical to binary32.
- `fn f(): f32` is refused; return the bits in an `i64` and bind them with `var r: f32`.
- `const K: f32` is refused; use a typed global.
- An f64 literal to the right of an f32 is misread, with a compile-time warning, so the no-warnings gate catches it.
- An f32 assigned to an f64 copies the bits silently; widen with `f32_to`.
- Generics refuse `f32` as a type argument.

This plan re-probed what sharira adds, on the installed toolchain on 2026-12-02 (M0's P0 keeps the probe):

- **Nested f32 structs work and pack:** `SharVec3` is 12 bytes, `SharQuat` 16, and a bone record `{id; parent; length:
  f32; mass: f32; pos: SharVec3; rot: SharQuat}` is 52 bytes with no padding. `b.rot.x` reads and writes the field at f32.
- **glam's scalar `Quat * Quat`, written in Cyrius f32, gave bits identical to Python's binary32 per-operation model**
  (`0x3E3DEC78 0x3EBDEC78 0x3F0E715A 0x3F3851EC` for the sample).
- **`&b.rot` is refused** ("the address of a field is not taken", G:1369–1374). A pointer to a nested field must be
  built from an untyped address plus a byte offset.
- **A typed `*SharBone` plus an integer scales by `sizeof(SharBone)`.** `b2 + 36` meant bone 38, not byte 36. The probe
  wrote past its allocation **with no error**.
- **Rule for sharira:** field addresses come only from generated helpers (`_shar_bone_rot_at(p)`), built from
  `scripts/oracle/layout.py`'s table. A layout test in every gate checks each offset, by writing through the field and
  reading at the offset, and the suites run under `--bounds`.

**What "accurate" means in the f32 tier.** The two f32 siblings differ:
- **jantu (accepted):** every `+ − × ÷ √` is rounded to binary32, exactly as Rust's f32 code, and only the
  transcendentals change (correctly rounded).
- **soorat:** each formula is evaluated in f64 and rounded once to f32. That is more accurate, and differs from Rust
  on 1,149 of 1,436 `math.tsv` rows (soorat ADR 0002 #32).

**This plan follows jantu,** for three reasons:
- it is the maintainer's "lean into matching rust"
- 1.2.0's own bits then differ only where glibc misrounds or glam's SIMD path reorders (class F) *(as measured, ADR 005: and
  where serde_json misrounds a number it reads)*
- the f64 transform stays a type substitution

soorat's method is the alternative the maintainer can choose instead.

**The two tiers.**

| | **f32 tier** (2.0.0) | **f64 tier** (2.1.0) |
|---|---|---|
| Names | `shar_*`, `Shar*` | `shar64_*`, `Shar64*` |
| API types | 1.2.0's: f32, with f64 in allometry, bridge and bioenergetics | every `f32` becomes `f64` |
| What "accurate" means | every operation in the precision it runs in; every transcendental correctly rounded to it | the same, at binary64 |
| Against Rust 1.2.0's own bits | identical, except where glibc misrounds a transcendental, where glam's SSE2/NEON order differs from the scalar path, and in the rows downstream of those *(as measured, ADR 005: and where serde_json misrounds a number it reads)* | different in nearly every row past the 7th digit |
| JSON | f32 text, byte-compatible with 1.x both ways | f64 text; 1.x documents still read |
| Correctly rounded primitives | soorat's `crf32` method over vendored correctly rounded f64 | the vendored correctly rounded f64 directly |
| Python reference | `gen.py --prec 32` (MPFR at 24 bits, binary32 range, `mpfr_subnormalize`) | `gen.py --prec 64` (MPFR at 53 bits) |
| For | kiran, bhava, soorat-side visualization; anything that exchanges 1.x data | long simulations; the f64 stack (impetus 2.0, rasayan 2.0, mastishk 2.0) |

**How one source serves both** (jantu §0.3):
1. The f32 modules are hand-written to fixed conventions: f32 literals as `f32_from(<decimal>)`, typed globals or
   generated bits; f32 results returned as bits in an `i64`; transcendentals through `_shar_cr_<fn>f`; widening only
   through `f32_to`, inside the math shims; the f64 islands written as f64 from the start.
2. `scripts/gen_f64.py` writes `src/f64/<module>.cyr`, and transforms the `.tcyr` suites and `.bcyr` benches the same
   way. Its exception list names the hand-written functions (`slerp`, D15). *(As built, M1b part 1: the suites and
   benches go to `tests/f64/`; names a shared file defines without a twin stay as they are; `--build` compiles the f64
   tier; and the one difference of definition, glam's `acos_approx`, is a helper pair in `src/mathx.cyr`, so no
   function is an exception.)*
3. `gen.py` is one Python model with `--prec 32` / `--prec 64`.
4. From M1, every gate checks that `gen_f64.py --check` passes and that the f64 files compile. The f64 golden rows and
   the shipping wait for M8 (2.1.0). Probe P11 proves the whole path on `fatigue` first.

### 0.4 D15 in detail: glam's operation order

- **What 1.2.0 runs.** hisab 1.4 builds glam 0.29.3 with default features, so on x86_64 `Quat`, `Vec4` and `Mat4` are
  `__m128` types:
  - `Quat * Vec3` goes through `mul_vec3a` (SSE2), and `Quat * Quat` through shuffles and sign masks;
  - `Vec3` is always scalar;
  - aarch64 builds take the NEON path.
  1.2.0 has no single set of bits. *(Measured, M1b part 3b: of the operations 1.2.0 calls, the SSE2 path orders only
  `Quat`'s `dot`, `normalize`, `Quat * Quat` and `slerp` differently, and `slerp` takes its sines from glam's own
  `m128_sin` polynomial. `mul_vec3a`, `Vec3A::cross` and the Mat4 products compute the scalar path's expression in
  every lane, and agree with it on every P4 input; `scripts/oracle/glam_sse2.py`, port-parity.md §16.)*
- **What the port runs.** The scalar path is glam's portable definition, the same on every target, and the one its
  f64 types share. Each of the ~25 operations sharira calls is transcribed in Python (`gen.py`'s `glam` module) and in
  `src/vecmath.cyr` from the same file and line, with the source location in a comment. Probe P4 checks both
  implementations bit for bit over 10⁶ seeded inputs per operation on three targets. It also records how often SSE2's
  order changes a result: that is the class F (1) model.
- **The operations** (1.2.0's library call sites):
  - `Vec3`: `length`, `dot`, `cross`, `normalize`, `try_normalize`, `normalize_or_zero`, and `+ − ×` scalar or
    component-wise;
  - `Vec2` in the hull and ZMP;
  - `Quat`: `from_axis_angle`, `from_euler(XYZ)`, `to_euler(XYZ)` (through `Mat3::from_quat` and glam's `atan2` /
    `sqrt` extraction), `from_mat3`, `inverse` (the conjugate), `slerp` (with `acos_approx`), `Quat * Quat`,
    `Quat * Vec3`;
  - `Mat4`: `from_rotation_translation`, `col`, `truncate`, `transform_point3`, `Mat4 * Mat4`; `Mat3::from_cols`.
- **Transcendentals inside glam** become the vendored correctly rounded ones: `sin_cos` → `_shar_cr_sincosf`,
  `atan2` → `_shar_cr_atan2f`, `sqrt` → the correctly rounded `f64_sqrt` narrowed (exact for f32, since 53 ≥ 2·24 + 2).
  `acos_approx` stays a polynomial (D15).

---

## 1. References and the language

### 1.1 Porting models (method only; the Rust → Cyrius mapping comes from the Cyrius docs, §8)

- **jantu** ([plan](../../../jantu/docs/development/jantu-port-plan.md), accepted 2026-12-02) is the **structural
  template**: the same maintainer, the same day, an f32 library with bhava as a consumer, Python-only from day one. This
  plan keeps its sections, classes and probe numbering where they apply.
- **soorat** (in progress) is the model for f32 3D math:
  - `src/math.cyr`: column-major matrices, vectors and quaternions by pointer with out pointers, inputs read before
    outputs are written;
  - `src/crf32.cyr`: correctly rounded f32 from correctly rounded f64, settling midpoints with the accurate path;
  - `src/animation.cyr`: skeletons and joint matrices in Cyrius.
- **rasayan 2.0.1** is the tooling template:
  - `scripts/oracle/`: `golden.py` (TSV format 1), `gen.py`'s `stateful()` generator, `mpfr_ref.py`, `cr_verify.py`;
  - the harness `tests/parity.tcyr`, `parity_core.cyr` and `ulp.cyr`;
  - `scripts/gates.sh`, `surface_parity.py`, `rust_test_ledger.py`;
  - `src/mathx.cyr`, `src/json.cyr`, `src/logging.cyr`;
  - and the optional-dependency bundles (P5).
- **pramana 2.0.1**:
  - ADR 010 (corpus generated by Python, never committed, digests committed);
  - `scripts/vendor_crmath.py` (copies a chosen closure from kimiya's tag and renames the prefix);
  - ADR 008 (local stand-ins for library gaps);
  - `dce = true`; `scripts/upstream_ledger.py`.
- **kimiya 2.0.1**:
  - where the correctly rounded `exp`, `ln`, `pow`, `sin`, `cos`, `sincos`, `acos` and `atan2` come from;
  - ADR 0003 (transcribe missing hisab routines), ADR 0006 (correct rounding as the target) and ADR 0007 (the shared
    work-table pool).
- **Cyrius 6.7.18** (`/home/macro/Repos/cyrius`): `docs/guides/cyrius-guide.md`, `docs/stdlib-reference.md`,
  `docs/stdlib-modules.md`, `docs/platform-status.md`, `docs/development/ecosystem-migration.md`,
  `docs/development/issues/`, `docs/development/proposals/`.
- **vidya** (`/home/macro/Repos/vidya/content/cyrius/`):
  - `language/core.cyml`: types (f32 is not a legal return type), nested struct literals, the field-chain rules;
  - `language/features.cyml` and `language/tooling.cyml`: `cyrius port`, `distlib`, `deps`;
  - `language/stdlib_modules.cyml`: freelist, bayan, sakshi.

### 1.2 Language review: Cyrius 6.7.18 against sharira's Rust surface

Reviewed 2026-12-02 against the guide, the stdlib, vidya's notes and the open issues. jantu's review, the same day,
covers every row sharira shares with it; this table repeats those briefly and adds what sharira needs beyond jantu.

Abbreviations:
- **G**: `cyrius/docs/guides/cyrius-guide.md`
- **I/**: `cyrius/docs/development/issues/`
- **Pr/**: `cyrius/docs/development/proposals/`

**The review found no language reason to drop any module or feature.** Every gap has a workaround a sibling port
already uses or that the probe showed.

| Rust feature | sharira's use | Cyrius 6.7.18 | Verdict |
|---|---|---|---|
| `f32` scalar | everything but the f64 islands | first-class scalar, bit-identical to binary32. Gaps: no `: f32` return, no `const K: f32`, f64-literal misread (warned), silent bit copy into f64 (jantu §1.2; I/2026-11-15-f32-returns-consts-and-f16) | the f32 tier's type, with jantu's conventions |
| glam `Vec3` / `Quat` / `Mat4` fields | `Bone.local_position`, `local_rotation`, muscle offsets, IK targets | **nested structs, inline, f32-packed** (probe: 12 / 16 / 52 bytes); assignment copies; structs over 16 bytes return through a hidden pointer (G:1511–1962) | `SharVec3`, `SharQuat`, `SharMat4` value structs; `src/vecmath.cyr` by pointer |
| `&mut self.field` passed on | in-place quaternion and vector updates | **`&x.f` is refused** (G:1369–1374); **a typed pointer plus n scales by the pointee's size**, silently (probe) | generated `_shar_<type>_<field>_at(p)` byte-offset helpers, a layout test in every gate, `--bounds` runs (§0.3) |
| `self.x = f(…)` with `f` returning a struct | every FK and IK update | `s.f = g(t.e)` stores the argument, not the result, when `g` returns a struct. Silent, **High** (I/2026-11-09-field-store-of-struct-call-copies-a-field-argument) | out-pointer style for every vecmath result (soorat's); any by-value call is bound to a local first (`CLAUDE.md` rule) |
| Operator overloading | glam's `*`, `+`, `-` | `T_add`-style operator functions exist (G:1944) | not used: explicit `shar_quat_mul(out, a, b)` keeps the operation order visible and avoids struct returns into fields |
| Float math | `exp` 6, `cos` 1, `acos` 2, `ln` 1, `powf` 6 (5 f64, 1 f32), `sqrt`, `powi` 10; glam's `sin_cos`, `atan2`, `sqrt` | builtins within 1 ulp, not correctly rounded; `sin` / `cos` the same bits everywhere, `exp` / `ln` / `atan` not (G:4734–4782). No public `fmod`, `is_nan`, `is_finite` | vendored correctly rounded set (kimiya), `crf32` narrowing for the f32 tier; `sqrt` / `floor` / `ceil` builtins (exact) |
| Integer shifts and wrapping | morphology's u64 hash (`x >> 33`, `wrapping_add`, `as u32`) | **`>>` is the logical shift and `>>>` the arithmetic one** (probe P1, port-parity.md §0.2: `-9 >> 1` is 2⁶³ − 5, `-9 >>> 1` is −5); `+` / `*` wrap at 64 bits; `/` truncates toward zero | Rust's `u64 >>` is `>>`, `i64 >>` is `>>>` (`CLAUDE.md` rule) |
| `rem_euclid` | gait's cycle position | no `fmod` (Pr/2026-12-02-exact-f64-fmod-and-rem-euclid, mastishk's) | exact `_shar_rem_euclid` on integer bit operations, `UPSTREAM(L2)` |
| `min` / `max` / `clamp` | 38 sites, 1.2.0's NaN guards | `f64_min(a, b)` is `a < b ? a : b`: a NaN is ignored only as the first operand (I/2026-11-11-f64-min-max-drop-nan-only-as-first-operand) | `_shar_min` / `_shar_max` / `_shar_clamp` with Rust's rules |
| Owned `Vec<T>` of structs | bones, joints, muscles, matrices, gaits, scales | `vec` holds 8-byte words and aborts on allocation failure (I/2026-11-11-vec-keeps-outgrown-buffer-and-aborts); `freelist` gives O(1) alloc/free | freelist-owned strided record arrays with fallible growth (D8) |
| `String` fields | bone, joint, muscle, gait and morphology names; soorat labels | `Str` and byte strings; no owned-string type with a drop | bytes in the owner's string arena; lookups compare bytes (class A) |
| `Option<T>` fields and returns | `parent: Option<BoneId>`; `JointLimits`' three `Option<AxisLimit>`; `IKTarget`'s `Option<Quat>` / `Option<Vec3>`; `Pose`'s `Vec<Option<Quat>>`; `bone_direction`, `position`, `rotation` → `Option` | value-form `Option` / `Result` allocate nothing; small-struct `Result` payloads are read as addresses (I/2026-11-08-small-struct-result-payload-read-as-address) | a `−1` sentinel for `BoneId`; a presence flag beside each optional field; presence plus out-pointer for returns; never a struct payload in a `Result` |
| Data-carrying enum | `ShariraError(String)` | no tagged unions (Pr/2026-12-02-data-carrying-enum-variants) | codes (D7) |
| `#[non_exhaustive]` unit enums | `GaitPhase`, `GaitType`, `JointType`, `MuscleGroup`, `BodyPlan` | integer enums with global variant names; `match` needs a `_ =>` arm; an enum is no return type (G:6965–7460) | `SHAR_*` members, append-only, shared by both tiers |
| Fixed arrays in structs | soorat's `[f32; 3]`; `Mat4`'s 16 floats | no array fields (Pr/2026-12-02-inline-fixed-array-struct-fields) | three named f32 fields; `SharMat4` as four `SharVec4` columns |
| Sorting | `sort_by(total_cmp)` (`GaitController::new`); `sort_unstable_by(partial_cmp…)` (the hull) | no stdlib sort over records | a stable insertion sort keyed by `total_cmp`'s bit order (gait); the hull's sort on finite points only (D11), where any correct sort gives the same hull |
| Iterator chains, closures | `.sum()` 6, `fold` 1, `zip`, `filter_map`, `position` | closures capture floats untyped (I/2026-11-15-closure-captured-f64-is-untyped-in-arithmetic) | explicit loops in the source's order, seeded as Rust's float `Sum` (−0.0) |
| serde derives | 30 types | `#derive(Serialize)` writes f32 widened; decoder bugs (I/2026-11-07-derive-serialize-…, I/2026-11-12-…) | hand codecs (D6) |
| `thiserror`, `tracing`, `tracing-subscriber` | `ShariraError`, 11 events, `logging::init` / `try_init` | sakshi spans and events, `lib/log.cyr`, `getenv` | D7, D12 |
| Namespacing | 19 public modules, `pub use` re-exports | one namespace, last duplicate wins silently (I/2026-11-11-duplicate-fn-across-bundles-last-wins) | prefixes (D4) |
| Attributes | `#[must_use]` on pure functions, `#[inline]` on hot paths | `#must_use`, `#inline`, `#pure`; an attribute before a `var` attaches to the next fn (I/2026-11-09-an-attribute-before-a-var-attaches-to-the-next-fn); `#inline` refuses some numeric helpers (I/2026-11-11-inline-refuses-small-numeric-helpers) | attributes only directly on functions; inlining measured at P9 |
| SIMD | glam's SSE2 / NEON | `f32v4`, `f32v8`, `f64v2`, `f64v4` with runtime gating (G:4783–5075) | scalar in 2.0; a SIMD path only where it is bit-identical to the scalar order (§9) |
| Tests, benches, fuzz, coverage | 244 tests, 35 benches, 1 example | `.tcyr` (`--bounds`), `.bcyr`, `.fcyr` (`--poison`); `coverage` counts functions | port; 80% function coverage |
| `cyrius port` | M0 | moves the Rust tree to `rust-old/` and scaffolds; overwrites `CLAUDE.md`, the roadmap, `state.md` and workflows, writes 0.1.0, leaves `bench` out of `[test] stdlib` (I/2026-11-08-cyrius-port-clobbers-project-docs-and-omits-bench) | M0 step 2 restores from git |

---

## 2. What is different about sharira

1. **A 3D math layer under everything.** 1.2.0 never writes vector math itself; glam does, and its four code paths
   disagree in the last bits (§0.4). The port owns that layer (`src/vecmath.cyr`, D15, D16) and proves it before any
   module uses it (M1 part b).
2. **Owned, growing, named data.** Skeletons gain bones through `add_bone`, bodies gain joints and muscles, and every
   one of them carries a name. sharira is the first port in the family whose core types own collections and strings
   (D8).
3. **Modules depend on each other.**
   - `skeleton` underlies `joint`, `pose`, `kinematics`, `body`, `ik`, `muscle`, `allometry`, `morphology` and
     `soorat`;
   - the IK and soorat tests build their fixtures with `allometric_skeleton`.
   So the milestones follow dependency order (§7), unlike jantu's leaves.
4. **Iterative and geometric algorithms, transcribed exactly** (rasayan P9):
   - FABRIK: a data-dependent iteration count, a reachability test with `tolerance.max(1e-6)`, and the effector
     orientation solve;
   - the two-bone law of cosines with its pole-plane fallbacks;
   - Andrew's monotone-chain hull and the Euclidean stability margin;
   - the fatigue model's two regimes and closed-form endurance.
   Golden rows record iteration counts and branch taken.
5. **Stateful updates** become class T trajectories: `FatigueState::update`, the muscle activation dynamics,
   `GaitController::update`, `Body::update` (with its cache invalidation through `pose_mut`), and
   `MetabolicCoupling::tick` across the rasayan boundary.
6. **Rust's NaN semantics are load-bearing.** The 1.2.0 audit added guards throughout:
   - `x.is_nan() || x <= 0.0`, `unit_clamp` mapping NaN to 0;
   - `AxisLimit::clamp`'s NaN-bound and inverted-bound rules;
   - the `dt ≤ 0 or NaN` early returns.
   Every NaN, ±inf and negative-input test becomes golden rows.
7. **Order-sensitive code.**
   - float sums (6) and one fold fix a summation order and a seed;
   - `GaitController::new` sorts by `total_cmp` (stable, a total order over NaNs and signed zeros);
   - the hull's unstable sort is only well defined on finite points (D11);
   - `chain_to_root`'s cycle guard and `get_bone`'s O(1)-then-scan lookup define which bone wins on duplicate IDs.
8. **Mixed precision.** The f64 islands meet the f32 core at `as f32` / `as f64` casts (37 sites). Each cast is
   transcribed: widening is exact, narrowing rounds to nearest.
9. **A cross-library boundary.** `bioenergetics` couples sharira's f32 `FatigueState` to rasayan's f64 energy state
   (D17).
10. **Consumers.**
    - bhava's call shapes get dedicated rows: `body_mass_to_bmr` and the `GaitType` set.
    - The impetus, ushma and dravya bridges (`bridge.rs`, pure value conversions) get rows over their inputs' edges.
      impetus will consume them when it un-defers its bridge.
11. **Determinism is a feature here.**
    - 1.2.0's FK, IK and quaternion results differ between x86_64 (SSE2), aarch64 (NEON) and glibc versions.
    - The port's are the same bits on every target, which kiran's lockstep simulation needs.
12. **Two precisions from one source** (§0.3).

---

## 3. Accuracy: what Cyrius can do better than Rust

### 3.1 Method

- **The f32 tier's reference value** of a row is 1.2.0's formula, in the spec's operation order (glam's scalar path
  for 3D math, D15), with:
  - every f32 `+ − × ÷ √` rounded to binary32, and every f64 one to binary64; neither Rust nor Cyrius contracts to
    FMA, which P8 confirms;
  - every `exp`, `ln`, `pow`, `sin`, `cos`, `acos` and `atan2` correctly rounded to the precision of its operand:
    MPFR at 24 bits with binary32's exponent range and `mpfr_subnormalize`, or 53 bits;
  - literals as the nearest value of their decimal text at their type (D9);
  - glam's `acos_approx` evaluated as the polynomial it is (D15).

  Classes B, C and T compare at **0 ulp**.
- **The f64 tier's reference** is the same formula in binary64, at 0 ulp. `slerp` uses glam's f64 definition, the correctly rounded `acos(clamp(x, −1, 1))`.
- **Rust 1.2.0's own bits are modelled, not run.** `libm_model.py` takes the reference arithmetic and changes two
  things, which is what 1.2.0 runs on x86_64 Linux:
  - glibc's `expf`, `logf`, `sinf`, `cosf`, `acosf` and `atan2f` (and the f64 `pow`) through ctypes;
  - glam's SSE2 order for `Quat * Quat`, `Quat * Vec3` and the `Mat4` products. *(As built, M1b part 3b:
    `glam_sse2.py`, whose `REPLACES` stands in for glam.py's functions. Of these only `Quat * Quat` orders differently;
    `Quat::dot`, `normalize` and `slerp` join it, `slerp` through glam's `m128_sin`, so 1.2.0's x86_64 `slerp` calls
    no glibc function at all.)*

  *(2.2.0: `class_f.py` also reads JSON as serde_json 1.0.154 does, which misrounds some numbers and skips unknown
  members unread, and keeps 1.2.0's bone strength; ADR 005.)*

  Class F lists every row where it differs from the reference.

### 3.2 What f32 costs 1.2.0 (to be measured by probe P6)

Rust's f32 loses accuracy where a per-step change falls below half an ulp of the state, or where error compounds
along a chain. P6 measures each candidate in both tiers against the exact value, at `dt` 1/60, 1/30, 0.1 and 1:

| Candidate | Why it may matter |
|---|---|
| FK along a 100-bone chain | about 100 compounded quaternion and matrix products; the effector's position error grows with chain length and reach |
| repeated `pose_blend` / `slerp` | `acos_approx`'s error plus renormalization drift |
| long gait clocks | `time_s` is f32. At t = 10⁶ s (11.6 days) an f32 ulp is 0.0625 s, 6% of a 1 s stride, so `limb_phase` jitters |
| `FatigueState::update` at small `dt` | the implicit-Euler compartments' per-step transfer `dt·F·MA` against MF's ulp near 1 |
| muscle activation dynamics | `dt / τ` with τ 10–40 ms at large `dt` |
| FABRIK convergence | the tolerance test against f32 position noise; iteration counts in f32 against exact |

The f32 tier keeps whatever P6 finds, because it matches 1.2.0. ADR 005 documents the findings and points long-running
consumers to the f64 tier.

### 3.3 Expected gains, Cyrius over Rust

- **The f32 tier:**
  - correctly rounded `expf`, `logf`, `sinf` / `cosf` (every quaternion from an angle), `acosf` and `atan2f`
    (every Euler extraction in joint clamping); glibc's `cosf` alone misrounds about 1 argument in 75 (soorat P3);
  - the same bits on all three targets, where 1.2.0 differs by target and libm (§2 item 11);
  - NaN and ±inf handled exactly as specified.
- **The f64 tier:** all of that at binary64, about 9 more significant digits, the correctly rounded `slerp`, and none
  of the f32 drift P6 finds.
- **No new physics in 2.0 or 2.1** (D11).

### 3.4 What accuracy costs

- **Correctly rounded transcendentals cost 39–138 ns** each (kimiya's measurements), against a few ns for glibc's f32
  functions. The expensive sites are:
  - `Joint::clamp_rotation` (`to_euler`: three `atan2f` and a `sqrt`; `from_euler`: three `sincosf`), and so
    `Body::constrain_pose`;
  - each IK joint's `rotation_between` (`acosf` and a `sincosf`);
  - the Hill force-length and tendon curves (`expf`);
  - the fatigue endurance closed form (`logf`).
- **FK has no transcendental.** Its cost is scalar arithmetic against glam's SSE2 and struct copies (I/2026-11-02-
  memcpy-memset-byte-loops-dominate-frame-copies). soorat's straight-line `mul_mat4` runs 115 ns, against the loop
  form's 294.
- **Measured at M0 part 3b (P9, port-parity.md §6):**
  - the binary32 primitives cost 72–162 ns, the binary64 ones 45–141, and the stdlib's builtins 20–37;
  - a `Mat4` product costs 111 ns in binary32 and binary64 alike, in any source shape;
  - an `fk_chain_100` skeleton takes 17.3 µs against Rust's 1,431 ns (12×), and `ik_two_bone` 1.10 µs against 444 ns
    (2.5×, most of it four transcendentals);
  - `#inline` takes none of the out-pointer vector helpers (three parameters, two of them `*T`);
  - the cause (part 3c, disassembly): about 11 instructions per float operation, each operand moved from a general
    register into XMM and back. glam's column-major product sums each lane as the scalar path does, so `f32v4` lanes
    give the same bits; M1b measures whether they are faster. *(Measured, M1b part 4: the same bits on 1,052,672
    products, but 273–714 ns against the scalar 105–108 ns in three packed shapes, so the scalar form stays;
    `scripts/probes/p9_f32v4.bcyr`, port-parity.md §17.)*
- **The vendored math is about the size of sharira.** The closure for eight functions with their tables, plus `crf32`,
  is a few thousand lines, until ganita ships a correctly rounded tier (L1).
- **One class of speedup is allowed: anything bit-identical.** For example, `sincos` for one angle instead of
  separate `sin` and `cos`; reusing `WorldTransforms`; later, an f32-specific algorithm per function, checked against
  `crf32` over all 2³² inputs.

---

## 4. Scope

### 4.1 Everything, by milestone

Each f32 module listed here gets a generated f64 twin at M8.

| Milestone | Rust module | Code lines | Public fns | Unit tests | Doc tests | Benches | Cyrius module(s) (f32 tier) |
|---|---|---|---|---|---|---|---|
| M1a | *(correctly rounded primitives, NaN helpers)* | — | — | — | — | — | `src/crmath_data.cyr`, `src/crmath.cyr` (vendored), `src/crf32.cyr`, `src/mathx.cyr` |
| M1a | *(JSON and Debug text)* | — | — | — | — | — | `src/fmtf.cyr` (vendored), `src/json.cyr` |
| M1a | `error.rs` | 18 | — | 1 | — | — | `src/error.cyr` (shared), `src/str_debug_data.cyr` (vendored from pravash 2.0.1: rustc's str escape set) |
| M1a | `logging.rs` | 9 | 2 | 1 | 1 | — | `src/logging.cyr` (shared) |
| M1a | *(constants, defaults, field layouts)* | — | — | — | — | — | `src/constants.cyr`, `src/layout_data.cyr`, `src/<module>_data.cyr` (generated) |
| M1b | *(glam 0.29.3's scalar path, D15)* | — | — | — | — | — | `src/vecmath.cyr`; glam's `acos_approx` pair in `src/mathx.cyr` |
| M2a | `skeleton.rs` | 189 | 15 | 12 | — | 7 | `src/skeleton.cyr` |
| M2a | `joint.rs` | 167 | 12 | 14 | — | — | `src/joint.cyr` |
| M2a | `pose.rs` | 78 | 7 | 8 | — | 1 | `src/pose.cyr` |
| M2b | `preset.rs` | 49 | 4 | 6 | — | — | `src/preset.cyr` |
| M2b | `allometry.rs` | 240 | 13 | 14 | — | 1 | `src/allometry.cyr` |
| M2b | `morphology.rs` | 152 | 11 | 11 | — | 1 | `src/morphology.cyr` |
| M2c | `kinematics.rs` | 105 | 7 | 9 | — | 3 | `src/kinematics.cyr` |
| M2c | `body.rs` | 111 | 13 | 10 | — | 1 | `src/body.cyr` |
| M3 | `ik.rs` | 291 | 5 | 21 | — | 3 | `src/ik.cyr` |
| M4 | `muscle.rs` | 192 | 10 | 22 | — | 3 | `src/muscle.cyr` |
| M4 | `fatigue.rs` | 115 | 7 | 19 | 1 | 2 | `src/fatigue.cyr` |
| M4 | `bioenergetics.rs` | 67 | 4 | 7 | — | — | `src/bioenergetics.cyr` (`[lib.bio]`) |
| M5 | `gait.rs` | 390 | 19 | 33 | — | 5 | `src/gait.cyr` |
| M5 | `biomechanics.rs` | 128 | 8 | 19 | — | 6 | `src/biomechanics.cyr` (with the transcribed hull) |
| M6 | `bridge.rs` | 116 | 15 | 19 | — | — | `src/bridge.cyr` |
| M6 | `integration/soorat.rs` (+ `mod.rs`) | 166 | 5 | 10 | — | 2 | `src/soorat.cyr` |

**Totals:** 157 of 157 public functions and methods, 236 unit tests, 2 doc tests, 6 integration tests (M7), 35
benchmarks and 1 example (`basic.rs`, M7). `lib.rs` (34 lines of module wiring and re-exports) becomes the bundle
lists. Each module's JSON codecs, `Debug` writers and `_eq` functions land in that module's part.

### 4.2 Rust features → Cyrius

| Rust feature | Cyrius |
|---|---|
| *(default: none)* | `[lib]` |
| `soorat-compat` | `src/soorat.cyr` in `[lib]`; DCE drops it from consumers that never call it (D5) |
| `bioenergetics` | `[lib.bio]`: `[lib]` + `src/bioenergetics.cyr` on rasayan 2.0.1 (2.1.0 since 2.2.0), optional `[deps.rasayan]` (D5, D17) |
| `logging` | `src/logging.cyr`, in every bundle: sakshi + `lib/log.cyr`, `SHARIRA_LOG` via `getenv` (D12) |
| *(new)* f64 precision | `[lib.f64]`, `[lib.bio64]`, `[lib.dual]`, 2.1.0 (D1, D5) |

### 4.3 API changes in the Cyrius version (seed for ADR 002)

| # | Rust 1.2.0 | Cyrius 2.0.0 (f32 tier) / 2.1.0 (f64 tier) | Golden comparison |
|---|---|---|---|
| 1 | f32 parameters and returns | **f32 tier:** the same types, but an f32 is returned as bits in an `i64` (Cyrius refuses `: f32` returns); callers bind `var r: f32 = shar_…(…)`. **f64 tier:** `shar64_*`, f64 throughout | each tier against its reference; 1.2.0's modelled bits as class F |
| 2 | glam `Vec3` / `Quat` / `Mat4` by value; `pub use hisab` | `SharVec3` / `SharQuat` / `SharMat4` value structs passed by pointer, results through out pointers; no hisab re-export (D16) | component-wise |
| 3 | `ShariraError` variants with `String` payloads, `thiserror` Display text | `SHAR_ERR_*` codes; the detail in a level-gated event (D7) | code, class A; text not compared |
| 4 | methods; `impl Default`; preset constructors (`Gait::human_walk`, `GaitController::bipedal_default`, …) | `shar_<type>_<method>(p, …)`; `shar_<type>_default(out)` and `shar_<type>_<preset>(out)` filled from generated data | per function |
| 5 | `Vec`-owning types and `String` names | freelist-owned record arrays with `_drop`, names in the owner's string arena, fallible growth (D8) | element-wise; names as bytes, class A |
| 6 | `Option<BoneId>`, `Option` fields, `Option` returns | `−1` sentinel; presence flags; presence plus out-pointer | presence and index class A |
| 7 | `Vec<FootPlacement>`, `Vec<Vec2>` (hull), soorat builders returning owned structs | caller buffer plus count, or an owned array (D8) | element-wise |
| 8 | `usize` / `u8` / `u16` / `u32` parameters and fields | i64, saturated into the Rust type's range (D9) | rows at 0, the maximum and just outside |
| 9 | glam's per-target operation order | glam's scalar path on every target (D15) | class F (1) reports the SSE2 differences |
| 10 | `slerp` (`acos_approx`) | f32 tier: unchanged. f64 tier: glam's own f64 `slerp`, `acos(clamp)`, on the correctly rounded `acos` (D15) | each tier against its reference |
| 11 | `support_polygon` with a non-finite contact point: unspecified, may panic | non-finite points dropped before the hull (D11) | rows with NaN / ±inf at every position |
| 12 | `GaitController::current_gait` clones | returns a pointer to the current gait, or blends into caller storage while transitioning (D11) | the gait, field by field |
| 13 | 1.x JSON documents (f32 text, glam arrays) | f32 tier byte-compatible both ways; f64 tier reads 1.x and writes f64 text (D6) | reader and writer rows, class A |
| 14 | the `logging` feature's `EnvFilter` directives | level names and `sharira=<level>`; other syntax refused with a warning (D12) | parsing rows, class A |
| 15 | `#[non_exhaustive]` enums | integer `SHAR_*` members, append-only, shared by both tiers, returned as i64 | class A |
| 16 | `derive(Debug)`, `derive(PartialEq)` | `shar_<type>_debug`, `shar_<type>_eq` (D13) | class A |
| 17 | `bioenergetics` on rasayan 1.2 (Rust) | `[lib.bio]` on rasayan 2.0.1 (Cyrius; 2.1.0 since 2.2.0); `MetabolicCoupling.energy` is an `RyBioenergyState` (D17) | the tick's state, class T |

### 4.4 Not carried

Rust mechanics only:
- `#[inline]`; `#[must_use]`, which becomes `#must_use`
- lifetimes and `Clone` / `Copy` derives (struct copies instead)
- the `Hash` derive on `BoneId`, an integer in Cyrius
- the `pub use hisab` re-export (D16)

Nothing observable is dropped.

---

## 5. M0: prep, then initialize with `cyrius port`

0. **Freeze the spec.** *Maintainer: git only.*
   - 1.2.0 is tagged (`9543df3`). Publish it to crates.io if that hasn't happened, so bhava 2.x keeps building
     (D14), and move the zugot recipe from 1.1.0 to 1.2.0.
   - The 2026-12-02T00:29:30Z benchmark record (35 benches) becomes the Rust column of
     `docs/benchmarks-rust-v-cyrius.md`.
   - Check crates.io reverse dependencies and record them in the header table.
1. **Scaffold.**
   - Run `cyrius port --dry-run .`, then `cyrius port .`. It moves `Cargo.toml`, `src/`, `tests/`, `benches/`,
     `examples/` and `target/` into `rust-old/`.
   - Move by hand into `rust-old/`: `Makefile`, `deny.toml`, `rust-toolchain.toml`, `codecov.yml`,
     `scripts/bench-history.sh`, `scripts/version-bump.sh`, `bench-history.csv`, `benchmarks.md`,
     `docs/architecture/overview.md`, `docs/guides/testing.md` and the Rust workflows. (As run: `cyrius port` moved the
     manifest files, `bench-history.csv` and `benchmarks.md` itself.)
   - Add `rust-old/LINES_OF_SOURCE.txt`. Do not track `rust-old/Cargo.lock`: nothing builds the crate.
2. **Repair what the scaffold overwrites** (an open issue at 6.7.18).
   - Restore `CLAUDE.md`, merging this repo's process with the Cyrius rule translations (rasayan's and jantu's):
     - cleanliness becomes `cyrius lint`, `fmt --check`, `vet`, `audit` and `doc --check`;
     - `#must_use` on pure functions;
     - "no unwrap or panic" becomes "no abort path";
     - "every type is serde" becomes "every type has JSON codecs and a round-trip test";
     - `SHAR_` enum members are append-only, and `#[non_exhaustive]` becomes the `_ =>` arm rule;
     - bind every by-value call to a local before a field store;
     - field addresses only through the generated `_at` helpers (§0.3);
     - "Vec arena over HashMap" becomes "strided record arrays".
     - Add §0.3's f32 conventions and a rule that `src/f64/` is generated and never edited.
   - Restore the roadmap (rewritten for 2.x, §12), the README, the CHANGELOG, the workflows and `.gitignore` (`build/`,
     `tests/golden/`).
   - Keep `VERSION` at 1.2.0 until M7.
   - The ADRs (`docs/adr/`, all 2026-12-02): 001, the port and D1–D17 (with the plan's acceptance); written at M0
     part 1:
     - 002: the divergences, §4.3;
     - 003: correct rounding at both precisions;
     - 004: JSON, D6;
     - 005: the two tiers, D1, with P6's table (appended at M0 part 3);
     - 006: glam's scalar path and owning the vector layer, D15 and D16.
3. **`cyrius.cyml`.**
   - `version = "${file:VERSION}"`, `cyrius = "6.7.18"`, `[build] dce = true`.
   - `[deps] stdlib = […]`: every leaf the code calls (math, alloc, freelist, atomic, result, tagged, str, fmt, io,
     bayan, sakshi, log).
   - `[deps.rasayan]`: git, tag `2.0.1`, `modules = ["dist/rasayan.cyr"]`, `optional = true`;
     `[features] bioenergetics = ["rasayan"]`.
   - `[lib]`, in dependency order (no `src/` file includes another): error, constants, layout_data, crmath_data,
     crmath, crf32, mathx, fmtf, json, logging, vecmath, then the modules in milestone order, soorat last.
   - `[lib.bio]` is `[lib]` plus `bioenergetics`. `[lib.f64]`, `[lib.bio64]` and `[lib.dual]` arrive at M8.
   - `[test] stdlib = ["assert", "bench"]`.
4. **Math check** (P1's scope). Compare Rust's and Cyrius's:
   - NaN semantics for `min` / `max` / `clamp` and 1.2.0's `unit_clamp`;
   - `is_finite` / `is_nan` as bit tests on 32- and 64-bit patterns;
   - `floor`, `ceil`, `rem_euclid`;
   - float → usize / u32 / u16 casts (saturating, NaN → 0) and integer → f32 casts;
   - `total_cmp`'s order;
   - the seed of Rust's float `Sum` (−0.0);
   - `to_radians` / `to_degrees` (core's constants);
   - `powi`'s multiplication order (`__powisf2` / `__powidf2`);
   - signed zeros.
5. **The reference tooling** (`scripts/oracle/`, Python only):
   - `golden.py`: vendored from rasayan, TSV format 1 (`fn  class  inputs  outputs  note`; f32 as `g:<8 hex>`, f64 as
     `f:<16 hex>`).
   - `mpfr_ref.py`: the MPFR binding at 24 bits (binary32 range) and 53 bits.
   - `glam.py`: glam 0.29.3's scalar operations (D15), each citing its source file and line, at either precision,
     with pluggable transcendentals. *(As built, M0 part 2b: the SSE2 orders for class F move to M1b, beside the vector
     layer's rows that use them.)*
   - `libm_model.py`: 1.2.0's x86_64 path (§3.1), class F: glibc's functions through ctypes, and a `--report` of
     where they misround on the corpus.
   - `rustsrc.py`: reads `rust-old/src` as text: `const` items, `Default` and preset literals, the bone names and
     layouts the presets and `allometric_skeleton` build, doc examples, and every float literal (D9). It carries a
     completeness proof that every `const` and literal-built default is covered.
   - `layout.py`: every struct's field offsets for both tiers. It writes `src/layout_data.cyr` (the f32 tier, in
     `[lib]`), `src/f64/layout_data.cyr` (the f64 tier's, which names `Shar64*` types `[lib]` lacks; gen_f64.py leaves
     it to layout.py) and the layout test; `--self-test` proves the model against the compiler before any struct
     lands. *(As built, M1b part 1: the shared files' structs, which have no twin, go to `src/layout_shared_data.cyr`,
     which both bundles take, and each tier has its layout test, `tests/layout.tcyr` and `tests/f64/layout.tcyr`.)*
   - `gen.py`: per-module input vectors (edges, the Rust tests' cases, seeded grids on rasayan's xorshift64*), the
     accurate outputs at `--prec 32` and `--prec 64`, the class F model, and the data files. `--check` regenerates in
     memory and compares bytes.
   - `cr_verify.py`: the dense MPFR sweep of the vendored primitives at both precisions (`--quick` for routine runs).
   - `digests.txt` (D2).
6. **Data and code generation**, never retyped:
   - `src/constants.cyr` (fatigue's three rates, muscle's tendon strain, `PI`, `INFINITY`, per tier);
   - `src/<module>_data.cyr`: every `Default`, preset and literal-built constructor, and the preset skeletons' bone
     tables;
   - `scripts/vendor_crmath.py`: the closure of `exp`, `ln`, `pow`, `sin`, `cos`, `sincos`, `acos` and `atan2` from
     kimiya's 2.0.1 tag (2.0.2 since sharira 2.1.2), renamed to `_shar_km_`; `--check` in the gates;
   - `src/crf32.cyr`: the `_shar_cr_<fn>f` (`expf`, `logf`, `sinf`, `cosf`, `sincosf`, `acosf`, `atan2f`, `powf`) after soorat's, each settling a midpoint with its function's accurate
     path;
   - `scripts/gen_f64.py` (§0.3) with `--check`.
7. **The parity harness.** Copy rasayan's `tests/parity.tcyr`, `parity_core.cyr` and `ulp.cyr`, with jantu's f32
   rows. Each row is ok, FAILED, measured, accepted or pending; the exit code is the number of failing modules.
8. **Baselines on three targets** through `scripts/gates.sh`. Run targets one at a time and check for the summary
   line: wine can truncate output under load and still exit 0.
9. **Probes** (`scripts/probes/`, written up in `docs/development/port-parity.md`):
   - **P0: the language facts.** jantu's f32 facts, plus §0.3's: nested f32 struct layout, the refused field address,
     typed-pointer scaling, strided record arrays. Kept as regression probes, so a toolchain change that affects them
     shows.
   - **P1: math semantics** (step 4). Identical to the Python model on three targets, at both precisions.
   - **P2: `_shar_rem_euclid`** against Python's `math.fmod` on 10⁶ arguments: huge, subnormal, ±0, both signs, exact
     multiples of 1.
   - **P3: the primitives.**
     - `vendor_crmath.py --check` and `cr_verify.py --quick` on three targets.
     - For the f32 narrowing: run `expf`, `logf`, `sinf`, `cosf` and `acosf` over **all 2³² inputs** on x86_64, and
       list every argument whose f64 result is an f32 midpoint. Each becomes a golden row, checked against MPFR.
     - `atan2f` and the f64 `pow` (two-argument, so no exhaustive run) get dense MPFR sweeps over sharira's argument ranges.
     - The cost of each per call.
   - **P4: glam.**
     - `glam.py` and `src/vecmath.cyr` agree bit for bit on 10⁶ seeded inputs per operation on three targets.
     - The SSE2 order's disagreement rate per operation (class F's model).
     - `acos_approx` against the correctly rounded `acosf` over every f32 in [−1, 1] (D15's evidence).
     - *(As built, M1b part 3a: compared by digest, not as golden rows: `scripts/probes/p4_glam.py` and
       `p4_glam.cyr` draw the same inputs and fold the outputs into FNV-1a digests, `p4_glam.expected` committed; 88
       operations, all identical on the three targets; the gates run a 2·10⁴-input prefix. `acos_approx` is within 3
       ulp of `acosf` everywhere, so D15's polynomial stays. The SSE2 rate is part 3b.)* *(As built, M1b part 3b:
       `scripts/oracle/glam_sse2.py` transcribes the SSE2 path lane by lane, and `scripts/probes/p4_sse2.py` runs both
       paths over P4's inputs and over a unit stratum, 10⁶ each. Only `Quat::dot`, `normalize`, `Quat * Quat` and
       `slerp` differ: on unit inputs in 33–77% of results, never by more than 2⁻²³ (`slerp` 5·2⁻²⁴). 2.6% of unit
       `slerp` inputs take the other branch on x86_64, the first discrete flip. `p4_sse2.expected` committed, its
       prefix in every gate.)*
   - **P5: memory.**
     - 10⁴ build-and-drop cycles of a 100-bone `Body`, with joints and muscles: zero heap growth after warm-up.
     - 10⁶ frames of FK + two-bone IK + FABRIK + gait update: zero allocation.
     - The out-of-memory path returns `SHAR_ERR_OUT_OF_MEMORY`.
   - **P6: f32 drift and stalls** (§3.2), in both tiers. ADR 005's evidence.
   - **P7: JSON.**
     - Read 1.x documents: glam arrays, `Option` nulls, `BoneId`, tuples, `Pose`, `GaitController`, the nested
       `BioenergyState`.
     - Write serde_json's f32 text byte for byte, and f64 text for the f64 tier.
     - Unknown fields ignored as serde does.
   - **P8: float hygiene** (rasayan p12): literals, signed zeros, no FMA contraction in Cyrius or Python, at both
     precisions.
   - **P9: cost.** `fk_chain_100` and `ik_two_bone` skeletons against Rust's 1,431 and 444 ns; struct copies;
     `#inline` on the vecmath helpers.
   - **P10: platforms** (D10): build `[lib]` for bare-metal ELF and AGNOS userspace and list the missing stdlib leaves.
   - **P11: the transform** (§0.3). `fatigue` hand-written in f32; `gen_f64.py` writes its f64 twin, tests and bench;
     both tiers pass their golden rows on three targets.
   - **P12: rasayan.** `[deps.rasayan]` at tag 2.0.1 resolves and locks; `[lib.bio]` builds with rasayan's bundle; no
     symbol collides (`ry_` / `shar_`); `MetabolicCoupling::tick` rows from the Python model of rasayan 1.2.0's
     `energy.rs` match the Cyrius pair bit for bit.
10. **Draft upstream issues** found by the probes in `docs/development/issues/` (§10), for the maintainer to file.

**M0 gate:**
- `cyrius build` (both profiles) and `cyrius bench` run;
- the harness runs on 0 modules with no warnings;
- `gen.py --check`, `vendor_crmath.py --check`, `gen_f64.py --check`, the layout test and the digests agree;
- `lint`, `fmt --check` and `audit` are clean;
- ADRs 001–006 are written.

---

## 6. Parity policy

### 6.1 Classes

Each class applies to both tiers, against that tier's reference (§3.1).

| Class | Tolerance | sharira examples |
|---|---|---|
| **A, exact** | bit-identical; equal integers, codes and bytes | constants and generated defaults; preset skeletons (bone counts, names, parents); enum values (`GaitPhase`, `GaitType`, `JointType`); `SHAR_ERR_*` codes; booleans (`is_updated`, reachability, validation outcomes); bone lookups and `chain_to_root` sequences; hull vertex order; IK and FABRIK iteration counts; JSON and Debug text |
| **B, arithmetic** | ≤ 2 ulp, expected 0 | `+ − × ÷ √` only: FK matrices and positions, `world_center_of_mass`, `bone_direction`, the law-of-cosines elbow, FABRIK's position passes, the force-velocity curve, GRF per limb, CoT, ZMP, the hull and stability margin, allometric `as f32` narrowing, the bridge conversions, `powi`, gait phase arithmetic and `blend`'s circular interpolation |
| **C, transcendental** | **0 ulp** against the MPFR-evaluated reference at the tier's precision | `from_axis_angle` and `from_euler` (`sincos`), `to_euler` (`atan2`), `rotation_between` and joint violation (`acos`), the force-length and tendon curves (`exp`), pennation (`cos`), endurance time (`ln`), Kleiber and allometric scaling (`pow`), and every row downstream of one |
| **D, iterative** | relative ≤ 1e-12 | only where an ADR names a path that cannot be transcribed bit for bit. None are planned: FABRIK and the fatigue solve are transcribed exactly |
| **T, trajectory** | the full state at chosen frames, bit for bit | `FatigueState` under scripted loads, muscle activation under scripted excitation, `GaitController` speed ramps and transitions, `Body` update/constrain loops, `MetabolicCoupling` ticks; `dt` from 1/240 to 1 s |
| **F, functional (measured)** | none gated: maximum error per row family, plus every discrete flip | (1) The f32 tier against 1.2.0's bits as `libm_model.py` models them: identical except rows downstream of a glibc misrounding or an SSE2 reordering, each listed in ADR 005 *(as measured, also a number serde_json misrounds)*. (2) The f64 tier against the f32 tier: precision gained, every flip (a reachability verdict, a gait phase, a hull vertex, an iteration count) and P6's drift |

- **A zero carries the reference's sign** in every class.
- **Never widen a class to make a row pass.** A failure is a port defect, an upstream defect (draft the issue), or a
  spec defect (the port does it right, with an ADR 002 row).
- **Test every branch point on both sides:**
  - **IK:**
    - reach exactly at `reach + tolerance.max(1e-6)`;
    - a collinear pole (the perpendicular-component fallbacks);
    - `dot` at ±1 in `rotation_between` (the `any_perpendicular` branch);
    - chains of 1, 2 and 3 bones;
    - malformed and cyclic chains.
  - **Muscle:** the tendon's exponential-to-linear switch at 3.3% strain; concentric versus eccentric at v = 0;
    `v` at and past the maximum velocity.
  - **Fatigue:** MR < 0, which selects regime 2; demand ≤ 0; capacity below the load; R = 0.
  - **Gait:** `limb_cycle_position` at whole cycles ±1 ulp; duty-factor edges; a zero `transition_duration`; `dt`
    ≤ 0 or NaN.
  - **Joints:** NaN bounds, inverted bounds, `Fixed` joints; `w` at ±1 in the violation.
  - **Skeletons:** duplicate IDs; a parent stored after its child; a missing parent; non-finite lengths and masses;
    sparse IDs in FK.
  - **Hull:** collinear and duplicate points; fewer than three points; non-finite points (D11).
  - In the f32 tier, every literal D9 flags and every `crf32` midpoint P3 lists that falls in a function's range.

### 6.2 Functional parity with Rust

This is how "Rust is the functionality parity" is proven without running Rust:

- **Surface parity.** `scripts/surface_parity.py` reads `rust-old/src` as text. Every `pub fn`, method, const, type
  and enum member must have an f32-tier counterpart or an ADR 002 row. It is gated. At 2.1.0 it also checks that every
  f32-tier function has its f64 twin.
- **The Rust test ledger.** `scripts/rust_test_ledger.py` accounts for every unit, integration and doc test: each is
  ported into an f32-tier `.tcyr` suite, or folded into golden rows, with the ledger naming the rows.
  - It is gated: **244 of 244** at M7 (236 unit, 6 integration, 2 doc).
  - The f64 tier runs the same suites, transformed.
  - 1.2.0's own FK round-trip tests carry over as written, in the IK suite (+Y chains, −Y legs under a rotated root,
    allometric skeletons, the pole side, orientation).
- **Invariants, in both models and both tiers** (D3):
  - every IK solution's effector, run back through FK, lands within the solver's tolerance or reports unreachable;
  - quaternions from `from_axis_angle`, `from_euler`, `rotation_between` and `slerp` stay unit within the tier's
    bound;
  - fatigue's three compartments sum to 1 at every step.
- **Reference scenarios** from the literature 1.2.0 implements, run in both tiers as `.tcyr` tests plus class B, C
  and T rows:
  - Hill-type muscle: Thelen 2003 force-length, Katz 1939 eccentric slope, Zajac 1989 tendon strain at F_max;
  - Xia & Frey-Law 2008 three-compartment fatigue, with the endurance curve 1.2.0 checks (80% MVC: 20–40 s; 50%:
    90–180 s);
  - Hildebrand footfall sequences for walk, trot, canter and gallop;
  - Alexander 1984 peak GRF per limb;
  - the cart-table ZMP;
  - the allometric scaling exponents 1.2.0 documents.
- **Consumer call shapes:**
  - bhava's `body_mass_to_bmr` and `GaitType` set;
  - the bridges' impetus, ushma and dravya conversions;
  - rasayan's `MetabolicCoupling::tick` session (the shape rasayan pinned at its M2);
  - the example's output (`docs/examples/basic.cyr` plus `.expected`).

---

## 7. Milestones

Every milestone ends with the full gate run:

- `cyrius build` on every bundle; `cyrius test` and `test --bounds` with no warnings.
- The full corpus on ELF, PE and aarch64 through `scripts/gates.sh`; `cyrius bench` against the Rust record.
- `vet`, `lint`, `fmt --check`, `doc --check` and `audit`; `coverage --exec` at 80% or more.
- `fuzz --poison --bounds` on every reader of untrusted input: the JSON decoders, `SHARIRA_LOG`, skeleton building
  from arbitrary bone tables, and the soorat builders.
- `distlib --all` and `--check`; `deps --locked`; `vendor_crmath.py --check` (until 2.2.0); the layout test.
- `gen_f64.py --check`, and the generated f64 files compile (from M1; their golden rows are gated from M8).
- Surface parity and the test ledger (§6.2); the milestone's range-edge sweep; its JSON, Debug and `_eq` writers.
- The CHANGELOG and `state.md`.

| Milestone | Modules | Key work | Golden grid (minimum) |
|---|---|---|---|
| **M1a Foundation** | primitives, mathx, error, logging, constants, layouts, json / fmtf | the vendored primitives and the six `crf32` functions; the NaN-semantic helpers, `_shar_rem_euclid`, the saturating casts; `SHAR_ERR_*`; `shar_log_init` / `try_init`; serde_json's f32 and f64 text; generated constants, defaults and field offsets | each primitive over sharira's ranges plus `cr_verify.py --quick` and P3's midpoint list; the helpers over NaN, ±inf, ±0; 9k+ floats' JSON text at each precision; every `SHARIRA_LOG` form |
| **M1b The vector layer** | vecmath | the ~25 glam operations (§0.4) by pointer with out pointers; `SharVec2` / `SharVec3` / `SharQuat` / `SharMat3` / `SharMat4`; their JSON shapes (glam's arrays) | P4's 10⁶ rows per operation (class A against `glam.py`, B / C against MPFR); unit-norm invariants; aliasing (out = input) for every operation |
| **M2a Skeleton, joints, poses** | skeleton, joint, pose | owned bone arrays and names; `get_bone`'s fast path, `find_bone`, `children`, the cycle-guarded `chain_to_root`, `bone_direction`, `validate`; joint limits with 1.2.0's NaN rules, `clamp_rotation` through Euler angles, violations; pose storage and `blend` (`slerp`) | lookups over sparse and duplicate IDs; every validation failure; Euler round trips over the joint ranges; `blend` over `t` ∈ [0, 1] and antipodal quaternions |
| **M2b Builders and scaling** | preset, allometry, morphology | the body-plan presets and `allometric_skeleton` (generated bone tables, f64 power laws narrowed to f32); morphology scales | every `BodyPlan` × masses from 0.001 to 10⁴ kg, NaN and ±inf masses; generated skeletons valid, with ID == index; bhava's `body_mass_to_bmr` |
| **M2c Kinematics and the body** | kinematics, body | FK into a reused `WorldTransforms` with its sparse index; the world center of mass; `Body` update, cache invalidation through `pose_mut`, `constrain_pose`, `total_violation` | chains of 1–100 bones, sparse IDs, parents out of order, rotated roots; `Body` loops (class T) |
| **M3 Inverse kinematics** | ik | `ChainGeometry` with contiguity checks and the parent frame; two-bone (law of cosines, pole, fallbacks); FABRIK with effector orientation; `IKChain::from_skeleton` with its cycle guard; scratch from the pool (D8) | targets on, inside and outside reach (±1 ulp of the reach test); poles collinear, opposite and perpendicular; orientations; the FK round-trip invariant on every row; 1.2.0's malformed and cyclic chains |
| **M4 Muscle and energy** | muscle, fatigue, bioenergetics | the Hill model (force-length, force-velocity, tendon); activation dynamics; the Xia & Frey-Law two-regime update and closed-form endurance; `MetabolicCoupling` on rasayan 2.0.1 (`[lib.bio]`) | force grids over length × velocity × activation with every branch; endurance across 1–100% MVC; fatigue sessions at several `dt` (T); `MetabolicCoupling` sessions (T) |
| **M5 Locomotion and balance** | gait, biomechanics | gait cycles and presets, `limb_phase` and the cycle position, foot placements, circular `blend`, the controller's sort and transitions; GRF, CoT, ZMP, the transcribed hull and stability margin | footfall sequences per gait over many cycles; time near whole cycles; blends across the wrap; controller speed ramps (T); hulls of 0–64 points, collinear, duplicate and non-finite (D11) |
| **M6 Bridges and visualization** | bridge, soorat | the impetus / ushma / dravya conversions; the soorat structures, freelist-owned, built into caller storage; DCE confirmed to drop them | every bridge over its inputs' edges; visualizations of every preset skeleton and muscle set; JSON of every structure |
| **M7 Release 2.0.0 (f32 tier)** | all | the 6 integration tests; the ledger at 244 of 244; the surface diff at zero; `docs/benchmarks-rust-v-cyrius.md` with 35 twins; `docs/examples/basic.cyr` plus `.expected`; `docs/guides/migration-2.0.md` (§4.3, bits-in-an-`i64` returns, D4 names, profiles); README, usage guide and architecture overview rewritten for Cyrius; `VERSION` 2.0.0 | the full f32 corpus green on ELF, PE and aarch64, both profiles; the class F (1) report in ADR 005 |
| **M8 Release 2.1.0 (f64 tier)** | all, generated | every module's f64 twin, tests and benches from `gen_f64.py`; `slerp`'s hand-written f64 form; `[lib.f64]`, `[lib.bio64]`, `[lib.dual]`; f64 JSON and Debug text; the class F (2) report with P6's table in both tiers; `docs/guides/precision.md`; `VERSION` 2.1.0 | the full f64 corpus (`gen.py --prec 64`) green on ELF, PE and aarch64 at 0 ulp; both tiers linked together through `[lib.dual]` |

**Order:**
- **M1a → M1b → M2a → M2b → M2c → M3.** IK needs the skeleton, joints, poses and FK, and its tests need
  `allometric_skeleton`.
- **M4, M5 and M6 in any order after M2c.** soorat needs muscles and gaits, so M6 follows M4 and M5 in practice.
- **Then M7, and M8 as an additive release.**
- Each milestone splits into verified parts, a module per part (CLAUDE.md task sizing). M3 is one large module; it
  splits into geometry, two-bone and FABRIK parts.

---

## 8. Rust → Cyrius mapping

### 8.1 Math functions

| Rust | Call sites | f32 tier | f64 tier | Class |
|---|---|---|---|---|
| `exp` (f32) | 6: muscle (force-length, tendon) | `_shar_cr_expf` (`crf32` over vendored `exp`) | `_shar64_cr_exp` | C |
| `cos` (f32) | 1: pennation | `_shar_cr_cosf` | `_shar64_cr_cos` | C |
| `acos` (f32) | 2: `rotation_between`, joint violation | `_shar_cr_acosf` | `_shar64_cr_acos` | C |
| `ln` (f32) | 1: fatigue endurance | `_shar_cr_logf` | `_shar64_cr_log` | C |
| `powf` (f64) | 5: bridge 4, allometry's `scale` | `_shar64_cr_pow` (an f64 island: the f64 name in both tiers) | `_shar64_cr_pow` | C |
| `powf` (f32) | 1: allometry's limb offset `mass_f.powf(0.33)` | `_shar_cr_powf` | `_shar64_cr_pow` | C |
| glam `sin_cos` | `from_axis_angle`, `from_euler` | `_shar_cr_sincosf` | `_shar64_cr_sincos` | C |
| glam `atan2` | `to_euler` (three per call) | `_shar_cr_atan2f` | `_shar64_cr_atan2` | C |
| glam `acos_approx` | `slerp` | transcribed polynomial (D15) | `_shar64_cr_acos` (D15) | B / C |
| `sqrt` | 1 direct; glam's `length`, `normalize` family, `to_euler`, `from_mat3` | `f32_from(f64_sqrt(f32_to(x)))` (correctly rounded) | builtin `f64_sqrt` | B |
| `powi` | 10: bridge 8, morphology, muscle | `_shar_powi` in `__powisf2` / `__powidf2`'s order | the same in f64 | B |
| `floor`, `ceil` | gait | builtins through f64, exact | builtins | A |
| Integer shifts and wrapping | morphology's u64 hash (`x >> 33`, `wrapping_add`, `as u32`) | **`>>` is the logical shift and `>>>` the arithmetic one** (probe P1, port-parity.md §0.2: `-9 >> 1` is 2⁶³ − 5, `-9 >>> 1` is −5); `+` / `*` wrap at 64 bits; `/` truncates toward zero | Rust's `u64 >>` is `>>`, `i64 >>` is `>>>` (`CLAUDE.md` rule) |
| `rem_euclid` | gait's cycle position | `_shar_rem_euclid` (exact, `UPSTREAM(L2)`), then the f32 operations | the same in f64 | A for the remainder |
| `min` / `max` / `clamp` | 7 / 12 / 19: on f32, 6 / 8 / 13 (the rest are 1 integer `min`, 4 integer `max` and `AxisLimit`'s own 6 `clamp`) | `_shar_min` / `_shar_max` / `_shar_clamp` with Rust's NaN semantics | `_shar64_*` | A |
| `is_finite`, `is_nan`, `abs` | 15, 18, 15 | bit tests on the 32-bit pattern; `x & 0x7FFFFFFF` | on the 64-bit pattern; `f64_abs` | A |
| `to_radians`, `to_degrees` | 2, 1 | core's f32 constants (D9) | core's f64 constants | B |
| `as f32` / `as f64` | 11 / 26 | `f32_from` (round to nearest) / `f32_to` (exact) | identity in the f64 tier where both sides become f64 | A |
| `as usize` / `as u32` / `as u16` | 5 / 2 / 1 | saturating like Rust's cast (NaN → 0) | the same | A |
| `PI`, `INFINITY` | 1, 6 | `0x40490FDB`, `0x7F800000` as typed globals | binary64 constants | A |
| `iter().sum()`, `fold` | 6, 1 | left-to-right loops seeded as Rust's `Sum` (P1) | the same in f64 | B |
| `sort_by(total_cmp)` | 1 | stable insertion sort on `total_cmp`'s bit order | the same | A |

### 8.2 glam operations (D15)

All take pointers and write results through out pointers; an out pointer may alias an input (every input is read
first).

| glam 0.29.3 (scalar path) | Cyrius f32 tier |
|---|---|
| `Vec3::length`, `dot`, `cross` | `shar_vec3_length(a): i64` (bits), `shar_vec3_dot`, `shar_vec3_cross(out, a, b)` |
| `normalize` (`self * (1 / length)`), `try_normalize`, `normalize_or_zero` | `shar_vec3_normalize(out, a)`, `shar_vec3_try_normalize(out, a): i64` (presence), `shar_vec3_normalize_or_zero(out, a)` |
| `Vec3` `+ − ×`; `Vec2::new` | `shar_vec3_add` / `_sub` / `_scale` / `_mul(out, …)` |
| *(as built, M1b part 1)* `Vec3::new`, `ZERO`, `-v`, `v / s`, `is_finite`; `Vec2` `+ − ×`, `dot`, `length`; `Vec4::new`, `is_finite`, `truncate` | `shar_vec3_new(out, x, y, z)`, `shar_vec3_zero(out)`, `shar_vec3_neg`, `shar_vec3_div(out, a, s)`, `shar_vec3_is_finite(a): i64`; `shar_vec2_new` / `_add` / `_sub` / `_scale` / `_dot` / `_length`; `shar_vec4_new`, `shar_vec4_is_finite`, `shar_vec4_truncate(out, v)`; `Mat4 * Vec4`'s sums and scalings are `_shar_vec4_add` / `_scale`. glam's `Sum` folds from `ZERO` (+0): a caller seeds with `shar_vec3_zero` |
| `math::acos_approx` (slerp's angle) | `_shar_acos_approx(x: f32): i64` (the polynomial) and `_shar64_acos_approx(x: f64): f64` (`acos(clamp)`), in `src/mathx.cyr` |
| `Quat::from_axis_angle`, `from_euler(XYZ)`, `to_euler(XYZ)`, `from_mat3` | `shar_quat_from_axis_angle(out, axis, angle)`, `shar_quat_from_euler_xyz(out, a, b, c)`, `shar_quat_to_euler_xyz(q, ox, oy, oz)`, `shar_quat_from_mat3(out, m)` *(as built, M1b part 2: `shar_quat_to_euler_xyz(out, q)`, the angles as a `SharVec3`; also `shar_quat_new`, `shar_quat_identity`, `shar_quat_from_rotation_x/y/z`, `shar_quat_normalize`, `shar_quat_is_finite`, `shar_mat3_from_quat`; `shar_mat4_col(out, m, i): i64` returns 0 past 3, ADR 002 row 18; Rust core's `EPSILON`, `PI`, `FRAC_PI_2`, `FRAC_PI_4` as `SHAR_CORE_*` / `SHAR64_CORE_*`)* |
| `Quat * Quat`, `Quat * Vec3`, `inverse`, `slerp` | `shar_quat_mul(out, a, b)`, `shar_quat_rotate(out, q, v)`, `shar_quat_inverse(out, q)`, `shar_quat_slerp(out, a, b, t)` |
| `Mat4::from_rotation_translation`, `col`, `truncate`, `transform_point3`, `Mat4 * Mat4`; `Mat3::from_cols` | `shar_mat4_from_rotation_translation(out, q, t)`, `shar_mat4_col(out, m, i)`, `shar_vec4_truncate(out, v)`, `shar_mat4_transform_point3(out, m, p)`, `shar_mat4_mul(out, a, b)`, `shar_mat3_from_cols(out, c0, c1, c2)` |
| *(as built, M1b part 4)* glam's `Serialize`, `Deserialize` and `Debug` for `Vec2`, `Vec3`, `Vec4`, `Quat`, `Mat3`, `Mat4` | `shar_<type>_to_json(sb, p): i64` (the text's length), `shar_<type>_from_json(text, n, out): Result`, `shar_<type>_debug(sb, p, alt, depth): i64`; glam's f64 names (`DVec3`) through src/debug.cyr's `_shar_glam_name` pair |

### 8.3 Libraries

| Rust | Cyrius |
|---|---|
| `hisab` 1.4 → glam 0.29.3 | `src/vecmath.cyr`, glam's scalar path (D15, D16) |
| `hisab::geo::convex_hull_2d` | transcribed into `src/biomechanics.cyr` (D16) |
| `rasayan` 1.2 (`energy`) | rasayan 2.0.1, `[deps.rasayan]`, `[lib.bio]` (D17) |
| `serde` + `serde_json` | hand codecs: bayan to read, `str_builder` + vendored `fmtf.cyr` to write (D6) |
| `thiserror` | `SHAR_ERR_*`, `shar_error_name` / `_message` (D7) |
| `tracing` + `tracing-subscriber` | sakshi events + `lib/log.cyr`, `SHARIRA_LOG` (D12) |
| glibc's f32 / f64 transcendentals | the vendored correctly rounded f64, narrowed by `src/crf32.cyr` (§8.1) |
| `criterion` | `cyrius bench` (`*.bcyr`): all 35 benchmarks twinned in the f32 tier; the f64 tier's twins generated |

### 8.4 Types and idioms

| Rust | Cyrius |
|---|---|
| `BoneId(usize)` | an i64 index; `−1` for "no parent" |
| `Bone`, `Joint`, `Muscle` (plain data with glam fields) | `SharBone`, `SharJoint`, `SharMuscle` with inline `SharVec3` / `SharQuat` fields; names in the owner's arena |
| `Skeleton`, `Body`, `Pose`, `WorldTransforms`, `IKChain`, `Gait`, `GaitController`, `Morphology` | freelist-owned record arrays with `shar_<type>_drop` (D8) |
| `fn update(&mut self, …)` | `shar_<type>_<method>(p, …)` through a pointer; field addresses through `_at` helpers; by-value calls bound to locals before a field store |
| `fn f(…) -> f32` | `fn shar_f(…): i64` returning the bits; callers write `var r: f32 = shar_f(…);` |
| `-> Vec3` / `-> Quat` / `-> Mat4` | an out pointer |
| `Option<T>` returns | presence (0 / 1) plus out-pointer |
| `JointLimits { x: Option<AxisLimit>, … }` | `SharAxisLimit` fields with presence flags |
| `impl Default`, presets | `shar_<type>_default(out)`, `shar_<type>_<preset>(out)` from generated data |
| unit enums | `SHAR_<ENUM>_<VARIANT>`, append-only, shared, returned as i64 |
| `ShariraError` | `SHAR_ERR_*` (D7) |
| iterator chains and closures | explicit loops in the source's order |
| f32 literals | `f32_from(<decimal>)`, typed globals, or generated bit patterns (D9) |
| `#[must_use]`, `#[inline]` | `#must_use` (and `#pure` where it holds) directly above a `fn`, never above a `var` or `const` |

---

## 9. Performance expectations

- **The Rust column** is the 1.2.0 record (35 benches, 2026-12-02, this host). It is not re-run.
- **Cyrius twins** do each criterion bench's work, measured pinned at each milestone, with both columns in
  `docs/benchmarks-rust-v-cyrius.md`. Where Rust measured an inlined constant (0–1 ns: `skeleton_get_bone_100`,
  `gait_speed`, `gait_controller_update`, `ground_reaction_force`, `balance_margin_1d`), the twin's number stands
  alone. At 2.1.0 the f64 tier's generated twins get a third column.
- **What to expect** from the siblings:
  - rasayan's arithmetic twins ran 5–10× Rust, with a median of 6.2× across 48;
  - FK and body updates should land in that band: scalar against glam's SSE2, plus struct copies (P9);
  - functions with correctly rounded transcendentals cost more: joint clamping (six `sincosf` / `atan2f` calls), IK
    (`acosf` + `sincosf` per joint), muscle force (`expf`).
- **A slow row is a finding to file with its numbers, not a gate.** Bit-identical speedups are in scope: `f32v4`
  paths only where they reproduce the scalar order exactly, reuse of `WorldTransforms`, `sincos` over separate calls.
  Anything that changes a value is not.

---

## 10. Upstream requests and the ledger

Each gap has a local stand-in marked `UPSTREAM(Ln)`, a row here, and a request filed in the upstream repo's own
`docs/development/issues/` or `proposals/`. Each was confirmed on 6.7.18 before it was filed, each extends the open
issue or proposal where one exists, and each was checked first against that file and every sibling repo's pending
drafts, so nothing is filed twice (M0 part 3c, 2026-12-02; `docs/development/issues/README.md` records where each went).
A request names the upstream file. A draft not yet filed would be named `sharira:docs/development/issues/<file>`. A
stand-in that arrives with a later milestone is listed by the path it will have. A request the upstream resolved and
archived is named by its `archived/` path, and its row stays open until sharira takes the fix.

*(2026-12-24, sharira 2.2.0 on cyrius 6.7.24: every row is closed. The gap and the stand-in are written as they were
measured on 6.7.18, and "Replaced by" says what sharira has now, in which cyrius release it came, and, for five rows,
why sharira has not taken it: those are the roadmap's.)*

**The ledger.**

| Row | Status | Stand-in | The gap (measured) | Request | Replaced by | Parity on conversion |
|---|---|---|---|---|---|---|
| L1 | closed | `src/crmath.cyr`, `src/crmath_data.cyr`: kimiya 2.0.2's exp, ln, pow, sin, cos, sincos, acos and atan2 (its tables `const` string literals), vendored by `scripts/vendor_crmath.py`; `src/crf32.cyr`: binary32 by narrowing, with the accurate path deciding the 22 midpoints | ganita has no correctly rounded tier, and nothing at binary32. The stdlib's builtins misround up to 15 of 424 rows (`f64_cos`; port-parity §2); plain narrowing misrounds 13 of the 22 binary32 midpoints (P3). sharira's is the tenth private copy, after impetus, kimiya, pravash, ushma, soorat, pramana, rasayan, mastishk and jantu | `ganita:docs/development/issues/archived/2026-11-09-correctly-rounded-exp-sin-cos-hypot.md` (sharira's section, filed 2026-12-02: all eight at binary32; P3's lists; P9's costs) | ganita's correctly rounded tier, cyrius 6.7.19: `src/crf32.cyr` keeps sharira's names and calls it, and the vendored files and their script are gone (2.2.0) | every class C row at 0 ulp, the 34 midpoint rows included |
| L2 | closed | `src/mathx.cyr`: `_shar_fmod_core` (hisab 3.5.0's exact remainder), `_shar_fmod` / `_shar_rem_euclid` and their `_shar64_` twins | the stdlib has no float remainder; `%` on floats takes the bit patterns' integer remainder, silently (port-parity §0) | `cyrius:docs/development/proposals/archived/2026-12-02-exact-f64-fmod-and-rem-euclid.md` (sharira's section: gait's `rem_euclid(1.0)` and its strict-range compare; P2) | `lib/math.cyr`'s `f32_fmod`, `f64_fmod` and their `rem_euclid`, cyrius 6.7.21 (2.2.0) | the rem_euclid rows and P2's digests |
| L3 | closed | `src/mathx.cyr`: `_shar_is_nan`, `_is_finite`, `_max`, `_min`, `_clamp`, `_to_u16` and their `_shar64_` twins; `total_cmp`'s key with the gait controller (M5) | `f64_max` / `f64_min` differ from Rust on 45 of 624 rows each (a NaN second operand); `f64_to` neither saturates nor sends NaN to 0 (`as u16`); no `is_nan`, `is_finite` or `total_cmp`; nothing at f32 | `cyrius:docs/development/issues/archived/2026-11-11-f64-min-max-drop-nan-only-as-first-operand.md` (sharira's section: f32, `total_cmp`) | `lib/math.cyr`'s `total_cmp` and saturating `as u16`, cyrius 6.7.21 (2.2.0). `_shar_is_nan` … `_shar_clamp` stay: the stdlib's give the same values, but these inline, 9 ns against 15 for a max, a min and a clamp | the class A min, max, clamp and `as u16` rows |
| L5 | closed | `scripts/gen_f64.py` and everything it writes (`src/f64/`, the transformed tests and benches) | generics refuse `f32` as a type argument ("unknown type 'f32' as a type argument", 6.7.18), so the f64 tier cannot be an instance | `cyrius:docs/development/issues/archived/2026-12-02-generics-refuse-f32-type-argument.md` (jantu's issue, filed with sharira's section: glam defines `slerp` differently at each precision) | generics take `f32` since cyrius 6.7.21. **Not taken**: the roadmap's "What cyrius made possible" says what is left | both tiers' rows |
| L6 | closed | the f32 conventions (CLAUDE.md; §0.3): every f32 result returned as its bits in an `i64`, every f32 constant a typed global | `fn f(): f32` and `const K: f32` are refused (P0) | `cyrius:docs/development/issues/archived/2026-11-15-f32-returns-consts-and-f16.md` (sharira's section) | both work since cyrius 6.7.23. **Not taken**: it changes every public f32 signature, so it waits for 3.0 (the roadmap) | every f32 row |
| L7 | closed | `scripts/oracle/layout.py`, which writes `src/layout_data.cyr`'s `_at` helpers (from M1a) | `&p.f` is refused by design (D3 (b), 6.7.13), and its message's advice, `&x + offset`, is wrong for a `*T`: `p + 40` lands 40 records on and `&p + 40` on the stack, both silently. The one warning-free typed form is a fn declared `: *T` around untyped arithmetic, which every port generates or restates (P0; the draft's repro) | `cyrius:docs/development/issues/archived/2026-12-02-field-offset-advice-is-wrong-for-a-typed-pointer.md` (new) | `offsetof(T, f)`, cyrius 6.7.21: the generated helpers take their numbers from the compiler (2.2.0). `&p.f` is still refused, so the helpers stay | the layout test |
| L8 | closed | `src/vecmath.cyr` (M1b): the ~25 glam operations 1.2.0 calls, in glam's scalar order (D15, D16) | hisab 3.5.0 is f64-only, allocates every value, orders its operations its own way and uses the stdlib's sin / cos. soorat and impetus carry private value-type layers too | `hisab:docs/development/issues/archived/2026-12-02-no-f32-value-type-vector-tier.md` (new) | hisab 3.6.0's `vecglam`, both precisions in glam's order. **Not taken**: it waits for 3.0 (the roadmap; ADR 006) | P4's rows and every class C row through the vector layer |
| L9 | closed | `src/vecmath.cyr` (M1b): `SharMat4` as four `SharVec4` columns; `src/soorat.cyr` (M6): each `[f32; 3]` as three fields | struct fields cannot be arrays | `cyrius:docs/development/proposals/archived/2026-12-02-inline-fixed-array-struct-fields.md` (sharira's section) | array fields, cyrius 6.7.22. **Not taken**: the fields are public names, so it waits for 3.0 (the roadmap) | the layout test and the JSON rows |
| L10 | closed | `src/error.cyr` (M1a): `SHAR_ERR_*` codes and the record `SharError` (a code and a borrowed text) with its writers; the failure site's text in a sakshi event | no inline data-carrying variants for `ShariraError`'s six `String` payloads | `cyrius:docs/development/proposals/archived/2026-12-02-data-carrying-enum-variants.md` (sharira's section) | `enum … : union`, cyrius 6.7.23. **Not taken**: `SharError` and the codes are public, so it waits for 3.0 (the roadmap) | the error and Debug rows |
| L11 | closed | `src/gait.cyr` (M5): a stable insertion sort for `GaitController::new`; `src/biomechanics.cyr` (M5 part 3): a stable merge sort of the hull's points | no stable sort; `vec_sort_by` is introsort, and 1.2.0's `sort_by` keeps equal speeds in input order (the hull's sort, unstable in 1.2.0, is made stable so that points equal but for a zero's sign give a defined vertex) | `cyrius:docs/development/issues/archived/2026-11-11-no-stable-sort.md` (sharira's section) | `lib/sort.cyr`'s stable sort sorts the hull's points, cyrius 6.7.21 (2.2.0); the controller's insertion of one gait into a sorted array stays | the gait controller's rows; the hull's signed-zero rows |
| L12 | closed | `src/fmtf.cyr`: selah 1.0.1's shortest-digit printer (impetus's Burger & Dybvig, generalised over the format), vendored by `scripts/vendor_fmtf.py` (M1a part 3a); `src/debug.cyr`'s `_shar_fmt_f64_debug`, the f64 Debug form the vendored printer lacks (M1a part 4) | the stdlib has no shortest round-trip printer in Rust's or serde_json's forms; bayan's Grisu2 printer round-trips but is not always shortest | `cyrius:docs/development/issues/archived/2026-11-13-derive-debug-and-shortest-float-digits.md` (sharira's section: 25,424 serde_json texts at both precisions, filed 2026-12-02) | `lib/float_text.cyr`, cyrius 6.7.23: `src/fmtf.cyr`, its script and `src/debug.cyr`'s own printer are gone (2.2.0) | every JSON and Debug row |
| L13 | closed | `src/json.cyr`'s pre-pass (`_shar_json_lift`, pramana's, through jantu), M1a part 3b | bayan's tree refuses a document with an integer at or above 2^63, reads `-0` as +0, accepts raw control bytes and invalid UTF-8 in strings, and reads a number past binary64 as ±∞ with no error | `bayan:docs/development/issues/archived/2026-11-09-json-integer-above-i64-max-refuses-the-document.md`, with `bayan:docs/development/issues/archived/2026-11-11-json-integer-negative-zero-loses-its-sign.md`, `bayan:docs/development/issues/archived/2026-11-11-json-strings-accept-raw-control-bytes-and-invalid-utf8.md` and `bayan:docs/development/issues/archived/2026-11-12-json-number-past-f64-range-reads-as-infinity-with-no-error.md` (sharira uses jantu's code unchanged, so no section of its own) | bayan 1.11.2's tree, cyrius 6.7.19: the pre-pass is gone (2.2.0; ADR 004 has what a skipped member now reads as) | the json read rows |
| L14 | closed | `_shar_json_big_exp` in `src/json.cyr` (M1a part 3b) | the stdlib's f64 parse drops exponent digits past six | `cyrius:docs/development/issues/archived/2026-11-17-f64-parse-drops-exponent-digits-past-six.md` | the stdlib's parse, cyrius 6.7.20: the rewrite is gone (2.2.0) | the json read rows |
| L15 | closed | `_shar_jr_num`'s midpoint step in `src/json.cyr` (M1a part 3b) | no decimal → binary32 parse, and bayan keeps no number's source text, so a text on a binary32 midpoint is found by its place | `cyrius:docs/development/issues/archived/2026-11-12-no-f32-decimal-parse.md`; `bayan:docs/development/issues/archived/2026-11-12-json-tree-number-keeps-no-source-text.md` | `f32_parse_n` on the number's own text, cyrius 6.7.23 and bayan 1.11.2: the midpoint step is gone (2.2.0) | the json::f32 read rows |
| L16 | closed | the document-size guard in `_shar_json_open` (`src/json.cyr`, M1a part 3b) | `vec_push_a` aborts the process when a vec would double past `VEC_CAP_MAX` | `cyrius:docs/development/issues/archived/2026-11-11-vec-keeps-outgrown-buffer-and-aborts.md` | `vec_push_a` returns -1, cyrius 6.7.21: the guard is gone (2.2.0) | the json rows |
| L17 | closed | `src/logging.cyr`: `_shar_text_fixed` / `_shar64_text_fixed`, Rust's `{:.N}` on src/fmtf.cyr's bignum with a shift, an increment and a division by 10⁹ (M2b part 2) | the stdlib's `fmt_float_buf` writes a point at 0 decimals, prints a NaN as `nan` or `-nan`, switches to an exponent form from 1e20 and pads past 18 decimals with zeros; Rust's `{:.N}` is the exact value rounded half to even | `cyrius:docs/development/issues/archived/2026-12-03-fmt-float-buf-is-not-rusts-fixed-precision.md` | `fmt_f32_fixed_buf` and `fmt_float_fixed_buf`, cyrius 6.7.23 (2.2.0) | the `f32::fixed` / `f64::fixed` rows and every allometry skeleton's name |
| L18 | closed | `src/owned.cyr`: `_shar_alloc` / `_shar_free`, the hook's countdown and its live-block count (P(-1) part 4b), through which every freelist block in `src/` passes | the freelist has no failure injection and no count of live blocks; the stdlib's `fail_after_n_allocs` drives only the `Allocator` interface over the global heap, which never frees, so a freelist owner's out-of-memory paths can't be tested through it | `sharira:docs/development/issues/archived/2026-12-05-freelist-has-no-allocation-failure-hook.md` (drafted, never filed: cyrius had it first) | `fl_fail_after`, `fl_live_count` and `fl_allocator`, cyrius 6.7.21. The hook stays by choice: the freelist's cannot fail once and then recover, and counts only in poison mode | the out-of-memory sweeps (`tests/oom_sweep.cyr`) in both tiers |

L4, a WASM target, is not requested: 1.2.0 never built for WASM.

**Also filed at step 10** (sharira's sections; no stand-in, since a `CLAUDE.md` rule covers each). *(2026-12-24: all
but the static-data advisory are resolved upstream; each says in which release. The lost `--win` output is still met.)*
- the struct-call-into-field miscompile, still on 6.7.18 with packed f32 fields (P0; repaired in 6.7.19):
  `cyrius:docs/development/issues/archived/2026-11-09-field-store-of-struct-call-copies-a-field-argument.md`;
- `#inline`'s refusals, which keep every vector helper a call (P9; lifted in 6.7.23, port-parity §53 has the trial):
  `cyrius:docs/development/issues/archived/2026-11-11-inline-refuses-small-numeric-helpers.md`;
- the scalar float codegen, about 1 ns and 11 instructions per operation, which puts FK at 12× Rust (P9; the first
  half came in 6.7.23, floats kept in registers within an expression):
  `cyrius:docs/development/issues/archived/2026-11-11-struct-values-and-f64v4-lanes-cost-in-pair-loops.md`.
- *(filed at M2a part 1b; answered in 6.7.21, which reads the output through a pipe, and met again on 6.7.24, in one full
  run of six)* `cyrius test --win` dropping the tail of one test's output while counting it passed (the gates rerun the
  PE step once): `cyrius:docs/development/issues/archived/2026-12-03-test-win-drops-the-tail-of-a-test-output.md`.
- *(filed at M2b part 2, repaired in 6.7.19)* the stdlib's byte-at-a-time `memcpy`, more than half of `allometric_skeleton`'s time
  through `add_bone`'s record copies (sharira's section):
  `cyrius:docs/development/issues/archived/2026-11-02-memcpy-memset-byte-loops-dominate-frame-copies.md`.
- *(drafted at M4 part 3, for the maintainer to file in cyrius)* the large-static-data advisory counting initialized
  read-only tables: sharira's `[lib]` and rasayan 2.0.1's bundle each vendor kimiya's tables and cross the 128 KiB line
  together (132,168 B on ELF; the margin depends on the target), so `scripts/gates.sh` accepts it only from a suite or
  bench on rasayan's bundle and keeps `[lib]`'s build free of it *(2026-12-24: the two libraries share ganita's tables
  now and stay under the line; the parity harness, 196,120 B, is what still prints it, and 6.7.24 still counts tables)*: `sharira:docs/development/issues/2026-12-03-large-static-data-advisory-counts-read-only-tables.md`.
- *(2026-12-23, sharira's own, repaired in 2.2.0)* the bone strength bridge put the apparent density into a fit for the
  ash density (ADR 002 row 24): `sharira:docs/development/issues/archived/2026-12-23-bone-yield-strength-puts-apparent-density-into-an-ash-density-fit.md`.

`python3 -I -B scripts/upstream_ledger.py --check` (pramana's, a gate step) checks the ledger against the code and the
filed requests:
- every `UPSTREAM(Ln)` note in `src/` and `scripts/` names an open row;
- every open row's stand-in that exists carries its note;
- every request exists (upstream where a sibling checkout is present, unverified otherwise);
- every draft still in `docs/development/issues/` is named here, so none is left unfiled.

---

## 11. Risks

| Risk | Mitigation |
|---|---|
| The Python model and the port share a misreading (no Rust run to catch it) | all 244 Rust tests ported; the IK FK-round-trip, unit-quaternion and compartment-sum invariants in both models (D3); the reference scenarios (§6.2); `mpfr_ref.py --check`; class F (1) against modelled 1.2.0 bits, which must agree on every row a misrounding (glibc's or serde_json's) or SSE2 reordering does not touch; models written from the Rust text, not from the Cyrius module |
| glam transcribed wrongly (25 operations, four code paths) | one cited source path (D15); P4's 10⁶ rows per operation on three targets before any module uses them (M1b); algebraic invariants as tests |
| A nested-field pointer built wrong (silent typed-pointer scaling, P0) | field addresses only through generated `_at` helpers; the layout test in every gate; `--bounds` on every suite; the `CLAUDE.md` rule |
| A struct-returning call stored into a field (silent, High) | out-pointer style throughout vecmath; the `CLAUDE.md` rule; P0 keeps the repro |
| Owned arrays leak or are used after `_drop` | freelist ownership with one owner per array; P5's soak; `_drop` tests; fuzzing skeleton construction under `--poison` |
| An f32 result (bits in an `i64`) bound to an untyped or f64 variable | the migration guide, getting-started guide and example bind `var r: f32`; L6 would remove the shape |
| The f64 tier drifts from the f32 source | `src/f64/` generated, never edited; `gen_f64.py --check` in every gate from M1; P11 before any module |
| A literal double-rounds on its way to f32 | `rustsrc.py` checks every literal at 24 bits (D9) |
| A `crf32` midpoint mishandled | P3's exhaustive enumeration for the one-argument functions; dense sweeps for `atan2f` and the f64 `pow`; each midpoint a golden row |
| Class T amplifies a 1-ulp difference over long runs | transcribe operation for operation, no algebraic "simplifications"; no FMA contraction (P8) |
| rasayan and sharira disagree at the boundary | P12; rasayan's own corpus pins its functions; `MetabolicCoupling` sessions as class T |
| The vendored math outgrows sharira and drifts from its source | retired in 2.2.0 with the copy (L1): the functions are ganita's, in the stdlib, and `cr_verify.py` checks them against MPFR. Until then `vendor_crmath.py --check` ran against kimiya's tag in every gate |
| bhava 2.x and kiran stay on Rust 1.2.x | D14: the spec is unaffected; bhava's Cyrius port takes 2.x, and kiran's own port decides its move |
| Python effort | rasayan's `gen.py` is 2,755 lines for a library 2.6× sharira's size; `glam.py` is shared by every module; `stateful()` covers the T sessions |

---

## 12. After 2.0.0

*(After the port, the [roadmap](roadmap.md) holds the live plan; P(-1) part 1 reorganized it from this list, the
ledger and the open items, 2026-12-05.)*

- **2.0.x** (no API change):
  - delete `rust-old/` (the maintainer);
  - retire `surface_parity.py` and `rust_test_ledger.py` (their records stay);
  - move the zugot recipe to the Cyrius bundle;
  - follow the upstream drafts;
  - bit-identical performance work;
  - a deprecation notice for crates.io 1.2.x.
- **2.1.0**: the f64 tier (M8).
- **2.2.x**: the 1.2.0 model backlog (D11), with a benchmark regression gate against the Cyrius record:
  - hinge-aware IK and FABRIK pole vectors;
  - segment centers of mass (Dempster / Winter);
  - DOF enforcement for hinge, pivot and saddle joints;
  - Thelen's activation-dependent time constants and length-dependent pennation.
- **2.3.x onward**: the 1.x roadmap's milestones, renumbered:
  - muscle wrapping and proprioception, the respiratory system, the circulatory system, the injury and damage model,
    and multi-body coordination;
  - kiran and impetus integration guides;
  - hisab's f32 tier (L8) replacing `vecmath.cyr` when it ships.

---

## 13. Tracking

| Milestone | Status | Golden rows | Rust tests ported | Bench twins | Notes |
|---|---|---|---|---|---|
| M0 Prep + scaffold + tooling + probes | part 1 done 2026-12-02 (steps 0–3: freeze checks, `cyrius port`, repairs, ADRs 001–006, manifest; `cyrius audit` clean); part 2a done 2026-12-02 (steps 4–7 on the shared math: the math probe, the Python/MPFR oracle core, the vendored primitives, `crf32`, `mathx`, constants, `gen_f64.py`, the harness); part 2b done 2026-12-02 (`glam.py`, `layout.py` with its compiler self-test, `libm_model.py`, `cr_verify.py`: every primitive correctly rounded and identical on ELF, aarch64 and PE; it found and the part fixed an `atan2f` tie-break defect, and added the binary32 `powf` the plan had missed); part 3a done 2026-12-02 (step 8: `scripts/gates.sh`, every step clean on three targets in 138 s; probes P0, P1, P2, P8; P4, P5, P7, P11 moved to their milestones); part 3b done 2026-12-02 (P3: 22 binary32 midpoints over all 2³² inputs, 34 golden rows; P6: ADR 005's table; P9: FK skeleton 12× Rust, `#inline` refuses every vector helper; P10: AGNOS and bare-metal builds; P12: rasayan 2.0.1 locked, no name shared); part 3c done 2026-12-02 (step 10: §10 as the ledger table, L1–L3 and L5–L11, checked by `scripts/upstream_ledger.py`; 13 requests filed upstream after a duplicate check: new issues L7 (cyrius), L8 (hisab) and jantu's f32 generics (cyrius, L5), and ten sections in open issues and proposals; `docs/development/issues/README.md` records them). **M0 done**; M1a next | constants 21, math 18,124 (A 6,077, B 2,080, C 9,967): **18,145 ok** on x86_64 ELF, `--bounds`, PE and aarch64 | — | — | crates.io reverse dependencies: bhava, kiran. Probe P1: `>>` is logical and `>>>` arithmetic in Cyrius. glam's f64 `slerp` is the true `acos` (D15 amended) |
| M1a Foundation | part 1 done 2026-12-02 (`src/error.cyr` and `SharError`; rustc's str escape set vendored; `surface_parity.py` and `rust_test_ledger.py`; coverage on); part 2 done 2026-12-02 (`src/logging.cyr`: `SHARIRA_LOG`, `init` / `try_init`, the event helpers and the failure-site event; `logging_xcheck.py` against Rust's filter; the fuzz harness; ik.rs's `clamp(-1, 1)` rows restored); part 3a done 2026-12-02 (`src/fmtf.cyr` vendored from selah 1.0.1; `src/json.cyr`'s writers; the float event fields; `decimal_to`'s subnormal double rounding fixed); part 3b done 2026-12-02 (`src/json.cyr`'s readers; `json_xcheck.py` against serde_json's recorded text; P7's checks covered; the JSON fuzz; ledger L13–L16); part 4 done 2026-12-02 (`src/debug.cyr`: the f32 and f64 `{:?}` and core::fmt's struct, tuple and list layout; `debug_xcheck.py` against rustc's recorded text). **M1a done** | error 1,004, logging 140, json 42,571, debug 25,482 (A): **87,390 ok** | 3 of 3 | — | |
| M1b The vector layer | part 1 done 2026-12-02 (`src/vecmath.cyr`: the six types and the Vec2 / Vec3 / Vec4 operations; `acos_approx` as a `src/mathx.cyr` pair; the first generated module, `src/f64/vecmath.cyr` with its suite and bench in `tests/f64/`, from `gen_f64.py` in jantu's M1 form with `--build`; `layout.py`'s three files and a layout test per tier); part 2 done 2026-12-02 (Quat, Mat3, Mat4: `from_euler` / `to_euler`, `from_mat3`, `slerp`, the products; Rust core's constants per tier, `SHAR_CORE_*`; `Mat4::col` past 3 returns 0, ADR 002 row 18); part 3a done 2026-12-02 (probe P4: 88 operations × 10⁶ seeded inputs, bit for bit with `glam.py` on ELF, aarch64 and PE, the prefix in every gate; `acos_approx` within 3 ulp of `acosf` over every f32 in [−1, 1]); part 3b done 2026-12-03 (glam's SSE2 path in `glam_sse2.py`; `Quat::dot`, `normalize`, `Quat * Quat` and `slerp` differ from the scalar path, within 2⁻²³ on unit inputs, and 2.6% of unit `slerp` inputs flip branch; `Quat * Vec3` and the Mat4 products identical over P4's inputs); part 4 done 2026-12-03 (each type's JSON both ways and Debug, both tiers: 540 json and 45 debug rows, all ok, `*out` untouched on a refusal; the `f32v4` product bit-identical but 2.5–6.6× slower, not kept): **M1b complete**; M2a next | vecmath 57,902 (both tiers, every vector result also with its out pointer aliasing each input), constants 29; part 4: json 540, debug 45 (the glam types): **145,885 ok** in the corpus | — (glam has no sharira tests); `tests/vecmath.tcyr` 149 assertions per tier (part 4: glam's own serde refusals among them) | — | `tests/vecmath.bcyr` (both tiers, transformed; part 2: `Quat * Quat` 57 ns, `Mat4 * Mat4` 144 ns, `slerp` 529 ns, minimum of three runs); part 4: `scripts/probes/p9_f32v4.bcyr`, the `f32v4` product A/B |
| M2a Skeleton, joints, poses | part 1a done 2026-12-03 (`src/owned.cyr`'s record arrays and name arenas, ADR 007; `src/skeleton.cyr`: building, clone, drop and every query of skeleton.rs, none allocating; its three events; `validate`'s six failures with their Display text); part 1b done 2026-12-03 (`BoneId`, `Bone` and `Skeleton` JSON both ways and Debug, both tiers; serde's missing-`Option` rule and sequence form; a skeleton read into owned storage without events); part 2a done 2026-12-03 (`src/joint.cyr`: joint.rs's types, clamps and presets, both tiers; the presets' literals generated into `src/joint_data.cyr`); part 2b done 2026-12-03 (the joint's JSON both ways and Debug, both tiers); part 3 done 2026-12-03 (`src/pose.cyr`: pose.rs's storage, joints, blend and text, both tiers): **M2a complete** | skeleton 25,977; part 1b: json 11,724, debug 92; part 2a: joint 14,641; part 2b: json 2,890, debug 94; part 3: pose 6,770, json 1,080, debug 24 (both tiers, all ok on the first run): **209,177 ok** in the corpus | 34 of 34, and `chain_to_root_traversal` (skeleton.rs's 12, joint.rs's 14, pose.rs's 8); `tests/skeleton.tcyr` 115, `tests/joint.tcyr` 64 and `tests/pose.tcyr` 30 assertions per tier | 8 of 8 (`tests/skeleton.bcyr` and `tests/pose.bcyr`, both tiers: `get_bone` 12 ns, `validate` 6.2 µs, `pose_blend_20` 10.6 µs, minimum of three) | |
| M2b Builders and scaling | part 1 done 2026-12-03 (`src/preset.cyr`, shared: `BodyPlan`; `src/allometry.cyr`: `AllometricParams`, the first f64 island, with its presets generated and its field names a generated `u8` array); part 2 done 2026-12-03 (`scale_skeleton`, `allometric_skeleton`; Rust's exact `{:.N}` in `src/logging.cyr`, ledger L17); part 3 done 2026-12-03 (`src/morphology.cyr`: `BoneScale`, `Morphology` and its presets, `random`, `apply_morphology`, their text; `tall`'s literal expression generated per width): **M2b complete** | part 1: preset 44, allometry 5,542, json 300, debug 24; part 2: allometry 1,112, debug 2,148; part 3: morphology 2,224, json 1,360, debug 43 (all ok on the first run): **221,974 ok** in the corpus | 31 of 31 (preset.rs's 6, allometry.rs's 14, morphology.rs's 11); `tests/preset.tcyr` 28, `tests/allometry.tcyr` 71 and `tests/morphology.tcyr` 48 per tier | 2 of 2 (`allometric_skeleton_biped_70kg` 8.3 µs, `apply_morphology_20` 11.0 µs; f64 10.6 and 14.9 µs); `allometry_predict_8` (Cyrius only) 1.20 µs | preset.rs has no bone tables: allometric_skeleton builds its bones in code; both twins are mostly `add_bone`'s byte-loop `memcpy` |
| M2c Kinematics and the body | part 1 done 2026-12-03 (`src/kinematics.cyr`: `WorldTransforms`, caller-owned and reused, FK, the queries, the world center of mass, Debug); part 2 done 2026-12-03 (`src/body.cyr`: the body with reused cached transforms, moves in `new` and `set_pose`, `constrain_pose`, Debug; `muscles` at M4): **M2c complete** | part 1: kinematics 1,794, debug 18; part 2: body 342, debug 15 (all ok on the first run): **224,143 ok** in the corpus | 19 of 19 (kinematics.rs's 9, body.rs's 10; `add_joint_and_muscle` ported with M4 part 1's muscles); `tests/kinematics.tcyr` 30 and `tests/body.tcyr` 35 per tier (45 from M4 part 1) | 4 of 4 (`fk_biped_20` 4.2 µs, `fk_chain_100` 20.9 µs, `world_center_of_mass_100` 2.8 µs, `body_update_20` 4.9 µs; f64 4.3, 21.1, 2.9, 5.0 µs) | `Body.muscles` holds M4's `Muscle`: `add_muscle` and `add_joint_and_muscle` ported at M4 part 1 (both ledgers listed them until then); the Body loops are class A scripts (class T is the MPFR-checked primitives') |
| M3 Inverse kinematics | part 1 done 2026-12-03 (`src/ik.cyr`: `IKChain`, `IKTarget`, the chain geometry, `to_pose`, `rotation_between`, `any_perpendicular`; the work-table pool in `src/owned.cyr`); part 2 done 2026-12-03 (`shar_solve_two_bone`, every solved row checked through FK); part 3 done 2026-12-03 (`shar_solve_fabrik`, the same): **M3 complete** | part 1: ik 5,438, debug 24; part 2: ik 3,465; part 3: ik 4,475 (all ok): **237,545 ok** in the corpus | 21 of 21; `tests/ik.tcyr` 53 per tier | 3 of 3 (`ik_two_bone` 4.9 µs, `ik_fabrik_5_bone` 8.9 µs, `ik_fabrik_5_bone_oriented` 11.7 µs; f64 4.8, 9.0, 11.4 µs) | 1.2.0 bends toward rounding noise on a degenerate two-bone bend plane (port-parity.md §29), as the port does; at binary64 `fabrik_orientation_constraint`'s goal lies on the straight chain and the chain stays straight (§30) |
| M4 Muscle and energy | part 1 done 2026-12-03 (`src/muscle.cyr`, `src/muscle_shared.cyr`: muscle.rs's Hill model in its operation order, the activation dynamics, the tendon, moment arms, antagonists, JSON and Debug, both tiers; Body's `muscles`, `add_muscle` and the shared `names` arena); part 2 done 2026-12-03 (`src/fatigue.cyr`: fatigue.rs's two-regime implicit-Euler update with its guard, reset and event, the closed-form endurance, capacity, JSON and Debug, both tiers); part 3 done 2026-12-03 (`src/bioenergetics.cyr` in `[lib.bio]` on rasayan 2.0.1: the coupling's tick, its event, JSON and Debug, both tiers; `SharBioenergyState` declares rasayan's state so the bundle names no rasayan type): **M4 complete** | part 1: muscle 3,354, json 625, debug 30, body 26; part 2: fatigue 6,984 (sessions to 66,000 steps, every recorded frame), json 450, debug 16; part 3: bioenergetics 3,474 (sessions to 72,000 ticks, against the model of rasayan 1.2.0's energy, `ry_energy.py`), json 323, debug 16 (all ok on the first run): **252,843 ok** in the corpus | 49 of 49 (muscle.rs's 22, fatigue.rs's 19 and its doc test, bioenergetics.rs's 7), and integration.rs's `muscle_force_curve`; `tests/muscle.tcyr` 79, `tests/fatigue.tcyr` 56 and `tests/bioenergetics.tcyr` 32 per tier | 5 of 5 (`muscle_current_force` 134 ns, `muscle_force_at_with_velocity` 131 ns, `muscle_activation_update` 22 ns, `fatigue_update` 141 ns, `fatigue_time_to_exhaustion` 126 ns; f64 101, 98, 23, 148, 109 ns), and the Cyrius-only `metabolic_coupling_tick` 179 ns (f64 180) | a force is two correctly rounded transcendentals (exp, cos), most of its cost; the binary32 primitives' midpoint test makes the f32 tier the slower (port-parity.md §31); fatigue's step is arithmetic, 97 % of the bench's million steps in the second regime, and its endurance one correctly rounded ln (§32); `[lib]` and rasayan's bundle cross the compiler's static-data advisory together, accepted once per suite on rasayan's bundle and drafted for cyrius (§33) |
| M5 Locomotion and balance | part 1 done 2026-12-04 (`src/gait.cyr`, `src/gait_shared.cyr`: the cycles and gaits on owned arrays and arenas, the six presets from generated literals, speed, `limb_phase` and the cycle position, `foot_placements` into a caller array, the circular `blend`, JSON and Debug, both tiers); part 2 done 2026-12-04 (the gait controller: the stable sort, the defaults, transitions, the current gait, JSON and Debug); part 3 done 2026-12-04 (`src/biomechanics.cyr`: the center of mass, the forces, the cost of transport, the balance margin, the support polygon on hisab 1.4's transcribed hull, the ZMP and the stability margin, both tiers): **M5 complete** | part 1: gait 34,861, json 2,444, debug 96 (all ok on the first run); part 2: gait 2,594 (45 sessions a tier, every recorded frame), json 512, debug 16; part 3: biomechanics 8,796: **302,162 ok** in the corpus | 52 of 52 (gait.rs's 33, biomechanics.rs's 19), and integration.rs's `gait_presets_valid`, `serde_roundtrip`, `full_body_assembly` and `biomechanics_edge_cases` | 11 of 11 (`gait_limb_phase`, `gait_speed`, `gait_blend`, `foot_placements_4_limbs`: 43, 9, 395, 586 ns; f64 46, 10, 435, 674; `gait_controller_update` 7 ns, f64 7; biomechanics, taken again quiet at M6 part 1: 1,831, 13, 604, 14, 239, 9 ns, f64 1,829, 15, 842, 17, 233, 9) | `foot_placements` computes each limb's position once where 1.2.0 computes it twice (§34); part 2: the controller adds by stable insertion on `total_cmp`'s key (ADR 002 row 20), `current_gait` uses the caller's scratch gait (row 12) and refuses an index past the gaits (row 21); part 3: non-finite contacts dropped from the hull and its ties stable (rows 11, L11), the hull into a caller array of up to 2n − 1 (row 7), the u8 limb count saturated (row 8) |
| M6 Bridges and visualization | part 1 done 2026-12-05 (`src/bridge.cyr`: bridge.rs's 15 conversions, an f64 island, both tiers; the `[f64; 3]` returns into a caller's three slots); part 2a done 2026-12-05 (`src/soorat.cyr`: the eight structures on owned arrays and arenas, the five builders, push, clone, drop and `_eq`, both tiers; DCE drops all of it from a consumer that never calls it); part 2b done 2026-12-05 (soorat's JSON both ways and Debug, both tiers, its field names in `src/soorat_shared.cyr`; its readers in the fuzz harness): **M6 complete** | part 1: bridge 15,206; part 2a: soorat 1,744; part 2b: json 2,626, debug 172 (all ok on the first run): **321,910 ok** in the corpus | 29 of 29 (bridge.rs's 19, soorat.rs's 10): the ledger at 244 of 244; `tests/bridge.tcyr` 43 and `tests/soorat.tcyr` 97 per tier | 2 of 2 (`soorat_skeleton_viz_20` 7.8 µs, `soorat_muscle_overlay_19` 4.7 µs; f64 8.5, 5.8), and the Cyrius-only `bridge_body_surface_area`, `bridge_skin_radiation_loss`, `bridge_bone_to_box_inertia` 264, 26, 36 ns (f64 263, 26, 36) | part 1: the `[f64; 3]` returns write out[0 … 2] (ADR 002 row 22), the u8 limb count saturates (row 8); biomechanics' six benches taken again quiet (§37); part 2a: each `[f32; 3]` as three fields (row 23, L9), a non-member refused (row 15), the world matrices read in place (§38); part 2b: a record's String read into the caller's buffer, an owner's into its arena (§39) |
| M7 Release 2.0.0 (f32 tier) | part 1 done 2026-12-05 (`docs/examples/basic.cyr`, rust-old's `basic.rs` on the `[lib]` bundle, against `basic.expected` from the reference models on three targets; skeleton building from arbitrary bone tables in the fuzz harness); part 2 done 2026-12-05 (the class F (1) report in ADR 005: `class_f.py` reruns the corpus under glibc and glam's SSE2 order; 98.45 % of 1.2.0's 202,495 rows the same bits, 19 flips, each listed; corrected in 2.2.0 to 97.28 % and 21, for serde_json's rounding); part 3 done 2026-12-05 (README, getting-started, migration guide, architecture overview and SECURITY for Cyrius; every benchmark taken again together; `VERSION` 2.0.0): **M7 complete** | 321,910 ok in the corpus (unchanged since M6) | 6 of 6 integration (ported with their modules); 244 of 244 in all | 35 of 35 | the example and the skeleton fuzz (§40); class F (1) (§41, ADR 005); the 2.0.0 record (§42) |
| M8 Release 2.1.0 (f64 tier) | part 1 done 2026-12-05 (`[lib.f64]`, `[lib.bio64]` and `[lib.dual]`, their lists written into `cyrius.cyml` by `gen_f64.py` and bundled; every Rust public item's f64 name in surface parity, 269 generated twins and 77 shared names; `docs/examples/dual.cyr`, both tiers in one program from `[lib.dual]`, against the models at both precisions on three targets); part 2a done 2026-12-05 (the class F (2) report in ADR 005: `class_f2.py` replays the f32 tier's 112,466 rows through the f64 tier on the same inputs; 78.1 % equal to the f64 result rounded, 1,033 flips, each at f32's range, a gait phase boundary, IK's reach test or a threshold); part 2b done 2026-12-05 (probe P6 on the library: `p6_drift.cyr` runs its cases and FABRIK in both tiers on `[lib.dual]`, identical to `p6_drift.py`'s models step by step on three targets, gated; ADR 005's table in both tiers; `docs/guides/precision.md`); part 3 done 2026-12-05 (the README, the guides, the architecture overview, `SECURITY.md` and `CONTRIBUTING.md` for the f64 tier and its bundles; `VERSION` 2.1.0 and the five bundles with it; the CHANGELOG's `[2.1.0]`). **M8 done: the port is complete** | 321,910 ok in the corpus, both tiers (unchanged) | the 244, transformed | 35 generated | the bundles, DCE across the tiers and the dual example (§43); class F (2) (§44, ADR 005); P6 on the library (§45); the release (§46) |
