# Architecture overview

sharira 2.x is a flat Cyrius library: one global namespace, every public name prefixed (`shar_`, `Shar`, `SHAR_`;
`shar64_`, `Shar64`, `SHAR64_` in the f64 tier), and no library file including another. The bundles in `cyrius.cyml`
list the files in dependency order; `src/main.cyr`, the `build/sharira` binary's entry, takes `[lib]`'s list (written
there by `gen_f64.py`), so the gates build and vet the whole library through it. The Rust crate 1.2.0 (`rust-old/`)
is the functional spec; the Rust-era overview is `rust-old/docs/architecture/overview.md`.

## Module map

```
the shared layer (both precision tiers, never transformed)
├── constants            generated: every scalar const of 1.2.0's source, per tier (gen.py)
├── crmath_data, crmath  vendored: kimiya's correctly rounded binary64 exp, ln, pow, sin, cos, sincos, acos, atan2
├── crf32                the binary32 primitives, each the binary64 one narrowed with its midpoints settled
├── mathx                Rust's NaN semantics (min, max, clamp), powi in compiler-rt's order, exact casts and remainder
├── error                SharError and the SHAR_ERR_* codes, Display and Debug text, shar_sb_on
├── fmtf                 vendored: the shortest f32 and f64 decimal text (selah's)
├── logging              SHARIRA_LOG, shar_log_init / try_init, the event helpers (sakshi + lib/log)
├── json, debug          serde_json's text both ways (bayan's tree), and Rust's {:?} layout
└── owned                SharArray (record arrays), SharArena (names), the IK scratch pool
the f32 tier (written by hand; src/f64/ holds the generated f64 tier, the same modules, since 2.1.0)
├── vecmath              glam 0.29.3's scalar path: SharVec2/3/4, SharQuat, SharMat3/4, by pointer, out pointers
├── skeleton, joint, pose            bone hierarchies, joints and their limits, sparse joint rotations
├── preset, allometry, morphology    body plans, allometric skeletons (an f64 island), anatomical variation
├── kinematics, body                 FK into reused world transforms, the body aggregate
├── ik                               chain geometry, two-bone and FABRIK solvers
├── muscle, fatigue                  the Hill model and activation, the three-compartment fatigue model
├── gait, biomechanics               cycles, presets, the controller; center of mass, GRF, the hull, ZMP, stability
├── bridge                           impetus / ushma / dravya conversions (an f64 island)
├── soorat                           the soorat visualization structures
└── bioenergetics                    the rasayan coupling ([lib.bio] only)
beside them: <module>_shared (hand-written: the enums and field names both tiers share); generated, <module>_data
(preset literals) and layout_*_data (each nested field's address helper, since `&p.f` is refused)
```

## Bundles

| Bundle | File | What it holds |
|---|---|---|
| `[lib]` | `dist/sharira.cyr` | the shared layer and the f32 tier, soorat and logging included |
| `[lib.bio]` | `dist/sharira-bio.cyr` | `[lib]` plus bioenergetics, on rasayan 2.0.1 |
| `[lib.f64]` | `dist/sharira-f64.cyr` | the shared layer and the f64 tier, as `[lib]` |
| `[lib.bio64]` | `dist/sharira-bio64.cyr` | `[lib.f64]` plus bioenergetics, on rasayan 2.0.1 |
| `[lib.dual]` | `dist/sharira-dual.cyr` | both tiers, the shared layer once |

With `dce = true` a consumer carries only what it calls; a program on `[lib.dual]` that calls one tier carries none of
the other's code. `gen_f64.py` writes the three f64 lists into `cyrius.cyml` from `[lib]` and `[lib.bio]`.

## Conventions

- **Y-up world**, ground plane y = 0, SI units (m, kg, N, s, rad).
- A bone's **origin** is its proximal joint: `local_position` places it in the parent's frame, `local_rotation`
  orients it. Its **direction** is inferred: toward its children, else along its own offset, else +Y.
- Bones are stored **parents first**; a bone stored at the index of its ID is found in O(1).
- An f32 result is returned as its bits in an i64 and bound to a typed `f32`.
- A function that builds or computes a structure writes it through an out pointer; inputs are read before outputs are
  written, so an out pointer may alias an input.

