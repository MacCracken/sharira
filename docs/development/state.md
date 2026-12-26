# sharira — Current State

> Refreshed every milestone part. `CLAUDE.md` is preferences/process/procedures (durable); this file is **state**
> (volatile).

## Version

**2.2.0** in `VERSION` (2026-12-24): the move to cyrius 6.7.24, on 2.1.2 (the tables as literals, for bhava's re-pin)
and 2.1.1 (the P(-1) audit of 2.1.0, which completed the port with the f64 tier beside the f32 tier). The Rust crate
1.2.0 (tag `1.2.0`, `9543df3`) is the last Rust release, and the functional spec for the port.

## 2.2.0: the move to cyrius 6.7.24 (2026-12-24)

`port-parity.md` §53; the CHANGELOG has what a consumer and a caller see.
- **The stdlib in place of the stand-ins:** ganita's correctly rounded functions, `lib/float_text.cyr`, bayan's tree,
  `lib/math.cyr`'s exact remainder, saturating casts and `total_cmp`, `lib/sort.cyr`'s stable sort, and `offsetof`.
  `crmath`, `crmath_data`, `fmtf` and their two vendoring scripts are gone. The upstream ledger has no open row but one
  draft, the static-data advisory's.
- **The bone strength bridge** is Carter and Hayes' (ADR 002 row 24), about half of what it gave.
- **Formulas as expressions** in five modules: every bit the same, up to a third faster.
- **Corpus:** 322,038 rows. Two digests moved: 106 JSON reader rows that hold bytes that are not UTF-8 in a member no
  type has are refused, and the bone strength's rows; 128 JSON rows are new.
- **Speed:** 0.60 of 2.1.2's time over 124 benches, on a busy host. The record's own tables are 2.1.1's still: taking
  them again needs a quiet machine.
- **No P(-1) pass** was done for this release (the roadmap asks one of each); the last is 2.1.1's, below.
- **Against 1.2.0's bits** (class F (1), ADR 005): 196,921 of 202,559 rows (97.22 %). The script models serde_json's own
  reading now: 66 documents that 1.2.0 reads are refused, and 2,349 reader rows are off by its rounding.
- **Static data** of a program on `dist/sharira.cyr` alone: 37,256 B on x86_64 ELF, from 22,376: ganita's tables.
- **Gates:** every step exits 0, in 1,560 s (under load from sibling runs): one parity line (322,038 rows ok) and 42
  suites on ELF, `--bounds`, PE and aarch64; `cr_verify.py --quick` all correctly rounded and identical on the three
  targets; both class F records reproduced; the examples and probes identical on three targets; 0 warning lines, and the
  static-data advisory once a target, from the parity harness; the fuzz ok; coverage 774 of 774.

## 2.1.2: the tables as literals, for bhava (2026-12-08)

`port-parity.md` §52. bhava's Cyrius port pins sharira under `physiology`, and its core plus sharira 2.1.1 crossed the
compiler's static-data advisory (137,480 B against 131,072).
- **kimiya 2.0.2, re-vendored:** its eight tables are `const` string literals (53,152 B), copied byte for byte with
  only the name renamed, so every vendor's copy in a program shares one stored copy. A signaling NaN now gives a quiet
  NaN in the binary64 primitives; `pow(sNaN, ±0)` and `pow(+1, sNaN)` are NaN, not 1.
- **The Debug escape table** (`_SHAR_STR_DEBUG_ESC`, 14,560 B) is a `const` string literal in kimiya's form,
  byte-identical to mastishk's `_MSK_STR_DEBUG_ESC`.
- **Static data** of a program on `dist/sharira.cyr` alone: 90,120 → 22,376 B on x86_64 ELF (aarch64 89,864 →
  22,152). bhava's core plus sharira falls to about 69,800 B.
- **Kleiber's 3.5** (bhava's `metabolic_load`) is pinned in `tests/bridge.tcyr`; the roadmap's 2.2 allometry item
  keeps the bridge at 3.5 and makes a correction opt-in.
- **Docs:** bhava's Cyrius port is a consumer; D14 says bhava 2.x on crates.io keeps 1.x and 1.2.x is never yanked.
- **Ledger:** six upstream requests resolved since 2.1.1 (ganita 1.3.0's opt-in tier for L1; bayan 1.11.2 for L13
  and L15) moved to `archived/` upstream; the ledger names those paths, and the rows stay open until the toolchain
  update.
- **A/B:** 2.1.1's and 2.1.2's primitives agree NaN-blind on all 32 entry points on ELF, aarch64 and PE, once the
  two changed `pow` cases are set aside.
- **Gates:** every step exits 0, in 1,444 s (under load from two sibling gate runs): `gen.py --check` 321,910 rows with
  0 differences; one parity line (321,910 rows ok) on ELF, `--bounds`, PE and aarch64; `cr_verify.py` all correctly
  rounded and identical on every target; both class F records reproduced; the examples and probes identical on three
  targets; 0 warning lines; the static-data advisory once a target, from the parity harness (five before); the fuzz ok;
  coverage 774 of 774; the upstream ledger 0 failures.

## After the port: the P(-1) pass on 2.1.0

`CLAUDE.md`'s P(-1) process, in parts, each ending with a request to commit:

| Part | Status |
|---|---|
| 1: steps 0–3: the open items read and collected, the sweep, the baseline benchmarks; the roadmap reorganized | done 2026-12-05 |
| 2a: step 4, the internal deep review (six reviewers, every finding checked), and the library's repairs | done 2026-12-05 |
| 2b: the review's tooling, gates, CI and guide findings | done 2026-12-05 |
| 3: step 5, external research: the models against their literature and current practice, accuracy, missing capabilities; findings into the roadmap and ADRs | done 2026-12-05 |
| 4a: steps 7–8: the bit-identical speedups the reviewers measured, each kept only when an A/B proves it | done 2026-12-05 |
| 4b: step 7: an allocation-failure hook, and tests of every out-of-memory path's promise | done 2026-12-05 |
| 4c: 2.1.1: the version, the whole bench suite retaken, the docs | done 2026-12-06 |

**Part 4c, 2026-12-06** (`port-parity.md` §51), **2.1.1**:
- **The retake:** all 143 benches, three passes on core 3, at the 2.0.0 record's clock. Every table in the benchmark
  record now holds them. The f32 tier's median is 9.8× Rust's (10.4× at 2.0.0).
- **Found and fixed:** part 2a's BoneId repair had put a call per bone into four skeleton queries (+27–62 %). Written
  out, they are within 6 % of 2.0.0 (`bone_direction` 9 % faster), with the same results. `apply_morphology` got the
  same change (−1.0 %).
- **Checked against tag 2.1.0, whole tree:** the f64 rows that read over the record are level. The muscle overlay is
  +5.7 % from code layout; writing out its saturations measured nothing and was reverted.
- **Release:** `VERSION` and the bundles are 2.1.1, the install snippets take tag 2.1.1, and the CHANGELOG has its
  `[2.1.1]` section.
- **Gates:** every step exits 0 (1,184 s, with `TMPDIR` on disk): one parity line on all four runs, both class F
  records reproduced, the advisory only on rasayan's five suites on every target.

**Part 4b, 2026-12-05** (`port-parity.md` §50):
- **The hook:** every freelist block in `src/` passes `_shar_alloc` / `_shar_free` (`src/owned.cyr`), and a gate step
  refuses any other freelist call. UPSTREAM(L18) records the stdlib gap, with a draft for cyrius.
- **The sweep:** `tests/oom_sweep.cyr` fails every allocation in turn, once and then from k on. It covers 96 cases
  over 92 public functions in 16 suites, in both tiers.
- **Found:** FK's and `body_update`'s docs promised unchanged transforms, but the matrices keep the room they grew when
  the index can't grow. The docs now say so. Every other promise held.
- **Cost (hook off):** +0.1–1.1 % on the allocating benches; the soorat overlay +4.0 %, mostly code layout.
- **Gates:** every step exits 0 (1,186 s): one parity line on all four runs, both class F records reproduced, the
  advisory only on rasayan's five suites on every target.

**Part 4a, 2026-12-05** (`port-parity.md` §49):
- **Kept**, each an A/B of both forms in one run, every result the same bits (321,910 parity rows):
  - the binary32 midpoint test as a bit test, with its own suite (`tests/crf32.tcyr`, 42 suites now);
  - the muscle's e⁴ − 1 as a generated constant, and `cos` skipped at zero pennation;
  - a pose slot copied by words;
  - `center_of_mass` in locals;
  - `foot_placements`' shared cycle position;
  - soorat's child sums in one pass, with a test against the scan on edited records.
- **Gains (f32):**
  - the muscle's force −25 % to −42 %;
  - `center_of_mass_100` −42 %;
  - the skeleton visualization −28 % at 20 bones and −64 % at 100;
  - `foot_placements_4_limbs` −12 %, `fatigue_time_to_exhaustion` −10 %, posed FK −8 %.
- **New benches:** `muscle_force_at_stretched`, `fk_chain_100_posed`, `soorat_skeleton_viz_100`.
- **Not taken:** `to_euler`'s seven entries and the clamp's ∞, measured as noise.
- **Moved:** `gait_controller_update` reads 7 against 6 ns from layout; its code is untouched.
- **Gates:** every step passes (1,188 s), with one parity line on all four runs and both class F records reproduced;
  `distlib --check` passed on a rerun once the bundles were regenerated, with the examples and probes rerun on them.

**Part 3, 2026-12-05** ([`research-2.1.md`](research-2.1.md)):
- **The review:** four web-research reviews: the muscle, fatigue and energetics, gait and balance, and joints, IK,
  segments and scaling. Each claim is tagged read or recalled, and the load-bearing ones were checked here.
- **Findings:**
  - the muscle's passive factor and tendon do not match their cited source;
  - the fatigue defaults are unsourced (sustainable load 18 % MVC against the fitted 6–9 %);
  - the gait phase spins during blends, and stance feet skate;
  - Euler joint limits, where the field uses swing-twist;
  - inconsistent allometric strides.
- **Changes:** doc comments corrected in five modules (no computation changed). The roadmap now holds 2.2 (joints, IK,
  mass, muscle), 2.3 (locomotion and balance) and 2.4 (fatigue and energetics), with the 1.x milestones at 2.5–2.9.
- **Gates:** every step exits 0 in 1,821 s. A first run had failed only `distlib --check`, while the machine's shared
  `/tmp` quota was full (another project's session temp); cyrius compiles there. Once the space was freed the bundles
  regenerated cleanly and the rerun passed: one parity line (321,910 rows) on all four runs; both class F records
  reproduced; coverage 774 of 774.

**Part 2b, 2026-12-05** (`port-parity.md` §48):
- **Guides:** the getting-started IK snippet freed stack garbage in its own flow, and now runs on a three-bone leg,
  guarded. The whole guide builds as one program and runs clean under poison. The f64 islands' literals, `validate`'s
  error names and the drops are now written down.
- **gen_f64.py:** it refuses the forms it couldn't carry (non-literal `f32_from`, uncalled `_shar_cr_*f`, kept f32
  names). A `#` in a string no longer cuts a line short, a short or empty manifest list is refused, and `--build`
  takes rasayan's rule.
- **Gates:**
  - `src/main.cyr` now takes `[lib]`'s list (written by `gen_f64.py`), so build and vet check the library itself;
  - "unverified" fails a cross-check;
  - every suite and bench must run;
  - the per-file loops cover the f64 benches and the suites.
