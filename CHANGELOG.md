# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/), and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [2.2.0] - 2026-12-24

The move from cyrius 6.7.18 to 6.7.24. The releases between them shipped most of what sharira had asked for, so the
vendored math, the vendored float printer, the JSON pre-pass and the other stand-ins are gone, and sharira calls the
stdlib instead. The bone strength bridge is repaired. No public name was added, renamed or removed.
- **What a consumer needs:** cyrius 6.7.23 or later, and the stdlib leaves each bundle's `.deps` file lists. New among
  them: `ganita`, `math`, `float_text` and `sort`; `vec` is no longer one. `[lib.bio]` and `[lib.bio64]` need rasayan
  2.1.0, from 2.0.1.
- **What a caller sees change:**
  - `shar_bone_density_to_yield_strength` and its f64 twin give about half of what they gave (Fixed).
  - In a member the type does not have, which serde_json skips, two things that were refused are read, as serde_json
    reads them: a repeated key, and nesting of 129 to 512 levels.
  - A string or a key that is not UTF-8 in such a member is refused with `SHAR_ERR_DESERIALIZE`. It was read past. A
    member the type has reads as before.
  - A document over 512 MiB is no longer refused for its length; one over 2 GiB still is. Reading a document whose
    tree fits 4 KiB takes no allocation.
- **No P(-1) pass was done for this release**, the hardening pass the roadmap asks of each. The last was 2.1.1's.
- **The public `f32` results stay bits in an `i64`**, and the f64 tier stays generated. cyrius takes `f32` returns,
  constants and type arguments now, but using them there would change what callers wrote; the roadmap has them for 3.0.

### Added
- Tests: `tests/crf32.tcyr` checks every wrapper of both tiers on arguments whose answers come from MPFR;
  `tests/json.tcyr` covers what bayan now judges, the depth limit, an array past the stdlib's bound, the arena and its
  allocator; `tests/bridge.tcyr` the bone strength at 500 and 1800 kg/m³ and below 0; `tests/allometry.tcyr` the bounds
  on the number of decimals. The 41 suites that count make 4,038 assertions, from 3,901.
- 128 rows of the JSON reader in the golden corpus: 322,038 rows, from 321,910.
- `scripts/probes/p9_f32v4.bcyr`: the 4×4 product on typed `f32v4` locals, a fifth form.

### Changed
- **Correct rounding comes from the stdlib** (ADR 003): `exp`, `ln`, `sin`, `cos`, `acos`, `atan2` and `pow` are
  ganita's at both precisions, under the names `src/crf32.cyr` keeps. No golden row moved for it, and of 11.9 million
  arguments checked against MPFR on x86_64, aarch64 and Windows none is misrounded.
- **Text comes from the stdlib** (ADR 004): floats print through `lib/float_text.cyr`, and an `f32` is read from its
  decimal text by `f32_parse_n`, rounded once.
- **bayan judges the document** (ADR 004). Its tree is built in an arena on the caller's stack and, for a larger one, in
  a freelist block.
- `src/vecmath.cyr`, `muscle`, `fatigue`, `gait` and `biomechanics` write a formula as one expression where its parts
  are used once (Performance); CLAUDE.md has the rule.
- The exact remainder, `total_cmp`, the saturating casts, the hull's stable sort and the field offsets are the stdlib's
  and the compiler's.
- `scripts/gen_f64.py` renames `f32_from_u64` for the f64 tier, and refuses a direct call into ganita or of another
  stdlib `f32_*` function in an f32-tier file. Its `--build` no longer lets rasayan's list print the compiler's
  static-data advisory: that list is far below it.
- `scripts/oracle/class_f.py`, which compares the f32 tier with Rust 1.2.0's bits (ADR 005), models three more things of
  1.2.0's: its bone strength, the unknown members its JSON reader skips unread, and how serde_json rounds a number.
  196,921 of 202,559 rows are 1.2.0's bits (97.22 %). 66 of the others are documents 1.2.0 reads and sharira refuses.
  The 98.45 % that 2.0.0's report gave had left out serde_json's rounding: counted, it was 97.28 %.
- The installer in the CI and release workflows is downloaded, then run. Piped into `sh`, a failed download ran nothing
  and passed the step.
- `LICENSE` is the notice of the GNU General Public License, version 3 of the License only. It was one line naming
  `GPL-3.0-only`; the license is the same.
- The roadmap's model releases, planned as 2.2 to 2.9, are 2.3 to 2.10.

### Removed
- `src/crmath.cyr`, `src/crmath_data.cyr` and `src/fmtf.cyr`, with `scripts/vendor_crmath.py` and
  `scripts/vendor_fmtf.py`, which kept them equal to kimiya's and selah's. `dist/sharira.cyr` is 14,019 lines, from
  19,066, and `dist/sharira-dual.cyr` 24,300, from 29,836.
- From the files that stay: the narrowing with its midpoint tie-break, the transcribed remainder, the JSON pre-pass, the
  exponent rewrite, the comparison of decimals at a midpoint, the index of a document's numbers, the document-size guard
  and the exact fixed-precision printer.

### Fixed
- **The bone strength bridge** (ADR 002 row 24). `shar_bone_density_to_yield_strength` gave 137 ρ^1.88 MPa, credited to
  Keller (1994). It is one half of a fit for the *ash* density of light bone, about 0.6 of the apparent density the
  function is given, so a bone came out 1.9 (at 1800 kg/m³) to 2.3 times (at 300 kg/m³) as strong as the source of the
  modulus beside it says: the unsafe side. It is Carter and Hayes' 68 ρ² MPa now, as that modulus is theirs: 220.3 MPa
  at 1800 kg/m³ from 413.6, 17.0 at 500 from 37.2, 6.1 at 300 from 14.2. The function keeps its name and its answers for
  a density of 0 or less and for a NaN. This departs from Rust 1.2.0.
- Two suites used a call's float result without giving it a type, so the operator worked on its bits as an integer. In
  `tests/ik.tcyr` the angle that two joint-limit checks allow came out near 10³⁶, and neither could fail; in
  `tests/gait.tcyr` one comparison of the gallop's order was of bits. Both read typed floats now, and pass.

### Issues
- Two are closed and in `docs/development/issues/archived/`: the bone strength, and the draft on the freelist's
  missing failure hook, which cyrius 6.7.21 has. Every request filed upstream has been answered (port plan §10).
  The draft on the compiler's static-data advisory stays open: 6.7.24 still counts initialized tables.
- `cyrius test --win` can still lose the end of one suite's output while the suite passes: on 6.7.24 it did in one full
  run of six, on a busy host. `scripts/gates.sh` keeps its one rerun for it.

### Performance
- 2.1.2 built by cyrius 6.7.18 against 2.2.0 built by 6.7.24, run in turn on a busy host, the minimum of 12 rounds
  (`docs/benchmarks-rust-v-cyrius.md`): over 124 benches 2.2.0 takes 0.60 of the time (geometric mean), and none is
  slower. Much of that is the compiler's.
- FK over 100 bones 46.7 → 24.6 µs, two-bone IK 9.6 → 5.5 µs, `apply_morphology` over 20 bones 22.9 → 6.8 µs, a support
  polygon of 4 points 1,166 → 523 ns, a fatigue update 256 → 125 ns.
- **Formulas as expressions**: since cyrius 6.7.23 floats stay in registers within an expression, so 423 locals that
  were used once went into the expressions that used them, with the grouping and every bit unchanged. Alone, on the same
  compiler: `Mat4 * Mat4` 210 → 134 ns, FK over 100 bones 34.8 → 24.4 µs, a fatigue update 177 → 126 ns.
- **Static data grows**: a program on `dist/sharira.cyr` that calls `shar_body_mass_to_bmr` holds 37,256 bytes on x86_64
  ELF, from 22,376. ganita's tables are initialized variables where the vendored copy was string literals; every library
  in the program that calls ganita shares them.

## [2.1.2] - 2026-12-08

A patch for bhava, whose Cyrius port takes sharira under its `physiology` feature and re-pins this release. sharira's
read-only tables become `const` string literals, which the compiler's static-data count leaves out: kimiya 2.0.2's
tables, re-vendored, and the Debug escape table in the same form. Kleiber's 3.5, which bhava's `metabolic_load`
returns, is pinned by a test, and the docs name bhava as a Cyrius consumer. No public name, type, signature, JSON or
Debug text changes. Every non-NaN result is 2.1.1's, bit for bit, except two signaling-NaN cases of `pow` (Fixed):
an A/B of 2.1.1's and 2.1.2's primitives, about 5 million calls a target on x86_64 ELF, aarch64 and PE, agrees on
every result once NaNs are read as one and those two cases are set aside, and the corpus is unchanged (321,910 rows).

### Changed
- **kimiya 2.0.2, re-vendored** (`scripts/vendor_crmath.py`, ledger L1; kimiya's CHANGELOG 2.0.2, "Migration
  (vendors)", and its `docs/architecture/001-vendored-mathx.md`). kimiya's eight tables that sharira's primitives
  read (`_SHAR_KM_CR_EXP_T`, `_EXP_ACC`, `_LN_T`, `_LN_ACC`, `_SC_T`, `_TWOPI`, `_ATAN_T`, `_ATAN_ACC`: 53,152 B) are
  `const NAME = "\xHH…";   #skip-lint` lines now, the same little-endian words, read as `load64(NAME + 8·i)`; the 42
  scalars stay `var`s. The script gathers kimiya's `const` items as well as its `var` items, and copies each line
  byte for byte, renaming only the name: the compiler stores identical literals once, so sharira's tables and every
  other vendor's renamed copy in one program share one stored copy. sharira's own code reads no kimiya table, so no
  `&` read needed changing (Migration step 2), and it has no signaling-NaN wrapper to retire (step 3).
- **The Debug escape table is a `const` string literal** (`src/str_debug_data.cyr`, `scripts/vendor_str_debug.py`).
  `_SHAR_STR_DEBUG_ESC`, rustc's `<str as Debug>` escape set vendored from pravash 2.0.1 (910 ranges, 1,820 words,
  14,560 B), is written in kimiya 2.0.2's form: one line, the same words little-endian, every byte `\xHH` in upper-case
  hex, as kimiya's `mathx_tables.py` writes them. `_shar_debug_escapes` reads `load64(_SHAR_STR_DEBUG_ESC + 16 * mid)`.
  mastishk's copy (`_MSK_STR_DEBUG_ESC`, the same ranges from the same tag) is written by the same rule, and the two
  literals are byte-identical, so a program that links both stores the table once.
- **Static data** (both changes). A program that includes only `dist/sharira.cyr` (with its stdlib leaves) and calls
  `shar_body_mass_to_bmr` holds 22,376 B of static data on x86_64 ELF, against 90,120 B at 2.1.1 (aarch64: 22,152 B,
  was 89,864). The tables now sit in `.rodata`, which the compiler's `large static data` advisory (past 131,072 B)
  does not count. bhava's core plus sharira, 137,480 B at 2.1.1 (6,408 B over the line), falls by the 67,712 B of
  tables to about 69,800 B. In sharira's own gates the bio suites, both layout tests and `[lib.bio]`'s benches no
  longer print the advisory; the parity harness (both tiers, rasayan 2.0.1's `var` tables and its own data) still
  does, at 176,568 B on ELF, from 244,328 (`port-parity.md` §52).
- **Docs: bhava is a Cyrius consumer.** bhava's Cyrius port pins sharira (2.1.1, then this release) under its
  `physiology` feature and calls `bridge::body_mass_to_bmr` and the 10 `GaitType` members. CLAUDE.md, `state.md`, the
  roadmap, the README and the port plan said no Cyrius consumer existed, or that bhava used the Rust crate; they now
  say so, and that impetus's condition for its deferred bridge (a Cyrius consumer) is met. The README says how bhava
  uses sharira (its bridge reads the body into mood and metabolic load), not that it shapes gait.
- **D14's framing** (port plan, ADR 001): bhava 2.x on crates.io keeps sharira 1.x for its Rust consumers
  (secureyeoman stays on bhava 2.x), and bhava's Cyrius port uses 2.x. crates.io 1.2.x gets a deprecation notice and is
  never yanked: bhava 2.x's `physiology` feature resolves `sharira = "1"` (roadmap, Packaging).
- **Roadmap 2.2, allometry:** Kleiber's 3.5 stays in `bridge::body_mass_to_bmr` (both tiers) and in
  `AllometricParams::mammalian`. A corrected coefficient (`research-2.1.md`: 3.39 W) is opt-in, a new function or
  preset; if an ADR ever makes it the bridge's default, the CHANGELOG says so, so bhava can keep its pin.
- **The reference model reads the literal** (`scripts/oracle/rustsrc.py`): the Python model of `<str as Debug>`
  decodes `_SHAR_STR_DEBUG_ESC`'s bytes, eight to a little-endian word, where it parsed the array's hex words.
- **The upstream ledger** (port plan §10): six requests the upstream resolved since 2.1.1 and moved to `archived/` are
  named by those paths, as are the `UPSTREAM(L1)` and `UPSTREAM(L13)` notes that cite them, so `upstream_ledger.py
  --check` finds them again: L1's (ganita 1.3.0's opt-in correctly rounded tier) and five bayan requests of L13 and
  L15 (bayan 1.11.2). The rows stay open: the pinned cyrius 6.7.18 bundles bayan 1.11.1, and taking either fix waits
  for the toolchain update.
