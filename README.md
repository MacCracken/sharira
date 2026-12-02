# Sharira

**Sharira** (शरीर — Sanskrit for "body, physical form") — physiology engine for skeletal structures, musculature, locomotion, and biomechanics.

Part of the [AGNOS](https://github.com/MacCracken) ecosystem.

> **Porting to Cyrius.** sharira is moving from Rust to Cyrius: 2.0.0 keeps 1.2.0's f32 types with correctly rounded
> results, the same bits on every target, and 2.1.0 adds an f64 tier ([port plan](docs/development/sharira-port-plan.md)).
> The Rust crate 1.2.0 is frozen in `rust-old/` and stays on [crates.io](https://crates.io/crates/sharira); the rest
> of this README describes it until the port's release rewrites it.

## What It Does

Sharira defines what a body **is** — bones, joints, muscles, gaits, and biomechanics. Other crates decide what it does, how it moves, and how it looks.

```text
soorat  → renders the body (mesh + skinned skeleton)
sharira → defines the body (bones, joints, muscles, gaits)  ← this crate
jantu   → decides what the body does (instinct, survival)
bhava   → shapes how it moves (personality, emotion)
impetus → physics (forces, collision, gravity)
raasta  → navigation (where to go)
```

## Features

- **Skeleton** — bone hierarchies with parent-child navigation, mass computation, chain traversal, structural validation
- **Joints** — ball, hinge, pivot, saddle, fixed, planar — with axis limits, clamping, violation measurement, stiffness, damping
- **Muscles** — Hill-type model (Gaussian active force-length, exponential passive tension, Hill/Katz force-velocity, pennation), activation dynamics, tendon (toe + linear region), moment arms
- **Kinematics & IK** — forward kinematics, poses with slerp blending, analytic two-bone IK (pole vectors) and FABRIK (effector orientation), both verified by FK round trip
- **Gaits** — walk, run, trot, canter, gallop presets with Hildebrand footfall timing, circular gait blending, speed-driven gait controller, foot placements
- **Biomechanics** — center of mass, ground reaction force (per limb), cost of transport, support polygon, Zero Moment Point, stability margin
- **Fatigue** — three-compartment motor-unit model (Xia & Frey-Law 2008) with closed-form endurance time
- **Scaling & variation** — allometric skeletons from body mass (McMahon, Alexander), morphology presets and random variation
- **Body Plans** — bipedal, quadruped, hexapod, octopod, serpentine, avian, aquatic, centipede
- **Bridges** — primitive-value converters for impetus (physics), ushma (thermal), dravya (materials)

## Quick Start

Add to your `Cargo.toml`:

```toml
[dependencies]
sharira = "1.2"
```

Requires Rust 1.100+ (edition 2024). Math types (`Vec3`, `Quat`, …) come from
[hisab](https://crates.io/crates/hisab), re-exported as `sharira::hisab`.

```rust
use sharira::{Skeleton, Bone, BoneId, Gait, Muscle, MuscleGroup};

// Build a skeleton
let mut skeleton = Skeleton::new("biped");
skeleton.add_bone(Bone::new(BoneId(0), "pelvis", 0.2, 5.0, None));
skeleton.add_bone(Bone::new(BoneId(1), "femur_l", 0.45, 4.0, Some(BoneId(0))));

// Query it
let mass = skeleton.total_mass();
let roots = skeleton.roots();
let chain = skeleton.chain_to_root(BoneId(1));

// Muscles with full Hill model
let mut quad = Muscle::new("quad", BoneId(0), BoneId(1), MuscleGroup::Extensor, 5000.0, 0.3);
quad.set_activation(0.8);
let force = quad.current_force(0.3);        // isometric force at rest length
let dynamic = quad.force_at(0.3, -3.0);     // force while shortening

// Gait preset
let walk = Gait::human_walk();
let speed = walk.speed();
```

### Optional Features

```toml
[dependencies]
sharira = { version = "1.2", features = ["logging"] }
```

| Feature         | Description                                                          |
|-----------------|----------------------------------------------------------------------|
| `logging`       | `tracing-subscriber` initialization (`SHARIRA_LOG` env filter)       |
| `soorat-compat` | Visualization data for the soorat renderer (`integration::soorat`)   |
| `bioenergetics` | Energy-driven fatigue rates via rasayan (`bioenergetics` module)     |

## Dependencies

| Crate     | Purpose                              |
|-----------|--------------------------------------|
| `hisab`   | Math primitives (vectors, quaternions, matrices, convex hull) |
| `serde`   | Serialization / deserialization      |
| `thiserror` | Error handling                     |
| `tracing` | Structured logging                   |
| `tracing-subscriber` | Optional (`logging`)      |
| `rasayan` | Optional (`bioenergetics`): bioenergy state |

## Consumers

| Crate       | Usage                                          |
|-------------|------------------------------------------------|
| **kiran**   | Character/creature body definitions             |
| **soorat**  | Skeletal mesh rendering, muscle debug overlay   |
| **jantu**   | Body plan drives creature behavior capabilities |
| **bhava**   | Personality/emotion influences gait and posture |
| **impetus** | Body mass/inertia for physics simulation        |

## Development

```bash
make check      # fmt + clippy + test + audit + deny + doc
make test       # cargo test --all-features
make bench      # run benchmarks with history
make coverage   # HTML coverage report
make doc        # build docs (warnings = errors)
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full workflow.

## Roadmap

See [docs/development/roadmap.md](docs/development/roadmap.md) for completed work, planned cross-crate bridges, and future features.

## License

[GPL-3.0](LICENSE)
