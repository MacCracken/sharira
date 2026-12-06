# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in sharira, please report it
responsibly through **GitHub Security Advisories**:

1. Go to the [Security tab](../../security/advisories) of this repository.
2. Click **"Report a vulnerability"**.
3. Fill in the details and submit.

**Do not open a public issue for security vulnerabilities.**

## Response Timeline

| Action | Target |
|---|---|
| Acknowledgement | Within **48 hours** |
| Initial assessment | Within **5 business days** |
| Fix for critical severity | Within **14 days** |
| Fix for high severity | Within **30 days** |
| Fix for moderate/low severity | Next scheduled release |

## Scope

This policy covers the `sharira` Cyrius library (2.x) and its published API in both precision tiers: the bundles
`dist/sharira.cyr`, `dist/sharira-bio.cyr`, `dist/sharira-f64.cyr`, `dist/sharira-bio64.cyr` and
`dist/sharira-dual.cyr`. Vulnerabilities in dependencies (the Cyrius stdlib, rasayan) should be reported to the
respective upstream projects (and flagged here if they affect sharira users).

## Supported Versions

| Version | Supported |
|---------|-----------|
| 2.1.x (Cyrius) | Yes — the current release; fixes land here |
| 2.0.x (Cyrius) | Upgrade to 2.1.x: it adds the f64 tier and changes nothing 2.0 had |
| 1.2.x (Rust, crates.io) | Frozen: the functional spec of the port, never re-released |
| < 1.2 | No |

## Design Principles

- **No aborts** — library code never panics, exits or uses an aborting operator (`+?`, `vec_push`, `assert_fatal`);
  every failure is a `Result` value with a `SHAR_ERR_*` code
- **Bounded memory** — owned structures grow from the freelist and refuse (`SHAR_ERR_OUT_OF_MEMORY`) rather than abort;
  text writers fill a caller's buffer and never write past it; the JSON reader's tree is capped at 128 times its text
- **No I/O** — pure computation; the only input outside the arguments is the `SHARIRA_LOG` variable, and the only
  output is log events (to stderr, at the level it sets)
- **Minimal dependencies** — the Cyrius stdlib, and optionally rasayan 2.0.1 (`[lib.bio]`, `[lib.bio64]`); vendored code (the
  correctly rounded primitives, the float printer, the string escape table) is checked against its source tag in
  every gate run
- **Supply chain** — `cyrius deps --locked` and `cyrius audit` in every gate run and in CI

## Untrusted Input

Every public type has a JSON reader, so structures can arrive from untrusted data. Known hazards and their
mitigations:

| Area | Hazard | Mitigation |
|------|--------|------------|
| JSON readers | Malformed, deep or huge documents; strings that are not UTF-8; integers out of range | serde's rules, refused with `SHAR_ERR_DESERIALIZE`; nesting past 128 levels refused; the tree capped at 128 times the text; every reader fuzzed (`tests/sharira.fcyr`, 50,000 inputs a run) |
| `skeleton` | Parent cycles, missing / duplicate / out-of-order bones, NaN or negative lengths and masses | `shar_skeleton_validate` refuses them; `chain_to_root` and `shar_ik_chain_from_skeleton` stop after visiting every bone, so a cycle cannot loop forever; skeleton building from arbitrary bone tables is fuzzed |
| `joint` | Inverted (`min > max`) or NaN axis limits | `AxisLimit`'s clamp orders the bounds and treats a NaN bound as unbounded |
| `ik` | Chains that are not parent → child, malformed or cyclic chains, non-finite targets | `Ok(0)`, no pose; the solvers give their scratch back on every path |
| `muscle`, `fatigue`, `gait`, `bioenergetics` | NaN / negative timesteps and activations poisoning state | NaN treated as 0 or ignored; non-positive timesteps are no-ops; pools and activations stay in [0, 1] |
| `muscle` | Exponential tendon force overflowing to infinity | Linear region above 3.3% strain keeps the force finite |
| `kinematics` | Very large sparse bone IDs | IDs saturate into the u16 space; the lookup table is bounded by it (≤ 65,536 entries) |
| `biomechanics` | NaN or infinite contact points (1.2.0's hull may panic on them) | dropped before the hull |
| `soorat` | Enum values no Rust type can hold | refused by the builders; the target left as it was |
| `logging` | Double initialization; a `SHARIRA_LOG` value that is malformed or not UTF-8 | `shar_log_try_init` reports it and `shar_log_init` ignores it; a refused value applies `warn` with one warning |

## Disclosure

We follow coordinated disclosure. Once a fix is released, we will publish a
security advisory crediting the reporter (unless anonymity is requested).