- **CLAUDE.md:** a vendored table is a `const` string literal in kimiya's form, never a `var` array; the advisory rule
  is explained by rasayan's tables, which still count.
- **Version:** `VERSION` is 2.1.2, and so are the five bundles. The install snippets in the README and the guides take
  tag 2.1.2.

### Fixed
- **A signaling NaN given to a binary64 primitive gives a quiet NaN** (crmath, from kimiya 2.0.2's fix). Each NaN
  branch returned the argument itself, so a signaling NaN came back signaling; now it is `x + x` (or `x + y`), as
  IEEE 754-2019 §6.2 and glibc, which 1.2.0's `f64::powf` and its kin call on Linux, give. `pow(sNaN, ±0)` and
  `pow(+1, sNaN)` are a quiet NaN, not 1. In sharira this reaches the f64 tier's `_shar64_cr_*` and the f64 islands
  in both tiers. The only result that was not already a NaN: an `AllometricParams` predictor (an f64 island) with a
  signaling-NaN exponent, at exactly 1 kg, gives NaN where it gave the coefficient. The f32 tier's `_shar_cr_*f`
  never see a signaling NaN, since `f32_to` quiets it when widening. No golden row has a signaling NaN where it
  matters (the corpus's `pow` NaN rows hold quiet NaNs), and class A and C rows match any NaN.

### Added
- **Kleiber's 3.5, pinned** (`tests/bridge.tcyr`, both tiers). bhava's `metabolic_load` returns
  `body_mass_to_bmr`'s value, and bhava's golden rows and doc example (70 kg: about 84.7 W) depend on it. The suite
  checks 70 kg → 84.70159223727555 W (`0x40552CE6E3208E76`) and 1 kg → 3.5, bit for bit. tests/golden/bridge.tsv holds
  the same bits but follows the model, so a coefficient changed in both would move with it; this test would fail.
  Checked by mutation: with the bridge's coefficient at 3.39, all three of the suite's Kleiber assertions fail.
- **A signaling-NaN exponent** (`tests/allometry.tcyr`, both tiers): at 1 kg a quiet NaN exponent gives the
  coefficient and a signaling one NaN (Fixed, above). Against 2.1.1's primitives the second assertion fails.

## [2.1.1] - 2026-12-06

The P(-1) audit of 2.1.0 (`CLAUDE.md`'s process, in six parts): an internal review and its repairs, the tooling and
CI's, research on the models against their literature, bit-identical speedups and tests of every out-of-memory path.
No public name, type, signature or JSON text changes. Every computed value is 2.1.0's, except where Fixed says
otherwise: records edited in place to BoneIds out of range, a body given its own pose, and a crafted JSON document
read in quadratic time. The research's findings that would change a model's results are scheduled for 2.2–2.4 in the
roadmap.

### Added
- **The allocation hook and the out-of-memory sweeps** (P(-1) part 4b; `port-parity.md` §50).
  - Every freelist block in `src/` now passes through `_shar_alloc` / `_shar_free` (`src/owned.cyr`). A suite can
    fail allocation k, once or from k on (an exhausted freelist), and count the blocks held.
  - `tests/oom_sweep.cyr` runs each case with every allocation failing in turn, in both passes. Each failed run must
    return out of memory, give back its scratch, and keep what its doc promises: out untouched, nothing kept, or the
    target unchanged. It covers 96 cases over 92 public functions in 16 suites, in both tiers: every constructor,
    clone, push, preset, builder and reader that allocates, and both IK solvers.
  - Every promise held but one, a doc the sweep corrected (Fixed, below). The scratch pool's retry at the size asked
    recovers from a failure that happens once, as designed.
  - The gates refuse a direct `fl_alloc` or `fl_free` in `src/`.
  - The stdlib's `fail_after_n_allocs` cannot reach freelist blocks: UPSTREAM(L18), drafted for cyrius.
  - Cost while no suite has it on: a call, a load and a branch per allocation and free. `gait_blend` +1.1 % (4 ns),
    the others +0.1–0.5 %, and `soorat_muscle_overlay_19` +4.0 %, of which +3.0 % remains with the hook reduced to a
    plain call (code layout).
- **Benches** (P(-1) part 4a), in both tiers:
  - `muscle_force_at_stretched`: the bench muscle past rest length, where the passive curve runs;
  - `fk_chain_100_posed`: every joint set, so FK reads every pose slot;
  - `soorat_skeleton_viz_100`: the visualization at 100 bones, where its scan per bone showed.

### Changed
- **Version** (P(-1) part 4c): `VERSION` is 2.1.1, and so are the five bundles. The install snippets in the README
  and the guides take tag 2.1.1.
- **Benchmarks** (P(-1) part 4c): the whole suite was taken again on the released code (143 benches, both tiers, three
  passes on one core, at the 2.0.0 record's clock), and every table in `docs/benchmarks-rust-v-cyrius.md` holds it.
  The f32 tier takes a median 9.8× Rust's time across the 35 twins (10.4× at 2.0.0). The record lists what moved:
  - the speedups below;
  - the skeleton's `chain_to_root` and `children` 6 % slower, the cost left of the BoneId repair;
  - the muscle overlay 5 % slower, from code layout;
  - three new benches (Added).
- **Roadmap** (P(-1) part 1): reorganized after the port. The port's milestones and closed backlog items move to
  Completed. 2.1.x lists the post-port work with no API change, among it detaching the reference tooling from
  `rust-old/`, which it still reads, before the maintainer deletes it. 2.2 holds 1.2.0's model backlog in two parts,
  and 2.3–2.7 the 1.x milestones as capabilities. The upstream conversions (L1–L17) are a table under Unscheduled.
- **Benchmarks** (P(-1) part 1): the 2.1.0 baseline, all 137 benches three times, recorded against the 2.0.0 record.
  Every bench sits 3–9 % above the record, its control too, so the record stands.
- **Research** (P(-1) part 3): `docs/development/research-2.1.md` checks the models against their literature, with
  the load-bearing claims verified against the papers' text, OpenSim's source or the code:
  - **muscle:** the passive shape factor 4 is De Groote 2016's, not Thelen's 5; the tendon pairs De Groote's
    stiffness with Zajac's strain; Thelen's activation-scaled velocity is missing;
  - **fatigue:** the default rates are in no paper found, and give an 18 % MVC sustainable load against the fitted
    6–9 % (Frey-Law 2012);
  - **gait:** the phase spins during controller blends, stance feet skate unless β = ½, and the controller's speed
    never reaches the cycle;
  - **joints:** Euler limits, where the literature and physics engines use swing-twist, and the shoulder's y limit
    cannot bind;
  - **allometry:** inconsistent stride constants.

  Nothing computed changes. The doc comments these findings disprove are corrected, in `muscle`, `fatigue`,
  `allometry`, `biomechanics` and `bridge`.
- **Roadmap** (P(-1) part 3): reshaped by the research. 2.2 is joints, IK, mass and muscle (swing-twist limits,
  FABRIK's repairs, de Leva segments, the muscle's constants against their sources); 2.3 is locomotion and balance (a
  phase accumulator, skate-free placements, the capture point); 2.4 is fatigue and energetics (per-joint presets,
  3CC-r, muscle energetics). The 1.x milestones move to 2.5–2.9.

### Fixed
- **BoneIds edited in place** (P(-1) part 2a; ADR 002 row 8). A bone record's `id` and `parent`, a joint's bones and
  a muscle's bones are public fields, and a record edited in place can hold any value. Every reader now takes them
  as `shar_skeleton_validate` always did: an id saturated into 0 … 65535, a negative parent None. Before:
  - forward kinematics indexed by the raw values, so an id of −3 wrote below its index, and a parent of −10¹¹ or an
    id of i64's maximum crashed it;
  - IK's chain and the morphology read a parent of −2 or −3 as a real one;
  - the JSON and Debug writers wrote ids their readers refuse.

  A query id outside the range still names nothing, as before, now written down in ADR 002 row 8. One family of golden
  rows changes: `soorat::add_joints` drew joints whose child is −1, and its reference model read that raw ("no
  transform", the origin). The model now reads it as the port does, as bone 0, and 87 rows change (41 in the f32 tier,
  46 in the f64); `scripts/oracle/digests.txt` carries the new digest. Class F (2)'s record moves by four rows (ADR
  005).
- **json** (P(-1) part 2a): an f32-tier document full of numbers on a binary32 midpoint read in quadratic time. Such a
  document is crafted, for example with odd integers past 2²⁴; 1.x never writes one. 8,000 such quaternions took 44 s
  and now take 0.04 s, through a number index each document builds once. Every value is unchanged.
- **body** (P(-1) part 2a): `shar_body_set_pose` given the body's own pose emptied it. It now keeps the pose and
  invalidates the cached values, as Rust's `set_pose(mem::take(…))` does.
- **kinematics** (P(-1) part 2a): FK reads its root position and rotation before its output can grow, so they may
  lie in the transforms themselves.
- **logging** (P(-1) part 2a): `shar_log_try_init` claims its once-only flag by compare-and-swap, so of two threads
  installing at once exactly one succeeds, as Rust's `set_global_default` does.
- **owned** (P(-1) part 2b):
  - a name longer than a chunk (1,016 bytes) became the arena's open chunk, stranding the free tail of the one before;
    it now gets a chunk of its own behind the open one;
  - a scratch slot that can't grow to twice its size now tries the size asked before reporting out of memory.
- **Guides** (P(-1) part 2b):
  - **getting-started, the IK snippet:** it used and dropped a chain without checking that it had been found. In the
    guide's own flow the chain could not exist, so the drop freed whatever the stack held. It now runs on a
    three-bone leg, its solves guarded on `found`, with the drops the guide's rules ask for. The whole guide, run as
    one program, builds warning-free and runs clean under poison;
  - **getting-started:** it now says allometry's mass is an f64; `f32_from(70.0)` there reads garbage silently;
  - **migration guide:** the f64 islands' literals, and `validate`'s two error names;
  - **architecture overview:** the `<module>_shared` files are hand-written.
- **gen_f64.py** (P(-1) part 2b). It now refuses what it cannot carry into the f64 tier:
  - an `f32_from` of anything but a decimal literal;
  - a `_shar_cr_<fn>f` that is not a direct call;
  - a kept name that is f32-only (`_shar_fmt_f32_debug`, glam's `_SHAR_ACOS_APPROX_*`).

  Each of these had passed `--check`, `--build` and `--self-test`, leaving f32 code in the f64 tier. A `#` inside a
  string no longer ends the transformed code. A `[lib]` or `[lib.bio]` list that parses empty, or short of its last
  file, is refused: a comment in the manifest could cut it short, and the truncated f64 lists then passed. `--build`
  allows the large-static-data advisory only where rasayan's bundle is in, as the gates do. The self-test covers each
  case.
- **Gates** (P(-1) part 2b):
  - the build and vet steps checked `src/main.cyr`, a stub that included nothing. It now takes `[lib]`'s list, which
    `gen_f64.py` writes and `--check` keeps current, and smoke-runs the library, so the library is built warning-free
    and vetted;
  - the six cross-checks against sibling repos fail on "unverified" instead of passing;
  - every suite and bench on disk must run;
  - the per-file loops cover the f64 benches (fmt, lint) and the suites (docs).
- **CI and the release** (P(-1) part 2b):
  - CI builds the library warning-free, then smoke-runs and vets it;
  - CI requires the suites warning-free, every one of them run;
  - CI runs `cyrius audit`, the fuzz, class F (2)'s record, surface parity and the Rust-test ledger;
  - the release resolves its dependencies `--locked`, and a tag with no CHANGELOG section fails.
- **kinematics, body** (P(-1) part 4b): the docs of `shar_forward_kinematics` and `shar_body_update` said the
  transforms stay unchanged when they cannot grow. When the index cannot grow, the matrices keep the room they grew.
  The contents are unchanged, as the sweep confirms, and the docs now say so; the room is freed at the drop and reused
  by the next call.
- **Docs** (P(-1) part 2a). Doc comments that misstated their code:
  - FABRIK saturates its `max_iterations`;
  - the support polygon's count bound is 2n − 1, and ±∞ contacts are dropped for the reason now given (ADR 002 row
    11 amended);
  - `Gait::blend` at t = 0 and 1, `limb_phase` and the cycle position;
  - the pose's `get_joint` and `clear_joint`;
  - the JSON reader's refusal of repeated keys.

### Performance
Bit-identical speedups (P(-1) parts 4a and 4c; `port-parity.md` §49 and §51). Every result keeps its bits: the
parity corpus is unchanged at 321,910 rows. Each change is an A/B of both forms in one run, alternating, on one core; the figures are
minima in ns per call, f32 tier, with the f64 tier where it was measured.
- **skeleton** (P(-1) part 4c): `get_bone`, `children`, `chain_to_root` and `bone_direction` read a BoneId with the
  saturation written out, where part 2a's repair (Fixed, above) had added a call per bone. Same results; an A/B
  against the repair:
  - `skeleton_children_100` 700 → 455 (−35 %);
  - `skeleton_bone_direction_100` 775 → 537 (−31 %);
  - `skeleton_chain_to_root_100` 1,951 → 1,505 (−23 %);
  - `skeleton_get_bone_100` 14 → 12 (−14 %);
  - `apply_morphology_20`, the same change, 9,817 → 9,714 (−1.0 %).
- **crf32:** the binary32 primitives' midpoint test reads the binary64's bits instead of rounding and averaging.
  `tests/crf32.tcyr`, a new suite, holds it to the old test over special values, every constructed midpoint and its
  neighbours, and 400,000 seeded patterns. `fatigue_time_to_exhaustion` 120 → 108 (−10 %); the f64 tier has no
  midpoint test.
- **muscle:** the passive curve's e⁴ − 1 is a generated constant, the value the expression rounded to; `cos` is skipped
  at zero pennation, where it is exactly 1. With the midpoint test:
  - `muscle_current_force` 124 → 92 (−26 %);
  - `muscle_force_at_with_velocity` 123 → 92 (−25 %);
  - a muscle past rest length (new bench `muscle_force_at_stretched`) 264 → 153 (−42 %);
  - f64: −5.5 %, −8.0 % and −27.5 %.
- **pose:** a slot's rotation is copied by words, not by the stdlib's byte-at-a-time `memcpy`. FK with every joint set
  (new bench `fk_chain_100_posed`) 22,393 → 20,609 (−8 %); f64 −14.7 %.
- **biomechanics:** `center_of_mass` sums in locals, with Vec3's operations in Vec3's order. `center_of_mass_100`
  1,860 → 1,082 (−42 %); f64 −41.6 %.
- **gait:** `foot_placements` computes the shared cycle position once, not once per limb, and reuses the swing
  fraction. `foot_placements_4_limbs` 575 → 504 (−12 %); f64 −10.5 %.
- **soorat:** the skeleton visualization builds every bone's child sum in one pass, where 1.2.0's shape scans every
  bone per bone. A new test compares every segment's bits with the per-bone scan on records edited in place.
  - `soorat_skeleton_viz_20` 8,110 → 5,812 (−28 %);
  - at 100 bones (new bench) 105,361 → 38,373 (−64 %);
  - f64: −26 % and −62 %.
- **Measured and not taken:**
  - `to_euler` computing only the matrix entries it reads (+0.6 %);
  - the joint clamp's ∞ computed only for a NaN bound (noise);
  - the muscle overlay's two saturations written out (+0.6 %).
- **Unchanged code that moved:** `gait_controller_update` reads 7 against 6 ns in the f32 tier (the f64 tier is
  level). Its code is untouched and follows `foot_placements` in the file.

## [2.1.0] - 2026-12-05

The f64 tier: every function of 2.0.0 in binary64 (`shar64_*`), generated from the f32 source, which completes the
port of the Rust crate 1.2.0. Nothing 2.0.0 had changes. [`docs/guides/precision.md`](docs/guides/precision.md) says
which tier to take.

### Changed
- **Version** (M8 part 3): `VERSION` is 2.1.0, and so are the five bundles.
- **Documentation** (M8 part 3): the README (the f64 tier, all five bundles), `docs/guides/getting-started.md` (the
  f64 tier's names and bundles), `docs/guides/migration-2.0.md` (the f64 tier beside 1.x's types),
  `docs/architecture/overview.md` (the bundles, both class F reports and P6), `SECURITY.md` (2.1.x supported, the five
  bundles in scope), `CONTRIBUTING.md` and the roadmap, for the port complete.
- **Benchmarks**: not taken again. `src/` and the suites are unchanged since 2.0.0, whose record measured both tiers
  (`docs/benchmarks-rust-v-cyrius.md`); every gate run still builds and runs every bench of both.

### Added
- **The f64 tier** (M1–M8; ADR 005): every f32-tier function, type and float constant in binary64 (`shar64_*`,
  `Shar64*`, `SHAR64_*`), written by `scripts/gen_f64.py` from the hand-written f32 tier. It has the same formulas in
  the same order, every operation and transcendental correctly rounded at binary64, and `slerp` on the correctly
  rounded `acos` (ADR 006). It has its own rows in the golden corpus, at 0 ulp on x86_64 ELF, PE and aarch64; all 244
  of 1.2.0's tests through the transformed suites; and serde_json's f64 text and Rust's f64 Debug. Enum members, error
  codes, integer constants, logging and the IK scratch pool are the f32 tier's.
- **Bundles** (M8 part 1; D1, D5): `[lib.f64]` (`dist/sharira-f64.cyr`: the f64 tier, every f32-tier module's
  generated `shar64_*` twin with the shared files), `[lib.bio64]` (`dist/sharira-bio64.cyr`, the same on rasayan
  2.0.1) and `[lib.dual]` (`dist/sharira-dual.cyr`: both tiers in one program, the shared files once).
  `scripts/gen_f64.py` writes their lists into `cyrius.cyml` from `[lib]` and `[lib.bio]`, `--check` keeps them
  current, and `--build` compiles all three warning-free. With `dce = true` a program on `[lib.dual]` that calls one
  tier carries none of the other's code.
- **Example** (M8 part 1): `docs/examples/dual.cyr`, basic.rs's leg computed in both tiers from `[lib.dual]`, each
  value as Rust's `{:?}` writes it. It prints `docs/examples/dual.expected` (gen.py's models at both precisions) on
  x86_64 ELF, aarch64 and PE, and `scripts/example.sh` checks both examples.
- **Surface parity** (M8 part 1): `scripts/surface_parity.py` also checks that every Rust public item reaches
  `[lib.f64]`: 269 through their generated twins, and 77 (the enums, error codes, logging, body plans) as names both
  tiers share, with no f32 in their definitions.
- **Class F (2)** (M8 part 2a; ADR 005): `scripts/oracle/class_f2.py` replays the f32 tier's 112,466 rows of the
  corpus (every function with an f64 twin; JSON, Debug, constants, errors and logging left out) through the f64 tier
  on the same inputs, widened exactly. `scripts/oracle/class_f2.expected` records the comparison, and every gate run
  reproduces it. 78.1 % of the rows have every f32 output equal to the f64 output rounded to binary32. All 1,033
  discrete flips are at an edge: 573 at f32's range, 378 at a gait phase boundary, 74 at IK's reach test, and 8 at a
  threshold literal or a transition's last frame. ADR 005 holds the report.
- **Parity harness** (M8 part 2a): a dump mode (`SHARIRA_PARITY_DUMP`) prints each row's outputs in the golden token
  format, which class F (2) reads. A gate run never sets it.
- **Probe P6 on the library** (M8 part 2b; ADR 005): `scripts/probes/p6_drift.cyr` runs P6's cases (fatigue,
  activation, the gait clock, FK chains, repeated `slerp`) on sharira's own functions, both tiers in one program on
  `[lib.dual]`, and adds FABRIK's convergence. Each case prints its end values and a digest of every step's state in
  both tiers, and `p6_drift.py --lib` prints the same 38 lines from its models. `scripts/probes/run.sh` checks them on
  x86_64 ELF, aarch64 and PE in every gate run, so ADR 005's table is the library's. FABRIK in the f32 tier runs the
  same rounds as the f64 tier at 10⁻³ and 10⁻⁴, and converges on 47 of 72 targets at 10⁻⁸ where the f64 tier converges
  on 60. An f32-tier consumer that wraps a binary64 clock to the cycle keeps the gait phase within 7.4·10⁻⁸ cycles at
  any simulated time.
- **Guide** (M8 part 2b): `docs/guides/precision.md`, on choosing a tier. It covers what binary32 costs and where, by
  P6's and class F (2)'s measurements; when to take the f64 tier; keeping a long clock on the f32 tier; both tiers in
  one program; and what the f64 tier costs.

## [2.0.0] - 2026-12-05

sharira in Cyrius: the port of the Rust crate 1.2.0, its f32 tier (2.1.0 adds the f64 tier, `shar64_*`). Plan of
record: [`docs/development/sharira-port-plan.md`](docs/development/sharira-port-plan.md); decisions in `docs/adr/`.

### Breaking
- **A Cyrius library.** sharira 2.0.0 is the Rust crate 1.2.0 ported to Cyrius: the same modules, functions,
  formulas and JSON, with every result correctly rounded and the same bits on every target. The API takes Cyrius's
  forms: an f32 result comes back as its bits in an i64 (bind it to a typed `f32`); names carry `shar_` / `Shar` /
  `SHAR_`; methods take their receiver by pointer and write results through out pointers; owned structures are built
  into the caller's storage and released with `_drop`; errors are `Result` values with `SHAR_ERR_*` codes; `Option`
  returns are a 1 / 0 flag. [`docs/guides/migration-2.0.md`](docs/guides/migration-2.0.md) is the migration guide,
  and ADR 002 lists every difference. The Cargo features become bundles: `dist/sharira.cyr` (`soorat-compat` and
  `logging` included) and `dist/sharira-bio.cyr` (`bioenergetics`, on rasayan 2.0.1). Rust users stay on crates.io
  1.2.x, which is frozen.

### Changed
- **Version** (M7 part 3): `VERSION` is 2.0.0.
- **Benchmarks** (M7 part 3): every figure in `docs/benchmarks-rust-v-cyrius.md` taken again together on a quiet
  machine: across the 35 twins the f32 tier takes a median 10.4× Rust's time, from level (`zero_moment_point`) to 33×
  (`world_center_of_mass_100`).
- **Language**: sharira is being ported from Rust to Cyrius 6.7.18. The Rust crate 1.2.0 moved to `rust-old/` as the
  functional spec, read as text only (ADR 001). Rust users stay on crates.io 1.2.x.
- **Build**: `cyrius.cyml` replaces `Cargo.toml` (`version = "${file:VERSION}"`, `dce = true`, rasayan 2.0.1 as the
  optional dependency behind `bioenergetics`); the scaffold's Cyrius CI and release workflows replace the Rust ones,
  which moved to `rust-old/.github/workflows/`.
- **Dependencies**: `cyrius.lock` pins rasayan 2.0.1 by commit, and `lib/` vendors its bundle with the stdlib leaves it
  needs (`cyrius deps --features bioenergetics`); `scripts/gates.sh` and CI now check that lock.
- **Docs**: `CLAUDE.md` and `CONTRIBUTING.md` rewritten for the Cyrius process (the f32 conventions, the generated f64
  tier, the field-address rule, no Rust in the tooling); `docs/development/roadmap.md` maps the 1.2.0 backlog to the
  port's releases and renumbers the 1.x milestones as 2.3–2.7; `docs/development/state.md` added. The Rust-era
  architecture overview and testing guide moved to `rust-old/docs/`.
- **gen_f64.py** takes jantu's M1 form: a name a shared file defines without an f64 twin stays as it is; each module's
  suite and bench are transformed into `tests/f64/`; `--build` compiles the f64 tier warning-free (in the gates and
  CI); comments keep file names and source paths (`no-f32-…`, glam's `f32/vec3.rs`) as they are. The `slerp` exception
  became `src/mathx.cyr`'s `acos_approx` pair, so no function is an exception (ADR 005, ADR 006 as built).
- **layout.py** writes three files so each bundle takes each helper once: the f32 tier's structs
  (`src/layout_data.cyr`), their twins (`src/f64/layout_data.cyr`), and the shared files' structs
  (`src/layout_shared_data.cyr`, `SharError`), with a layout test per tier (`tests/f64/layout.tcyr` added).
- **glam.py** adds `Vec3 * Vec3`, `Vec3 / f32`, `is_finite`, `Sum` (seeded with +0) and Vec2's `+` and `*`; an IEEE
  division helper replaces the zero-divisor special case.
- **Benches**: each module's benches live in `tests/<module>.bcyr`; `tests/sharira.bcyr` keeps the baseline.
- **layout.py** (M2a part 2a): an array helper whose name is already a field helper's takes `_item_at`
  (`_shar_joint_limits_item_at`); no earlier name changes. `scripts/surface_parity.py` drops ported modules from its
  schedule.
- **gen_f64.py** (M4 part 1): an `# f32` return marker on a wrapped signature is refused (the transform rewrites the
  return type only on a one-line signature, so it would have kept `: i64`); the self-test covers it. Every generated
  file is unchanged.
- **gen.py** (M4 part 1): preset data skips a field written as `x.into()`, a glam constant or an expression of a
  parameter (`rest_length * 0.5`), and `MODULE_FIELDS` gains Muscle's 17 field names.
- **gen.py** (M4 part 3): `scripts/oracle/ry_energy.py` models rasayan 1.2.0's energy functions from rasayan's frozen
  text, pinned by digest and checked against `../rasayan` when it is checked out; `mpfr_ref.py` gains `expm1`; a
  Default impl's literal is preset data, another crate's constructor (`energy::BioenergyState::default()`) is skipped,
  and a dependency's field names (BioenergyState's) are generated from the transcription, checked against
  `lib/rasayan.cyr`'s declaration. Every earlier generated file and row is unchanged.
- **layout.py** and **gen_f64.py** (M4 part 3): the structs of the modules `[lib.bio]` adds get their own helper pair
  (`src/layout_bio_data.cyr` and its twin), the layout tests take rasayan's bundle and `[lib.bio]`'s list, a generated
  line past 120 columns wraps at its last argument, and `gen_f64.py --build` also compiles the f64 bio bundle on
  rasayan. Every earlier helper is unchanged.
- **gates.sh** (M4 part 3): the compiler's large-static-data advisory is accepted only from a suite or bench on
  rasayan's bundle, at most once each (sharira's and rasayan's vendored tables cross 128 KiB together, by an amount
  that depends on the target: the layout tests cross it on ELF and aarch64, not on PE), and is left out of the
  cross-target diff; the request is drafted for cyrius (`docs/development/issues/`). The bench step now fails on a
  compiler warning, as the test steps do.
