# Sharira — Claude Code Instructions

> **Core rule**: this file is **preferences, process, and procedures** — durable rules that change rarely. Volatile
> state (current version, module counts, port progress, test counts, consumers) lives in
> [`docs/development/state.md`](docs/development/state.md). Do not inline state here.

## Project Identity

**Sharira** (शरीर — Sanskrit: body, physical form) — physiology engine for skeletal structures, musculature,
locomotion, and biomechanics

- **Type**: Flat library (Cyrius), ported from the Rust crate 1.2.0; the port ships as 2.0.0 (f32 tier) and 2.1.0
  (f64 tier)
- **License**: GPL-3.0-only
- **Language**: Cyrius. The toolchain is pinned in `cyrius.cyml` `[package].cyrius`
- **Version**: `VERSION` at the project root is the source of truth. Don't inline the number here
- **Functional spec**: sharira 1.2.0 (tag `1.2.0`), frozen at `rust-old/`. It says *what* to port. It is read as
  text: never compiled or run, never edited, never re-released. The maintainer deletes it after the port
- **Reference**: accuracy (ADR 001). Every golden value is the spec's formula, in the spec's operation order (glam's
  scalar path for 3D math, D15), evaluated with every operation and transcendental correctly rounded at its precision
  (MPFR). It is never any implementation's printed bits, and no Rust is run anywhere
- **Precision**: two tiers, f32 first (D1, ADR 005). The **f32 tier** (`shar_*`) is hand-written and keeps 1.2.0's
  types, its f64 islands (allometry, bridge, bioenergetics) included. The **f64 tier** (`shar64_*`) is generated from
  it by `scripts/gen_f64.py` and never edited by hand
- **Plan of record**: [`docs/development/sharira-port-plan.md`](docs/development/sharira-port-plan.md), with the ADRs
  in [`docs/adr/`](docs/adr/)
