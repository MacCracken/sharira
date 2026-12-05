# Sharira

**Sharira** (शरीर — Sanskrit for "body, physical form") — physiology engine for skeletal structures, musculature,
locomotion, and biomechanics, in [Cyrius](https://github.com/MacCracken/cyrius).

Part of the [AGNOS](https://github.com/MacCracken) ecosystem.

> **2.0.0 is the Cyrius port of the Rust crate 1.2.0**: the same modules and formulas, 1.2.0's f32 types and JSON,
> every result correctly rounded and the same bits on every target. Rust users can stay on
> [crates.io](https://crates.io/crates/sharira) sharira 1.2.x (frozen in `rust-old/`); the
> [migration guide](docs/guides/migration-2.0.md) covers the move. 2.1.0 adds an f64 tier.

## What It Does

Sharira defines what a body **is** — bones, joints, muscles, gaits, and biomechanics. Other libraries decide what it
does, how it moves, and how it looks.

```text
soorat  → renders the body (mesh + skinned skeleton)
sharira → defines the body (bones, joints, muscles, gaits)  ← this library
jantu   → decides what the body does (instinct, survival)
bhava   → shapes how it moves (personality, emotion)
impetus → physics (forces, collision, gravity)
```

## Features

- **Skeleton** — bone hierarchies with parent-child navigation, mass computation, chain traversal, structural validation
- **Joints** — ball, hinge, pivot, saddle, fixed, planar — with axis limits, clamping, violation measurement, stiffness,
  damping
- **Muscles** — Hill-type model (Gaussian active force-length, exponential passive tension, Hill/Katz force-velocity,
  pennation), activation dynamics, tendon (toe + linear region), moment arms
- **Kinematics & IK** — forward kinematics, poses with slerp blending, analytic two-bone IK (pole vectors) and FABRIK
  (effector orientation), both verified by FK round trip
- **Gaits** — walk, run, trot, canter, gallop presets with Hildebrand footfall timing, circular gait blending,
  speed-driven gait controller, foot placements
- **Biomechanics** — center of mass, ground reaction force (per limb), cost of transport, support polygon, Zero Moment
  Point, stability margin
- **Fatigue** — three-compartment motor-unit model (Xia & Frey-Law 2008) with closed-form endurance time
- **Scaling & variation** — allometric skeletons from body mass (McMahon, Alexander), morphology presets and random
  variation
- **Body Plans** — bipedal, quadruped, hexapod, octopod, serpentine, avian, aquatic, centipede
- **Bridges** — primitive-value converters for impetus (physics), ushma (thermal), dravya (materials)
- **soorat** — skeleton, muscle, gait and body-plan visualization data, dropped by DCE when unused
- **Bioenergetics** — energy-driven fatigue rates on rasayan 2.0.1 (the `[lib.bio]` bundle)
- **Text** — every type reads and writes serde_json's text (byte-compatible with 1.x) and Rust's `{:?}`

## Quick Start

```toml
[deps]
stdlib = ["log", "sakshi", "vec", "result", "string", "str", "io", "fmt", "bayan", "freelist", "atomic"]

[deps.sharira]
git = "https://github.com/MacCracken/sharira.git"
tag = "2.0.0"
modules = ["dist/sharira.cyr"]
```

```cyrius
# A skeleton, a muscle on the Hill model, a gait. An f32 comes back as its bits in an i64: bind it to a typed f32.
var skeleton: SharSkeleton;
var t, e = shar_skeleton_new(&skeleton, "biped", 5);
var b: SharBone;
shar_bone_new(&b, 0, "pelvis", 6, f32_from(0.2), f32_from(5.0), SHAR_BONE_NONE);
var t0, e0 = shar_skeleton_add_bone(&skeleton, &b);
shar_bone_new(&b, 1, "femur_l", 7, f32_from(0.45), f32_from(4.0), 0);
var t1, e1 = shar_skeleton_add_bone(&skeleton, &b);
var mass: f32 = shar_skeleton_total_mass(&skeleton);

var quad: SharMuscle;
shar_muscle_new(&quad, "quad", 4, 0, 1, SHAR_MUSCLE_GROUP_EXTENSOR, f32_from(5000.0), f32_from(0.3));
shar_muscle_set_activation(&quad, f32_from(0.8));
var force: f32 = shar_muscle_current_force(&quad, f32_from(0.3));      # isometric, at rest length
var dynamic: f32 = shar_muscle_force_at(&quad, f32_from(0.3), f32_from(-3.0));   # while shortening

var walk: SharGait;
var tw, ew = shar_gait_human_walk(&walk);
var speed: f32 = shar_gait_speed(&walk);

shar_gait_drop(&walk);
shar_skeleton_drop(&skeleton);
```

[`docs/examples/basic.cyr`](docs/examples/basic.cyr) is a complete program (1.2.0's `basic.rs`, with IK and the
posed body's center of mass); [the guide](docs/guides/getting-started.md) shows each task.

### Bundles

| Bundle | Rust feature | Description |
|---|---|---|
| `dist/sharira.cyr` (`[lib]`) | default, `soorat-compat`, `logging` | everything but bioenergetics; DCE drops what a program never calls |
| `dist/sharira-bio.cyr` (`[lib.bio]`) | `bioenergetics` | adds the rasayan coupling; declare rasayan 2.0.1 before it |

## Dependencies

| Dependency | Purpose |
|---|---|
| Cyrius stdlib | `alloc` / `freelist` (owned storage), `atomic` (the IK scratch pool), `bayan` (JSON), `sakshi` + `log` (logging), `result`, `str`, `fmt`, `io` |
| rasayan 2.0.1 | optional (`[lib.bio]`): the bioenergy state |

The vector layer is sharira's own: glam 0.29.3's scalar path, transcribed (ADR 006). The correctly rounded primitives
are vendored from kimiya (ADR 003).

## Consumers

| Library | Usage |
|---|---|
| **kiran** | Character/creature body definitions |
| **soorat** | Skeletal mesh rendering, muscle debug overlay |
| **jantu** | Body plan drives creature behavior capabilities |
| **bhava** | Personality/emotion influences gait and posture |
| **impetus** | Body mass/inertia for physics simulation |

## Documentation

- [Getting started](docs/guides/getting-started.md) — the common tasks in Cyrius
- [Migrating from 1.x](docs/guides/migration-2.0.md) — what changes from the Rust crate
- [Architecture overview](docs/architecture/overview.md) — module map, memory, numbers, verification
- [ADRs](docs/adr/) — the port's decisions; ADR 002 lists every API difference, ADR 005 the numbers against 1.2.0
- [Benchmarks](docs/benchmarks-rust-v-cyrius.md) — every 1.2.0 benchmark, twinned

## Development

```sh
cyrius deps                                   # resolve dependencies (vendors lib/)
cyrius build src/main.cyr build/sharira       # compile
cyrius test                                   # every suite and the 321,910-row parity corpus
cyrius bench                                  # benchmarks
bash scripts/gates.sh                         # every gate, on x86_64 ELF, PE and aarch64
```

Correctness is checked against an accurate reference, not against Rust: Python and MPFR evaluate each formula of
1.2.0's source with every operation correctly rounded (`scripts/oracle/`), and the Cyrius library must match every row
at 0 ulp on three targets. All 244 of 1.2.0's tests are ported, and every Rust public item has its Cyrius name. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the workflow and [CLAUDE.md](CLAUDE.md) for the rules.

## Roadmap

See [docs/development/roadmap.md](docs/development/roadmap.md): the f64 tier (2.1.0), then the model changes 1.2.0's
backlog holds.

## License

[GPL-3.0](LICENSE)