- **gen.py** (M7 part 2): vecmath's gimbal-lock and near-pair `slerp` inputs are drawn in named helpers
  (`gimbal_quat`, `near_pair`), so class F can tell an input from an output; every row is unchanged.
- **gates.sh** (M7 part 2): `class_f.py --check` (measured, never gated: on a host with another glibc it says so).
- **Fuzz harness** (M7 part 1): skeleton building from arbitrary bone tables, each input a table of up to 24 bones
  (ids, parents, lengths, masses, positions and rotations from a pool of specials), then every query, FK, the center
  of mass, soorat's visualization, an IK chain with both solvers, and the skeleton's JSON and Debug; a loosened cycle
  guard and an IK scratch leak each fail it.
- **gen.py** (M7 part 1): `example_basic` writes `docs/examples/basic.expected`; `gen.py --check` keeps it current.
- **gates.sh** (M7 part 1): the reserved example step runs `scripts/example.sh`.
- **gen.py** (M6 part 2b): soorat's text model (`so_json`, `so_read`, `so_value`, `so_docs`, the field names read
  from soorat.rs) and its rows at the end of the JSON and Debug modules; every earlier row of both is unchanged and in
  its place.
- **Fuzz harness** (M6 part 2b): it takes `[lib]`'s whole list and reads every input as each of soorat's eight
  structures (eight soorat seeds join the 32): each reader keeps its contract, writes nothing past a record's buffer,
  and what it reads writes JSON that reads back to the same text.