- **Standards**: [First-Party Standards](https://github.com/MacCracken/agnosticos/blob/main/docs/development/applications/first-party-standards.md) · [First-Party Documentation](https://github.com/MacCracken/agnosticos/blob/main/docs/development/applications/first-party-documentation.md)

## Consumers

kiran (game engine), soorat (renderer), jantu (creature AI), bhava (emotion/personality), impetus (physics). bhava's
Cyrius port consumes the Cyrius library: it pins a sharira tag under its `physiology` feature and calls
`bridge::body_mass_to_bmr` (its `metabolic_load`, which depends on Kleiber's 3.5) and the 10 `GaitType` members. kiran,
and bhava 2.x on crates.io, use the Rust crate 1.x. The current list is in `state.md`.

**Depends on**: the Cyrius stdlib; rasayan 2.1.0 (optional, `[lib.bio]`, D17). No hisab: sharira owns its vector
layer until 3.0, since its types are public (D16, ADR 006).

## Quick Start

```sh
cyrius deps                                   # resolve dependencies (vendors lib/)
cyrius build src/main.cyr build/sharira       # compile
cyrius test                                   # run tests/*.tcyr
cyrius bench                                  # run benchmarks
cyrius distlib --all                          # dist/sharira.cyr ([lib]) once modules land
```

The reference tooling (from M0 part 2; Python only, MPFR through ctypes; `scripts/oracle/README.md`):

```sh
python3 -I -B scripts/oracle/gen.py --write .     # write tests/golden/ (never committed) and the generated files
python3 -I -B scripts/oracle/gen.py --check .     # regenerate in memory: digests and generated files agree
python3 -I -B scripts/oracle/mpfr_ref.py --check .   # every class-C and -T row against MPFR
python3 -I -B scripts/vendor_str_debug.py . --check # src/str_debug_data.cyr against pravash's tag
python3 -I -B scripts/gen_f64.py . --check        # src/f64/ and tests/f64/ are the transform of the f32 tier
python3 -I -B scripts/gen_f64.py . --build        # [lib.f64], [lib.bio64] and [lib.dual] compile, warning-free
python3 -I -B scripts/oracle/glam.py              # glam's scalar path (D15), self-checks
python3 -I -B scripts/oracle/glam_sse2.py         # glam's SSE2 path (1.2.0 on x86_64, class F), self-checks
python3 -I -B scripts/oracle/logging_xcheck.py .  # SHARIRA_LOG's forms against Rust's filter (rasayan's record)
python3 -I -B scripts/oracle/json_xcheck.py .     # the JSON models against serde_json (selah's, rasayan's, pravash's)
python3 -I -B scripts/oracle/debug_xcheck.py .    # the Debug models against rustc's recorded text (pravash's, selah's)
python3 -I -B scripts/oracle/layout.py --check .  # the field-address helpers and the layout test are current
python3 -I -B scripts/oracle/cr_verify.py --quick # the primitives sharira calls against MPFR, ELF + aarch64
python3 -I -B scripts/upstream_ledger.py --check  # UPSTREAM(Ln) notes, the §10 ledger and docs/development/issues/ agree
bash scripts/example.sh                           # each docs/examples/*.cyr prints its .expected on ELF, aarch64, PE
python3 -I -B scripts/oracle/class_f.py --check .  # class F (1): 1.2.0's x86_64 bits against the corpus (ADR 005)
python3 -I -B scripts/oracle/class_f2.py --check . # class F (2): the f64 tier on the f32 tier's rows (ADR 005)
```

Generated files are never edited by hand: `src/constants.cyr`, `src/<module>_data.cyr`, the golden corpus and
`docs/examples/*.expected` (`gen.py`); `src/layout_data.cyr`, `src/layout_shared_data.cyr`,
`src/f64/layout_data.cyr`, `src/layout_bio_data.cyr`, `src/f64/layout_bio_data.cyr`, `tests/layout.tcyr` and
`tests/f64/layout.tcyr` (`layout.py`); `src/str_debug_data.cyr` (`vendor_str_debug.py`);
`scripts/oracle/class_f.expected` (`class_f.py --write`); `scripts/oracle/class_f2.expected` (`class_f2.py --write`);
everything else under `src/f64/` and `tests/f64/`, the transformed suites and benches, `cyrius.cyml`'s `[lib.f64]`,
`[lib.bio64]` and `[lib.dual]` below its GENERATED line, and `src/main.cyr`'s include block between its markers,
`[lib]`'s list, so the gates build and vet the whole library (`gen_f64.py`).

## Development Process

### P(-1): Scaffold Hardening (before any new features)

0. Read the roadmap, the port plan, the CHANGELOG and the open issues — know what was intended before auditing what
   was built
1. Test + benchmark sweep of existing code
2. Cleanliness check (below)
3. Get baseline benchmarks
4. Internal deep review — gaps, optimizations, security, logging/errors, docs
5. External research — domain completeness, missing capabilities, best practices, world-class accuracy
6. Cleanliness check — must be clean after review
7. Additional tests/benchmarks from findings
8. Post-review benchmarks — prove the wins
9. Repeat if heavy

### Cleanliness check

```sh
cyrius fmt --check <files>
cyrius lint <files>
cyrius vet src/main.cyr
cyrius doc --check <files>      # every public fn documented
cyrius build src/main.cyr build/sharira
cyrius test                     # must be warning-free, not just passing
cyrius test --bounds
cyrius bench
cyrius coverage --exec          # target ≥ 80 % (it counts functions)
cyrius distlib --all && cyrius distlib --check
cyrius deps --locked
cyrius audit                    # never pipe it through tail: you would read tail's exit status
```

`bash scripts/gates.sh` runs all of the above, and `bash scripts/probes/run.sh` the probes. It also runs the
reference-side checks, the layout test and the parity corpus on three targets (x86_64 ELF, PE, aarch64), one at a
time, with logs in `build/gates/`.

`cyrius test` must be **warning-free**. The float type diagnostics are warnings, not errors, and each one is a bug:
- *f32 arithmetic with a non-f32 right operand* (an f64 literal or an integer read as f32 bits)
- *f64 arithmetic with a non-f64 right operand*
- *integer arithmetic with an f64 right operand*
- *an integer stored into an f64/f32 slot*
- *comparison mixes f64 and integer*
- *assigning non-pointer to typed pointer* (often a byte offset about to be scaled; see the field-address rule)

The one line the gates allow is the compiler's *large static data* advisory, at most once per suite or bench that
includes rasayan's bundle (`[lib.bio]`'s suites and benches, the layout tests, the parity harness). At 6.7.24 only the
parity harness prints it: both tiers, rasayan and the corpus's own data in one program. The advisory counts every
initialized `var` table, the stdlib's among them (`ganita`'s are most of what a program on `[lib]` carries), and what a
compile holds depends on the target, so whether a suite near the 128 KiB prints it can differ between ELF, PE and
aarch64 (port plan §10, "Also filed"). A large table sharira writes itself is a `const` string literal, which the
advisory does not count, never a `var` array. No other suite, `[lib]`'s own build and the lists `gen_f64.py --build`
compiles may ever print it. The benches compile warning-free too.

