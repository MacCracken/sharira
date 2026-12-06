# Sharira Roadmap

> **Sharira** (Sanskrit: body) — physiology engine for skeletal structures, musculature, locomotion, and biomechanics.

## The Cyrius port (complete)

sharira has moved from Rust to Cyrius: **2.0.0** (M7, 2026-12-05) is the f32 tier, 1.2.0's types with every result
correctly rounded, and **2.1.0** (M8, 2026-12-05) adds the f64 tier, which completes the port. Rust 1.2.0 is the last
Rust release and the functional spec, frozen in `rust-old/`. The plan of record is [`sharira-port-plan.md`](sharira-port-plan.md), its decisions are in
[ADR 001](../adr/001-cyrius-port-rust-spec-accuracy-reference.md), and progress is in [`state.md`](state.md).

| Milestone | Scope | Release |
|---|---|---|
| M0 | scaffold, Python + MPFR reference tooling, parity harness, probes | — |
| M1a | foundation: correctly rounded primitives (binary64 and binary32), NaN-semantic helpers, errors, logging, JSON, field layouts | — |
| M1b | the vector layer: glam 0.29.3's scalar path (`src/vecmath.cyr`) | — |
| M2a | skeleton, joints, poses | — |
| M2b | builders and scaling: presets, allometry, morphology | — |
| M2c | kinematics and the body | — |
| M3 | inverse kinematics | — |
| M4 | muscle and energy: muscle, fatigue, bioenergetics (on rasayan 2.0.1) | — |
| M5 | locomotion and balance: gait, biomechanics | — |
| M6 | bridges and visualization: bridge, soorat | — |
| M7 | the f32 tier: 1.2.0's types, correctly rounded | **2.0.0** |
| M8 | the f64 tier (`shar64_*`), generated from the f32 source; `[lib.f64]`, `[lib.bio64]`, `[lib.dual]`; the precision guide | **2.1.0** |

## Scope

Sharira owns the **science of bodies**: bone hierarchies, joint articulation, muscle force models, gait cycles, and biomechanics. It defines what a body IS; other crates decide what it DOES, how it MOVES, and how it LOOKS.

```
soorat  -> renders the body (mesh + skinned skeleton)
sharira -> defines the body (bones, joints, muscles, gaits)  <- THIS CRATE
jantu   -> decides what the body does (instinct, survival)
bhava   -> shapes how it moves (personality, emotion)
impetus -> physics (forces, collision, gravity)
raasta  -> navigation (where to go)
```

Sharira does NOT own:
- **Rendering** -> soorat/kiran (they consume sharira for body visualization)
- **Physics integration** -> impetus (forces, collision)
- **Behavior/AI** -> jantu (creature decisions)
- **Math primitives** -> hisab (vectors, matrices, transforms). In the Cyrius port sharira carries its own small
  vector layer, glam's operations in glam's order, until hisab ships an f32 value-type tier (port plan D16, L8)
- **Material stress** -> dravya (bone/tissue material science)

---

## Completed

- **1.0.0** — FK, poses, body aggregation, IK (two-bone, FABRIK), fatigue, gait blending and controller, allometry, morphology, joint constraint enforcement, bridges, soorat visualization data
- **1.1.0** — `bioenergetics` feature: rasayan energy state drives fatigue/recovery rates
- **1.2.0** (the final Rust release) — P(-1) hardening: MSRV 1.100, dependency refresh; IK rebuilt on skeleton-derived geometry (pole vectors, effector orientation, −Y limbs, non-root chains); fatigue model corrected to Xia & Frey-Law 2008 with closed-form endurance time; gait footfall timing (Hildebrand) and circular blending; panic/NaN/cycle hardening; `Skeleton::validate`; see CHANGELOG

## The 1.2.0 backlog, mapped to the port (port plan D11)

**In 2.0.0** (API and spec-defect fixes; ADR 002 rows 11–12):
- [x] **gait**: `GaitController::current_gait` without cloning — it returns a pointer, or blends into caller storage
  while transitioning (M5 part 2)
- [x] **biomechanics**: `support_polygon` drops non-finite contact points before the hull (Rust's sort is unspecified
  on them, and may panic) (M5 part 3)