- **Ledgers** (M6 part 2b): soorat's LATER entries are gone; surface parity and the Rust-test ledger are complete.
- **gen.py** (M6 part 2a): the soorat model (`so_*`: the five builders over the kinematics, muscle and gait models)
  and its rows, `soorat::…` and `soorat64::…`. Every earlier generated file and row is unchanged.
- **layout.py** (M6 part 2a): a generated line still past 120 characters once its last argument wraps (soorat's
  long struct names) breaks after the call's opening parenthesis, its arguments packed onto continuation lines of at
  most 120; every earlier generated line is unchanged.
- **kinematics** (M6 part 2a): `_shar_world_transforms_matrix_ref`, a world matrix read in place, which the soorat
  builders use instead of copying each 64-byte matrix with the stdlib's byte loop (145 → 39 ns an attachment, A/B of
  both forms alternating, eight passes); `shar_world_transforms_matrix` is unchanged.
- **Ledgers** (M6 part 2a): `surface_parity.py` and `rust_test_ledger.py` count soorat as ported, its JSON and Debug
  and `body_plan_serializes` listed for part 2b.
- **gen.py** (M6 part 1): the bridge model (`br_*`: the 15 conversions in Rust's operation order, `powi` in
  `__powidf2`'s order and `powf` correctly rounded; each literal it names must occur in bridge.rs's text) and its rows,
  `bridge::…` and `bridge64::…`. Every earlier generated file and row is unchanged.
- **Ledgers** (M6 part 1): `surface_parity.py` and `rust_test_ledger.py` count bridge as ported.
- **gen.py** (M5 part 3): the biomechanics model (`bm_*`: the center of mass, the forces, the hull as hisab 1.4 writes
  it, the ZMP, the signed area, the segment distance and the stability margin) and its rows, `biomechanics::…` and
  `biomechanics64::…`. Every earlier generated file and row is unchanged.
- **Ledgers** (M5 part 3): `surface_parity.py` and `rust_test_ledger.py` count biomechanics as ported; L11 lists the
  hull's sort beside the controller's.
- **gen.py** (M5 part 2): a constructor written as `Self::new(vec![(speed, gait), …], duration)` from literals is preset
  data too (`MODULE_FN_DATA`): each local `let x = Gait { … }` literal under its name, the speeds as one array per
  tier, the duration; `MODULE_FIELDS` gains GaitController. Every earlier generated file and row is unchanged.
- **gen.py** (M5 part 1): preset data takes a tuple (each element under its index) and a `vec!` of float literals (one
  typed array per tier, `SHAR_…: f32[N]` and `SHAR64_…: f64[N]`, and `_SHAR_…_LEN`); `MODULE_DATA` gains the six gait
  presets and `MODULE_FIELDS` GaitCycle, Gait and FootPlacement. Every earlier generated file and row is unchanged.
- **gen_f64.py** (M5 part 1): a generated float array (`var SHAR_X: f32[N]`) is a float constant, renamed to its
  `SHAR64_` twin; it had been left with the f32 name, so the f64 tier read the f32 tier's values.
- **gen.py** (M4 part 2): `MODULE_DATA` and `MODULE_FIELDS` gain FatigueState (`src/fatigue_data.cyr`: with_rates'
  pools and the five field names); every earlier generated file and row is unchanged.
- **Benches** (M4 part 1): `tests/allometry.bcyr` folds its f64 sum into a typed sink (it had added an f64 to an
  integer, a warning).
- **layout.py** (M3 part 1): `snake` ends an acronym where a capitalized word starts (`SharIKChain` → `ik_chain`, D4's
  name); every earlier helper is unchanged.
- **gen.py** (M2b part 3): preset data skips `Vec::new()` fields and evaluates a field written as an expression of
  literals (`tall`'s `1.15 * 1.15 * 1.15`) at each width; `rustsrc.struct_fields` reads shorthand fields
  (`Self { bone_id, … }`). The data files' headers gain a sentence; no constant changes.
- **gen_f64.py** (M2b part 2): the hex-literal check needs a word boundary before `0x`, so a decimal's tail in a
  string (`"0.50x"`) is no longer read as a hex literal. Every generated file is unchanged.
- **gen.py** (M2b part 1): a preset's float in a field Rust declares `f64` gets only its `SHAR64_…` constant, which
  both tiers read; a field-name list too long for one line is a generated `u8[N]` array in the module's data file
  (rasayan's form). `src/joint_data.cyr`'s header gains the sentence; its constants are unchanged.
- **Parity harness** (M2a part 1b): `Debug<Bone>` and `Debug<BoneId>` go through `src/skeleton.cyr`'s writers instead
  of the harness's model; the text buffer grows to 16 KiB for a skeleton's alternate Debug.
- **layout.py** reads `src/` in `[lib]`'s order, so a struct follows the structs it embeds. Its f64 renaming keeps a
  shared struct's name (`SharArray` inside `Shar64Skeleton`), as gen_f64.py does. `src/logging.cyr` gains the
  `_shar_text_num` pair, Rust's `{}` of a float at each tier's width, for failure texts.
- **Parity harness** (M1b part 4): the glam Debug rows M1a modelled in the harness (`Debug<Vec3>`, `Debug<Quat>`,
  `Debug<DVec3>`, and the Vec3 and Quat inside `Debug<Bone>` and `Debug<Vec<Vec3>>`) now go through
  `src/vecmath.cyr`'s writers. A glam reader row also checks that a refused document leaves `*out` byte for byte as it
  was.

### Added
- **Documentation** (M7 part 3): the README, `docs/guides/getting-started.md` (the common tasks in Cyrius) and
  `SECURITY.md` rewritten for the Cyrius library; `docs/guides/migration-2.0.md`, the move from 1.x;
  `docs/architecture/overview.md`, the module map, bundles, memory model, numbers and verification.
- **The class F (1) report** (M7 part 2), in ADR 005: 2.0.0's f32 tier against Rust 1.2.0's own x86_64 bits, row by
  row over the corpus (`scripts/oracle/class_f.py`). Of 202,495 rows of 1.2.0's, 199,346 (98.45 %) are the same bits;
  the rest differ only where glibc misrounds a transcendental by 1 ulp or glam's SSE2 order rounds differently, and
  19 rows flip a verdict, each at a deliberate decision edge (the blend's identity threshold, IK's reach test) or on a
  skeleton at f32's overflow limit. The record (`scripts/oracle/class_f.expected`) is reproduced in every gate run.
- **The example** (M7 part 1): `docs/examples/basic.cyr`, rust-old/examples/basic.rs ported on the `[lib]` bundle
  (`dist/sharira.cyr`) as a consumer takes it: a leg skeleton, the knee, the quadriceps' Hill forces, the human walk,
  fatigue's endurance, two-bone IK and the posed body's center of mass, printed line for line. It must print
  `docs/examples/basic.expected`, which gen.py writes from the reference models, and `scripts/example.sh` checks that
  on x86_64 ELF, aarch64 and PE in the gates.
- **soorat: the text** (M6 part 2b), both tiers, which completes M6: JSON both ways and Debug for soorat.rs's eight
  structures, as serde's derive and the derived Debug write and read them (each `[f32; 3]` an array, ADR 002 row 23;
  Strings escaped and read as UTF-8; `u8`, `u16` and `usize` in range; bools); a record's String read into the
  caller's buffer, an owner into storage of its own; the field names in the new shared `src/soorat_shared.cyr`.
  `body_plan_serializes` ported: all 244 of 1.2.0's tests now are, and every Rust public item has its Cyrius name.
  The fuzz harness reads each input as every soorat structure. 2,798 rows, all at 0 ulp; the corpus is 321,910.
- **soorat: the structures and builders** (M6 part 2a), both tiers: soorat.rs's eight structs (`SharBoneSegment`,
  `SharJointViz`, `SharSkeletonVisualization`, `SharMuscleViz`, `SharMuscleOverlay`, `SharLimbTrack`,
  `SharGaitCycleVisualization`, `SharBodyPlanVisualization`), each `[f32; 3]` as three fields (ADR 002 row 23, L9);
  the owners' `Vec`s as owned arrays with their texts in an arena (row 5), with `_new`, `_push_…`, the indexed queries,
  `_clone`, `_drop` and the derived `_eq`; the five builders `from_skeleton`, `add_joints`, `from_muscles`,
  `from_gait` and `from_body_plan` into caller storage (row 7), a value that is no enum member refused (row 15), the
  u8 / u16 counts saturated (row 8). In `[lib]`, where 1.2.0 has the `soorat-compat` feature. soorat.rs's tests but
  `body_plan_serializes` ported (243 of 244), and both benches. 1,744 rows, all at 0 ulp; the corpus is 319,112.
- **bridge** (M6 part 1), both tiers: bridge.rs's 15 impetus, ushma and dravya conversions, an f64 island: an f32
  parameter is the tier's float, clamped or made absolute at its precision and widened exactly, and every result is an
  f64 in both tiers (ADR 002 row 1). `shar_bone_to_box_inertia`, `shar_bone_to_cylinder_inertia` and
  `shar_grf_to_force_vector` write Rust's `[f64; 3]` into the caller's three f64 slots (row 22);
  `shar_body_to_limb_force`'s u8 limb count saturates into 0 … 255 (row 8). bridge.rs's 19 tests ported (234 of 244),
  and three Cyrius-only benches. 15,206 rows, all at 0 ulp; the corpus is 317,368.
