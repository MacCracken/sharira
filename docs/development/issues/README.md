# Issues — sharira

sharira's issues folder, as every project in the ecosystem keeps one. What sharira raises in another repository is
filed **in that repository** (its `docs/development/issues/` or `proposals/`), where its maintainers read it; this
folder records where each request went. A draft waits here only until it is filed, and
`python3 -I -B scripts/upstream_ledger.py --check` fails while a draft here is named by no ledger row (port plan §10).
sharira's own issues are added here in the target repository's format. A closed one moves to `archived/`, with what
closed it.

**Every request in the tables below has been answered** (checked 2026-12-24 at cyrius 6.7.24, hisab 3.6.0 and ganita
1.5.1): each file named is in its repository's `archived/` folder now, and the port plan's §10 names the release that
answered it and what sharira did. The tables are kept as they were filed. One draft is still to be filed, the
static-data advisory's.

## Filed at M0 part 3c (2026-12-02)

Each was verified on cyrius 6.7.18 (x86_64; P0, P1 and P2 also on aarch64 and PE), hisab 3.5.0 and ganita's open
issue. Before filing, every target was checked for an existing sharira section and for the same ask in the file, its
archived siblings, and every sibling repo's pending drafts. Each section stands alone: it cites only text that is
upstream or a file in a repository.

| Request | Filed in | What sharira added | Ledger |
|---|---|---|---|
| new issue: `&x + offset`, the refusal's advice, is wrong for a `*T` | cyrius `docs/development/issues/2026-12-02-field-offset-advice-is-wrong-for-a-typed-pointer.md` | `p + 40` lands 40 records on and `&p + 40` on the stack, both silently; the repro overwrites bone 40 under `--bounds`. Asks for `offsetof(T, f)` or `&p.f` for nested fields, a correct message, and two warnings | L7 |
| new issue: an f32 value-type vector tier in glam's order | hisab `docs/development/issues/2026-12-02-no-f32-value-type-vector-tier.md` | four private layers (impetus, pravash, sharira, soorat), three in glam's order; what `hisab_alloc_scope` solves and what it doesn't | L8 |
| new issue: generics refuse `f32` | cyrius `docs/development/issues/2026-12-02-generics-refuse-f32-type-argument.md` | jantu's issue (marked filed in jantu's folder), with a Placement and a Related line, and sharira's section: glam defines `slerp` differently by precision | L5 |
| section | ganita `docs/development/issues/2026-11-09-correctly-rounded-exp-sin-cos-hypot.md` | all eight functions at binary32; P3's midpoints (ln 8 and acos 2 new; sin, cos and exp match jantu's scan); 13 of 22 misrounded by plain narrowing; the `atan2f` subnormal tie case; P9's costs | L1 |
| section | cyrius `docs/development/proposals/2026-12-02-exact-f64-fmod-and-rem-euclid.md` | gait's `rem_euclid(1.0)`, a second strict-range caller after mastishk's `wrap_24`, reachable at binary32; P2's 10⁶ pairs per precision, about 10⁵ of them on the `|y|` edge | L2 |
| section | cyrius `docs/development/issues/2026-11-11-f64-min-max-drop-nan-only-as-first-operand.md` | 1.2.0's counts; 45 of 624 rows; `as u16`; the f32 surface; `f32_total_cmp` / `f64_total_cmp` | L3 |
| section | cyrius `docs/development/issues/2026-11-15-f32-returns-consts-and-f16.md` | ~31 f32-returning functions and 9 constants; an untyped binding multiplies the bits as integers, silently | L6 |
| section | cyrius `docs/development/proposals/2026-12-02-inline-fixed-array-struct-fields.md` | `Mat4` and the soorat bridge's `[f32; 3]`; the field-store bug at 12 bytes of f32; open question 1 for nested fields | L9 |
| section | cyrius `docs/development/proposals/2026-12-02-data-carrying-enum-variants.md` | `ShariraError`'s six `String` variants; what codes lose | L10 |
| section | cyrius `docs/development/issues/2026-11-11-no-stable-sort.md` | `GaitController::new`, where the order of equal speeds is API | L11 |
| section | cyrius `docs/development/issues/2026-11-09-field-store-of-struct-call-copies-a-field-argument.md` | reproduced with packed f32 fields (12 bytes), on three targets (P0) | — |
| section | cyrius `docs/development/issues/2026-11-11-inline-refuses-small-numeric-helpers.md` | `#inline`'s exact limits; a call costs about 3 ns; no new ask | — |
| section | cyrius `docs/development/issues/2026-11-11-struct-values-and-f64v4-lanes-cost-in-pair-loops.md` | the disassembly: about 11 instructions per float operation; `Mat4 * Mat4` 111 ns at either precision; FK 12× Rust | — |