### Work Loop / Working Loop (continuous)

1. Work phase — one module at a time, in the order the port plan gives (dependency order: the vector layer, then
   skeleton, joints and poses first)
2. Cleanliness check
3. Test + benchmark additions: golden parity rows, single-step rows, trajectories (class T), the IK FK-round-trip and
   unit-quaternion invariants, reference scenarios, JSON and Debug rows, the Rust tests ported, benches
4. Run benchmarks, recorded against the Rust record (`docs/benchmarks-rust-v-cyrius.md`)
5. Internal review — performance, memory (no allocation in the hot paths), security, throughput, correctness, and a
   surface-parity diff against `rust-old/src/`
6. Cleanliness check — must be clean after audit
7. Deeper tests/benchmarks from audit observations
8. Run benchmarks again — prove the wins
9. If audit heavy → return to step 5
10. Documentation — CHANGELOG, `state.md`, roadmap, the port plan's tracking table
11. Version check — `VERSION` and `cyrius.cyml` (`${file:VERSION}`) in sync
12. Return to step 1

### Task Sizing

- **Low/Medium effort**: Batch freely — multiple items per work loop cycle
- **Large effort**: Small bites only — break into sub-tasks, verify each before moving to the next. Never batch large items together
- **If unsure**: Treat it as large. Smaller bites are always safer than overcommitting
- Each verified milestone part ends with a summary and a request to commit before the next part starts

### Refactoring

- Refactor when the code tells you to — duplication, unclear boundaries, performance bottlenecks
- Never refactor speculatively. Wait for the third instance before extracting an abstraction
- Refactoring is part of the work loop, not a separate phase. If a review (step 5) reveals structural issues, refactor before moving to step 6
- Every refactor must pass the same cleanliness + benchmark gates as new code

## Key Principles

### Porting and reference

- **Everything ports.** Every Rust module, feature, test, doc example, benchmark and example gets a Cyrius
  counterpart, and nothing is dropped or deferred. If something seems to have none, grep `lib/`, the Cyrius docs and
  the sibling ports' `src/` first, and **compile a probe on the installed toolchain** before calling it a language
  limitation; then show the evidence and ask.
- **Cyrius-native, not Rust-shaped.** Rust is the functional spec, not the design. Port each capability the way a
  Cyrius library builds it, using stdlib and sibling idioms rather than Rust's mechanics, and record the Cyrius form in
  an ADR.
- **The Rust code is frozen.** `rust-old/` is never edited and never re-released. Where its behaviour is wrong, the
  port does it right, and an ADR 002 row records the difference.
- **Accuracy is the reference** (ADR 001).
  - The correctness bar is the accurate value of the source's algorithm at its precision (every operation and
    transcendental correctly rounded), within the tolerance class the port plan (§6) assigns.
  - Two implementations must agree on every row: the Python model (`scripts/oracle/gen.py`, written from the Rust
    text before the Cyrius module) and the Cyrius port.
  - **No Rust in the tooling**: no cargo step, no Rust crate, no Rust binary.
- **glam's scalar path is the spec for 3D math** (D15). Every vector, quaternion and matrix operation in
  `src/vecmath.cyr` and in `scripts/oracle/glam.py` cites its glam 0.29.3 source file and line, and follows that
  order. Never glam's SSE2 / NEON order, and never an algebraic equivalent.
