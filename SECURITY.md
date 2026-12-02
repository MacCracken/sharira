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

This policy covers the `sharira` crate and its published API. Vulnerabilities
in dependencies should be reported to the respective upstream projects (and
flagged here if they affect sharira users).

## Supported Versions

| Version | Supported |
|---------|-----------|
| 1.2.x | Yes |
| < 1.2 | No |

## Design Principles

- **Zero unsafe** — no `unsafe` blocks anywhere in the codebase
- **No unwrap/panic** — all error paths return `Result` or safe defaults
- **No I/O** — pure computation library, no network or filesystem access
- **Minimal dependencies** — hisab (math; only its `transforms`, `geo`, `num` modules), serde, thiserror, tracing; optional tracing-subscriber (`logging`) and rasayan (`bioenergetics`)
- **Supply chain** — `cargo audit` and `cargo deny` in CI on every push; the license allowlist contains only licenses present in the graph

## Untrusted Input

Every public type derives `Deserialize`, so structures can arrive from
untrusted data. Known hazards and their mitigations:

| Area | Hazard | Mitigation |
|------|--------|------------|
| `skeleton` | Parent cycles, missing / duplicate / out-of-order bones, NaN or negative lengths and masses | `Skeleton::validate()` rejects them; `chain_to_root` and `IKChain::from_skeleton` stop after visiting every bone, so a cycle cannot loop forever |
| `joint` | Inverted (`min > max`) or NaN axis limits — `f32::clamp` panics on these | `AxisLimit::clamp` orders the bounds and treats a NaN bound as unbounded; never panics |
| `ik` | Short `joints` vectors, chains that are not parent → child, non-finite targets | Bounds-checked access; such chains and targets return `None` |
| `muscle`, `fatigue`, `gait`, `bioenergetics` | NaN / negative timesteps and activations poisoning state | NaN treated as 0 or ignored; non-positive timesteps are no-ops; pools and activations stay in [0, 1] |
| `muscle` | Exponential tendon force overflowing to infinity | Linear region above 3.3% strain keeps the force finite |
| `kinematics` | Very large sparse `BoneId`s | Lookup table bounded by the `u16` ID space (≤ 65 536 entries) |
| `logging` | Double initialization when the host already installed a subscriber | `init()` never panics; `try_init()` reports it |

## Disclosure

We follow coordinated disclosure. Once a fix is released, we will publish a
security advisory crediting the reporter (unless anonymity is requested).