- **biomechanics** (M5 part 3), both tiers, which completes M5: `shar_center_of_mass` (the masses an f32 array, the
  positions `SharVec3` records, each with its count), `shar_ground_reaction_force` and `_per_limb` (the u8 limb count
  saturated into 0 … 255: ADR 002 row 8), `shar_cost_of_transport`, `shar_balance_margin`, `shar_support_polygon`
  (hisab 1.4's monotone-chain `convex_hull_2d` transcribed, D16; a contact with a NaN or ±∞ x or z dropped first, D11,
  ADR 002 row 11; a stable merge sort, UPSTREAM(L11), so of points equal but for a zero's sign the first is the vertex;
  the vertices into the caller's array and their count as the Ok payload, ADR 002 row 7, up to 2n − 1 where the
  turns overflow as in 1.2.0; scratch from the work-table pool), `shar_zero_moment_point` (1 with out written, or 0
  with out as it was), `shar_stability_margin`. biomechanics.rs's 19 tests and integration.rs's `full_body_assembly`
  and `biomechanics_edge_cases` ported (215 of 244). 8,796 rows, all at 0 ulp; the corpus is 302,162.
- **gait: the controller** (M5 part 2), both tiers: `SharGaitController` (its gaits an owned array of
  `SharGaitEntry` records, Rust's `(f32, Gait)` pairs) with `new` and `add` (each pair moved in at its place in a
  stable insertion sort on `total_cmp`'s key, the order 1.2.0's `sort_by` gives: ADR 002 row 20, UPSTREAM(L11)), the
  bipedal and quadrupedal defaults from generated literals, `set_speed`, `update`, `current_gait` (the controller's
  own gait, or a blend or the human walk in the caller's scratch gait: ADR 002 row 12; an index past the gaits, which
  only a document can hold, is `Err(InvalidGait)` where 1.2.0 panics: row 21), `is_transitioning`, `speed`, the
  entry queries, clone and drop, JSON and Debug. gait.rs's 9 controller tests ported (194 of 244). 3,122 rows, all at
  0 ulp; the corpus is 293,366.