## Data flow

```
BodyPlan + mass ──► allometry / morphology ──► SharSkeleton ──► SharBody (+ pose, joints, muscles)
                                                     │                │
                                                     ▼                ▼
                                    shar_forward_kinematics ──► SharWorldTransforms (a Mat4 per bone)
                                                                      │
        ┌──────────────────────┬──────────────────────┬──────────────┼──────────────────────┐
        ▼                      ▼                      ▼              ▼                      ▼
   ik (poses back)      biomechanics (CoM,      soorat (segments,  bridge (impetus,    gait / fatigue /
                        GRF, hull, ZMP)         markers)           ushma, dravya)      muscle (time steps)
```

## Memory

- **Owned structures** keep each Rust `Vec` as a `SharArray` (a freelist block of fixed-stride records, doubling from
  8) and their names in a `SharArena` (chunks whose bytes never move, so a record holds a plain pointer). Growth that
  can't be had returns `SHAR_ERR_OUT_OF_MEMORY` and leaves the structure as it was. `_drop` gives everything back.
- **Every freelist block passes one hook,** `_shar_alloc` / `_shar_free` (`src/owned.cyr`). The suites turn it on to
  fail each allocation in turn and count the blocks still held (`tests/oom_sweep.cyr`), so every documented
  out-of-memory promise is tested in both tiers. Off, it is a call, a load and a branch.
- **The hot paths allocate nothing per call:** FK into transforms the caller reuses, the body update, both IK solvers
  (their scratch from an 8-slot pool claimed by atomic compare-and-swap and given back on every return), the gait and
  fatigue updates, muscle force.
- **Text** goes into a caller's buffer through `shar_sb_on`, which never grows.
- **Nothing aborts.** No `+?`, `vec_push`, `panic` or `assert_fatal` in `src/`; failures are `Result` values.

## Numbers

Every f32 operation rounds as 1.2.0's code rounds it, in 1.2.0's order (glam's scalar path for the vector layer,
compiler-rt's for `powi`, the source's own for sums and solvers). Every transcendental is correctly rounded at its
operand's precision, so a result is the same bits on x86_64, aarch64 and Windows. Rust's NaN rules for `min`, `max` and
`clamp` and the sign of every zero are kept.

## Two tiers

The f32 tier is written by hand. `scripts/gen_f64.py` transforms it, its tests and its benches into the f64 tier
(`shar64_*`, `Shar64*`): one source, two precisions, checked to compile warning-free in every gate run. Where the two
differ in definition (glam's `acos_approx` in `slerp`), the difference is a hand-written helper pair in `mathx`. The
shared layer, the enums, the error codes and integer constants (`SHAR_*`), logging and the IK scratch pool serve both
tiers once. `docs/guides/precision.md` says which tier a consumer wants.

## Verification

- **The reference** is Python and MPFR (`scripts/oracle/`): each module's formulas transcribed from 1.2.0's text and
  evaluated with every operation and transcendental correctly rounded. No Rust is ever run (ADR 001).
- **The golden corpus** (321,910 rows, both tiers) is replayed by `tests/parity.tcyr` on x86_64 ELF, under bounds
  checking, on Windows PE and on aarch64, at 0 ulp; its digests are committed and `gen.py --check` keeps it current.
- **The suites** port all 244 of 1.2.0's tests, and `surface_parity.py` checks every Rust public item has its Cyrius
  name; the fuzz harness covers every reader of untrusted input and skeleton building from arbitrary bone tables.
- **Class F** measures what the reference changes from 1.2.0's own bits (class F (1)) and what the f64 tier changes
  from the f32 tier on the same inputs (class F (2)); probe P6 measures what f32 costs in typical use, on the library
  in both tiers (ADR 005).
- `scripts/gates.sh` runs all of it, with fmt, lint, docs, coverage, both examples on three targets and the audit.

Non-obvious constraints a reader can't derive from the code are numbered notes beside this file
([README](README.md)); decisions are [ADRs](../adr/).
