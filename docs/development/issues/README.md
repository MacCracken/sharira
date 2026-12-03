# Issues — sharira

sharira's issues folder, as every project in the ecosystem keeps one. It holds what sharira raises in other
repositories, drafted here in the target repository's own format for the maintainer to file. sharira's own issues are
added here in the same format.

Each draft names its target file in its first line. Each one is a request in the port plan's conversion ledger (§10),
on an `UPSTREAM(Ln)` row or in its "Also filed" block. `python3 -I -B scripts/upstream_ledger.py --check` fails on a
draft that the ledger doesn't name. When the maintainer files a draft, its ledger row names the upstream file instead,
and the draft moves to `filed/`.

**Filing order.** Seven of these follow drafts that jantu or mastishk wrote the same day and have not filed yet, so
theirs go first:
- jantu's `2026-12-02-generics-refuse-f32-type-argument.md` is a new issue, and sharira's L5 addendum is its first
  section;
- jantu's sections on the correctly rounded tier, the fmod proposal, the float surface, `: f32` returns and `#inline`,
  and mastishk's on the field-store bug, come before sharira's on the same files.

## Drafted at M0 part 3c (2026-12-02), not yet filed

All verified on cyrius 6.7.18 (x86_64; P0, P1 and P2 also on aarch64 and PE), hisab 3.5.0 and ganita's open issue.

Addenda to issues or proposals that are already open:

| Draft | Target | What it adds | Ledger |
|---|---|---|---|
| [correctly rounded tier](2026-11-09-correctly-rounded-exp-sin-cos-hypot.addendum.md) | ganita `docs/development/issues/2026-11-09-correctly-rounded-exp-sin-cos-hypot.md` | binary32 at ln, acos, atan2, sincos and pow; P3's midpoints (ln 8 and acos 2 new; sin, cos and exp match jantu's scan), 13 of 22 misrounded by plain narrowing; the `atan2f` subnormal tie case; P9's costs | L1 |
| [exact fmod](2026-12-02-exact-f64-fmod-and-rem-euclid.addendum.md) | cyrius `docs/development/proposals/2026-12-02-exact-f64-fmod-and-rem-euclid.md` | gait's `rem_euclid(1.0)` with 1.2.0's own strict-range compare, reachable at binary32; P2's 10⁶ pairs per precision, about 10⁵ of them on the `|y|` edge, identical on three targets | L2 |
| [Rust float surface](2026-11-11-f64-min-max-drop-nan-only-as-first-operand.addendum.md) | cyrius `docs/development/issues/2026-11-11-f64-min-max-drop-nan-only-as-first-operand.md` | 1.2.0's counts at f32; 45 of 624 rows; `as u16`; and `f32_total_cmp` / `f64_total_cmp` | L3 |
| [f32 generics](2026-12-02-generics-refuse-f32-type-argument.addendum.md) | cyrius `docs/development/issues/2026-12-02-generics-refuse-f32-type-argument.md` (jantu's draft) | still refused on 6.7.18; glam defines `slerp` differently by precision, so generics need a per-type specialization | L5 |
| [f32 returns and consts](2026-11-15-f32-returns-consts-and-f16.addendum.md) | cyrius `docs/development/issues/2026-11-15-f32-returns-consts-and-f16.md` | ~31 f32-returning functions and 9 constants; an untyped binding of a result multiplies the bits as integers, silently | L6 |
| [array fields](2026-12-02-inline-fixed-array-struct-fields.addendum.md) | cyrius `docs/development/proposals/2026-12-02-inline-fixed-array-struct-fields.md` | `Mat4` and the soorat bridge's `[f32; 3]`; the field-store bug at 12 bytes of f32; a nested-struct address beside rule 7 | L9 |
| [data-carrying enums](2026-12-02-data-carrying-enum-variants.addendum.md) | cyrius `docs/development/proposals/2026-12-02-data-carrying-enum-variants.md` | `ShariraError`'s six `String` variants; what codes lose | L10 |
| [stable sort](2026-11-11-no-stable-sort.addendum.md) | cyrius `docs/development/issues/2026-11-11-no-stable-sort.md` | `GaitController::new`, where the order of equal speeds is API | L11 |
| [field-store bug](2026-11-09-field-store-of-struct-call-copies-a-field-argument.addendum.md) | cyrius `docs/development/issues/2026-11-09-field-store-of-struct-call-copies-a-field-argument.md` | reproduced with packed f32 fields (12 bytes), on three targets (P0) | — |
| [inline](2026-11-11-inline-refuses-small-numeric-helpers.addendum.md) | cyrius `docs/development/issues/2026-11-11-inline-refuses-small-numeric-helpers.md` | `#inline`'s exact limits; no out-pointer vector helper qualifies; a call costs about 3 ns (P9) | — |
| [float codegen](2026-11-11-struct-values-and-f64v4-lanes-cost-in-pair-loops.addendum.md) | cyrius `docs/development/issues/2026-11-11-struct-values-and-f64v4-lanes-cost-in-pair-loops.md` | about 11 instructions and 1 ns per float operation, with the disassembly; `Mat4 * Mat4` 111 ns at either precision; FK 12× Rust (P9) | — |

New issues:

| Draft | Target | What it asks | Ledger |
|---|---|---|---|
| [field-offset advice](2026-12-02-field-offset-advice-is-wrong-for-a-typed-pointer.md) | cyrius `docs/development/issues/` | `offsetof(T, f)` or `&p.f` for nested struct fields; a correct message for a `*T`; warnings for `p + k` stored into another pointer type and for `&p + k` (P0; the draft's repro overwrites bone 40 under `--bounds`) | L7 |
| [f32 vector tier](2026-12-02-no-f32-value-type-vector-tier.md) | hisab `docs/development/issues/` | a value-type tier in glam's scalar order, f32 and f64, with correctly rounded trigonometry; sharira, soorat and impetus each carry a private layer (D16) | L8 |

## Checked and not drafted

- **`>>` is the logical shift and `>>>` the arithmetic one** (P1). The guide documents it, with the note that it is
  the reverse of Java's and JavaScript's. sharira's `CLAUDE.md` carries the rule.
- **A default NaN's sign is the target's** (P1: set on x86_64, clear on aarch64). The guide and the stdlib reference
  say so ("its bits are the target's", "a NaN's sign aside"), and Rust leaves it unspecified too.
- **Typed-pointer scaling and the D18 (a) warning** behave as the guide documents. L7 is about the refusal's advice,
  which leads into them; it doesn't ask to change either.
- **`memcpy`'s byte loops** (`issues/2026-11-02-memcpy-memset-byte-loops-dominate-frame-copies.md`). A struct
  assignment of sharira's records costs 3 ns for 52 bytes and 8 ns for 64 (P9), and its hot paths copy nothing
  larger, so sharira has nothing to add.
- **The exponent-literal diagnostic** (`issues/2026-11-16-exponent-literal-diagnostic-never-says-exponent.md`). It
  still reproduces on 6.7.18, and P8 pins the message (*expected ';', got identifier 'e'*). rasayan's issue says
  everything sharira would.
- **The last of two same-named definitions wins** (`issues/2026-11-11-duplicate-fn-across-bundles-last-wins.md`).
  P12's name check finds none shared between rasayan's 1,480 top-level names and sharira's 214, and reruns in every
  gate.
- **Other platforms** (P10). The math layer builds warning-free for AGNOS userspace and the bare-metal kernel target,
  so it needs nothing either one lacks.
- **`vec` aborts on a refused allocation.** sharira's owned data lives in freelist record arrays (D8), and `src/` has
  no `vec_push`.
