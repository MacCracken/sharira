# sharira — Current State

> Refreshed every milestone part. `CLAUDE.md` is preferences/process/procedures (durable); this file is **state**
> (volatile).

## Version

**1.2.0** in `VERSION`, which stays at 1.2.0 until the port's release milestone (M7) sets 2.0.0. The Rust crate 1.2.0
(tag `1.2.0`, `9543df3`) is the last Rust release, and the functional spec for the port.

## Port progress

The plan of record is [`sharira-port-plan.md`](sharira-port-plan.md), with decisions D1–D17 accepted 2026-12-02
(ADR 001): two precision tiers, f32 first; glam's scalar path; no hisab dependency; rasayan 2.0.1 behind
`bioenergetics`.

| Milestone | Status |
|---|---|
| M0 part 1: steps 0–3 (freeze checks, scaffold, repairs, ADRs, manifest) | done 2026-12-02 |
| M0 part 2: steps 4–7 (math check, reference tooling, data and code generation, parity harness) | next |
| M0 part 3: steps 8–10 (three-target baselines, probes P0–P12, upstream drafts) | — |
| M1a–M7 (2.0.0, f32 tier), M8 (2.1.0, f64 tier) | — |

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

- **Cyrius pin**: `6.7.18` (in `cyrius.cyml [package].cyrius`)
- **Reference tooling**: Python 3 (stdlib) plus MPFR (`libmpfr.so.6`) through ctypes, from M0 part 2. No Rust.

## Source

- **Rust spec:** 7,561 lines at `rust-old/`, of which 2,617 are library code; frozen and read as text.
- **Cyrius port:** the scaffold only (`src/main.cyr` and the test, bench and fuzz stubs).

## Tests

The smoke suite has 2 assertions. The Rust test ledger stands at 0 of 244 (236 unit, 6 integration, 2 doc).

## Dependencies

- **stdlib** (`[deps]`): string, fmt, alloc, str, syscalls, io, math.
- **optional**: rasayan 2.0.1 (`[deps.rasayan]`, `bioenergetics`).
- **test stdlib**: assert, bench.

## Consumers

bhava 2.0.0 (Rust, optional `physiology` feature) and kiran use crates.io sharira 1.x. impetus 2.0.0 (Cyrius) has
deferred its sharira bridge until a Cyrius consumer exists. No Cyrius consumer yet.

## Next

M0 part 2:
- **Step 4:** the math check.
- **Step 5:** the Python reference tooling in `scripts/oracle/`: `golden.py`, `mpfr_ref.py`, `glam.py`,
  `libm_model.py`, `rustsrc.py`, `layout.py`, `gen.py`, `cr_verify.py`.
- **Step 6:** data and code generation: `vendor_crmath.py`, `src/crf32.cyr`, `gen_f64.py`.
- **Step 7:** the parity harness.
