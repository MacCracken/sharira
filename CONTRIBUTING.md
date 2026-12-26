# Contributing to Sharira

Thank you for your interest in contributing to Sharira.

sharira is the Cyrius port of the Rust crate 1.2.0: 2.0.0 is the f32 tier, and 2.1.0 adds the f64 tier, which
completes the port. The Rust 1.2.0 crate is frozen in `rust-old/` as the functional spec, and is not edited. The port
plan, [`docs/development/sharira-port-plan.md`](docs/development/sharira-port-plan.md), records how it was built; new
work follows the [roadmap](docs/development/roadmap.md), one milestone part at a time, in both tiers.
[`CLAUDE.md`](CLAUDE.md) holds the rules.

## Development Workflow

1. Fork and clone the repository
2. Create a feature branch from `main`
3. Make your changes
4. Run the cleanliness check below, then `bash scripts/gates.sh`
5. Open a pull request

## Prerequisites

- The Cyrius toolchain at the version pinned in `cyrius.cyml` (`[package].cyrius`), installed with the upstream
  installer
- Python 3 and MPFR (`libmpfr.so.6`) for the reference tooling in `scripts/oracle/`
- For the three-target gates: `wine` (x86_64 PE) and `qemu-aarch64`
- The sibling checkouts the gates' cross-checks read, beside this one: `../pravash`, `../selah` and `../rasayan`.
  Without one, its check reports "unverified" and the gates fail; CI, which has none of them, leaves those checks to
  the gates

## Cleanliness check

```sh
cyrius deps --locked
cyrius build src/main.cyr build/sharira
cyrius test                 # warning-free, not just passing
cyrius test --bounds
cyrius bench
cyrius audit                # fmt, lint, docs, tests, bench
cyrius coverage --exec      # target ≥ 80 % of functions
```

## Porting a module

1. Write the module's Python model in `scripts/oracle/gen.py` from the Rust text, before the Cyrius code. Its 3D
   math goes through `scripts/oracle/glam.py`, glam 0.29.3's scalar path
2. Write `src/<module>.cyr` in the f32 tier (and any generated `src/<module>_data.cyr`), and add it to `[lib]` in
   dependency order. Never edit `src/f64/`: `scripts/gen_f64.py` writes it
3. Port every Rust test for the module into `tests/<module>.tcyr`, and twin its benchmarks
4. Make the golden rows pass on x86_64 ELF, PE and aarch64
5. Record any divergence from Rust as a row in ADR 002

## Code Style

- `cyrius fmt` — mandatory
- `cyrius lint` — clean
- Doc comments on all public functions (`cyrius doc --check`)
- Public names carry the `shar_` / `Shar` / `SHAR_` prefix; private helpers use `_shar_`. The f64 tier's are
  `shar64_` / `Shar64` / `SHAR64_`
- Enums append-only, with explicit values
- No aborting operations in `src/`; errors are `SHAR_ERR_*` codes in a value-form `Result`
- Nested-field pointers only through the generated `_shar_<type>_<field>_at` helpers
- Logging through the level-gated sakshi helpers, never `println`
- Units in comments: always annotate physical quantities (meters, kg, Newtons, radians)

## Testing

- Module suites in `tests/<module>.tcyr`; the golden corpus through `tests/parity.tcyr`
- Target: 80%+ function coverage (`cyrius coverage --exec`)

## Commits

- Use conventional-style messages
- One logical change per commit

## License

By contributing, you agree that your contributions will be licensed under GPL-3.0-only
(version 3 of the License only).