- **mathx** (M5 part 2): `_shar_total_key` and its `_shar64_` twin, `total_cmp`'s key (UPSTREAM(L3)).
- **gait** (M5 part 1), both tiers: `GaitPhase` and `GaitType` (shared, with their text); `SharGaitCycle` (its
  `limb_phase_offsets` an owned array of one-float `SharPhaseOffset` records) with `new`, `push_offset`, the offset
  queries, `speed`, clone and drop; `SharGait` (its name in its own arena, `speed_range` as two fields, its cycle)
  with `new` (moving the cycle in, ADR 002 row 19), the six presets (human walk and run; quadruped walk, trot, canter and gallop), `speed`, `limb_phase`,
  `foot_placements` (into the caller's array, the limb count returned, nothing allocated: ADR 002 row 7), the circular
  `blend` (offsets the short way round, `blend(a,b)` names), clone and drop; `SharFootPlacement`; JSON and Debug for
  all five. gait.rs's 24 gait tests and integration.rs's `gait_presets_valid` and `serde_roundtrip` ported (the
  controller and its 9 tests are part 2). 37,401 rows, all at 0 ulp; the corpus is 290,244.
- **owned** (M5 part 1): `_shar_arena_take`, room in a name arena for a name composed from parts (the blend's);
  `_shar_arena_copy` is it plus the copy.
- **bioenergetics** (M4 part 3), both tiers, in the new `[lib.bio]` bundle (`dist/sharira-bio.cyr`: `[lib]` plus
  bioenergetics, on rasayan 2.0.1, which its consumer declares): `SharMetabolicCoupling` (an f64 island) with
  `default`, `with_mass`, `atp_demand`, `met_from_activity`, `tick` (rasayan's exertion and tick, then fatigue's rates
  from the energy left, narrowed as Rust's `as f32`, with its `bioenergetics tick` TRACE event), `energy` (rasayan's
  view of the state), and JSON and Debug. `energy` is `SharBioenergyState`, sharira's declaration of rasayan's
  `RyBioenergyState`, so the bundle names no rasayan type. 3,813 rows (sessions of up to 72,000 ticks, every recorded
  frame bit for bit, against a Python model of rasayan 1.2.0's energy model with `exp_m1` correctly rounded), all ok
  at 0 ulp on the first run; sixteen mutations fail 16 to 1,860 rows each, or the suite for the event's one.
  bioenergetics.rs's 7 tests are ported. The tick runs at 179 ns (f32) and 180 ns (f64); 1.2.0 has no bench for it.
- **fatigue** (M4 part 2), both tiers: `SharFatigueState`, Xia & Frey-Law's three-compartment model in 1.2.0's
  operation order: `fresh`, `with_rates`, `update` (implicit Euler in its two regimes, the clamp-and-renormalize guard
  and the degenerate reset, with its `fatigue update` TRACE event), `capacity`, `is_fatigued`, `time_to_exhaustion`
  (the closed form, its ln correctly rounded), `reset`, and JSON and Debug. 7,450 rows (sessions of up to 66,000
  steps, every recorded frame bit for bit), all ok at 0 ulp on the first run; twenty-three mutations fail 3 to 1,404
  rows each, or the suite for the event's two. fatigue.rs's 19 tests and its doc test are ported. The twins run at
  141 / 126 ns (f32) and 148 / 109 ns (f64) against Rust's 29 / 8 ns.
- **muscle** (M4 part 1), both tiers: `SharMuscle` and `MuscleGroup` (`src/muscle_shared.cyr`), 1.2.0's Hill model in
  its operation order: `new`, `force_at` and `current_force` (Thelen's active curve, the passive curve, Hill's
  force-velocity hyperbola floored at 0 and the eccentric branch, cos of pennation), `set_activation` (with its
  `activation set` TRACE event), `set_excitation`, `update_activation` (implicit Euler), `tendon_force` (Zajac's toe,
  then its tangent line), `moment_arm`, `is_antagonist`, `with_attachments`, and JSON and Debug for both types. Body
  gains `muscles` (`shar_body_add_muscle`, `muscle_count`, `muscle_at`; names copied into the body's arena, now `names`
  for joints and muscles both; clone, drop and Debug carry them). 4,035 rows, all ok at 0 ulp; seventeen mutations fail
  1 to 444 rows each. muscle.rs's 22 tests, body.rs's `add_joint_and_muscle` and integration.rs's `muscle_force_curve`
  are ported. The twins run at 134 / 131 / 22 ns (f32) and 101 / 98 / 23 ns (f64) against Rust's 8 / 6 / 12 ns: two
  correctly rounded transcendentals a force.
- **ik, FABRIK** (M3 part 3), both tiers: `shar_solve_fabrik`, 1.2.0's forward and backward passes with the reach's
  tolerance floor and an effector orientation, into a caller's reused pose, its positions on pool scratch. 4,475 rows,
  all ok on the first run, each solved row checked through FK; seven mutations fail 3,458. ik.rs's nine FABRIK tests
  are ported (at binary64, `fabrik_orientation_constraint`'s goal lies on the straight chain's line and the chain stays
  straight; the f64 suite asserts that). The twins run at 8.9 µs (`ik_fabrik_5_bone`) and 11.7 µs (oriented), against
  Rust's 945 ns and 1,100 ns. **M3 is complete.**
- **ik, the two-bone solver** (M3 part 2), both tiers: `shar_solve_two_bone`, 1.2.0's law-of-cosines solver with its
  pole, fallbacks and unreachable test, into a caller's reused pose (Ok(1) / Ok(0) for Rust's Option); nothing
  allocates once the pool and the pose have grown. 3,465 rows, all ok on the first run, each solved row checked through
  FK; seven mutations fail 3,345. ik.rs's eight two-bone tests are ported. The `ik_two_bone` twin runs at 4.9 µs
  (f32), 4.8 µs (f64), against Rust's 444 ns. `src/logging.cyr` gains `_shar64_ev_f32`, the f64 twin of an f32 event
  field.
- **ik, the chain and its geometry** (M3 part 1), both tiers.
  - `SharIKChain` (`new`, `from_skeleton` with 1.2.0's cycle guard, `total_length`, `clone`, `drop`, Debug) and
    `SharIKTarget` (Debug).
  - 1.2.0's private chain geometry, `to_pose`, `rotation_between` and `any_perpendicular`, which the solvers (parts 2
    and 3) build on.
  - 5,462 rows, all ok; eight mutations fail 2,402. ik.rs's four chain tests are ported.
- **owned**: the work-table pool (kimiya's ADR 0007 on the freelist: 8 grow-only buffers claimed atomically, an
  overflow block freed on return), for IK's per-call scratch (D8); `src/pose.cyr` gains `_shar_pose_reset`, a rest
  pose written into reused storage. The stdlib's `atomic` joins `[deps]` (already vendored; the lock is unchanged).
- **body** (M2c part 2), both tiers.
  - `SharBody` owns its skeleton, pose and joints, and keeps its world transforms and center of mass as reused storage
    behind presence flags: `update` allocates nothing after its first call.
  - `shar_body_new` and `shar_body_set_pose` move their argument in, leaving the caller's record empty (ADR 002 row
    19). Also `pose_mut` and `set_pose` (both invalidate), `add_joint`, the world-space queries, `constrain_pose`,
    `total_violation`, `is_updated`, `clone`, `drop`, and the derived Debug.
  - `Body.muscles` holds M4's `Muscle`: until then Debug writes `muscles: []`, and `add_muscle` arrives with muscles.
  - 357 rows, all ok on the first run; seven mutations fail 809. body.rs's tests but the muscle one are ported.
  - **M2c is complete.**
- **kinematics** (M2c part 1), both tiers.
  - `SharWorldTransforms` (owned matrices and a direct bone-id index), caller-owned and reused: compute into it as
    often as needed, and FK allocates nothing after its first call for a skeleton (D8).
  - `shar_forward_kinematics` (1.2.0's loop in glam's scalar order: a parent not yet placed leaves its child on the
    root frame, and the index grows exactly as Rust's), `position`, `rotation`, `matrix`, `len`, `is_empty`, `clone`,
    `drop`, `shar_world_center_of_mass`, and the derived Debug.
  - 1,812 rows, all ok on the first run; seven mutations fail 2,465. kinematics.rs's 9 tests are ported.
- **morphology** (M2b part 3), both tiers.
  - `SharBoneScale` (`uniform`, `identity`) and `SharMorphology`, an owner (its name and bone scales) with the six
    presets, `with_bone_scale`, `clone`, `drop`, `random` (1.2.0's u64 hash, wrapping, with the logical shift) and
    `shar_apply_morphology` (each bone by its first override or the global factors, its position by its parent's
    length scale).
  - JSON both ways and Debug.
  - 3,627 rows, all ok on the first run; seven mutations fail 2,041. morphology.rs's 11 tests are ported. The
    `apply_morphology_20` twin runs at 11.0 µs (f32), 14.9 µs (f64), against Rust's 764 ns.
  - **M2b is complete.**
- **allometry, skeletons** (M2b part 2), both tiers: `shar_scale_skeleton` (lengths and positions × factor, masses ×
  factor³, named `{name}_scaled_{factor:.2}x`) and `shar_allometric_skeleton` (a skeleton from a mass and a body plan,
  spine, head and three bones per limb, ids equal to indices, named `{plan:?}_{mass:.1}kg`; a plan that is no member
  is refused).
  - Rust's `{:.N}` for the names: `_shar_text_fixed` / `_shar64_text_fixed` in `src/logging.cyr`, exact and half to
    even, with `NaN`, `inf` and a signed −0 as Rust prints them (ledger L17: the stdlib's `fmt_float_buf` differs on
    those, on `{:.0}`, from 1e20 and past 18 decimals; filed upstream).
  - 3,260 rows, all ok on the first run; seven mutations fail 1,617. allometry.rs's 14 tests are all ported. The
    `allometric_skeleton_biped_70kg` twin runs at 8.3 µs (f32), 10.6 µs (f64), against Rust's 804 ns, more than half
    of it the stdlib `memcpy`'s byte loop in `add_bone`.
- **preset** (M2b part 1), shared by both tiers: `BodyPlan`'s eight members with `limb_count`, `can_fly`, `can_swim`
  and `typical_joint_count` (−1 or false for a value that is no member), JSON both ways and Debug. preset.rs's 6
  tests are ported.
- **allometry, parameters** (M2b part 1), the first f64 island: `SharAllometricParams` is f64 in both tiers, as 1.2.0
  declares it.
  - The mammalian and avian presets (generated into `src/allometry_data.cyr`), `Default`, the eight predictors
    (`coeff × mass^exp` with a correctly rounded pow; 0 for a mass that is not positive and finite), `walking_speed`,
    JSON both ways and Debug.
  - 5,910 rows with the preset's, all ok on the first run; seven mutations fail 868. allometry.rs's 8 parameter tests
    are ported. `allometry_predict_8` (Cyrius only) runs the eight predictors in 1.20 µs.
  - `scale_skeleton` and `allometric_skeleton` follow in part 2.
- **pose** (M2a part 3), both tiers.
  - `SharPose`, an owned array of slots (a presence flag and a quaternion each). Its functions are `rest`,
    `set_joint` (growing the pose, the id saturated), `get_joint` (the identity when unset), `clear_joint`, `len`,
    `is_empty`, `clone`, `drop`, and `blend` (glam's `slerp` per slot; a slot within 1e-6 of the identity stored as
    `None`, as 1.2.0 does).
  - JSON both ways (`{"joint_rotations":[null,[x,y,z,w],…]}`, the derive's shape) and Debug.
  - 7,874 rows, all ok on the first run; four mutations fail 1,244. The 8 Rust tests are ported, 30 assertions per
    tier. The `pose_blend_20` twin runs at 10.6 µs (f32), 12.5 µs (f64), against Rust's 422 ns: the correctly rounded
    sines in `slerp`.
  - **M2a is complete.**
- **joint, text forms** (M2a part 2b): JSON both ways and Debug for `JointType` (shared: `"Hinge"` or
  `{"Hinge":null}`), `AxisLimit`, `JointLimits` (an axis `null` or left out is `None`) and `Joint` (its name decoded
  into the caller's buffer), as serde_json and the derives write them, both tiers. A joint whose type is no member
  writes nothing (−1).
  - 2,984 rows, all ok on the first run; four mutations fail 490. The suite has 64 assertions per tier.
  - Surface parity: joint 34 of 34.
- **joint** (M2a part 2a): `SharJointType` (shared, append-only) with `degrees_of_freedom` (−1 for a value that is
  no member); `SharAxisLimit` (`new`, `clamp` with 1.2.0's never-panicking rule, `range_degrees`); `SharJointLimits`
  (`free`, `hinge`, `clamp_rotation` and `violation` through glam's XYZ Euler path); `SharJoint` (`human_knee`,
  `human_shoulder`, `clamp_rotation`, `violation`, a fixed joint's angle on the correctly rounded `acos`), both tiers.
  - The presets' literals are generated into `src/joint_data.cyr` from joint.rs's text (gen.py's `module_data`, which
    flattens nested constructor calls by their parameter names).
  - 14,641 rows, all ok on the first run; four mutations fail 4,856 of them.
  - The 14 Rust tests ported, 37 assertions per tier.
- **skeleton, text forms** (M2a part 1b): JSON both ways and Debug for `BoneId` (`shar_bone_id_to_json` /
  `_from_json` / `_debug`, shared), `Bone` and `Skeleton`, as serde_json and the derives write them.
  - `parent` may be left out (serde reads a missing `Option` as `None`), and the sequence form is read too.
  - A lone `Bone`'s name is decoded into the caller's buffer.
  - A `Skeleton` is read into new owned storage, without `add_bone`'s event.
  - `src/json.cyr` gains `_shar_jr_struct_opt` (`Option` fields) and `_shar_jr_opt_uint`.
  - 11,724 json rows and 92 debug rows, all ok on the first run; four mutations fail 746. The suite has 115
    assertions per tier. Surface parity: skeleton 28 of 28.
- **skeleton** (M2a part 1a): `SharBone` and `SharSkeleton` in both tiers, ported from skeleton.rs. The functions are
  `shar_bone_new`, `_with_position` and `_with_rotation`; `shar_skeleton_new`, `_add_bone`, `_clone` and `_drop`; the
  record accessors `_bones`, `_bone_at` and `_bone_count`; and the queries `_find_bone`, `_get_bone` (its fast path
  first), `_total_mass` (folded from −0.0), `_roots`, `_children`, `_chain_to_root` (with the parent-cycle guard),
  `_bone_direction` and `_validate`.
  - `validate` checks in 1.2.0's order with a stack bit set and allocates nothing. Its failure writes thiserror's
    Display text at DEBUG.
  - The `adding bone`, `skeleton validated` and parent-cycle events port with their text.
  - Queries never allocate; a `Vec` result goes into a caller buffer whose return is the whole count.
  - Rows: 25,977, all ok on the first run, both tiers; four mutations fail 1,437 of them.
  - Tests: the 12 Rust tests and `chain_to_root_traversal` ported, 86 assertions per tier.
  - Benches: the seven skeleton benches twinned (`tests/skeleton.bcyr`).
- **owned storage** (M2a part 1a, ADR 007): `src/owned.cyr`, shared by both tiers. `SharArray` is a growable
  freelist-owned record array; a refused growth leaves it unchanged. `SharArena` stores names in freelist chunks
  whose bytes never move. `src/skeleton_shared.cyr` holds `SHAR_BONE_ID_MAX`, `SHAR_BONE_NONE` and the ID
  saturation (ADR 002 rows 6 and 8).
- **vecmath, text forms** (M1b part 4): `shar_<type>_to_json(sb, p)`, `shar_<type>_from_json(text, n, out)` and
  `shar_<type>_debug(sb, p, alt, depth)` for `Vec2`, `Vec3`, `Vec4`, `Quat`, `Mat3` and `Mat4` in both tiers. They use
  glam's serde shape (an array of the floats, matrices column by column; read only from an array of exactly that
  many, so `[]`, `{}` and every other length are refused) and its Debug forms (`Vec3(1.0, 2.0, 3.0)`,
  `Mat3 { x_axis: Vec3(…), … }`), with glam's f64 names (`DVec3`) through a `_shar_glam_name` pair in
  `src/debug.cyr`. `src/json.cyr` gains `_shar_nums_from_json` (and its f64 twin), which leaves `*out` untouched on a
  refusal; `src/debug.cyr` gains `_shar_dbg_tnums`. 540 json and 45 debug rows, all ok on the first run, and 57 more
  assertions per tier in `tests/vecmath.tcyr`.
- **Probe P9, part two** (M1b part 4): `scripts/probes/p9_f32v4.bcyr` times glam's `Mat4 * Mat4` on `f32v4` lanes in
  three packed shapes against the scalar form. All four forms are bit-identical on 1,052,672 products, but the packed
  ones take 273–714 ns against 105–108 ns, so the scalar form stays. The numbers went to cyrius's open issue on lane
  costs; `run.sh` requires the forms to stay identical.
- **glam's SSE2 path, class F's model** (M1b part 3b): `scripts/oracle/glam_sse2.py` transcribes, lane by lane, the
  SSE2 functions sharira 1.2.0 runs on x86_64 (`dot4`, Vec4 `normalize`, rtm's `mul_quat`, `mul_vec3a`, `slerp` with
  glam's `m128_sin` polynomial, the Mat4 products), with glam's own `m128_sin` test among its self-checks.
  `scripts/probes/p4_sse2.py` runs both paths over P4's inputs and a unit stratum, 10⁶ each (`p4_sse2.expected`):
  only `Quat::dot`, `normalize`, `Quat * Quat` and `slerp` differ, on unit inputs by at most 2⁻²³ (`slerp` 5·2⁻²⁴),
  and 2.6% of unit `slerp` inputs take the other branch on x86_64 (class F's first discrete flip, ADR 005).
  `Quat * Vec3`, `inverse` and the Mat4 products are identical. Measured, never gated; the self-checks and a
  2·10⁴-input prefix run in every gate and in CI.
- **Probe P4** (M1b part 3a): `scripts/probes/p4_glam.py` and `p4_glam.cyr` draw the same seeded inputs and digest the
  outputs of 88 vector operations (both tiers) × 10⁶ inputs: identical to the Python model on x86_64 ELF, aarch64 and
  PE (`p4_glam.expected`), with a 2·10⁴-input prefix in every gate. `p4_acos.cyr` sweeps glam's f32 `acos_approx`
  over every binary32 in [−1, 1]: within 3 ulp of the correctly rounded `acosf` (D15's evidence), its sample
  reproduced by `p4_acos.py`.
- **vecmath, quaternions and matrices** (M1b part 2): `Quat::from_axis_angle`, `from_rotation_x/y/z`,
  `from_euler` / `to_euler` in `EulerRot::XYZ` (through `Mat3::from_quat`, glam's gimbal-lock branch included),
  `from_mat3` (all four of DirectXMath's branches), `inverse`, `normalize`, `is_finite`, `Quat * Quat`, `Quat * Vec3`,
  `slerp` (the shorter arc, the lerp branch above `1 − EPSILON`, `acos_approx`); `Mat3::from_cols`, `Mat3::from_quat`;
  `Mat4::from_rotation_translation`, `col`, `Mat4 * Mat4` (every input read first, so out may be either operand),
  `transform_point3`. 22,664 golden rows, both tiers, all ok against `glam.py`, aliasing checked; `Mat4::col` past 3
  returns 0 where glam panics (ADR 002 row 18). `tests/vecmath.tcyr` reaches 92 assertions per tier.
- **constants**: Rust core's `EPSILON`, `PI`, `FRAC_PI_2` and `FRAC_PI_4`, generated per tier (`SHAR_CORE_*` at
  binary32, `SHAR64_CORE_*` at binary64, from core's own decimal text), so the f64 transform reads glam's `slerp` and
  `to_euler` thresholds at f64; 8 golden rows.
- **vecmath** (M1b part 1): `src/vecmath.cyr`, the vector layer's types (`SharVec2`, `SharVec3`, `SharVec4`,
  `SharQuat`, `SharMat3`, `SharMat4`) and glam 0.29.3's scalar Vec2, Vec3 and Vec4 operations 1.2.0 calls, by pointer
  with out pointers that may alias an input (D15, D16, ADR 006); glam's `acos_approx` as a helper pair in
  `src/mathx.cyr` (the polynomial at f32, the correctly rounded `acos(clamp)` at f64). The first f32-tier module, so the
  first generated one: `src/f64/vecmath.cyr` and its suite and bench in `tests/f64/`. 35,238 golden rows, both tiers,
  bit for bit against `scripts/oracle/glam.py`, each vector result also computed with its out pointer aliasing every
  input; `tests/vecmath.tcyr` (61 assertions per tier); `tests/vecmath.bcyr`.
- **debug** (M1a part 4): `src/debug.cyr`, the primitives of Rust's derived Debug: the f32 and f64 `{:?}` and
  core::fmt's struct, tuple and list layout, into caller buffers (ADR 004). 25,482 golden rows; `scripts/oracle/
  debug_xcheck.py` checks the models against rustc's recorded text (0 differences); `tests/debug.tcyr`. M1a is
  complete.
- **json readers** (M1a part 3b): `src/json.cyr`'s pre-pass, document and readers: any number text to the nearest f32
  or f64, integers, bools, Strings, arrays, structs and variants by serde's derive rules (D6, ADR 004). 16,977 golden
  rows; `scripts/oracle/json_xcheck.py` checks the models against serde_json's recorded text and decisions (31,972
  rows, 0 differences); `tests/json.tcyr`; the readers in the fuzz harness.
- **json writers and fmtf** (M1a part 3a): `src/fmtf.cyr` (selah 1.0.1's shortest-digit printer, vendored by
  `scripts/vendor_fmtf.py`) and `src/json.cyr`'s writers: serde_json's text of f32 and f64 values, Strings, u64 and bool,
  and the array, struct and variant helpers, into caller buffers (D6, ADR 004). 25,514 golden rows (10,294 f32,
  15,130 f64), byte for byte. The logging events gain their float fields.
- **logging** (M1a part 2): `shar_log_init` / `shar_log_try_init` on sakshi and `lib/log.cyr`, reading `SHARIRA_LOG`
  (level words and `sharira=<level>`; other syntax refused with one warning, `warn` applied; ADR 002 row 14), the
  event helpers and the failure-site event. 140 golden rows, checked against Rust's filter by
  `scripts/oracle/logging_xcheck.py` (rasayan's record); `tests/logging.tcyr` with both Rust tests; the fuzz harness.
- **error** (M1a part 1): `SHAR_ERR_*` codes and `ShariraError`'s value as the record `SharError`, with thiserror's
  Display, the derived Debug (`{:?}` and `{:#?}`) and equality, written into caller buffers (ADR 002 row 3, amended).
  A String's Debug text uses rustc's own escape set, vendored from pravash 2.0.1 by `scripts/vendor_str_debug.py`
  (ADR 004, amended). 1,004 golden rows (class A) and `tests/error.tcyr`, with `error_display` ported.
- **Parity bookkeeping** (M1a part 1): `scripts/surface_parity.py` (every public Rust item has its Cyrius name) and
  `scripts/rust_test_ledger.py` (every Rust test ported; `docs/development/rust-test-ledger.md`) in the gates; coverage
  on.
- **The conversion ledger and the upstream requests** (M0 part 3c): the port plan's §10 is a ledger table (L1–L3,
  L5–L11), and `scripts/upstream_ledger.py --check` (a gate and CI step) keeps every `UPSTREAM(Ln)` stand-in, ledger
  row and request in step. 13 requests were filed in the upstream repos, each checked for duplicates first;
  `docs/development/issues/README.md` records where each went:
  - three new issues: L7 for cyrius (the refusal of `&x.f` advises `&x + offset`, which silently lands in another
    record or on the stack for a `*T`); L8 for hisab (an f32 value-type tier in glam's order); and jantu's f32-generics
    issue for cyrius (L5), with sharira's section;
  - ten sections in open issues and proposals, with the probes' numbers: the binary32 midpoints for ganita's
    correctly rounded tier, gait's `rem_euclid`, the Rust float surface with `total_cmp`, f32 returns, array fields,
    data-carrying enums, a stable sort, the field-store miscompile with f32 fields, `#inline`, and the float codegen
    (about 11 instructions per operation).
- **ADRs 001–006**: the port and its accepted decisions D1–D17; API divergences; correct rounding at both precisions;
  JSON byte-identical to serde_json and Rust's Debug text; two precision tiers, f32 first; glam's scalar path and
  owning the vector layer.
- **The reference tooling** (`scripts/oracle/`, Python and MPFR only, no Rust): `golden.py`, `mpfr_ref.py` (exp, log,
  sin, cos, acos, atan2, pow at both precisions), `rustsrc.py` (the spec's constants at their own precision),
  `gen.py` and its committed digests; the corpus itself is generated, never committed.
- **The shared math layer** (`[lib]`, `dist/sharira.cyr`): kimiya 2.0.1's correctly rounded primitives vendored by
  `scripts/vendor_crmath.py`; `src/crf32.cyr` (correctly rounded binary32 `exp`, `ln`, `sin`, `cos`, `sin_cos`, `acos`,
  `atan2`, and the f64 tier's wrappers); `src/mathx.cyr` (Rust's `min` / `max` / `clamp` NaN semantics, `rem_euclid`,
  `powi`, the degree conversions and casts, at both precisions); the generated `src/constants.cyr`.
- **The parity harness** (`tests/parity.tcyr`): 17,346 golden rows, all ok; **`scripts/gen_f64.py`**, the f64-tier
  transform; **the math probe** (`scripts/probes/p1_math.cyr`, P1), which found that Cyrius's `>>` is the logical shift and
  `>>>` the arithmetic one.
- **The rest of the reference tooling** (M0 part 2b): `scripts/oracle/glam.py` (glam 0.29.3's scalar path, cited
  function by function), `layout.py` (packed struct layouts, the field-address helpers, and a self-test against the
  compiler), `libm_model.py` (Rust 1.2.0's own bits with glibc, for class F) and `cr_verify.py` (every primitive
  against MPFR on about 10⁶ arguments, on x86_64 ELF, aarch64 and PE: all correctly rounded, identical everywhere).
- **The gates and probes** (M0 part 3a): `scripts/gates.sh` runs every gate on x86_64 ELF, PE (wine) and aarch64
  (qemu), one step at a time; `scripts/probes/run.sh` checks probes P0 (the language facts, which confirm the
  struct-call-into-field miscompile still hits f32 vectors), P1 (the math check, pinned per target), P2 (`rem_euclid`
  against its Python model) and P8 (float hygiene) on all three.
- **binary32 `powf`** (`_shar_cr_powf`): allometry's limb offset is a binary32 `powf` in 1.2.0, which the plan had
  listed as f64.
- **Probes P3, P6, P9, P10, P12** (M0 part 3b; `docs/development/port-parity.md` §6):
  - P3 scanned all 2³² binary32 inputs of `expf`, `logf`, `sinf`, `cosf` and `acosf` for the 22 arguments whose
    binary64 value is a binary32 midpoint. `scripts/oracle/midpoints32.tsv` pins them, and `gen.py` checks each
    against MPFR and adds 34 golden rows, so the corpus is 18,145 rows, all ok on three targets.
  - P6 (`scripts/probes/p6_drift.py`) measured what binary32 costs 1.2.0; the table is appended to ADR 005.
  - P9 (`scripts/probes/p9_cost.bcyr`) measured the per-call cost of the primitives, record copies, `#inline`, and
    skeletons of `fk_chain_100` and `ik_two_bone`.
  - P10 builds `[lib]`'s modules for AGNOS userspace and the bare-metal kernel target.
  - P12 links rasayan 2.0.1 with sharira, pins its output on three targets, and checks that no name collides.

### Performance
- **vecmath**: `length`, `normalize`, `try_normalize` and `normalize_or_zero` write glam's `dot` and `length_recip`
  out in one body instead of nesting calls, with the same bits (every `vecmath` row unchanged): `normalize` 38 → 23 ns
  a call, measured as an A/B of both forms in one run (M1b part 2; part 1's 79 → 53 ns included the loop and was taken
  at a lower core clock, docs/benchmarks-rust-v-cyrius.md).

### Fixed
- **Reference tooling**: `rustsrc.decimal_to` rounded subnormal texts twice (`mpfr_set_str`'s success flag was
  passed to `mpfr_subnormalize` as the ternary value); it now uses `mpfr_strtofr`. No earlier row changed.
- **Reference tooling**: `rustsrc.library_part` cut each Rust file at its first `#[cfg(test)]`, which drops ik.rs (a
  `#[cfg(test)] use` at line 11); the corpus gains ik.rs's `clamp(-1.0, 1.0)` rows (48) and D9 checks 406 literals.
- **crf32**: `atan2f`'s midpoint tie-break returned a tie for an exact tiny quotient at a binary32 subnormal midpoint,
  where the true value lies toward zero (`atan2f(3·2⁻¹⁴⁹, 2)` gave `0x00000002`, should be `0x00000001`); found by
  `cr_verify.py`'s exact-quotient family before any module used it.
- **Reference tooling**: `cr_verify.py` read the PE driver's output through a pipe, and a cold `wine` starts
  wineserver and the prefix's services, which inherit the pipe and outlive the driver: when no wineserver was already
  up the step never saw EOF and the gates hung (overnight, at M4 part 3). The driver's output now goes to a file, and
  each run has a 1,800 s timeout as a backstop.
- **Benches**: `tests/kinematics.bcyr`'s `world_center_of_mass_100` added its f32 accumulator to the integer sink,
  which the f64 tier compiled as integer arithmetic with an f64 operand (a warning the bench step did not read); it
  now sinks through a comparison, as the skeleton benches do.

## [1.2.0] - 2026-12-01

P(-1) scaffold-hardening release: toolchain and dependency refresh, full audit, and repairs. Several models now match the literature they cite, which changes their outputs; each such change is listed under **Changed** with a migration note where callers could depend on the old values.

### Changed
- **MSRV 1.89 → 1.100** (edition 2024, already the latest edition). rasayan 1.2 requires 1.100. Consumers on older toolchains should stay on 1.1.x
- **Dependencies**: hisab ≥ 1.4 with `default-features = false` and only `transforms`, `geo`, `num` (drops the unused `calc` module; `num` is listed because hisab 1.4's `transforms` uses it without enabling it); rasayan 1.0 → 1.2; tracing ≥ 0.1.41; tracing-subscriber ≥ 0.3.20. Dev-dependency criterion 0.5 → 0.8 (benches use `std::hint::black_box`)
- **gait — phase offsets are footfall times (Hildebrand).** `limb_phase_offsets[i]` is now the fraction of the cycle at which limb *i* touches down, and `limb_phase` computes `time − offset` (was `time + offset`, so offsets meant "lead", contradicting the documented sequences). Walk, run and trot behave exactly as before (the quadruped walk's LH/RH offsets were relabeled 0.25 ↔ 0.75 to keep its lateral-sequence footfalls). **Migration:** for a custom asymmetric gait authored against 1.1, replace each offset `φ` with `(1 − φ) mod 1`
- **gait** — `quadruped_canter` is now a real right-lead canter (LH → RH+LF → RF → suspension; 1.1 paired two ipsilateral feet and had no suspension) and `quadruped_gallop` has its gathered suspension after the lead fore, as documented
- **gait** — `Gait::blend` interpolates phase offsets along the shorter way round the cycle (0.75 → 0.0 now passes 0.875 instead of 0.375)
- **fatigue — `time_to_exhaustion` returns endurance time**: seconds until residual capacity drops below the load (task failure), from the closed-form solution of the model. `f32::INFINITY` for sustainable loads (≤ R/(F+R) ≈ 18% MVC with default rates), `0.0` at 100% MVC. 1.1 returned the rough `capacity / (demand·F)`, e.g. 139 s at 80% MVC where the model gives 29 s
- **muscle** — eccentric force-velocity branch is a hyperbola rising toward 1.4×F_max with twice the concentric slope at isometric (Katz 1939); 1.1 used a linear ramp whose slope at isometric was 1/12 of the concentric slope rather than ~2×. Concentric branch unchanged except it no longer goes negative
- **muscle** — tendon force is linear above 3.3% strain (tangent continuation of the exponential toe region) instead of growing exponentially without bound
- **bridge** — `bone_to_box_inertia` puts the bone length along Y, matching `bone_to_cylinder_inertia` and the skeleton (1.1 used X). **Migration:** `[Ixx, Iyy]` values swap relative to 1.1 for the same inputs
- **integration::soorat** — `BoneSegment` spans the bone itself (origin → origin + length along its direction) and carries that bone's name and mass; `MuscleViz` endpoints include the muscles' attachment offsets
- **biomechanics** — `stability_margin` returns the exact Euclidean distance when the point is outside the polygon (1.1 returned the distance to the most-violated edge line, which underestimates near corners)
- **joint** — `Joint::clamp_rotation` returns identity for `JointType::Fixed` joints, and `Joint::violation` reports any rotation of a fixed joint
- **bioenergetics** — `MetabolicCoupling::tick` scales `FatigueState::DEFAULT_*` constants (same values as before) and ignores non-positive or non-finite `dt` and non-finite power
- `logging::init()` no longer panics when a global subscriber is already installed
- CI: `actions/checkout` v4 → v7, `codecov/codecov-action` v4 → v7, `softprops/action-gh-release` v2 → v3, prebuilt `cargo-audit`/`cargo-llvm-cov` via `taiki-e/install-action`, plus `--no-default-features` clippy and test runs
- `scripts/bench-history.sh` benches with `--all-features` and marks runs on uncommitted code with a `-dirty` commit suffix
- `cargo deny` license allowlist trimmed to licenses actually present; `homepage` manifest key removed (duplicated `repository`)

### Added
- **skeleton** — `Skeleton::validate()`: unique IDs, parents present and stored before children (rules out cycles), finite non-negative lengths/masses, finite transforms; `Skeleton::bone_direction()`: the axis a bone extends along, inferred from child offsets (else its own offset, else +Y) — the single convention IK, effector tips and the soorat export now share
- **ik** — `IKTarget::orientation` is honored by `solve_fabrik` (effector bone world rotation); field docs state which solver uses which constraint
- **biomechanics** — `ground_reaction_force_per_limb(mass, g, duty, limbs)`: `m·g / (n·β)` (Alexander 1984)
- **body** — `Body::pose_mut()`, which invalidates cached transforms
- **fatigue** — `FatigueState::DEFAULT_FATIGUE_RATE`, `DEFAULT_RECOVERY_RATE`, `RECRUITMENT_RATE`
- **muscle** — `Muscle::TENDON_STRAIN_AT_MAX_FORCE` (Zajac 1989)
- `logging::try_init()` returning whether the subscriber was installed
- `pub use hisab` so consumers can name `Vec3`/`Quat` without a matching direct dependency
- `ShariraError` derives `Clone`, `PartialEq`, `Eq` (its variants are now used, by `Skeleton::validate`)
- Makefile `msrv` target; `make check` also runs `deny` and `doc`
- Benchmarks: `skeleton_get_bone_100`, `skeleton_validate_100`, `skeleton_bone_direction_100`, `world_center_of_mass_100`, `ik_fabrik_5_bone_oriented`, `fatigue_time_to_exhaustion`, `soorat_skeleton_viz_20`, `soorat_muscle_overlay_19` (27 → 35)
- Tests: FK round-trip checks for both IK solvers (+Y and −Y limbs, rotated roots, allometric skeletons, pole side, orientation); footfall sequences derived from `limb_phase`; fatigue endurance against simulation; regression tests for every fix below

### Fixed
- **IK solutions missed their targets** in common cases: the pole-vector bend axis was applied in the wrong frame for the second bone; both solvers assumed every bone extends along +Y (limbs hanging along −Y, as built by `allometric_skeleton`, were solved pointing the wrong way); FABRIK used `root_rotation` as the chain root's parent frame (wrong for any chain below a rotated bone); and segment lengths came from `Bone::length` rather than the actual joint spacing. Both solvers now derive chain geometry from the skeleton and are verified by FK round trip
- **Fatigue model did not match Xia & Frey-Law 2008**: the active pool had a spurious `R·MA` drain and no target-load controller, so it ignored the load — a sustained 10% MVC hold drove capacity to ~0.2 within an hour (the model says ~0.55, sustainable). Now uses the published three-compartment ODE with the `L·(TL − MA)` / `L·MR` controller, integrated with implicit Euler (exact conservation, stable at any timestep)
- **Panics**: `AxisLimit::clamp` (and through it every joint clamp) panicked on inverted or NaN limits, e.g. from deserialized data; `solve_two_bone` indexed `chain.joints[0..2]` without bounds checks; `IKChain::from_skeleton` used `expect`
- **Infinite loops on cyclic hierarchies**: `Skeleton::chain_to_root` and `IKChain::from_skeleton` looped forever (growing a `Vec`) on a parent cycle
- **muscle** — shortening faster than `max_velocity` produced a negative (pushing) force; NaN activation/excitation/`dt` poisoned the state
- **gait** — negative times gave wrong phases (`fract()` of a negative number is negative); a zero cycle duration produced NaN foot positions; `GaitController` with `transition_duration = 0` never finished a transition (stuck on the old gait), and negative `dt` ran transitions backwards; `foot_placements` lifted stance feet off the ground when `heading` had a vertical component
- **integration::soorat** — bone segments were drawn from the parent's origin to the bone's origin, so each was labeled with the wrong bone, roots had zero length, and leaf bones (hands, feet, head) were never drawn
- **bridge** — box and cylinder inertia used different bone axes (X vs Y)
- Benchmark `ik_two_bone` passed a three-bone chain and measured only the early `None` return (5 ns); it now solves a real two-bone chain, and every IK bench asserts its solve succeeds
- `bench-history.csv` had no header and began with 20 raw `bencher` lines; those are kept as labeled CSV rows
- MSRV CI job never tested the MSRV: `rust-toolchain.toml` (`channel = "stable"`) overrode the installed toolchain. Now uses `cargo +1.100`
- Example computed the center of mass from local bone offsets; it now uses `Body` forward kinematics (and shows IK and fatigue endurance)
- Docs: `ground_reaction_force` claimed to be bipedal (it is the single-supporting-limb value, 2× a biped's per-foot mean); `FatigueState::capacity` described a formula it does not use; README feature/flag/dependency tables and quick-start version (`0.1`), architecture module map, CLAUDE.md module list, CONTRIBUTING MSRV, SECURITY supported versions, roadmap milestones (1.1.0 shipped bioenergetics, not muscle wrapping)

### Performance

Criterion 0.8, `--all-features`, same machine. Baseline = 1.1.0 (4f6d306) from a clean `git archive`, re-run under the same criterion 0.8 harness and with a valid `ik_two_bone` chain; both runs are in `bench-history.csv` (`4f6d306-criterion0.8` vs `4f6d306-dirty`).

| Benchmark | 1.1.0 | 1.2.0 | Change | Cause |
|-----------|------:|------:|-------:|-------|
| `skeleton_chain_to_root_100` | 2118 ns | 377 ns | −82% | `get_bone` O(1) when id == index (was a linear scan per step) |
| `fk_biped_20` | 761 ns | 323 ns | −58% | `WorldTransforms` direct-indexed `Vec<u32>` instead of a SipHash `HashMap` |
| `fk_chain_100` | 3649 ns | 1404 ns | −62% | same |
| `body_update_20` | 1031 ns | 373 ns | −64% | FK lookup table + world CoM iterates matrices in bone order |
| `ik_two_bone` | 775 ns | 463 ns | −40% | no full-skeleton FK; geometry from the chain's ancestry only |
| `ik_fabrik_5_bone` | 1403 ns | 1041 ns | −26% | same |
| `gait_blend` | 54 ns | 65 ns | +20% | circular (shortest-arc) phase interpolation; ~4 ns of it is the wrap (A/B on the same build), the rest build-to-build variation |
| `fatigue_update` | 24 ns | 34 ns | +42% | corrected model: when the resting pool runs out, a second implicit solve (3×3 system, closed form) |

New: `skeleton_validate_100` 516 ns, `skeleton_bone_direction_100` 54 ns, `skeleton_get_bone_100` < 1 ns, `world_center_of_mass_100` 89 ns, `ik_fabrik_5_bone_oriented` 1.28 µs, `fatigue_time_to_exhaustion` 8 ns, `soorat_skeleton_viz_20` 0.88 µs, `soorat_muscle_overlay_19` 0.74 µs. All other benchmarks within noise. `zero_moment_point` reads 6 ns under criterion 0.5 and 14 ns under 0.8 for identical code (harness `black_box` difference, not a regression).

### Stats

- `--all-features`: 236 unit + 6 integration + 2 doc-tests = **244 tests passing** (was 196)
- `--no-default-features`: 218 unit + 6 integration + 1 doc-test = **225 passing**
- 35 criterion benchmarks (was 27, one of which measured nothing)
- Clippy clean with `--all-features` and `--no-default-features` (`-D warnings`); rustdoc `-D warnings` clean; `cargo audit` clean (0 vulnerabilities, 0 warnings); `cargo deny` clean; tests pass on MSRV 1.100

## [1.1.0]

### Added
- **bioenergetics** — feature-gated (`bioenergetics`) rasayan coupling: `MetabolicCoupling` converts mechanical power to ATP demand and MET, ticks rasayan's `BioenergyState` (phosphocreatine/glycogen), and modulates `FatigueState` fatigue/recovery rates from energy availability and anaerobic state

## [1.0.0]

### Added
- **ik** — inverse kinematics: `IKChain` for bone chain definition, `IKTarget` with position + optional orientation + pole vector; analytic 2-bone solver (closed-form via law of cosines); FABRIK n-bone solver (iterative forward/backward reaching); both respect joint limits during solve
- **fatigue** — three-compartment motor unit fatigue model (Xia & Frey-Law 2008): `FatigueState` with resting/active/fatigued motor unit pools; `update()` with implicit Euler integration; `capacity()` multiplier for muscle force; `time_to_exhaustion()` estimate; recovery dynamics (faster at rest, slower under load)
- **gait** — `Gait::blend()` for interpolating all cycle parameters between gaits; `GaitController` state machine with speed-dependent gait selection, smooth transitions, and configurable duration; `GaitController::bipedal_default()` (idle→walk→run) and `quadrupedal_default()` (walk→trot→canter→gallop) presets
- **allometry** — `AllometricParams` for power-law body scaling (McMahon 1975, Alexander 2003): bone length/diameter/mass, muscle force, stride length/frequency, heart rate, metabolic rate; `mammalian()` and `avian()` parameter presets; `scale_skeleton()` for geometric scaling; `allometric_skeleton()` to generate plausible skeleton from mass + body plan
- **morphology** — `Morphology` for parametric within-species variation: per-bone `BoneScale` overrides (length, mass, width); `MorphologyProfile` presets (average, heavy, lean, tall, compact); `Morphology::random()` for population diversity; `apply_morphology()` to generate variant skeletons
- **joint** — `JointLimits::clamp_rotation()` (Euler decomposition + per-axis clamping); `JointLimits::violation()` (angular violation in radians); `Joint::clamp_rotation()` and `Joint::violation()` convenience methods
- **body** — `Body::constrain_pose()` (enforce all joint limits, returns clamped count); `Body::total_violation()` (sum of angular violations across joints)

## [0.3.0]

### Added
- **integration/soorat** — feature-gated `soorat-compat` module with visualization data structures: `SkeletonVisualization` (bone segments + joints from FK transforms), `MuscleOverlay` (attachment points + activation from muscles), `GaitCycleVisualization` (timeline with limb phase tracks from `Gait`), `BodyPlanVisualization` (limb count, capabilities from `BodyPlan`)

### Updated
- hisab 1.1.0 -> 1.3.0, zerocopy 0.8.47 -> 0.8.48

## [0.2.0]

### Added
- **kinematics** — forward kinematics: world-space bone transforms via parent chain matrix multiplication; `WorldTransforms` with position/rotation/matrix accessors; `world_center_of_mass()` from FK transforms
- **pose** — `Pose` struct: sparse joint angle storage (`Vec<Option<Quat>>`), `set_joint()`, `get_joint()`, `clear_joint()`, `blend()` (slerp interpolation between poses)
- **body** — `Body` struct: aggregates skeleton + pose + joints + muscles + cached world transforms; `update()` recomputes FK and CoM; automatic invalidation on pose change
- **bridge** — cross-crate primitive-value bridges for impetus (constraint torque, damping torque, bone inertia, muscle-to-joint torque, limb force, GRF vector), ushma (metabolic heat, BMR, body surface area, skin radiation, muscle activation heat), dravya (bone density to Young's modulus/yield strength, tendon stress)
- **skeleton** — `Bone::new()` constructor, `.with_position()` / `.with_rotation()` builders, `Skeleton::new()`, `add_bone()`, `bones()` accessor; `#[inline]` on `find_bone`, `get_bone`
- **muscle** — `Muscle::new()` constructor, `.with_attachments()` builder; `Muscle::moment_arm()` static method; `update_activation()` (implicit Euler excitation→activation dynamics); `set_excitation()`; `tendon_force()` (exponential series elastic element); `force_at()` with explicit velocity; attachment offsets (`origin_offset`, `insertion_offset`); activation dynamics fields (`excitation`, `tau_activation`, `tau_deactivation`); tendon fields (`tendon_slack_length`, `tendon_stiffness`)
- **gait** — `Gait::quadruped_canter()` (3-beat, duty 0.4, 4-8 m/s), `Gait::quadruped_gallop()` (4-beat, duty 0.3, 8-15 m/s); `FootPlacement` struct; `Gait::foot_placements()` with stance/swing arc; `GaitCycle::speed()` method; `GaitType::Run` variant
- **biomechanics** — `support_polygon()` (convex hull of ground contacts via hisab), `zero_moment_point()` (ZMP from CoM + acceleration), `stability_margin()` (signed distance from point to polygon edge)

### Changed
- **skeleton** — `Bone.local_position` migrated from `[f32; 3]` to `hisab::Vec3`; `Bone.local_rotation` migrated from `[f32; 4]` to `hisab::Quat`
- **biomechanics** — `center_of_mass()` now takes `&[Vec3]` instead of `&[[f32; 3]]`, returns `Vec3`
- **muscle** — Hill model active force-length Gaussian width parameter: 0.18 → 0.45 (Thelen 2003); added passive tension (exponential), force-velocity (Hill 1938), and pennation angle to the force model
- **gait** — human run preset now uses `GaitType::Run` instead of `GaitType::Gallop`
- **Cargo.toml** — license identifier `GPL-3.0` → `GPL-3.0-only` (SPDX compliance)

### Performance
- muscle_current_force: 4 ns → 13 ns (full Hill model with passive tension, force-velocity, pennation; still sub-microsecond)

## [0.1.0]

### Added
- **skeleton** — `BoneId`, `Bone`, `Skeleton` with hierarchy navigation (`find_bone`, `get_bone`, `total_mass`, `roots`, `children`, `chain_to_root`)
- **joint** — `JointType` (Ball, Hinge, Pivot, Saddle, Fixed, Planar), `AxisLimit`, `JointLimits`, `Joint` with presets (`human_knee`, `human_shoulder`)
- **muscle** — `MuscleGroup`, `Muscle` with activation, force calculation, antagonist detection
- **gait** — `GaitPhase`, `GaitType`, `GaitCycle`, `Gait` with presets (`human_walk`, `human_run`, `quadruped_walk`, `quadruped_trot`), `limb_phase()`, `speed()`
- **biomechanics** — `center_of_mass()`, `ground_reaction_force()`, `cost_of_transport()`, `balance_margin()`
- **preset** — `BodyPlan` (Bipedal, Quadruped, Hexapod, Octopod, Serpentine, Avian, Aquatic, Centipede)
- **error** — `ShariraError` with variants for skeleton, joint, gait, bone, and computation errors
- **logging** — optional tracing-subscriber initialization (feature-gated)