## Filed at M1a part 3a (2026-12-02)

| Request | Filed in | What sharira added | Ledger |
|---|---|---|---|
| section | cyrius `docs/development/issues/2026-11-13-derive-debug-and-shortest-float-digits.md` | serde_json's f32 and f64 text, 25,424 values byte for byte on three targets with `src/fmtf.cyr` (selah's, vendored); the `mpfr_set_str` / `mpfr_subnormalize` pitfall in a reference model; no new ask | L12 |

## Filed at M2b part 2 (2026-12-03)

Checked first against cyrius's open and archived issues and proposals, and every sibling's drafts: no request asks for
a fixed-precision printer; the shortest-digits issue (L12's) only names `fmt_float_buf` as the printer it is not.

| Request | Filed in | What sharira added | Ledger |
|---|---|---|---|
| new issue: `fmt_float_buf` is not Rust's `{:.N}` | cyrius `docs/development/issues/2026-12-03-fmt-float-buf-is-not-rusts-fixed-precision.md`, with `repros/2026-12-03-fmt-float-buf-fixed-precision.cyr` | the four differences measured (`{:.0}` writes a point, a signed `nan`, exponent form from 1e20, zeros past 18 decimals); asks for an exact printer beside the shortest one | L17 |
| section | cyrius `docs/development/issues/2026-11-02-memcpy-memset-byte-loops-dominate-frame-copies.md` | `add_bone`'s two 72-byte record copies, 244 ns against 30 ns as words: more than half of `allometric_skeleton_biped_70kg`'s 8.3 µs; no stand-in | — |

## Drafted at M4 part 3 (2026-12-03), waiting to be filed

| Request | To file in | What it shows | Ledger |
|---|---|---|---|
| new issue: the large-static-data advisory counts initialized read-only tables | cyrius `docs/development/issues/`, from this folder's `2026-12-03-large-static-data-advisory-counts-read-only-tables.md` | sharira's `[lib]` (88,672 B, 68,410 of it vendored tables) and rasayan 2.0.1's bundle (with its own copy of kimiya's exp and ln tables) cross 131,072 B together; asks to count `.bss` only or report tables apart | "Also filed" |

## sharira's own, open

None. An issue sharira repairs itself is listed here while it is open.

## Closed, in `archived/`

| Issue | Closed | By |
|---|---|---|
| [`2026-12-05-freelist-has-no-allocation-failure-hook.md`](archived/2026-12-05-freelist-has-no-allocation-failure-hook.md) (drafted at P(-1) part 4b, never filed) | 2026-12-24, sharira 2.2.0 | cyrius 6.7.21's `fl_fail_after`, `fl_live_count` and `fl_allocator`; sharira's hook stays, since a sweep needs a failure that happens once |
| [`2026-12-23-bone-yield-strength-puts-apparent-density-into-an-ash-density-fit.md`](archived/2026-12-23-bone-yield-strength-puts-apparent-density-into-an-ash-density-fit.md) (found by dravya 2.1.0) | 2026-12-24, sharira 2.2.0 | Carter & Hayes's strength, 68 ρ² MPa, in both tiers (ADR 002 row 24) |

## Pending elsewhere on 2026-12-02, on the same files (not sharira's to file)

Other ports drafted sections for these files on 2026-12-02 and have not filed them. sharira's sections went in without
them. Where one of theirs now repeats an ask sharira's section makes, it can say "as above" when it is filed:

| Target | Pending drafts | Overlap with sharira's filed section |
|---|---|---|
| ganita's correctly rounded tier | bodh, jivanu, jantu, sangha | jantu's asks for binary32 exp, log1p, sin, cos and pow; sharira's covers all but log1p |
| cyrius's float surface (min / max) | bodh, jivanu, jantu, sangha | jantu's asks for the f32 surface, which sharira's section now lists |
| cyrius's fmod proposal | jantu | jantu's asks for f32 forms, which sharira's section now asks too |
| cyrius's `: f32` returns | jantu | — |
| cyrius's `#inline` | jantu | — |
| cyrius's stable sort | bodh, sangha | — |
| cyrius's field-store bug | mastishk, sangha | evidence only |

## Checked and not filed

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
- **cyrius's open-queue list** in `docs/development/issues/README.md` is generated from the files by cyrius's own
  process, so the two new cyrius issues were not added to it by hand.