**Met by the port's design:**
- [x] Watch hisab's `transforms` / `num` features — retired: the port has no hisab dependency (D16)
- [x] Bit-identical results on every platform: correctly rounded primitives and glam's scalar operation order in both
  tiers (ADR 001), checked on three targets (the 321,910-row corpus at 0 ulp on x86_64 ELF, PE and aarch64)

**In 2.2** (model changes, after the f64 tier; no new physics in 2.0 or 2.1):
- [ ] Hinge-aware IK: bend about a hinge joint's axis instead of the pole plane, so hinge limits clamp meaningfully
- [ ] Pole vector support in FABRIK (bend-plane projection of interior joints)
- [ ] Segment centers of mass (Dempster/Winter fractions along each bone) instead of point masses at bone origins in `world_center_of_mass`
- [ ] DOF enforcement for `Hinge` / `Pivot` / `Saddle` joints in `Joint::clamp_rotation` (currently only `Fixed` is enforced; others use their limits)
- [ ] Activation-dependent activation/deactivation time constants (Thelen 2003) and length-dependent pennation (constant-thickness model)
- [ ] A benchmark regression gate against the Cyrius record

## After the port

- **2.1.x**: delete `rust-old/` (the maintainer); move the zugot recipe to the Cyrius bundles; a deprecation notice for
  crates.io 1.2.x; bit-identical performance work.
- **2.3 onward**: the 1.x roadmap's milestones, in order. Each lands in both tiers.

---

### 2.3 — Muscle Wrapping & Proprioception (was v1.3.0)

#### Muscle wrapping (`muscle` extension)
- [ ] `WrapPoint` struct: via-point position + bone attachment for muscles that wrap around bones
- [ ] `Muscle::with_wrap_points(Vec<WrapPoint>)` builder
- [ ] Multi-segment muscle path: origin → wrap₁ → wrap₂ → insertion
- [ ] Moment arm recalculation through wrap geometry
- [ ] Effective muscle length from piecewise path segments
- [ ] Force direction per segment (not just origin-to-insertion)

#### Proprioception (`proprioception`)
- [ ] `MuscleSpindle` struct: stretch sensor with sensitivity, firing rate
- [ ] `GolgiTendonOrgan` struct: tendon tension sensor with threshold
- [ ] `JointReceptor` struct: joint angle + velocity feedback
- [ ] `ProprioceptiveState` aggregation: all sensory feedback for a body
- [ ] `ProprioceptiveState::from_body(body, previous_state, dt)` — compute all feedback
- [ ] Firing rate models: linear + sigmoid activation functions

### 2.4 — Respiratory System (was v1.4.0)

#### Respiratory (`respiratory`)
- [ ] `LungState` struct: tidal volume, residual volume, vital capacity
- [ ] `BreathCycle`: inhale/exhale phases, respiratory rate, cycle duration
- [ ] `gas_exchange()`: O₂ uptake, CO₂ output based on alveolar ventilation
- [ ] `vo2_from_activity()`: VO₂ from metabolic demand (ml/kg/min)
- [ ] `vo2_max(mass_kg, fitness)`: maximum aerobic capacity
- [ ] `respiratory_quotient()`: CO₂ produced / O₂ consumed (RQ, diet-dependent)
- [ ] `ventilation_rate(vo2, vco2)`: minute ventilation from gas exchange
- [ ] Integration with fatigue: VO₂ drives aerobic energy supply
- [ ] Breath-by-breath dynamics: `LungState::update(dt, demand)`

### 2.5 — Circulatory System (was v1.5.0)

#### Circulatory (`circulatory`)
- [ ] `HeartState` struct: heart rate, stroke volume, cardiac output
- [ ] `BloodPressure` struct: systolic, diastolic, mean arterial pressure
- [ ] `heart_rate_from_demand()`: HR responds to metabolic demand + fitness
- [ ] `cardiac_output()`: CO = HR × stroke volume (L/min)
- [ ] `blood_flow_distribution()`: fraction of CO to muscles vs organs
- [ ] `oxygen_delivery()`: O₂ to muscles from blood flow × hemoglobin
- [ ] `lactate_threshold()`: transition from aerobic to anaerobic metabolism
- [ ] Baroreceptor reflex: BP regulation via HR/vessel tone feedback
- [ ] Integration with respiratory: O₂ uptake → blood O₂ → muscle delivery
- [ ] Allometric scaling: HR and CO scale with body mass (already in allometry)