- **CI:** it adds the warning-free rule, the audit, the fuzz, class F (2), surface parity and the ledger. The aarch64
  and PE runs are left to the gates, for want of qemu and wine on the runner. The release locks its dependencies and
  requires its CHANGELOG section.
- **owned:** the arena keeps its open chunk past a long name; scratch growth retries the exact size.
- **Gates:** every step exits 0 in 1,230 s; the build step compiles the library (516 KB) and vet passes its 43
  modules. CI's new steps run on the next push.

**Part 2a, 2026-12-05** (`port-parity.md` §47):
- **The review:** six reviewers read the module groups and the tooling cold, and every finding was checked before any
  repair. The numerics and orders of every module matched 1.2.0.
- **High:**
  - **A bone record edited in place out of BoneId's range:** FK indexed by the raw id and parent, so it wrote below
    its index or crashed. Every reader of a stored BoneId now saturates it, as `validate` did (ADR 002 row 8: stored
    values saturate; a query outside the range names nothing).
  - **f32 JSON:** a document of binary32-midpoint numbers read in O(N²); a per-document number index makes it
    O(N log N) (44 s to 0.04 s on 8,000 quaternions).
- **Low:**
  - `set_pose` with the body's own pose emptied it;
  - FK read a root inside its own output after growing it;
  - the log flag's race;
  - doc comments (ADR 002 row 11 amended).
- **Rows:** 87 soorat `add_joints` rows change: their model now reads a joint child of −1 as bone 0, as the port does.
  Class F (2) moves four rows. Every new test fails on the old code.