- **Transcribe stateful, iterative and order-sensitive code exactly**: same operation order, caps, tolerances and tests
  as the source. This covers FABRIK's passes and reachability test, the two-bone fallbacks, the fatigue model's two
  regimes, the gait controller, `chain_to_root`'s cycle guard, the hull, float sums' order and `−0.0` seed, and
  `total_cmp`'s order. An algebraically equal rewrite is not a transcription.
- **Rust NaN semantics are load-bearing.** Use the port's `_shar_min` / `_shar_max` / `_shar_clamp`, which are Rust's.
  The stdlib's `f64_min` / `f64_max` / `f64_clamp` and their f32 forms give the same values since cyrius 6.7.21; the
  port's stay because the transform renames them and they carry the f32 convention.
- **Stdlib-first.** Use the Cyrius stdlib (math, sakshi, log, bayan, freelist, …) for everything it provides. Where it
  falls short, use a local stand-in marked `UPSTREAM(Ln)` with a ledger row, and file the gap upstream with the
  numbers that show it (port plan §10).
- **Accuracy over glibc parity.** Transcendentals are correctly rounded and give the same bits on every target. Never
  pick a primitive because it matches glibc's bits.

### The two tiers

- **Only the f32 tier is written by hand.** `src/f64/` and the transformed tests and benches come from
  `scripts/gen_f64.py`; fix the f32 source or the transform, never the output. Where the two precisions differ in
  definition, the difference is a hand-written helper pair in `src/mathx.cyr` (`_shar_` / `_shar64_`: glam's
  `acos_approx` for `slerp`, D15), which the transform reaches by its renaming; no function is an exception.
- **A name a shared file defines without an f64 twin stays as it is** in the f64 tier (`shar_sb_on`, `_shar_jw_key`,
  `SharError`); one with a twin (`_shar_jw_num` / `_shar64_jw_num`) is renamed. `gen_f64.py --self-test` checks both.
- **Comments in an f32-tier file and its suite** are transformed too: "f32" becomes "f64" except in a file name or a
  path (after a `-` or `/`, or before a `/`). A suite names no precision where it matters, and every test holds in
  both tiers (find EPSILON by halving rather than writing it).