### 2.6 — Injury & Damage Model (was v1.6.0)

#### Injury (`injury`)
- [ ] `DamageState` per bone/muscle/tendon: accumulated damage (0-1)
- [ ] `InjuryType` enum: Fracture, Sprain, Strain, Contusion, Dislocation
- [ ] `Injury` struct: type, location (bone/muscle ID), severity (0-1), healing progress
- [ ] `damage_accumulation()`: stress/strain exceeding yield → damage increment
- [ ] `healing_rate()`: recovery over time based on blood flow, rest, severity
- [ ] Fracture model: bone stress > yield strength → fracture event
- [ ] Strain model: muscle/tendon elongation beyond safe range → micro-tears
- [ ] Fatigue-induced injury: accumulated fatigue lowers injury threshold
- [ ] `Body::injuries()` accessor and `Body::apply_damage()`
- [ ] Force capacity reduction from active injuries
- [ ] Integration with dravya bridge: bone safety factor drives fracture risk

### 2.7 — Multi-Body Coordination (was v1.7.0)

#### Multi-body (`coordination`)
- [ ] `ContactConstraint` struct: two bodies linked at contact points
- [ ] `GraspState`: hand/foot grip on external object (position, force, slip margin)
- [ ] `LoadCarry`: object mass distributed across attachment points on body
- [ ] `BimanualTask`: coordinated two-arm operation (carry, push, pull, throw)
- [ ] Center of mass shift from carried loads
- [ ] Gait modification under load: stride shortening, frequency increase
- [ ] Balance recalculation with external mass (shifted support polygon)
- [ ] `Body::attach_load(mass, attachment_bone, offset)` API
- [ ] `Body::detach_load()` API
- [ ] Integration with fatigue: load carrying accelerates fatigue

### Also after the port
- [ ] Batched FK / pose updates on Cyrius's `f32v4` / `f32v8` SIMD types, only where bit-identical to the scalar order
- [ ] Integration guides for kiran and impetus

---

## Consumers

| Consumer | What it uses |
|----------|-------------|
| **kiran** | Character/creature body definitions for game entities |
| **soorat** | Skeletal mesh rendering, muscle debug overlay |
| **jantu** | Body plan drives creature behavior capabilities |
| **bhava** | Personality/emotion influences gait and posture |
| **impetus** | Body mass/inertia for physics simulation |

## Boundary with Other Crates

| Feature | sharira | other |
|---------|---------|-------|
| Bone/joint/muscle definition | Yes | -- |
| Forward kinematics | Yes | -- |
| Inverse kinematics | Yes | -- |
| Pose representation | Yes | -- |
| Body state aggregation | Yes | -- |
| Joint constraint enforcement | Yes | -- |
| Biomechanics (CoM, ZMP, stability) | Yes | -- |
| Gait cycles, blending, & foot placement | Yes | -- |
| Muscle fatigue (3-compartment model) | Yes | -- |
| Allometric scaling (power laws) | Yes | -- |
| Morphology variation (parametric) | Yes | -- |
| Muscle wrapping & proprioception | 2.3 | -- |
| Respiratory system (VO₂, gas exchange) | 2.4 | -- |
| Circulatory system (HR, blood flow) | 2.5 | -- |
| Injury & damage model | 2.6 | -- |
| Multi-body coordination | 2.7 | -- |
| Bioenergetics coupling (fatigue rates) | Yes (`bioenergetics`, `[lib.bio]`) | rasayan |
| Cross-crate bridges | Yes | -- |
| Soorat visualization data | Yes | -- |
| Physics simulation (forces) | -- | impetus |
| Creature behavior/AI | -- | jantu |
| Material science (bone stress) | -- | dravya |
| Rendering (mesh/skeleton) | -- | soorat/kiran |
| Math (vectors, transforms) | own vector layer until hisab's f32 tier (D16) | hisab |
| Thermal physiology | -- | ushma |