- **Benchmarks:** an A/B shows FK level with the old code once its saturations are written out in the loop (the
  shared helpers' calls had cost 4–5 %).
- **Gates:** every step exits 0 in 1,253 s. One parity line (321,910 rows) on all four runs; coverage 774 of 774.

**Part 1, 2026-12-05:**
- **Step 0:** read the roadmap, the port plan (§10's ledger, §12), the CHANGELOG and `docs/development/issues/`. No
  TODO or FIXME marker is left in `src/`, `tests/` or `scripts/`. 6.7.18 is still the newest toolchain and cyrius's
  own version, so every ledger row (L1–L17) stays open.
- **A finding for 2.1.x:** the reference tooling still reads `rust-old/`. `gen.py` takes 1.2.0's constants, defaults,
  presets and literals from it through `rustsrc.py`, and `surface_parity.py` and `rust_test_ledger.py` read every
  public item and test. Deleting `rust-old/` (planned for 2.1.x) waits on detaching them. The roadmap lists it.
- **Steps 1–2:** the gate run on the release tree (identical to the 2.1.0 tag) is the sweep: every step exits 0 in
  1,759 s (`port-parity.md` §46).
- **Step 3, the baseline:** all 137 benches, both tiers, three times on core 3. Each bench's runs agree within 5 %;
  every minimum is 3–9 % above the 2.0.0 record, the control `fk_biped_20` included (4.24 µs against 4.06–4.09). That
  is machine state, so the record stands (`docs/benchmarks-rust-v-cyrius.md`).
- **The roadmap**, reorganized from the open items:
  - the port's milestones and the 1.2.0 backlog items 2.0.0 closed move to Completed;
  - **2.1.x** holds the post-port work with no API change: this audit, detaching the tooling from `rust-old/`, the
    process for new models, the benchmark regression gate, bit-identical performance, packaging and upstream;
  - **2.2** holds the D11 model backlog, in two parts (joints and IK; mass and muscle);
  - **2.3–2.7** hold the 1.x milestones, their Rust-shaped API sketches rewritten as capabilities;
  - **Unscheduled** holds the upstream conversions (L1–L18, as a table), SIMD and consumer integration guides.

## Port progress

The plan of record is [`sharira-port-plan.md`](sharira-port-plan.md), with decisions D1–D17 accepted 2026-12-02
(ADR 001): two precision tiers, f32 first; glam's scalar path; no hisab dependency; rasayan 2.0.1 (2.1.0 since 2.2.0) behind
`bioenergetics`.

| Milestone | Status |
|---|---|
| M0 part 1: steps 0–3 (freeze checks, scaffold, repairs, ADRs, manifest) | done 2026-12-02 |
| M0 part 2a: steps 4–7 on the shared math (math check, oracle core, vendored primitives, constants, harness) | done 2026-12-02 |
| M0 part 2b: sharira's own generators (`glam.py`, `layout.py`, `libm_model.py`, `cr_verify.py`) | done 2026-12-02 |
| M0 part 3a: step 8 (`scripts/gates.sh`, the three-target baselines) and probes P0, P1, P2, P8 | done 2026-12-02 |
| M0 part 3b: probes P3 (the 2³² midpoint scan), P6, P9, P10, P12 | done 2026-12-02 |
| M0 part 3c: step 10, the upstream requests (filed) and the conversion ledger | done 2026-12-02 |
| M0 part 3: steps 8–10 (three-target baselines, probes P0–P12, upstream requests) | done 2026-12-02 (parts 3a–3c) |
| M1a part 1: error, rustc's str escape set, surface parity, the Rust-test ledger, coverage | done 2026-12-02 |
| M1a part 2: logging, `SHARIRA_LOG`, fuzz | done 2026-12-02 |
| M1a part 3a: `fmtf`, the JSON writers, the float event fields | done 2026-12-02 |
| M1a part 3b: the JSON readers, probe P7, the JSON fuzz | done 2026-12-02 |
| M1a part 4: Debug's primitives | done 2026-12-02: **M1a complete** |
| M1b part 1: the vector types, Vec2/Vec3/Vec4, `acos_approx`, the first generated module (P11's path) | done 2026-12-02 |
| M1b part 2: Quat, Mat3, Mat4 (`from_euler` / `to_euler`, `from_mat3`, `slerp`, the products); core constants | done 2026-12-02 |
| M1b part 3a: probe P4 (10⁶ inputs per operation on three targets; `acos_approx` over every f32 in [−1, 1]) | done 2026-12-02 |
| M1b part 3b: glam's SSE2 order and its disagreement rate (class F's model) | done 2026-12-03 |
| M1b part 4: the vector types' JSON and Debug; the `f32v4` column product | done 2026-12-03: **M1b complete** |
| M2a part 1a: the skeleton's storage and queries (ADR 007's owned storage), its tests and benches | done 2026-12-03 |
| M2a part 1b: the skeleton's JSON and Debug (`BoneId`, `Bone`, `Skeleton`) | done 2026-12-03 |
| M2a part 2a: joints (`JointType`, `AxisLimit`, `JointLimits`, `Joint`, the generated presets) | done 2026-12-03 |
| M2a part 2b: the joint's JSON and Debug | done 2026-12-03 |
| M2a part 3: poses, `pose_blend_20` | done 2026-12-03: **M2a complete** |
| M2b part 1: body plans and allometric parameters (the first f64 island) | done 2026-12-03 |
| M2b part 2: `scale_skeleton`, `allometric_skeleton` (an exact `{:.N}` float printer for their names) | done 2026-12-03 |
| M2b part 3: morphology, `apply_morphology_20` | done 2026-12-03: **M2b complete** |
| M2c part 1: forward kinematics (`WorldTransforms`, reused; the world center of mass) | done 2026-12-03 |
| M2c part 2: the body (`muscles` at M4) | done 2026-12-03: **M2c complete** |
| M3 part 1: the IK chain, the target, the chain geometry; the work-table pool | done 2026-12-03 |
| M3 part 2: the two-bone solver, `ik_two_bone` | done 2026-12-03 |
| M3 part 3: FABRIK, the two FABRIK twins | done 2026-12-03: **M3 complete** |
| M4 part 1: muscle (the Hill model, activation, the tendon, the text); Body's muscles | done 2026-12-03 |
| M4 part 2: fatigue (the two-regime update, endurance, the doc test) | done 2026-12-03 |
| M4 part 3: bioenergetics on rasayan 2.0.1 (`[lib.bio]`) | done 2026-12-03: **M4 complete** |
| M5 part 1: gait (the cycles, presets, limb phases, foot placements, the circular blend) | done 2026-12-04 |
| M5 part 2: the gait controller (the stable sort, transitions, the current gait) | done 2026-12-04 |
| M5 part 3: biomechanics (center of mass, forces, the support polygon, ZMP, stability) | done 2026-12-04: **M5 complete** |
| M6 part 1: the bridges (the impetus, ushma and dravya conversions) | done 2026-12-05 |
| M6 part 2a: soorat's structures and builders | done 2026-12-05 |
| M6 part 2b: soorat's JSON and Debug | done 2026-12-05: **M6 complete** |
| M7 part 1: the example and the skeleton fuzz | done 2026-12-05 |
| M7 part 2: the class F (1) report | done 2026-12-05 |
| M7 part 3: the release docs, the benchmark record, 2.0.0 | done 2026-12-05: **M7 complete** |
| M8 part 1: the f64 bundles (`[lib.f64]`, `[lib.bio64]`, `[lib.dual]`), both tiers in one program | done 2026-12-05 |
| M8 part 2a: the class F (2) report (the f64 tier on the f32 tier's rows) | done 2026-12-05 |
| M8 part 2b: P6 taken again on the library in both tiers; the precision guide | done 2026-12-05 |
| M8 part 3: the release docs, 2.1.0 | done 2026-12-05: **M8 complete; the port is complete** |

**M8 part 3, 2026-12-05** (`port-parity.md` §46):
- **Docs:** the README, the getting-started and migration guides, the architecture overview, `SECURITY.md`,
  `CONTRIBUTING.md` and the roadmap cover the f64 tier and its bundles, and link `docs/guides/precision.md`. The
  guides' new snippets build warning-free on `[lib.dual]`. The release workflow needs no change: the source tarball
  carries all five bundles.
- **Version:** `VERSION` 2.1.0, and the five bundles with it; the CHANGELOG's `[2.1.0] - 2026-12-05`. `src/` is
  unchanged since 2.0.0, so 2.0.0's benchmark record (both tiers) stands.
- **Gates:** every step exits 0 in 1,759 s on the first run. One parity line (321,910 rows) on all four runs; the
  bundles current at 2.1.0; coverage 774 of 774.

**M8 part 2b, 2026-12-05** (ADR 005, `port-parity.md` §45):
- **P6 on the library:** `scripts/probes/p6_drift.cyr` runs P6's cases through sharira's own functions, both tiers on
  `[lib.dual]`, and adds FABRIK: fatigue, activation, the gait clock, FK chains, repeated `slerp`. Each case prints its
  end values and a digest of every step's state in both tiers. Its 38 lines are identical to `p6_drift.py --lib`'s
  (the models) on x86_64 ELF, aarch64 and PE, and `scripts/probes/run.sh` checks them in every gate run. ADR 005's
  table is now the library's, in both tiers.
- **FABRIK** (the bench's 5-bone chain, 72 targets, at most 1000 rounds): at 10⁻³ and 10⁻⁴ the two tiers run the same
  rounds on every target. At 10⁻⁸ the f32 tier converges on 47 targets and the f64 tier on 60. FABRIK's rounds are
  read from its `FABRIK converged` TRACE event through sakshi's emit hook; gen.py's model records them in its `stats`.
- **The wrapped clock:** an f32-tier gait given a binary64 clock wrapped to the cycle stays within 7.4·10⁻⁸ cycles at
  any simulated time to 10⁷ s, where the clock passed as f32 is 0.42 cycles off.
- **Guide:** `docs/guides/precision.md`, on when to take which tier.
- **Gates:** every step exits 0 in 1,555 s on the first run. The probe step takes 113 s with P6 in it. One parity
  line (321,910 rows) on all four runs; coverage 774 of 774.

**M8 part 2a, 2026-12-05** (ADR 005, `port-parity.md` §44):
- **Class F (2):** `scripts/oracle/class_f2.py` replays the f32 tier's 112,466 rows of the corpus (every function with
  an f64 twin; text formats left out) through the f64 tier on the same inputs, widened exactly, by the parity
  harness's new dump mode. 87,840 (78.1 %) have every output equal to the f64 tier's rounded to binary32; 23,593
  differ in float bits (11,202 by 1 ulp, 2,789 by 2). All 1,033 flips are at an edge: 573 at f32's range, 378 at a gait
  phase boundary (within one binary32 ulp, exactly), 74 at IK's reach test, 4 at the ZMP's 1e-8 test, 4 others
  explained in ADR 005. `scripts/oracle/class_f2.expected` is the record, which every gate run reproduces.
- **Gates:** every step exits 0 in 1,223 s on the first run: both class F records reproduced, both examples identical
  on three targets, one parity line (321,910 rows) on all four runs with the static-data advisory five times on each,
  only from rasayan's suites; the fuzz ok; coverage 774 of 774.

**M8 part 1, 2026-12-05** (`port-parity.md` §43):
- **Bundles:** `[lib.f64]`, `[lib.bio64]` and `[lib.dual]` in `cyrius.cyml`, below a GENERATED line that
  `scripts/gen_f64.py` writes from `[lib]` and `[lib.bio]` (and `--check` keeps current); `dist/sharira-f64.cyr`,
  `sharira-bio64.cyr` and `sharira-dual.cyr` beside the two 2.0.0 bundles. `gen_f64.py --build` compiles all three
  warning-free. `basic.cyr` built on `[lib.dual]` has `[lib]`'s instructions exactly: DCE drops the tier a program
  doesn't call.
- **Both tiers in one program:** `docs/examples/dual.cyr` computes basic.rs's leg in each tier from `[lib.dual]` and
  prints `docs/examples/dual.expected` (gen.py's models at both precisions) on the first run, on ELF, aarch64 and PE.
- **Surface parity:** every Rust public item reaches `[lib.f64]`, 269 through their generated twins and 77 as names
  both tiers share, checked to name no f32.
- **Gates:** every step exits 0 in 1,214 s on the first run: the corpus current, class F's record reproduced, the five
  bundles current, both examples identical on three targets, one parity line (321,910 rows) on all four runs with the
  static-data advisory five times on each, only from rasayan's suites; the fuzz ok; coverage 774 of 774.

**M7 part 3, 2026-12-05** (`port-parity.md` §42), **M7 complete: 2.0.0**:
- **Docs:** the README, `docs/guides/getting-started.md` and `SECURITY.md` rewritten for the Cyrius library;
  `docs/guides/migration-2.0.md` (from 1.x: the f32-as-bits rule, the names, out pointers and `_drop`, `Result`
  codes, the bundles, ADR 002's differences, the numbers); `docs/architecture/overview.md`. The README's quick start
  builds warning-free against `dist/sharira.cyr` and runs.
- **Benchmarks:** every figure taken again together, quiet (`fk_biped_20` at 4.06–4.09 µs): a median 10.4× Rust's
  time across the 35 twins, from level (`zero_moment_point`) to 33× (`world_center_of_mass_100`).
- **Version:** `VERSION` 2.0.0, the bundles regenerated; the CHANGELOG's 2.0.0 section, with its Breaking entry,
  is what the release workflow publishes.
- **Gates:** every step exits 0 in 1,197 s on the first run: the corpus current, class F's record reproduced, the
  bundles current at 2.0.0, the example identical on three targets, one parity line (321,910 rows) on all four runs with
  the static-data advisory five times on each, only from rasayan's suites; the fuzz ok; coverage 774 of 774.

**M7 part 2, 2026-12-05** (ADR 005, `port-parity.md` §41):
- **Class F (1):** `scripts/oracle/class_f.py` reruns gen.py's row builders with glibc's transcendentals and glam's
  SSE2 order (inputs still drawn with the reference's functions) and compares every row 1.2.0 has with the corpus. Of
  202,495, 199,346 (98.45 %) are the same bits; 3,128 differ only in float outputs, each downstream of a glibc
  misrounding (`ln`, `sin`, `cos` by 1 ulp; `pow` and rasayan's `expm1` / `log` once each) or glam's SSE2 order
  (`Quat::dot`, `normalize`, `mul`, `slerp`); 2 Debug texts print such a float; 19 rows flip, at the blend's identity
  threshold (1), IK's reach test (2), and one skeleton at f32's overflow limit under FABRIK (16). *(Corrected
  2026-12-24: serde_json's rounding of the numbers it reads was left out. With it, 196,995 (97.28 %) are the same bits,
  5,477 differ and 21 flip.)* ADR 005 holds the report; `scripts/oracle/class_f.expected` the record, which every gate run reproduces.
- **Gates:** every step exits 0 in 1,138 s on the first run (the class F check is the new 3.5 minutes): the corpus
  current, class F's record reproduced, the example identical on three targets, one parity line (321,910 rows) on all
  four runs with the static-data advisory five times on each, only from rasayan's suites; the fuzz ok; coverage 774 of
  774.

**M7 part 1, 2026-12-05** (`port-parity.md` §40):
- **The example:** `docs/examples/basic.cyr`, rust-old's `basic.rs` on the `[lib]` bundle as a consumer takes it,
  prints `docs/examples/basic.expected` (gen.py, from the reference models) line for line, on the first run, on x86_64
  ELF, aarch64 and PE; `scripts/example.sh` is its gate step.
- **The skeleton fuzz:** every input is also a bone table of up to 24 bones (ids, parents, lengths, masses, positions,
  rotations from a pool of specials), built and run through every query, FK, the center of mass, soorat's
  visualization, an IK chain with both solvers, and its JSON and Debug, each contract kept; a loosened cycle guard
  fails it on 9,744 inputs and an IK scratch leak on 1,995.
- **Gates:** every step exits 0 in 968 s on the first run: the example identical to its expected output on ELF, aarch64
  and PE; one parity line (321,910 rows) on all four runs, the static-data advisory five times on each, only from
  rasayan's suites; the fuzz harness's 50,000 skeletons and 2,305 soorat structures; coverage 774 of 774.

**M6 part 2b, 2026-12-05** (`port-parity.md` §39), **M6 complete**:
- **soorat's text:** JSON both ways and Debug for the eight structures, both tiers, as serde's derive and the derived
  Debug write and read them; a record's String into the caller's buffer, an owner into storage of its own; the field
  names in the new shared `src/soorat_shared.cyr`.
- **Rows:** 2,798 (json 2,626, debug 172, both tiers), all ok at 0 ulp on the first run (the corpus is 321,910; the
  JSON and Debug files grew only at their ends, each matching its committed digest without soorat's rows). Twenty-six
  mutations, every one caught, three by the fuzz harness too. `body_plan_serializes` ported: **the Rust test ledger
  stands at 244 of 244**, and surface parity has every Rust public item; `tests/soorat.tcyr` 97 assertions per tier.
- **Fuzz:** the harness takes `[lib]`'s whole list and reads every input as each soorat structure: about 2,300 read
  per run, each contract kept, what reads writing JSON that reads back to the same text.
- **Gates:** every step exits 0 in 954 s on the first run, one parity line (321,910 rows) on all four runs, the
  static-data advisory five times on each, only from rasayan's suites; the fuzz harness reads 2,305 soorat structures;
  coverage 774 of 774.

**M6 part 2a, 2026-12-05** (`port-parity.md` §38):
- **soorat:** `src/soorat.cyr`, both tiers: soorat.rs's eight structs with Rust's fields, each `[f32; 3]` as three
  fields (ADR 002 row 23, L9); the three owners' `Vec`s as owned arrays and their texts in an arena, the body plan's
  text too (row 5); `_new`, `_push_…` (texts copied in, integers saturated: row 8), the indexed queries, `_clone`,
  `_drop` and the derived `_eq`; the five builders into caller storage (row 7), a value that is no enum member refused
  (row 15). The world matrices are read in place (`_shar_world_transforms_matrix_ref`, new in `src/kinematics.cyr`).
  A `[lib]` consumer that never calls soorat builds byte-identical to the commit before it (DCE drops all 45 fns).
- **Rows:** 1,744 (both tiers), all ok at 0 ulp on the first run (the corpus is 319,112; every earlier module's file
  byte-identical, by its digest). Of twenty-seven mutations, twenty-six fail 6 to 484 rows each, or the suite, and one
  is equivalent (`bone_direction`'s +Y fallback can't be reached); the skeleton clone dropping its joints first
  survived, and the `add_joints` rows and the suite now clone too. soorat.rs's tests but `body_plan_serializes` are
  ported (243 of 244); `tests/soorat.tcyr` 79 assertions per tier. Surface parity 21 of 45, the 24 JSON and Debug items
  at part 2b.
- **Benches** (load average about 2, `fk_biped_20` alongside at 4.22–4.25 µs): `soorat_skeleton_viz_20` 7,794 ns,
  `soorat_muscle_overlay_19` 4,688 (f64 8,534, 5,774), against Rust's 840 and 671. Copying each matrix first, they read
  10,418 and 9,044 ns; an attachment costs 145 ns with the copy and 39 in place (A/B, eight alternating passes).
- **Gates:** every step exits 0 in 964 s, one parity line (319,112 rows) on all four runs, the static-data advisory five
  times on each, only from rasayan's suites; coverage 726 of 726. The first run failed two steps: the generated layout
  tests had lines past 120 characters (soorat's long struct names; layout.py's wrapping now breaks after the call's
  parenthesis when moving the last argument is not enough, every earlier line unchanged), and `push_track` was never run
  (coverage 724 of 726; the suite now builds a gait visualization by hand).

**M6 part 1, 2026-12-05** (`port-parity.md` §37):
- **Bridges:** `src/bridge.cyr`, both tiers: bridge.rs's 15 conversions, an f64 island like allometry (an f32
  parameter clamped or made absolute at its precision, then widened exactly; every result an f64). The two inertia
  diagonals and the force vector write Rust's `[f64; 3]` into a caller's three slots (ADR 002 row 22), and
  `body_to_limb_force`'s u8 limb count saturates into 0 … 255 (row 8). No type, so no text; no event.
- **Rows:** 15,206 (both tiers), all ok at 0 ulp on the first run (the corpus is 317,368; every earlier module's file
  byte-identical, by its digest). Twenty-seven mutations fail 6 to 1,612 rows each, among them a torque negated last
  (its zero turns +0) and the box's length along X, the axis bug 1.2.0's regression test names. bridge.rs's 19 tests
  are ported (234 of 244); `tests/bridge.tcyr` 43 assertions per tier. Surface parity 15 of 15.
- **Benches** (quiet, `fk_biped_20` alongside at 4.02–4.15 µs; 1.2.0 has none): the Cyrius-only
  `bridge_body_surface_area` 264 ns, `bridge_skin_radiation_loss` 26, `bridge_bone_to_box_inertia` 36 (f64 263, 26,
  36). Biomechanics' six, taken again quiet: 1,831, 13, 604, 14, 239, 9 ns (f64 1,829, 15, 842, 17, 233, 9), against
  Rust's 138, 1, 45, 14, 14, 1; they replace M5 part 3's figures taken under load.
- **Gates:** every step exits 0 in 951 s, one parity line (317,368 rows) on all four runs, the static-data advisory five
  times on each, only from rasayan's suites; coverage 652 of 652. The first run failed only `cyrius audit`: the suite's
  `main` had no doc comment.

**M5 part 3, 2026-12-04** (`port-parity.md` §36), **M5 complete**:
- **Biomechanics:** `src/biomechanics.cyr`, both tiers: the center of mass (an `*f32` of masses and `SharVec3`
  positions, each with its count), the ground reaction force (per limb, the u8 count saturated: ADR 002 row 8), the
  cost of transport, the 1D balance margin, the support polygon (hisab 1.4's monotone chain transcribed, D16: a contact
  with a non-finite x or z dropped, D11 and row 11; a stable merge sort, L11; the vertices into the caller's array, up
  to 2n − 1 where the turns overflow, row 7; scratch from the work-table pool), the ZMP (1 / 0, out untouched on 0) and
  the stability margin. No new type, so no text.
- **Rows:** 8,796 (both tiers), all ok at 0 ulp (the corpus is 302,162; every earlier module's file byte-identical, by
  its digest). Of twenty-seven mutations, twenty-six fail 3 to 528 rows each, or the suite, and one is equivalent (the
  outside fold's operands: lengths are never −0, and a NaN gives the same either way). The skip of short normals first
  survived: a zero-length edge gives 0/0, which Rust's min drops anyway; rows with a 1e-12 and a 1e-9 edge now catch
  it. biomechanics.rs's 19 tests and integration.rs's `full_body_assembly` and `biomechanics_edge_cases` are ported
  (215 of 244); `tests/biomechanics.tcyr` 82 assertions per tier. Surface parity 8 of 8.
- **On the way:** the first draft promised that a cap of n holds any hull; near the largest finite coordinates a turn
  is NaN, which pops nothing, so the chain keeps up to 2n − 1 points as 1.2.0's does, and 49 rows of drawn clouds there
  failed until the contract and the harness said 2n − 1.
- **Benches** (under outside load, to be taken again quiet: `fk_biped_20` alongside at 10.2 µs, 2.4× its quiet
  figure): `center_of_mass_100` 4,451 ns, `ground_reaction_force` 35, `support_polygon_4` 1,353, `zero_moment_point`
  32, `stability_margin` 497, `balance_margin_1d` 19 (f64, the control at 14.2 µs: 4,871, 40, 2,734, 41, 601, 23),
  against Rust's 138, 1, 45, 14, 14 and 1 ns. *(Taken again quiet at M6 part 1: 1,831, 13, 604, 14, 239, 9 ns.)*
- **Gates:** every step exits 0 in 2,285 s under outside load (load average 17–27), one parity line (302,162 rows) on
  all four runs, the static-data advisory five times on each, only from rasayan's suites; coverage 622 of 622.

**M5 part 2, 2026-12-04** (`port-parity.md` §35):
- **The controller:** `SharGaitController` and its `SharGaitEntry` records; `new` plus `add` per pair (a stable insertion
  sort on `total_cmp`'s key, `src/mathx.cyr`'s new `_shar_total_key`: ADR 002 row 20, L3, L11), the two defaults from
  generated literals (the idle gait's, the speeds, the duration), `set_speed`, `update`, `current_gait` into the
  caller's scratch gait (row 12) with an index past the gaits refused (row 21), `is_transitioning`, `speed`, clone and
  drop, JSON and Debug, both tiers.
- **Rows:** 3,122 (gait 2,594, json 512, debug 16), all ok at 0 ulp (the corpus is 293,366): `new` over tied, ±0, ±NaN
  and ±∞ speeds; single steps from raw states; 45 sessions per tier (the Rust tests' sequences, ramps up and down at 60
  and 240 Hz, seven transition durations, drawn scripts) at every recorded frame. Fourteen mutations fail 1 to 688 rows
  each, or the suite. gait.rs's 33 tests are all ported (194 of 244); `tests/gait.tcyr` 112 assertions per tier.
  Surface parity 57 of 57 for gait.
- **Benches:** `gait_controller_update` 7 ns in both tiers (Rust 0 ns: its update returns at the progress test once the transition is done, and inlines away).
- **Gates:** every step exits 0 in 810 s (load average 2–3), one parity line (293,366 rows) on all four runs, the
  static-data advisory five times on each, only from rasayan's suites; coverage 606 of 606.

**M5 part 1, 2026-12-04** (`port-parity.md` §34):
- **Gaits:** `src/gait_shared.cyr` (`GaitPhase`, `GaitType` and their text, shared) and `src/gait.cyr`: `SharGaitCycle`
  (its offsets an owned array of `SharPhaseOffset` records), `SharGait` (name in its arena, `speed_range` as two
  fields), `SharFootPlacement`; the six presets from generated literals (a `vec!` becomes one typed array per tier),
  both speeds, `limb_phase` and the cycle position (`rem_euclid` exact), `foot_placements` into a caller array (the
  count returned, nothing allocated), the circular `blend`, clone and drop, JSON and Debug, both tiers.
- **Rows:** 37,401 (gait 34,861, json 2,444, debug 96), all ok at 0 ulp on the first run (the corpus is 290,244);
  of seventeen mutations, sixteen fail 4 to 7,398 rows each and one is equivalent (the upper tie, alike on both paths).
  gait.rs's 24 gait tests and integration.rs's two gait tests are ported (185 of 244), the controller's 9 listed for
  part 2; `tests/gait.tcyr` 84 assertions per tier. Surface parity 45 of 57 for gait, 12 for part 2.
- **Fixes on the way:** `gen_f64.py` missed array constants (`: f32[N]`), so the f64 tier copied f32 values; it takes
  them now. `foot_placements` computes each limb's position once where 1.2.0 computes it twice (the same pure
  function), 1,595 → 1,276 ns under the same outside load.
- **Benches:** `gait_limb_phase` 43 ns, `gait_speed` 9 ns, `gait_blend` 395 ns, `foot_placements_4_limbs` 586 ns (f64:
  46, 10, 435, 674 ns), against Rust's 4, 0, 61 and 48 ns (minimum of three runs, quiet: `fk_biped_20` alongside at 4.36
  µs).
- **Gates:** every step exits 0 in 917 s (load average 4–6), one parity line (290,244 rows) on all four runs, the
  static-data advisory only from rasayan's suites (five on each: gait's 1.1 KB takes the layout tests over the line on
  PE too); coverage 570 of 570. The audit failed that run on three suite helpers without doc comments; with them it
  exits 0, rerun alone.

**M4 part 3, 2026-12-03** (`port-parity.md` §33), **M4 complete**:
- **Bioenergetics:** `SharMetabolicCoupling` (an f64 island) in the new `[lib.bio]` bundle (`dist/sharira-bio.cyr`,
  `[lib]` plus `src/bioenergetics.cyr` and its address helpers, rasayan 2.0.1 ahead of it as its consumer declares
  it): `default`, `with_mass`, `atp_demand`, `met_from_activity`, `tick` (`bioenergetics tick` at TRACE, after
  rasayan's two events at the same level), `energy`, JSON and Debug, both tiers. `energy` is `SharBioenergyState`,
  sharira's declaration of rasayan's `RyBioenergyState`, so the bundle names no rasayan type and `cyrius distlib`
  checks it alone.
- **The model:** `scripts/oracle/ry_energy.py` transcribes rasayan 1.2.0's energy functions from rasayan's frozen
  text (pinned by digest, verified against `../rasayan` when present), `exp_m1` correctly rounded.
- **Rows:** 3,813 (bioenergetics 3,474, json 323, debug 16), all ok at 0 ulp on the first run (the corpus is
  252,843), sessions of up to 72,000 ticks at every recorded frame; sixteen mutations fail 16 to 1,860 rows each, or
  the suite for the event's one. bioenergetics.rs's 7 tests are ported (159 of 244); `tests/bioenergetics.tcyr` 32
  assertions per tier. Surface parity 9 of 9.
- **Benches (Cyrius only):** `metabolic_coupling_tick` 179 ns, with the fatigue update 328 ns (f64: 180, 335 ns).
- **The advisory:** sharira's `[lib]` (88.7 KB of static data) and rasayan's bundle (61.5 KB, its own copy of kimiya's
  exp and ln tables) cross the compiler's 128 KiB advisory together, by a margin that depends on the target, so
  `scripts/gates.sh` accepts it only from a suite or bench on rasayan's bundle, at most once each; the request is
  drafted for cyrius (`docs/development/issues/`).
- **Gate fixes:** `cr_verify.py`'s PE step hung on a cold `wine` (its services held the driver's output pipe); the
  driver writes to a file now, with a timeout. The f64 kinematics bench warned (a float added to an integer sink),
  unseen because the bench step read no warnings; it does now.
- **Gates:** every step exits 0 in 1,393 s under outside load (load average 12–16), one parity line (252,843 rows) on
  all four runs, the static-data advisory only from rasayan's suites (five on ELF, `--bounds` and aarch64, three on PE);
  coverage 502 of 502.

**M4 part 2, 2026-12-03** (`port-parity.md` §32):
- **Fatigue:** `SharFatigueState`, fatigue.rs's Xia & Frey-Law model in its operation order: `fresh`, `with_rates`,
  `update` (implicit Euler in both regimes, the guard and the degenerate reset, `fatigue update` at TRACE),
  `capacity`, `is_fatigued`, `time_to_exhaustion` (ln correctly rounded), `reset`, JSON and Debug, both tiers.
- **Rows:** 7,450 (fatigue 6,984, json 450, debug 16), all ok at 0 ulp (the corpus is 249,030), sessions of up to
  66,000 steps compared at every recorded frame; twenty-three mutations fail 3 to 1,404 rows each, or the suite for
  the event's two. fatigue.rs's 19 tests and its doc test are ported (152 of 244); `tests/fatigue.tcyr` 56 assertions
  per tier. Surface parity 14 of 14.
- **Benches:** `fatigue_update` 141 ns and `fatigue_time_to_exhaustion` 126 ns (f64: 148, 109 ns), against Rust's 29
  and 8 ns.
- **Gates:** every step exits 0 in 812 s (load average 1–2; coverage 484 of 484).

**M4 part 1, 2026-12-03** (`port-parity.md` §31):
- **The muscle:** `SharMuscle` and `MuscleGroup` (shared), muscle.rs's Hill model in its operation order (the active
  and passive force-length curves, Hill's force-velocity hyperbola and the eccentric branch, cos of pennation), the
  activation setters (with `activation set` at TRACE) and implicit-Euler dynamics, Zajac's tendon, moment arms,
  antagonists, `with_attachments`, JSON and Debug, both tiers.
- **Body's muscles:** `shar_body_add_muscle`, `muscle_count`, `muscle_at`; names copied into the body's arena (now
  `names`, shared with the joints), ids saturated; clone, drop and Debug carry them. Both ledgers' LATER lists are empty.
- **Rows:** 4,035, all ok at 0 ulp on the first run (the corpus is 241,580); seventeen mutations fail 1 to 444 rows
  each. muscle.rs's 22 tests, body.rs's `add_joint_and_muscle` and integration.rs's `muscle_force_curve` are ported
  (132 of 244); `tests/muscle.tcyr` 79 and `tests/body.tcyr` 45 assertions per tier. Surface parity 25 of 25.
- **Benches:** `muscle_current_force` 134 ns, `muscle_force_at_with_velocity` 131 ns, `muscle_activation_update` 22 ns
  (f64: 101, 98, 23 ns), against Rust's 8, 6 and 12 ns.
- **Tooling:** `gen_f64.py` refuses an `# f32` return marker on a wrapped signature.
- **Gates:** every step exits 0 in 795 s under outside load (load average 4.5–5; coverage 464 of 464).

**M3 part 3, 2026-12-03** (`port-parity.md` §30), **M3 complete**:
- **FABRIK:** `shar_solve_fabrik`, 1.2.0's line by line (the reach with its tolerance floor, the passes, an orientation
  fixing the effector), into a caller's reused pose, its positions on a second pool slot, both tiers.
- **Rows:** 4,475, all ok on the first run (the corpus is 237,545), every solved row checked through FK; seven
  mutations fail 3,458 (an eighth is equivalent). ik.rs's nine FABRIK tests are ported (108 of 244);
  `tests/ik.tcyr` 53 assertions per tier. `fabrik_orientation_constraint` reaches at binary32 only by its rounding: at
  binary64 the goal sits on the straight chain's line and the chain stays straight, which the f64 suite asserts.
- **Benches:** `ik_fabrik_5_bone` 8.9 µs, `ik_fabrik_5_bone_oriented` 11.7 µs (Rust: 945 and 1,100 ns).
- **M3:** ik.rs complete; surface parity 9 of 9; all 21 of its tests; all three bench twins.
- **Gates:** every step exits 0 in 533 s (coverage 429 of 429).

**M3 part 2, 2026-12-03** (`port-parity.md` §29):
- **The two-bone solver:** `shar_solve_two_bone`, 1.2.0's line by line, into a caller's reused pose (Ok(1) / Ok(0) for
  Rust's Option), both tiers.
- **Rows:** 3,465, all ok on the first run (the corpus is 233,070), every solved row with its effector tip after FK;
  seven mutations fail 3,345. ik.rs's eight two-bone tests are ported (99 of 244); `tests/ik.tcyr` 34 assertions per
  tier. The round-trip check found 1.2.0 bending toward rounding noise when the bend plane degenerates (a pole on the
  target line, a target nearly along the rest direction); the port does the same, and the rows pin it.
- **Bench:** `ik_two_bone` 4.9 µs (f32), 4.8 µs (f64), against Rust's 444 ns.
- **Gates:** every step exits 0 in 892 s under outside load (coverage 427 of 427).

**M3 part 1, 2026-12-03** (`port-parity.md` §28):
- **The chain:** `SharIKChain` (`new`, `from_skeleton` with 1.2.0's cycle guard, `total_length`, `clone`, `drop`,
  Debug) and `SharIKTarget` (its Options as flags, Debug), both tiers.
- **The geometry:** 1.2.0's private `ChainGeometry` (contiguity, the parent frame, rest origins, lengths and axes),
  `to_pose`, `rotation_between` and `any_perpendicular`, on scratch from the new work-table pool in `src/owned.cyr`
  (kimiya's ADR 0007 on the freelist; the stdlib's `atomic` joins `[deps]`).
- **Rows:** 5,462, all ok (the corpus is 229,605); eight mutations fail 2,402. ik.rs's four chain tests are ported
  (91 of 244); `tests/ik.tcyr` 25 assertions per tier.
- **Gates:** every step exits 0 in 507 s (coverage 425 of 425).

**M2c part 2, 2026-12-03** (`port-parity.md` §27), **M2c complete**:
- **The body:** `SharBody` owns its skeleton, pose and joints and keeps its world transforms and center of mass as
  reused storage behind presence flags (`update` allocates nothing after its first call). `new` and `set_pose` move
  their argument in (ADR 002 row 19). `pose_mut`, `add_joint`, the queries, `constrain_pose`, `total_violation`,
  `clone`, `drop` and Debug, both tiers. `muscles` waits for M4: Debug writes `muscles: []`, and `add_muscle` with
  `add_joint_and_muscle` are listed under M4 in both ledgers.
- **Rows:** 357, all ok on the first run (the corpus is 224,143); seven mutations fail 809. body.rs's tests but the
  muscle one are ported (87 of 244); `tests/body.tcyr` 35 assertions per tier.
- **Bench:** `body_update_20` 4.9 µs (f32), 5.0 µs (f64), against Rust's 354 ns.
- **Gates:** every step exits 0 in 506 s (coverage 401 of 401).
- **M2c:** kinematics and the body done; surface parity 9 of 9 and 14 of 15 (`add_muscle` at M4); 18 of M2c's 19 Rust
  tests; all four bench twins.

**M2c part 1, 2026-12-03** (`port-parity.md` §26):
- **Kinematics:** `SharWorldTransforms` (owned matrices and a direct id index, caller-owned and reused: FK allocates
  nothing after its first call), `shar_forward_kinematics` (1.2.0's loop in glam's scalar order, its index grown as
  Rust's), `position`, `rotation`, `matrix`, `len`, `is_empty`, `clone`, `drop`, `shar_world_center_of_mass`, and
  the derived Debug, both tiers.
- **Rows:** 1,812, all ok on the first run (the corpus is 223,786), computed into one reused set of transforms; seven
  mutations fail 2,465. kinematics.rs's 9 tests are ported (78 of 244); `tests/kinematics.tcyr` 30 assertions per
  tier.
- **Benches:** `fk_biped_20` 4.2 µs, `fk_chain_100` 20.9 µs, `world_center_of_mass_100` 2.8 µs (Rust: 317, 1,431 and
  80 ns).
- **Gates:** every step exits 0 in 528 s (coverage 363 of 363).

**M2b part 3, 2026-12-03** (`port-parity.md` §25), **M2b complete**:
- **Morphology:** `SharBoneScale` (`uniform`, `identity`) and `SharMorphology` (an owner: its name and bone scales)
  with the six presets (generated, `tall`'s `1.15 * 1.15 * 1.15` evaluated at each width), `with_bone_scale`, `clone`,
  `random` (its u64 hash with Rust's wrapping and logical shift) and `apply_morphology`, JSON and Debug, both tiers.
- **Rows:** 3,627, all ok on the first run (the corpus is 221,974); seven mutations fail 2,041. morphology.rs's 11
  tests are ported (69 of 244); `tests/morphology.tcyr` 48 assertions per tier. `apply_morphology_20` runs at 11.0 µs
  (f32), 14.9 µs (f64), against Rust's 764 ns: `add_bone`'s byte-loop copies again.
- **M2b:** preset, allometry and morphology done; surface parity complete for all three; all 31 of M2b's Rust tests;
  both bench twins.
- **Gates:** every step exits 0 in 527 s (coverage 341 of 341).

**M2b part 2, 2026-12-03** (`port-parity.md` §24):
- **Skeletons:** `shar_scale_skeleton` and `shar_allometric_skeleton`, both tiers, 1.2.0's text line by line; each bone
  added with its event; a plan that is no member refused (`Err(InvalidSkeleton)`).
- **Rust's `{:.N}`:** `_shar_text_fixed` / `_shar64_text_fixed` in `src/logging.cyr`, exact and half to even, for the
  names (ledger L17; the stdlib's `fmt_float_buf` misprints NaN, `{:.0}`, values from 1e20 and decimals past 18:
  filed upstream).
- **Rows:** 3,260, all ok on the first run (the corpus is 218,347); seven mutations fail 1,617. allometry.rs's 14
  tests are all ported (58 of 244); `tests/allometry.tcyr` 71 assertions per tier.
- **Bench:** `allometric_skeleton_biped_70kg` 8.3 µs (f32), 10.6 µs (f64) against Rust's 804 ns; more than half of it
  is `add_bone`'s record copies through the stdlib's byte-at-a-time `memcpy` (sharira's numbers added to cyrius's open
  issue).
- **Gates:** every step exits 0 in 467 s (coverage 299 of 299).

**M2b part 1, 2026-12-03** (`port-parity.md` §23):
- **Body plans:** `src/preset.cyr`, all of preset.rs, shared by both tiers (no float): `BodyPlan`'s members, limb and
  joint counts, flight and swimming, JSON and Debug.
- **Allometric parameters:** `SharAllometricParams`, the first f64 island (f64 in both tiers): the mammalian and avian
  presets (generated into `src/allometry_data.cyr` with the field names, a `u8` array), `Default`, the eight
  predictors (`coeff × mass^exp`, pow correctly rounded, 0 for a mass that is not positive and finite),
  `walking_speed`, JSON and Debug.
- **Rows:** 5,910, all ok on the first run (the corpus is 215,087); seven mutations fail 868. The 6 preset tests and
  allometry's 8 parameter tests are ported (52 of 244 Rust tests); `tests/preset.tcyr` 28 assertions,
  `tests/allometry.tcyr` 33 per tier. `allometry_predict_8` (Cyrius only) runs at 1.20 µs.
- **Gates:** every step exits 0 in 430 s (coverage 295 of 295).

**M2a part 3, 2026-12-03** (`port-parity.md` §22), **M2a complete**:
- **Poses:** `SharPose` (an owned array of optional rotations) with `rest`, `set_joint` (growing, saturated),
  `get_joint`, `clear_joint`, `len`, `is_empty`, `clone`, `drop` and `blend` (1.2.0's 1e-6 identity test), both
  tiers. JSON follows the derive's real shape, `{"joint_rotations":[…]}` (ADR 004's as-built note corrects its
  wording), and there is Debug.
- **Rows:** 7,874, all ok on the first run (the corpus is 209,177); four mutations fail 1,244. The 8 Rust tests are
  ported (30 assertions per tier). `pose_blend_20` runs at 10.6 µs against Rust's 422 ns, the correctly rounded sines
  of `slerp`.
- **M2a:** skeleton, joint and pose done; surface parity complete for all three; 38 of 244 Rust tests ported; all
  eight M2a bench twins.
- **Gates:** every step exits 0 in 411 s (coverage 258 of 258); the PE step reran once after a cut output.

**M2a part 2b, 2026-12-03** (`port-parity.md` §21):
- **JSON and Debug** for `JointType` (shared), `AxisLimit`, `JointLimits` and `Joint`, as serde_json and the
  derives write them, in both tiers. A missing or `null` axis reads as `None`, and a lone `Joint`'s name goes into a
  caller buffer.
- **Rows:** 2,984 more (the corpus is 201,303), all ok on the first run; four mutations fail 490. Every earlier json
  and debug row is unchanged. The suite has 64 assertions per tier. Surface parity: joint 34 of 34.
- **Gates:** every step exits 0 in 420 s.

**M2a part 2a, 2026-12-03** (`port-parity.md` §20):
- **Joints:** `JointType` (shared) and its degrees of freedom; `AxisLimit` with 1.2.0's never-panicking clamp;
  `JointLimits`' hinge, clamp and violation through glam's XYZ Euler path; `Joint`'s presets, clamp and violation,
  a fixed joint included. Both tiers.
- **Generated presets:** `src/joint_data.cyr` comes from joint.rs's text. gen.py's `module_data` flattens each
  preset's literal through its nested constructor calls; the presets replay those calls, and the rows' model reads the
  same data.
- **Rows:** 14,641, all ok on the first run (the corpus is 198,319); four mutations fail 4,856. The 14 Rust tests are
  ported (37 assertions per tier). layout.py resolves its first helper-name collision with `_item_at`.
- **Gates:** every step exits 0 in 416 s.

**M2a part 1b, 2026-12-03** (`port-parity.md` §19):
- **JSON:** `BoneId` (a bare u16), `Bone` and `Skeleton` both ways, byte-identical to serde_json. `parent` may be left
  out (serde's missing-`Option` rule), and the sequence form is read too. A lone `Bone`'s name goes into a caller
  buffer; a `Skeleton` is read into new owned storage with no `adding bone` event, and a refusal keeps nothing.
- **Debug:** the derives' forms, glam's types inside under each tier's names; M1a's harness-built Bone rows now go
  through the writers.
- **Rows:** 11,816 more (the corpus is 183,678), all ok on the first run; four mutations fail 746. Every earlier json
  and debug row is unchanged. The suite has 115 assertions per tier. Surface parity: skeleton 28 of 28.
- **Gates:** every step exits 0 in 429 s (coverage 188 of 188). The `cyrius test --win` runner's intermittent loss of
  a test's output tail is narrowed (the binary under wine alone: 8 of 8 complete) and filed in cyrius; the gates
  rerun the PE step once, visibly, when every test exited 0 but a summary is missing.

**M2a part 1a, 2026-12-03** (`port-parity.md` §18, ADR 007):
- **Owned storage:** `src/owned.cyr` (shared): `SharArray`, a growable freelist-owned record array that a refused
  growth leaves unchanged, and `SharArena`, name chunks whose bytes never move. Every later owning type builds on
  them.
- **The skeleton:** `SharBone` / `SharSkeleton` in both tiers, from skeleton.rs:
  - building, `add_bone`, `clone`, `drop`, and direct access to the bone records;
  - the queries `find_bone`, `get_bone`, `total_mass`, `roots`, `children`, `chain_to_root`, `bone_direction` and
    `validate`. None allocates: a `Vec` result goes into the caller's buffer, and `validate` uses a stack bit set.
  - The events port with their text; a failure's Display text goes out at DEBUG.
- **Rows:** 25,977, all ok on the first run (the corpus is 171,862). Four mutations fail 1,437 rows across the four
  row families they touch.
- **Tests and benches:** the 12 skeleton.rs tests and `chain_to_root_traversal` ported (86 assertions per tier). The
  seven skeleton benches are 4–28× Rust's (`get_bone` 12 ns, `validate` 6.2 µs). Surface parity: 19 of 28 items,
  with the 9 text forms listed for part 1b.
- **Gates:** every step exits 0 in 392 s (coverage 173 of 173). A file that includes the generated layout helpers now
  takes `[lib]`'s whole list (CLAUDE.md); the cycle guard's timestamped WARN line is kept out of the compared output.

**M1b part 4, 2026-12-03** (`port-parity.md` §17), **M1b complete**:
- **Text forms:** each glam type's JSON both ways (an array of its floats, matrices column by column, read only from
  an array of exactly that many) and its Debug (`Vec3(1.0, 2.0, 3.0)`, `Mat3 { x_axis: Vec3(…), … }`), in both
  tiers. glam's f64 names (`DVec3`) come through a helper pair in `src/debug.cyr`, since the transform renames
  identifiers, not strings. A refused document leaves `*out` untouched.
- **Rows:** 540 json and 45 debug, all ok on the first run. The M1a glam Debug rows now go through the module's
  writers. Two mutations (a reader that copies before judging, Mat3's columns swapped) fail 133 rows. The corpus is
  145,885 rows; `tests/vecmath.tcyr` has 149 assertions per tier.
- **`f32v4`:** glam's `Mat4 * Mat4` in three packed shapes (`scripts/probes/p9_f32v4.bcyr`) is bit-identical on
  1,052,672 products but takes 273–714 ns against the scalar 105–108 ns. The scalar form stays, and the numbers went to
  cyrius's open issue on lane costs (uncommitted in the cyrius tree, beside the earlier requests).
- **Gates:** every step exits 0 in 373 s; the probe step now also requires the `f32v4` forms to stay identical.

**M1b part 3b, 2026-12-03** (`port-parity.md` §16):
- **The SSE2 model:** `scripts/oracle/glam_sse2.py` transcribes, lane by lane, every function of glam 0.29.3's SSE2
  path that 1.2.0's calls reach on x86_64 (`dot4`, Vec4 `normalize`, rtm's `mul_quat`, `mul_vec3a`, `slerp` with
  `m128_sin`, the Mat4 products). Its self-checks include glam's own `m128_sin` test and hand-derived reorderings.
- **The rate:** `scripts/probes/p4_sse2.py`, both paths over P4's own inputs and over a unit stratum, 10⁶ inputs per
  operation each. Only `Quat::dot`, `normalize`, `Quat * Quat` and `slerp` differ: on unit inputs in 40%, 33%, 77% and
  70% of results, by at most 2⁻²³ (`slerp` 5·2⁻²⁴). `Quat * Vec3`, `inverse` and the Mat4 products are identical
  everywhere.
- **A discrete flip:** on near-equal quaternions the SSE2 `dot` lands on the other side of `slerp`'s 1 − EPSILON test
  for 2.6% of unit inputs, so x86_64 1.2.0 takes the other branch. It is the first entry of ADR 005's flip list.
- **Gates:** `glam_sse2.py`'s self-checks and the measurement's 2·10⁴-input prefix (`--check --blocks 2`) run in every
  gate and in CI; summing the SSE2 `dot4` left to right fails exactly the `dot`, `normalize` and `slerp` lines. Every
  step exits 0 in 368 s.

**M1b part 3a, 2026-12-02** (`port-parity.md` §15):
- **Probe P4:** `scripts/probes/p4_glam.py` and `p4_glam.cyr` draw the same seeded inputs (xorshift64*, blocks of 10⁴
  seeded by operation and block) and fold every output into FNV-1a digests: 88 operations (44 per tier) × 10⁶ inputs,
  all 264 digest lines identical to the Python model's on x86_64 ELF, aarch64 and PE. The gates run the 2·10⁴-input
  prefix on the three targets (`run.sh`); a reassociated sum changes exactly its operation's digests.
- **`acos_approx`** over all 2,130,706,434 binary32 in [−1, 1]: never more than 3 ulp from the correctly rounded
  `acosf` (1 ulp on 91.5%), absolute error at most 2⁻²¹ rad. D15 stands: the f32 tier keeps glam's polynomial.
- **Gates:** every step exits 0 in 349 s; P4's prefix identical on the three targets in the probe step.

**M1b part 2, 2026-12-02** (`port-parity.md` §14):
- **`src/vecmath.cyr`:** the quaternion and matrix operations 1.2.0 calls: `from_axis_angle`, `from_rotation_x/y/z`,
  `from_euler` / `to_euler` (XYZ, gimbal-lock branch included), `from_mat3`, `inverse`, `normalize`, `is_finite`,
  `Quat * Quat`, `Quat * Vec3`, `slerp`; `Mat3::from_cols` / `from_quat`; `Mat4::from_rotation_translation`, `col`,
  `Mat4 * Mat4`, `transform_point3`. `Mat4::col` past 3 returns 0 (ADR 002 row 18).
- **Core constants per tier:** `SHAR_CORE_EPSILON`, `_PI`, `_FRAC_PI_2`, `_FRAC_PI_4` and their `SHAR64_` twins,
  generated from core's text, so glam's thresholds and ik.rs's half turn read each tier's own value.
- **Rows:** 22,664 more, both tiers, all ok on the first run; `gen.py` requires at least 100 gimbal-lock `to_euler`
  rows, 40 per `from_mat3` branch and 150 `slerp` rows on the lerp branch. A reassociated sum fails 80 `Quat * Quat` or
  133 `Mat4 * Mat4` rows. The corpus is 145,300 rows.
- **Tests:** 92 assertions per tier (identities exact, round trips, composition, `slerp`'s shorter arc bit for bit,
  aliasing).
- **Measurement:** the core's clock changes by up to 2× between bursts, which misled one comparison (a column-pointer
  `Mat4 * Mat4`, slower in an A/B and dropped). Speedups are now A/B in one run and figures the minimum of three:
  `Quat * Quat` 57 ns, `Mat4 * Mat4` 144, `slerp` 529; part 1's `normalize` gain restated as 38 → 23 ns a call.
- **Gates:** every step exits 0 in 289 s, one parity line (145,300 rows) on all four runs; coverage 101 of 101.

**M1b part 1, 2026-12-02** (`port-parity.md` §13):
- **`src/vecmath.cyr`:** the six types (`SharVec2`, `SharVec3`, `SharVec4`, `SharQuat`, `SharMat3`, `SharMat4`, packed
  f32 fields, the matrices as columns) and glam 0.29.3's scalar Vec2, Vec3 and Vec4 operations 1.2.0 calls, each
  citing its glam file and line; by pointer, out pointers that may alias an input, nothing allocated.
- **`acos_approx`:** glam defines it differently by precision, so it is a helper pair in `src/mathx.cyr` (the f32
  polynomial; `acos(clamp)` at f64), and `slerp` (part 2) will transform mechanically: `gen_f64.py` has no exception.
- **The first generated module:** `src/f64/vecmath.cyr`, `tests/f64/vecmath.tcyr` and `tests/f64/vecmath.bcyr`, from
  `gen_f64.py` brought to jantu's M1 form (shared names kept, suites and benches transformed, `--build` in the gates
  and CI). `layout.py` writes three files (f32 tier, f64 tier, shared) and a layout test per tier.
- **Rows:** 35,238 `vecmath` rows, both tiers (`Vec3::dot`, `DVec3::dot`), all ok on the first run: specials, zero
  vectors of every sign, squares that overflow, underflow or go subnormal, NaN and infinite components, seeded draws;
  every vector result also computed with its out pointer aliasing each input. A mutation (normalize dividing by the
  length) fails 326 rows. The corpus is 122,628 rows.
- **Tests and benches:** `tests/vecmath.tcyr` (61 assertions, the same in both tiers: exact cases, normalize as
  `· (1 / length)`, what `try_normalize` refuses, signs of zero, the unit-norm invariant, aliasing, `acos_approx`);
  `tests/vecmath.bcyr`. Writing `dot` and `length_recip` out in the normalizations makes `normalize` faster with the
  same bits (38 → 23 ns a call, as re-measured at part 2). Coverage runs for the first time: 100% of functions
  executed.
- **Gates:** every step exits 0 in 564 s, one parity summary line (122,628 rows) on ELF, `--bounds`, PE and aarch64,
  10 test files on each. `docs/benchmarks-rust-v-cyrius.md` is new: the 35 Rust benches awaiting their twins, and the
  vector layer's.

**M1a part 4, 2026-12-02** (`port-parity.md` §12) — **M1a complete**:
- **`src/debug.cyr`:** jantu's Debug primitives: the f32 and f64 `{:?}` (the f64 form beside the vendored printer,
  ledger L12), and core::fmt's struct, tuple and list layout, each value writing its own indentation.
- **Rows:** 25,482 (the float forms, and 58 layout rows on Vec3, Quat, BoneId, arrays, nested Vecs, `Bone`, DVec3),
  all ok on the first run; the corpus is 87,390 rows.
- **`debug_xcheck.py`:** the models against rustc's recorded Debug and Display (pravash's and selah's): 0
  differences.
- **Tests and fuzz:** `tests/debug.tcyr` (34 assertions); the float Debug writers in the fuzz harness.

**M1a part 3b, 2026-12-02** (`port-parity.md` §11):
- **`src/json.cyr`, the readers:** jantu's (pramana's pre-pass and document, mastishk's and rasayan's readers,
  pravash's f32 reader): any number text to the nearest f32 or f64, integers, bools, Strings, arrays, structs and
  variants by serde's derive rules, on bayan's tree in an arena released at close. Ledger rows L13–L16 for the bayan
  and stdlib gaps the pre-pass and guards work around.
- **Rows:** 16,977 read rows, all ok on the first run; the JSON module is 42,571 rows and the corpus 61,908.
- **`json_xcheck.py`:** the models against serde_json as selah, rasayan and pravash recorded it (31,972 rows): 0
  differences. It covers P7's model check; the rows and `tests/json.tcyr` cover its document shapes.
- **Tests and fuzz:** `tests/json.tcyr` (135 assertions, a soak among them); the fuzz reads every input as a document.

**M1a part 3a, 2026-12-02** (`port-parity.md` §10):
- **`src/fmtf.cyr`:** selah 1.0.1's shortest-digit printer, vendored by `scripts/vendor_fmtf.py` as jantu does (ledger
  row L12, the cyrius printer issue).
- **`src/json.cyr`, the writers:** serde_json's text of an f32 (the f32 tier's, byte-identical to 1.x) and an f64, a
  String, a u64, a bool, and the array, struct and variant helpers, into caller buffers. Rows: 10,294 f32 and 15,130
  f64 values, 79 Strings, all ok (class A); the corpus is 44,851 rows.
- **The float event fields:** `_shar_ev_f` and `_shar_ev_f32` (an f32 as tracing records it, widened).
- **A reference bug fixed:** `rustsrc.decimal_to` rounded subnormal texts twice (it passed `mpfr_set_str`'s success
  flag to `mpfr_subnormalize` as the ternary value). M0's literals are all normal, so no earlier row changed; it
  surfaced as four JSON rows at 2⁻¹²⁹ and 2⁻¹⁰²³, where `fmtf` was right and the model wrong.

**M1a part 2, 2026-12-02** (`port-parity.md` §9; ADR 002 row 14 as built):
- **`src/logging.cyr`:** `SHARIRA_LOG` (level words and `sharira=<level>`; anything else refused with one warning,
  `warn` applied), `shar_log_init` / `shar_log_try_init` (once only, `Err(AlreadyInitialized)` after), the level gates,
  the event builders (integer, bool and text fields; float fields at part 3 with `fmtf`), and the failure-site event
  carrying an error's Display text at DEBUG. The 11 events land with their modules; the 5 spans are not carried.
- **Rows:** 140 logging rows, class A, all ok. `logging_xcheck.py` checks them against Rust's filter as rasayan
  recorded it: the 59 read forms give Rust's level; 53 refused forms are the accepted divergence.
- **Tests:** both Rust tests as written, plus 92 more assertions; the fuzz harness runs 50,000 inputs through the
  reader and every text writer.
- **A gap closed:** `rustsrc.library_part` dropped ik.rs (the part 1 bug, in the generators). Fixed, the corpus gains
  ik.rs's `clamp(-1.0, 1.0)` pair (48 rows) and D9 checks 406 literals; the corpus is 19,337 rows.

**M1a part 1, 2026-12-02** (`port-parity.md` §8; ADR 002 row 3 and ADR 004 amended):
- **`src/error.cyr`:** the `SHAR_ERR_*` codes (variant order, then four Cyrius-only ones, `ALREADY_INITIALIZED` new
  for logging) and `ShariraError`'s value as the record `SharError`, with thiserror's Display, the derived Debug and
  `_eq`, written into caller buffers. `error_display` is ported as written.
- **Rust's `{:?}` of a str is rustc's own escape set**, vendored from pravash 2.0.1 (`src/str_debug_data.cyr`,
  `scripts/vendor_str_debug.py`), as mastishk does: a rule from the category and Grapheme_Extend is wrong on six
  code points. jantu still uses that rule.
- **Rows:** 1,004 error rows, class A, all ok; the corpus is 19,149 rows.
- **Bookkeeping:** `surface_parity.py` (error 11 of 11; logging's 3 at part 2) and `rust_test_ledger.py` (1 of 244;
  logging's 2 at part 2) run in the gates; coverage runs (7 of 7). The first struct brings the generated layout
  helpers (`src/layout_data.cyr`) and `tests/layout.tcyr` into every run. Fixing the scripts' source cut found that part
  3c's call counts had dropped ik.rs; the two cyrius sections filed then were corrected.

**M0 part 3c, 2026-12-02** (port plan §10; `docs/development/issues/README.md`):
- **The ledger:** §10 is now pramana's table, rows L1–L3 and L5–L11 (L11, a stable sort for `GaitController::new`,
  is new), plus three requests with no stand-in. `scripts/upstream_ledger.py --check`, a gate and CI step, checks:
  - every `UPSTREAM(Ln)` note in `src/` and `scripts/` against an open row;
  - every existing stand-in for its note;
  - every request's file (upstream where a sibling is checked out, and any draft still here);
  - that no draft is left here unnamed.
  The notes the checker found missing were added: L3 in `mathx`, L1 in `crf32`, L5 in `gen_f64.py`, L7 in the header
  `layout.py` writes.
- **13 requests filed upstream**, each confirmed on 6.7.18. Before filing, every target was checked for an existing
  sharira section and for the same ask in the file, its archived siblings, and every sibling repo's pending drafts.
  Each section cites only what is upstream or in a repository's files.
  - **Three new issues:**
    - **L7, cyrius:** the refusal of `&x.f` advises `&x + offset`, which is wrong for a `*T`. `p + 40` lands 40
      records on and `&p + 40` on the stack, both silently; the repro overwrites bone 40's id under `--bounds`. Asks
      for `offsetof` (or `&p.f` for nested fields), a correct message, and two warnings.
    - **L8, hisab:** an f32 value-type tier in glam's scalar order; impetus, pravash, sharira and soorat each carry a
      private layer.
    - **L5, cyrius:** jantu's f32-generics issue, never filed until now, with sharira's section; jantu's folder marks
      it filed.
  - **Ten sections in open issues and proposals.** The ganita section gives the correctly rounded tier P3's binary32
    midpoint lists:
    - ln 8 and acos 2 are new, and sin, cos and exp match jantu's scan;
    - plain narrowing misrounds 13 of the 22;
    - it adds the `atan2f` subnormal tie case.
  - **The float codegen section** carries the disassembly: about 11 instructions per float operation, every operand
    crossing from a general register into XMM.
  - bodh, jivanu, jantu, mastishk and sangha still have unfiled sections on the same files; the README lists them and
    where they now repeat sharira's asks.
- **Checked and not filed:** the shift operators and the default NaN's sign (both documented in the guide), the
  typed-pointer rules (by design), `memcpy` (sharira's records copy in 3–8 ns), the exponent-literal message
  (rasayan's issue covers it), duplicate names (P12 checks), the platforms (P10), `vec` (unused).
- **§8.1's call counts** gained their f32 breakdown (`min` / `max` / `clamp` 6 / 8 / 13 on f32, of 7 / 12 / 19).

**M0 part 3b, 2026-12-02** (`port-parity.md` §6, ADR 005):
- **P3, the binary32 midpoints:** every finite binary32 argument of `expf`, `logf`, `sinf`, `cosf` and `acosf` was
  scanned, all 2³² patterns per function (26 minutes for sin and cos). 22 arguments have a binary64 result that is
  exactly a binary32 midpoint: exp 0, ln 8, sin 4, cos 8, acos 2. They are pinned in
  `scripts/oracle/midpoints32.tsv`; `gen.py` checks each against MPFR and writes 34 class-C rows. All pass at 0 ulp on
  every target, so `crf32`'s tie-break is gated wherever it can act.
- **P6, binary32 against binary64** (Python and MPFR; the table is in ADR 005):
  - fatigue at 60 Hz stalls on about half its steps, and MF settles 0.012 % low;
  - the gait phase is off by 0.06 cycles at 10⁶ s of simulated time;
  - FK, activation and slerp drift are negligible.
  The f32 tier keeps all of it, as 1.2.0 does.
- **P9, cost:**
  - correctly rounded binary32 costs 72–162 ns a call, binary64 45–141, against 20–37 for the stdlib's builtins;
  - an `fk_chain_100` skeleton takes 17.3 µs against Rust's 1,431 ns (12×), all of it scalar float arithmetic: a
    `Mat4` product is 111 ns at either precision and in any source shape;
  - `ik_two_bone` takes 1.10 µs against 444 ns;
  - `#inline` refuses every out-pointer vector helper.
- **P10:** `[lib]`'s modules build warning-free for AGNOS userspace and the bare-metal kernel target.
- **P12:** rasayan 2.0.1 resolves and locks under `--features bioenergetics` (now a gate step). It builds alongside
  sharira, prints the same 15 lines on three targets, and shares none of its 1,480 top-level names with sharira's 214.
- **Corpus:** 18,145 rows, all ok on x86_64 ELF, `--bounds`, PE and aarch64.

**M0 part 3a, 2026-12-02** (`port-parity.md` §6–§7):
- **Step 8:** `scripts/gates.sh` runs every gate one step at a time. Its first clean run exits 0 on every step in
  138 s, with one parity summary line on ELF, ELF `--bounds`, PE and aarch64. Coverage, the parity ledgers, the
  example and the `bioenergetics` lock report SKIP with their milestones.
- **Probes** (`scripts/probes/run.sh`, on all three targets against their references):
  - **P0**, the language facts (new): layouts, nested offsets, typed-pointer scaling, and four compile-time facts.
    The struct-call-into-field miscompile still reproduces on sharira's f32 vectors, so the `CLAUDE.md` rule stays.
  - **P1**, the math check (renamed from part 2a's `p0_math`): its output is pinned. aarch64 differs only in the sign
    of 9 default NaNs (x86 negative, ARM positive, Rust unspecified), so it has its own pin.
  - **P2**, `rem_euclid` on 2·10⁶ seeded arguments: identical to its Python model.
  - **P8**, float hygiene: no FMA contraction, positional literals exact, negation's sign; exponent literals still
    refused.
- **Moved to their milestones:** P4 (M1b), P5 (M2c/M3), P7 (M1a), P11 (M1), P12's tick rows (M4).

**M0 part 2b, 2026-12-02** (`port-parity.md` §1.1, §3–§5):
- **`scripts/oracle/glam.py`:** glam 0.29.3's scalar path, every function cited by file and line, at either precision,
  with pluggable transcendentals; self-checks at both. glam's f64 `acos_approx` is the true `acos(clamp)`, so the f64
  tier's `slerp` is glam's own (D15, ADR 002 row 10, ADR 006 amended). The SSE2 orders join at M1b.
- **`scripts/oracle/layout.py`:** packed layouts from the struct declarations; the `_at` helpers (f32 in
  `src/layout_data.cyr`, f64 in `src/f64/layout_data.cyr`, which `gen_f64.py` leaves to it) and the layout test. Its
  self-test passes 74 of 74 compiler checks on probe 0's bone record, a mixed-width struct and their f64 twins.
- **`scripts/oracle/libm_model.py`:** Rust 1.2.0's x86_64 bits with glibc 2.44's functions; on the corpus glibc
  misrounds `cosf` 9 of 424, `sinf` 2, `logf` 2 (class F, measured).
- **`scripts/oracle/cr_verify.py`:** every primitive on about 10⁶ arguments (binary64) or 2·10⁵ (binary32), on ELF,
  aarch64 and PE: all correctly rounded and identical on every target. It found two things, both fixed here:
  - `atan2f`'s tie-break was wrong for exact tiny quotients at a binary32 subnormal midpoint (1,650 arguments, all
    with |x| ≥ 2, unreachable from sharira's own call sites);
  - allometry's `mass_f.powf(0.33)` is a binary32 `powf`, which the plan had listed as f64. `_shar_cr_powf` was added,
    with 765 golden rows and its sweep (197,165 arguments, 99 midpoints).
- **Corpus:** 18,111 rows, all ok on x86_64 ELF and `--bounds`; `mpfr_ref.py --check` agrees on all 9,933 class-C
  rows. CI adds the glam, layout and class F checks. `cyrius audit` is clean.

**M0 part 2a, 2026-12-02** (`port-parity.md` §0–§2):
- **Step 4, the math check:** `scripts/probes/p0_math.cyr` (renamed `p1_math.cyr` at part 3a, the plan's P1), jantu's probe 0 with mastishk's `powi` section, `as u16`
  for `as usize`, and sharira's `floor`, degree-constant and integer sections. 126 of jantu's 130 lines reproduce
  byte for byte. New: **`>>` is the logical shift and `>>>` the arithmetic one**, the reverse of Java's (now a
  `CLAUDE.md` rule; morphology's u64 hash needs `>>`). `f64_to` does not saturate for `as u16`. Rust 1.100.0's
  `to_radians` / `to_degrees` / `rem_euclid` were read from its core source as text.
- **Step 5, the reference tooling** (`scripts/oracle/`, Python and MPFR only):
  - `golden.py`: jantu's, the `g:` binary32 token;
  - `mpfr_ref.py`: exp, log, sin, cos, acos, atan2 and pow at 24 and 53 bits; acos and atan2 are new to the family;
  - `rustsrc.py`: each const at its own type's precision per tier (an `f64` island const stays binary64), names
    within a fn or impl, `Type::NAME` paths and `u32::MAX`; D9's literal check;
  - `gen.py` (`--write`, `--check`, `--digests`) and `digests.txt`. `tests/golden/` is ignored.
- **Step 6, data and code generation:**
  - `src/constants.cyr` (12 items: 9 f32 consts in both tiers, 2 f64 island consts, 1 integer) and
    `tests/parity_const.cyr`; none of the spec's 388 float literals double-rounds (D9; 406 since M1a part 2, ik.rs's included);
  - `scripts/vendor_crmath.py`: kimiya 2.0.1's `exp`, `ln`, `pow`, `sin`, `cos`, `sincos`, `acos` and `atan2` with
    their accurate-path internals (72 functions, 50 tables, 1 constant), as `src/crmath*.cyr`;
  - `src/crf32.cyr`: the six binary32 functions by narrowing, with the midpoint tie-break by each accurate path
    (`logf`, `acosf` and `atan2f`'s sides new, atan2's tiny-quotient case by Dekker's remainder), and the f64 tier's
    wrappers, which the f32 tier's f64 islands call too;
  - `src/mathx.cyr`: the Rust-semantics helpers at both precisions, `rem_euclid` on the exact `fmod`, `powi` in
    compiler-rt's order, core's degree constants, the saturating `as u16`, and the `_shar_widen` / `_shar_narrow`
    crossings;
  - `scripts/gen_f64.py`: jantu's transform, allowing f64 in the f32 tier for its islands; self-test and `--check`
    (no module yet).
- **Step 7, the parity harness:** `tests/parity.tcyr` on jantu's `parity_core.cyr` and `ulp.cyr`. `[lib]` holds the
  constants and the math layer; `dist/sharira.cyr` is 5,320 lines.
- **Corpus:** 17,346 rows (constants 21; math 17,325: A 6,077, B 2,080, C 9,168, both tiers), **all ok** on x86_64
  ELF and `--bounds`. `mpfr_ref.py --check` agrees on all 9,168 class-C rows. The stdlib's `f64_exp`, `f64_sin` and
  `f64_cos` are 1 ulp off on 4, 10 and 15 of their rows (shadow lines). `cyrius audit` is clean.
- **CI** now installs MPFR, checks and regenerates the corpus, re-verifies class C, checks the vendored primitives,
  the f64 transform and the bundle, and runs `cyrius test` and `test --bounds` after `deps --locked`.

**M0 part 1, 2026-12-02:**
- **Step 0:**
  - 1.2.0 is tagged and published on crates.io, as its newest version.
  - crates.io lists two reverse dependencies, **bhava** and **kiran**.
  - The benchmark record at that code is in `rust-old/bench-history.csv` (35 rows, 2026-12-02T00:29:30Z).
  - The zugot recipe (`marketplace/sharira.cyml`) still names 1.1.0. Moving it is the maintainer's (2.0.x lists the
    move to the Cyrius bundle).
- **Step 1:**
  - `cyrius port .` moved the crate into `rust-old/`: sources, tests, benches, the example, `Cargo.toml` and
    `Cargo.lock`, `Makefile`, `deny.toml`, `codecov.yml`, `rust-toolchain.toml`, `bench-history.csv`,
    `benchmarks.md` and `target/` (ignored). It wrote `rust-old/LINES_OF_SOURCE.txt` (7,561). It moves with a plain
    rename, so nothing was staged.
  - Moved by hand into `rust-old/`:
    - the Rust CI and release workflows (`rust-old/.github/workflows/`, restored from `HEAD`, since the scaffold
      overwrote them in place);
    - `scripts/bench-history.sh` and `scripts/version-bump.sh`;
    - `docs/architecture/overview.md` and `docs/guides/testing.md`.
  - `rust-old/Cargo.lock` stays ignored: nothing builds the crate.
- **Step 2:** the scaffold overwrote what cyrius issue `2026-11-08-cyrius-port-clobbers-project-docs-and-omits-bench`
  describes, plus `docs/adr/README.md` and `template.md`. The repairs:
  - restored from `HEAD`: the ADR index and template;
  - the roadmap rewritten: the port's milestones, the 1.2.0 backlog mapped to the port's releases, the 1.x
    milestones renumbered 2.3–2.7;
  - `CLAUDE.md` rewritten as this repo's process with the Cyrius rule translations, the f32 conventions, the
    generated f64 tier and the field-address rule. `CONTRIBUTING.md` rewritten for the Cyrius workflow;
  - the scaffold's Cyrius CI and release workflows kept (identical to jantu's). They gain `test --bounds`,
    `deps --locked`, `audit` and the reference checks with `scripts/gates.sh` at M0 part 3;
  - the scaffold stubs documented, so `cyrius audit` passes;
  - the getting-started guide rewritten, and a port notice added to the README;
  - `/tests/golden/` ignored (D2);
  - ADRs 002–006 written.
- **Step 3:** `cyrius.cyml` has:
  - `version = "${file:VERSION}"`, the repository, and `dce = true`;
  - `math` in `[deps]`;
  - rasayan 2.0.1 as an optional `[deps.rasayan]` behind `[features] bioenergetics` (not resolved without the
    feature; probe P12 checks it);
  - `bench` in `[test] stdlib`.

  `[lib]` is added when the first module lands (M1a); `[lib.bio]` at M4; `[lib.f64]`, `[lib.bio64]` and `[lib.dual]`
  at M8.
- **Checks:**
  - `cyrius deps` locks 26 stdlib files (the same set as jantu's). The scaffold's leftover `lib/args.cyr` and
    `lib/args_win.cyr` were dropped as the resolver advised. `cyrius deps --locked` agrees.
  - `cyrius build` produces 18,080 bytes after DCE.
  - `cyrius test` (2 of 2), `cyrius test --bounds` and `cyrius bench` run.
  - `cyrius vet` is clean.
  - `cyrius audit` exits 0: fmt, lint, docs, tests and bench.

## Toolchain

- **Cyrius pin**: `6.7.24` (in `cyrius.cyml [package].cyrius`)
- **Reference tooling**: Python 3 (stdlib) plus MPFR (`libmpfr.so.6`) through ctypes, from M0 part 2. No Rust.

## Source

- **Rust spec:** 7,561 lines at `rust-old/`, of which 2,617 are library code; frozen and read as text.
- **Cyrius port:** `[lib]` lists 40 files, and `[lib.bio]` the same plus three (bioenergetics, its data and its address
  helpers): the shared math layer (`src/constants.cyr`, `crf32.cyr`, `mathx.cyr`), the foundation (`error`, `logging`,
  `json`, `debug`, `owned`), the vector layer (`vecmath`), and the ported
  modules with their shared and generated files: skeleton, joint, pose, preset, allometry, morphology, kinematics,
  muscle, fatigue, body, ik, gait, biomechanics, bridge, soorat, and the layout helpers. `src/f64/` holds the f64 tier's
  16 generated modules (bioenergetics among them) and its layout helpers. `[lib.f64]` and `[lib.bio64]` are `[lib]`'s
  and `[lib.bio]`'s lists with those twins, and `[lib.dual]` takes both tiers (56 files), all three written by
  `scripts/gen_f64.py`; `dist/` holds the five bundles.
- **Examples:** `docs/examples/basic.cyr` (rust-old's `basic.rs`, on `[lib]`) and `docs/examples/dual.cyr` (its leg
  in both tiers, on `[lib.dual]`), each with its `.expected` from gen.py.

## Tests

`cyrius test` runs 42 suites: 25 in `tests/` (the parity harness among them, and `crf32`, a shared suite with no
twin) and 17 transformed twins in `tests/f64/`, warning-free but for the static-data advisory, which only the five on
rasayan's bundle may print, and only the parity harness does. The parity harness
replays 322,038 golden rows on x86_64 ELF, `--bounds`, PE and aarch64; the fuzz harness runs 50,000 inputs, each also
read as every soorat structure. The Rust test ledger (`docs/development/rust-test-ledger.md`, generated) stands at 244
of 244 (242 unit and integration, 2 doc): every test of 1.2.0 is ported.

## Dependencies

- **stdlib** (`[deps]`): string, fmt, float_text, alloc, str, syscalls, io, math, ganita, sort, result, sakshi, log,
  bayan, freelist, atomic.
- **optional**: rasayan 2.1.0 (`[deps.rasayan]`, `bioenergetics`), which `[lib.bio]` calls and its consumer declares.
- **test stdlib**: assert, bench, overflow.

## Consumers

- **bhava 3.x**, its Cyrius port (3.0.0, 2026-12-11), is the first Cyrius consumer. bhava 3.1.3 pins sharira 2.1.2
  under two optional features, `physiology` (`dist/sharira.cyr`) and `physiology64` (`dist/sharira-f64.cyr`). Its bridge
  calls `shar_body_mass_to_bmr` / `shar64_body_mass_to_bmr` (its `metabolic_load`: Kleiber's 3.5, pinned in
  `tests/bridge.tcyr`) and the 10 `SHAR_GAIT_TYPE_*` members.
- **bhava 2.x on crates.io** (Rust; secureyeoman stays on it) keeps crates.io sharira 1.x behind the same feature, and
  **kiran** uses crates.io 1.x. 1.2.x gets a deprecation notice and is never yanked.
- **impetus 2.0.0** (Cyrius) deferred its sharira bridge until a Cyrius consumer exists; one now does.

## Next

The roadmap's 2.2.x list, then 2.3:
- detaching the tooling from `rust-old/`, before the maintainer deletes it;
- the ADR on how new models are specified, before 2.3;
- a benchmark regression gate, and the record taken again on a quiet machine;
- filing the static-data advisory's draft in cyrius (the maintainer's).