- **f32 conventions** (they keep the transform mechanical; port plan §0.3):
  - every float literal is `f32_from(<decimal>)`, a typed `f32` local or global, or a generated bit pattern (D9);
  - every f32 result is returned as its bits in an `i64` (Cyrius took `: f32` return types at 6.7.23; the public
    signatures change at 3.0, ADR 002 row 1), and every caller binds it with `var r: f32 = …`. The `# f32` marker ends a
    one-line signature (`fn …(…): i64 {  # f32`), which the transform rewrites to `: f64`; it refuses the marker on a
    wrapped signature, so shorten the parameters instead;
  - every transcendental goes through `_shar_cr_<fn>f` (`src/crf32.cyr`);
  - widen only with `f32_to`, and only inside the math shims: an f32 assigned or passed to an f64 widens by itself,
    without a word, and in the f32 tier an unintended widening is a bug;
  - the f64 islands (allometry's power laws, the bridges, bioenergetics) are written in f64 from the start and call
    the f64 tier's own names (`_shar64_*` helpers, `_shar64_cr_*`, `SHAR64_*` constants), which the transform never
    renames, so an island reads the same in both tiers. Rust's `as f64` / `as f32` between an island and f32 code are
    `_shar_widen` (exact) and `_shar_narrow` (round to nearest), the only crossings an f32-tier module may write;
  - names are `shar_` / `Shar` / float `SHAR_`; enum members, error codes and integer constants are shared `SHAR_*`.
- **f32 hygiene.** An f32 left operand reads the low 32 bits of a right operand that is an f64 variable or an integer
  (`x * h` with h: f64 0.5 is 0, and only warns). A float literal there is converted, but write `x * f32_from(0.5)`,
  which the transform reads. `const K: f32 = 1.5` takes a literal, never a call; the constants stay typed global `var`s
  until 3.0.
- **Write a formula as one expression.** Floats stay in registers within an expression and go through memory at every
  `var` (cyrius 6.7.23), so a chain of one-operation locals takes about half as long again. Give a name to a load, a
  call's result and a value used twice, and leave the rest in the expression, with the source's grouping: parentheses
  wherever its order is not the operators' own.

### Benchmarks and tests

- **Never skip benchmarks.** Numbers don't lie, and the benchmark record is the proof. Speed is measured, not gated.
- **Tests + benchmarks are the way.** The coverage target is 80%+ (`cyrius coverage --exec`).
- **Own the stack.** If an AGNOS library wraps an external capability, depend on the AGNOS library. Where an AGNOS
  library cannot serve yet, carry a stand-in and file the gap (hisab had no f32 value-type tier until 3.6.0: D16, L8).
- **No magic.** Every operation is measurable, auditable, traceable.

### Cyrius forms of the Rust rules

- **Enums are append-only**, with explicit values that are never renumbered; this is the Cyrius form of
  `#[non_exhaustive]`. Variant names are global, so they carry the `SHAR_` prefix. Property functions `match` with an
  `_ =>` arm.
- **`#must_use` on all pure functions**, plus `#pure` where it applies.
- **`#inline` on hot paths** where a benchmark shows it helps.
- **Every public type has JSON codecs and a round-trip test** (the Cyrius form of "every type is Serialize +
  Deserialize"): hand-written, byte-identical to serde_json, with glam's array shapes (D6).
- **`str_builder` into caller buffers over temporaries** (Rust's "`write!` over `format!`").
- **Borrow pointers over copies.** State is passed as `p: *T` and called with `&x`, because a by-value struct over
  8 B is a copy. Vector-layer results go through out pointers; an out pointer may alias an input, so every input is
  read before any output is written.
- **Strided record arrays and direct indexing over `hashmap`** (Rust's "Vec arena over HashMap"). Never iterate a
  `hashmap`: its seed is random per process.
- **Bundles for optional stacks.** `[lib]` is the f32 tier with `soorat` and `logging` (DCE drops what a consumer
  never calls); `[lib.bio]` adds `bioenergetics` on rasayan. `[lib.f64]` and `[lib.bio64]` are the same lists in the
  f64 tier, and `[lib.dual]` takes both tiers; `gen_f64.py` writes those three from `[lib]` and `[lib.bio]`.

### Logging, errors and memory

- **No aborts in library code.** `src/` never uses `+?`, `-?` or `*?` (they exit the process), `assert_fatal`,
  `panic`, `unwrap` or `result_unwrap`. Errors return a value-form `Result` with a `SHAR_ERR_*` code; the detail goes
  into a level-gated sakshi event.
- **Results through out-pointers.**
  - A wide result fills the caller's `out: *T`, and the function returns a value-form `Result`. Never return a freshly
    allocated record in the payload.
  - Owned data (skeletons, bodies, poses, world transforms, IK chains, gaits, morphologies, the soorat structures)
    lives in freelist-owned record arrays with `shar_<type>_drop`, names in the owner's string arena, and growth that
    returns `SHAR_ERR_OUT_OF_MEMORY` instead of aborting (D8).
  - No `vec_push` in `src/`: it aborts the process when an allocation fails.
- **Every freelist block goes through the allocation hook**: `_shar_alloc` / `_shar_free` (`src/owned.cyr`), never
  `fl_alloc` / `fl_free` directly (the gates refuse it). The suites fail allocations through it: a function whose doc
  promises something on out of memory ("out untouched", "nothing kept", "unchanged") gets a case in its module's
  suite, swept by `tests/oom_sweep.cyr` with every allocation failing in turn.
- **No allocation in the hot paths** — FK, `Body` update, both IK solvers, gait and fatigue updates, muscle force.
  `WorldTransforms` is caller-owned and reused; IK scratch comes from the shared work-table pool (D8:
  `_shar_scratch_take` / `_shar_scratch_give` in `src/owned.cyr`), and every claim is given back on every return path
  (the parity harness fails an IK row that leaves a slot claimed). The global heap never frees.

### Float hygiene (both tiers)

- Bind every builtin or call result to a typed local (`: f32` / `: f64`) before using it in an operator or comparison.
- The left operand decides the operator's type. Write `0.0 - x` / `x * 2.0` (f64) or `x * f32_from(2.0)` (f32),
  never `0 - x` / `2 * x`.
- Wherever Rust writes a negation `-x`, write unary minus on a typed float, never `0.0 - x`. For x = +0, Rust's `-x`
  is −0 but `0.0 - x` is +0, and a zero's sign shows in class A rows and in JSON.
- Never put hex in a `const`: it is an integer. Write float bit patterns as a typed `var`.
- No exponent notation in literals; it is a compile error at the pin, which prints the positional form. Generated files
  write decimals positionally.
- **Never test a float for truth** (`if (x)`, `!x`): it tests the raw bits, so −0.0 is true. Compare explicitly.
- **Never use `%` on float values.** It takes the integer remainder of the bit patterns, with a warning. Use
  `_shar_rem_euclid` (gait's cycle position), which is the stdlib's exact one.

### Field addresses (port plan §0.3; probe P0)

- **`&p.f` is refused** for a field, so a pointer to a nested struct field (a bone's `rot`, a muscle's
  `origin_offset`) comes **only from the generated `_shar_<type>_<field>_at(p)` helpers** (`src/layout_data.cyr`,
  written by `scripts/oracle/layout.py`). A record in an array comes from `_shar_<type>_at(base, i)`, or
  `_shar_<type>_item_at` where that name is already a field helper's (`_shar_joint_limits_item_at`).
- **`p + n` on a typed pointer steps `n · sizeof(T)`, not n bytes.** A typed `*SharBone` plus a byte offset lands in
  another bone, silently, and `--bounds` does not catch a write that stays inside the heap. Never add a byte offset to
  a typed pointer by hand.
- The layout test checks every generated offset in every gate run, by writing through the field and reading at the
  offset.
- A file that includes `src/layout_data.cyr` or `src/layout_shared_data.cyr` (a suite, a bench, a probe) includes
  `[lib]`'s whole list before them, in `[lib]`'s order: the helpers name every module's structs, so each new module
  joins every such include list (layout.py's generated tests take the list itself). A file that takes `[lib.bio]`
  (`src/layout_bio_data.cyr`) includes `lib/rasayan.cyr` first, then `[lib.bio]`'s whole list, as its consumer does.
- `[lib.bio]` names no rasayan type, so `cyrius distlib` checks its bundle alone: `SharBioenergyState` is sharira's
  declaration of rasayan's `RyBioenergyState`, and `shar_metabolic_coupling_energy` hands rasayan its address untyped
  (a typed pointer of another struct is a compile error).

### Toolchain workarounds (open issues at the pin; port plan §1.2)

- An attribute (`#must_use`, `#inline`) directly before a `var` or `const` is dropped with a warning; put it on the fn.
- `#inline` takes at most 6 parameters (`*T` among them) and 64 tokens, with `if` / `else`, early returns and locals
  (since 6.7.23; probe P9); a function past that is not inlined, with a warning, which fails the warning-free rule. On
  the address helpers and the small vector functions it was tried and measured no gain (port-parity.md §53).
- Never `alloc_reset`.
- A struct is never a `Result`'s payload (a compile error): fill the caller's out pointer. No closures in `src/`, since
  a captured float is untyped.
- Struct fields can be arrays since 6.7.22. The public structs keep their named fields (`SharMat4` as four `SharVec4`
  columns) until 3.0.
- A generic call that infers its type from a float field computes on the field's bits until cyrius 6.8.0
  (`addf(p.x, p.y)`; `addf<f32>(…)` is right), and a generic function has one name; the f64 tier stays generated.

### Generated data, names and build

- **Constants and tables are generated, never typed by hand.** They come from rust-old's source text: every `const`,
  every `Default`, preset and literal-built constructor, and the preset skeletons' bone tables. `gen.py` writes them,
  and `--check` proves them current. A preset's `vec!` of float literals is one generated array per tier
  (`SHAR_…: f32[N]`, `SHAR64_…: f64[N]`, `_SHAR_…_LEN`), copied into its records whole. A field-name list too long
  for one line is a generated `u8[N]` array in the module's data file (`gen.py`'s `MODULE_FIELDS`): Cyrius joins no
  adjacent string literals.
- **Names.** Public names carry a written prefix (D4): `shar_*` fns, `Shar*` structs, `SHAR_*` constants, enum
  members and error codes; `_shar_` for private helpers. The f64 tier uses `shar64_` / `Shar64` / `SHAR64_` /
  `_shar64_`. Never `sr_` (soorat's) or `shr_` (shravan's).
- Build with `cyrius build`, not raw `cat file | cc5`; the manifest auto-resolves deps.
- Source files only need project includes; the stdlib auto-resolves from `cyrius.cyml`.
- `var buf[N]` = N **bytes**, not N entries.
- **`>>` is the logical shift and `>>>` the arithmetic one** (probe P1; port-parity.md §0.2), the reverse of Java's
  and JavaScript's. Rust's `u64 >>` (morphology's hash) is Cyrius `>>`; Rust's `i64 >>` is `>>>`. A wrong one
  changes the result silently. Wrapping `+` / `*` are the low 64 bits, and `/` truncates toward zero, as in Rust.

## DO NOT

- **Do not commit or push** — the user handles all git operations (commit, push, tag); this includes `git add`,
  `git mv` and anything else that stages
- **NEVER use `gh` CLI** — use `curl` to GitHub API only
- **Do not modify or delete `rust-old/`** — it is the functional spec, read as text, until the port is done; the
  maintainer deletes it then. No Rust fixes, no Rust releases, and never compile or run it
- **Do not add Rust to the tooling** — no cargo step, crate or binary in `scripts/` or the gates (ADR 001)
- **Do not edit `src/f64/`** or the transformed tests and benches — regenerate them with `gen_f64.py`
- **Do not drop or defer Rust functionality** — everything ports
- Do not modify `lib/` files (vendored stdlib / dep snapshots)
- Do not hardcode toolchain versions in CI YAML — `cyrius = "X.Y.Z"` in `cyrius.cyml` is the source of truth
- Do not widen a parity tolerance class to make a row pass
- Do not add unnecessary dependencies — keep it lean
- Do not abort or panic in library code
- Do not break backward compatibility without a major version bump
- Do not skip benchmarks before claiming performance improvements
- Do not skip tests before claiming changes work
- Do not commit `build/`, `tests/golden/` (generated; its digests are committed) or `rust-old/target/`

## Documentation Structure

```
Root files (required):
  README.md          — quick start, features, dependency stack, consumers, license
  CHANGELOG.md       — per-version changes (Added/Changed/Fixed/Removed)
  CLAUDE.md          — this file (development process, principles, DO NOTs)
  CONTRIBUTING.md    — fork, branch, cleanliness check, PR workflow
  SECURITY.md        — supported versions, scope, reporting
  CODE_OF_CONDUCT.md — Contributor Covenant
  LICENSE            — GPL-3.0-only

docs/:
  development/sharira-port-plan.md — the port plan of record
  development/state.md             — live state
  development/roadmap.md           — the port, then the post-port releases
  development/port-parity.md       — measured parity baselines and probe results (M0 steps 8–9)
  benchmarks-rust-v-cyrius.md      — Rust vs Cyrius benchmark record
  adr/NNN-title.md                 — architectural decision records (template.md)
  architecture/                    — module map, data flow, non-obvious constraints
  guides/                          — task-oriented how-tos
  examples/                        — runnable Cyrius examples (M7)
rust-old/                          — the frozen Rust 1.2.0 crate, its docs, benchmarks, scripts and CI
```

## CHANGELOG Format

Follow [Keep a Changelog](https://keepachangelog.com/):

```markdown
# Changelog

## [Unreleased]
### Added — new features
### Changed — changes to existing features
### Fixed — bug fixes
### Removed — removed features
### Performance — benchmark-proven improvements (include numbers)

## [X.Y.Z] - YYYY-MM-DD
### Added
- **module_name** — what was added and why
```

Rules:
- Every PR/commit that changes behavior gets a CHANGELOG entry
- Performance claims MUST include benchmark numbers
- Breaking changes get a **Breaking** section with migration guide
- Group by module when multiple changes in one release
- Link to ADR if a change was driven by an architectural decision
