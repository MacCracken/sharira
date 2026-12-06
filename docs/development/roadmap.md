# Sharira Roadmap

> **Sharira** (Sanskrit: body) — physiology engine for skeletal structures, musculature, locomotion, and biomechanics.

## Where it stands

**2.1.0** (2026-12-05) is current. The Cyrius port of the Rust crate 1.2.0 is complete, in two precision tiers:
- the **f32 tier** (`shar_*`, since 2.0.0) keeps 1.2.0's types and JSON;
- the **f64 tier** (`shar64_*`, since 2.1.0) runs the same functions in binary64.

Every result is correctly rounded and the same bits on every target. Rust 1.2.0 is the last Rust release; crates.io
1.2.x is frozen. Live state is in [`state.md`](state.md); how the port was built is in the
[port plan](sharira-port-plan.md) and the [CHANGELOG](../../CHANGELOG.md).

## How new work lands

- **Both tiers.** Every change is written in the f32 tier and generated into the f64 tier by `scripts/gen_f64.py`.
- **The reference stays Python and MPFR** (ADR 001's method). A new model is transcribed from its published source,
  cited, into `scripts/oracle/` before the Cyrius module, and both must agree on every golden row at 0 ulp on x86_64,
  aarch64 and Windows. Without a Rust spec, the written spec is the paper's equations, in an ADR.
- **A change to 1.2.0's behaviour is a behaviour change.** It needs an ADR, regenerated golden rows and a CHANGELOG
  entry. Whether the f32 tier keeps 1.2.0's behaviour behind it (opt-in) or changes its default is decided per change,
  in its ADR. A default that breaks 1.x JSON or callers waits for 3.0.
- **Each release starts with a P(-1) pass** (`CLAUDE.md`), and its benchmarks are recorded against the Cyrius record.

---

## 2.1.x — after the port (no API change)

- [ ] **P(-1) audit of 2.1.0** (in progress, from 2026-12-05): the test and benchmark sweep, the baseline, an internal
  review of every module, external research on the models, and repairs. Its findings land below as they come.
- [ ] **Detach the reference tooling from `rust-old/`**, so the maintainer can delete it:
  - `gen.py` reads 1.2.0's constants, `Default`s, presets and literals from `rust-old/src` through `rustsrc.py`;
    freeze what it reads into a committed spec snapshot, or make the generated tables the source;
  - retire `surface_parity.py` and `rust_test_ledger.py`, keeping their final records (port plan §12);
  - rewrite `CLAUDE.md`'s port rules (`rust-old/` as the spec, "everything ports") for post-port work;
  - then the maintainer deletes `rust-old/`.
- [ ] **The process for new models**: an ADR for the spec of new work, the paper's equations in place of a Rust
  source (above), before 2.2 starts.
- [ ] **A benchmark regression gate** against the Cyrius record (the port plan put it with 2.2; it should guard 2.2's
  changes, so it comes first).
- [ ] **Performance, bit-identical only.** The f32 tier takes a median 10.4× Rust's time. The causes are measured, and
  each is filed upstream: scalar float codegen at about 11 instructions an operation, `#inline`'s limits, and the
  byte-at-a-time `memcpy`. Work here keeps every bit; the upstream fixes do the rest.
- [ ] **Packaging** (the maintainer): the zugot recipe (`marketplace/sharira.cyml`, still at 1.1.0) to the Cyrius
  bundles; a deprecation notice for crates.io 1.2.x.
- [ ] **Upstream** (the maintainer): file the drafted large-static-data advisory issue
  (`docs/development/issues/2026-12-03-large-static-data-advisory-counts-read-only-tables.md`) in cyrius, and commit
  the 13 filed requests sitting in the sibling repos' working trees.

## 2.2 — the 1.2.0 model backlog (D11)

The model changes 1.2.0 deferred, which change outputs (ADR 005 moved them past the f64 tier). Each one needs a
reference model from its literature, an ADR, its golden rows in both tiers and its tests. The work comes in two parts;
2.2.0 ships when both are done, and 2.2.x patches carry repairs.

**Part 1: joints and IK**
- [ ] DOF enforcement for `Hinge`, `Pivot` and `Saddle` joints in `shar_joint_clamp_rotation`. Today only `Fixed` is
  enforced, and the others use their limits.
- [ ] Hinge-aware IK: the two-bone solver bends about a hinge joint's axis instead of the pole plane, so hinge limits
  clamp meaningfully.
- [ ] Pole vectors in FABRIK: the interior joints projected onto the bend plane.

**Part 2: mass and muscle**
- [ ] Segment centers of mass: Dempster or Winter fractions along each bone, in place of point masses at bone origins,
  in `shar_world_center_of_mass`.
- [ ] Activation-dependent activation and deactivation time constants (Thelen 2003).
- [ ] Length-dependent pennation (the constant-thickness model).

## 2.3 onward — the 1.x roadmap's milestones

New physiology, each in both tiers, with a reference model from the cited literature. Type and function names below
are sketches in D4's form, settled in each milestone's ADR.

### 2.3 — Muscle wrapping and proprioception (was 1.3.0)

**Muscle wrapping** (`muscle`)
- [ ] `SharWrapPoint`: a via point and the bone it rides on, for a muscle that wraps around a bone
- [ ] A muscle's wrap points, added in order
- [ ] The multi-segment path: origin → wrap₁ → wrap₂ → insertion
- [ ] Moment arms through the wrap geometry
- [ ] The muscle's length as the sum of its path segments
- [ ] A force direction per segment, not just origin to insertion

**Proprioception** (`proprioception`)
- [ ] Muscle spindles: stretch sensors with a sensitivity and a firing rate
- [ ] Golgi tendon organs: tendon tension sensors with a threshold
- [ ] Joint receptors: joint angle and velocity feedback
- [ ] A body's proprioceptive state: all its sensory feedback, from the body, the previous state and dt
- [ ] Firing-rate models: linear and sigmoid

### 2.4 — Respiratory system (was 1.4.0)

- [ ] Lung state: tidal volume, residual volume, vital capacity
- [ ] The breath cycle: inhale and exhale phases, respiratory rate, cycle duration
- [ ] Gas exchange: O₂ uptake and CO₂ output from alveolar ventilation
- [ ] VO₂ from metabolic demand (ml/kg/min), VO₂max from mass and fitness, the respiratory quotient (diet-dependent),
  minute ventilation from gas exchange
- [ ] Breath-by-breath dynamics: the lung state stepped by dt at a demand
- [ ] VO₂ drives the fatigue model's aerobic supply

### 2.5 — Circulatory system (was 1.5.0)

- [ ] Heart state: heart rate, stroke volume, cardiac output (HR × stroke volume, L/min)
- [ ] Blood pressure: systolic, diastolic, mean arterial
- [ ] Heart rate from metabolic demand and fitness
- [ ] Blood flow's distribution between muscles and organs; O₂ delivery to muscles from flow and hemoglobin
- [ ] The lactate threshold: the aerobic to anaerobic transition
- [ ] The baroreceptor reflex: blood pressure regulated through heart rate and vessel tone
- [ ] Coupled to 2.4: O₂ uptake → blood O₂ → muscle delivery
- [ ] Heart rate and cardiac output scaled with body mass (through allometry)

### 2.6 — Injury and damage (was 1.6.0)

- [ ] Damage per bone, muscle and tendon, accumulated in [0, 1]
- [ ] Injury types (fracture, sprain, strain, contusion, dislocation), an append-only `SHAR_INJURY_*` enum
- [ ] An injury: type, location (a bone or muscle id), severity in [0, 1], healing progress
- [ ] Damage accumulation: stress or strain past yield adds damage
- [ ] Healing over time, from blood flow, rest and severity
- [ ] Fracture: bone stress past yield strength
- [ ] Strain: muscle or tendon elongation past its safe range, as micro-tears
- [ ] Fatigue lowers the injury threshold
- [ ] A body's injuries, and damage applied to it
- [ ] Active injuries reduce force capacity
- [ ] The dravya bridge's bone safety factor drives fracture risk

### 2.7 — Multi-body coordination (was 1.7.0)

- [ ] Contact constraints: two bodies linked at contact points
- [ ] Grasp state: a hand or foot gripping an object (position, force, slip margin)
- [ ] Load carrying: an object's mass distributed across attachment points
- [ ] Bimanual tasks: two arms coordinated to carry, push, pull or throw
- [ ] A carried load shifts the center of mass and the support polygon
- [ ] Gait under load: stride shortening, frequency increase
- [ ] Loads attached to and detached from a body at a bone and offset
- [ ] Load carrying accelerates fatigue

## Unscheduled

- **Upstream conversions** (port plan §10 is the ledger). As each upstream piece ships, its stand-in goes, with
  parity kept by the rows named in the ledger:

  | Row | When upstream ships | sharira drops |
  |---|---|---|
  | L1 | ganita's correctly rounded tier, binary32 and binary64 | `src/crmath*.cyr`, `src/crf32.cyr` |
  | L2 | the stdlib's exact `f64_fmod` / `rem_euclid`, and f32 forms | `mathx`'s remainder core |
  | L3 | the stdlib's Rust-shaped float surface (NaN-correct `min`, `max`, `clamp`; `is_nan`; `total_cmp`; `as u16`) | `mathx`'s helpers |
  | L5 | generics that take `f32` | `gen_f64.py`: the f64 tier as an instance |
  | L6 | `: f32` returns and f32 constants | the bits-in-an-i64 convention (an API change: in 2.x only if source-compatible, else 3.0) |
  | L7 | `offsetof(T, f)` or `&p.f` for nested fields | `layout.py`'s `_at` helpers |
  | L8 | hisab's value-type vector tier, both precisions | `src/vecmath.cyr` |
  | L9 | fixed-array struct fields | `SharMat4`'s four columns, soorat's x / y / z fields (the JSON unchanged) |
  | L10 | data-carrying enum variants | `SharError`'s code and borrowed text |
  | L11 | a stable sort | the gait controller's and the hull's sorts |
  | L12 | a shortest round-trip float printer | `src/fmtf.cyr` |
  | L13 | bayan's strict tree (u64 nodes, signed zero, strict strings, range errors) | `src/json.cyr`'s pre-pass |
  | L14 | an f64 parse that reads any exponent length | `_shar_json_big_exp` |
  | L15 | an f32 decimal parse and bayan's number spans | `_shar_jr_num`'s midpoint step |
  | L16 | a `vec_push_a` that returns −1 | the document-size guard |
  | L17 | an exact fixed-precision printer | `_shar_text_fixed` |

- **SIMD**: batched FK and pose updates on Cyrius's `f32v4` / `f32v8` types, only where bit-identical to the scalar
  order. P9's part two found `Mat4 * Mat4` bit-identical in four f32v4 forms, but 2.5–7× slower than the scalar one at
  the pin, because building the operands costs more than the arithmetic saves (port-parity §17; the ask is filed
  upstream). Waits on that.
- **Consumers**: integration guides for kiran and impetus, when each takes the Cyrius library. impetus 2.0.0 deferred
  its sharira bridge until a Cyrius consumer exists; bhava and kiran use crates.io 1.x.

---

## Completed

- **1.0.0** — FK, poses, body aggregation, IK (two-bone, FABRIK), fatigue, gait blending and controller, allometry,
  morphology, joint constraint enforcement, bridges, soorat visualization data
- **1.1.0** — `bioenergetics` feature: rasayan energy state drives fatigue/recovery rates
- **1.2.0** (the final Rust release) — P(-1) hardening: MSRV 1.100, dependency refresh; IK rebuilt on
  skeleton-derived geometry (pole vectors, effector orientation, −Y limbs, non-root chains); fatigue model corrected to
  Xia & Frey-Law 2008 with closed-form endurance time; gait footfall timing (Hildebrand) and circular blending;
  panic/NaN/cycle hardening; `Skeleton::validate`
- **2.0.0** (M0–M7, 2026-12-05) — the Cyrius port, its f32 tier: every module, test, benchmark and example of 1.2.0,
  correctly rounded and the same bits on every target, byte-compatible JSON. From 1.2.0's backlog it carried
  `current_gait` without cloning and a `support_polygon` that drops non-finite contacts (ADR 002 rows 11–12)
- **2.1.0** (M8, 2026-12-05) — the f64 tier, generated from the f32 source; the `[lib.f64]`, `[lib.bio64]` and
  `[lib.dual]` bundles; class F (2) and probe P6 on the library in both tiers; the precision guide

---

## Scope

Sharira owns the **science of bodies**: bone hierarchies, joint articulation, muscle force models, gait cycles and
biomechanics. It defines what a body is; other libraries decide what it does, how it moves and how it looks.

```
soorat  -> renders the body (mesh + skinned skeleton)
sharira -> defines the body (bones, joints, muscles, gaits)  <- this library
jantu   -> decides what the body does (instinct, survival)
bhava   -> shapes how it moves (personality, emotion)
impetus -> physics (forces, collision, gravity)
raasta  -> navigation (where to go)
```

Sharira does NOT own:
- **Rendering** -> soorat/kiran (they consume sharira for body visualization)
- **Physics integration** -> impetus (forces, collision)
- **Behavior/AI** -> jantu (creature decisions)
- **Math primitives** -> hisab (vectors, matrices, transforms). sharira carries its own small vector layer, glam's
  operations in glam's order, until hisab ships a value-type tier (D16, L8)
- **Material stress** -> dravya (bone/tissue material science)

## Consumers

| Consumer | What it uses |
|----------|-------------|
| **kiran** | Character/creature body definitions for game entities |
| **soorat** | Skeletal mesh rendering, muscle debug overlay |
| **jantu** | Body plan drives creature behavior capabilities |
| **bhava** | Personality/emotion influences gait and posture |
| **impetus** | Body mass/inertia for physics simulation |

## Boundary with Other Libraries

| Feature | sharira | other |
|---------|---------|-------|
| Bone/joint/muscle definition | Yes | -- |
| Forward kinematics | Yes | -- |
| Inverse kinematics | Yes | -- |
| Pose representation | Yes | -- |
| Body state aggregation | Yes | -- |
| Joint constraint enforcement | Yes (DOF enforcement in 2.2) | -- |
| Biomechanics (CoM, ZMP, stability) | Yes (segment CoM in 2.2) | -- |
| Gait cycles, blending, & foot placement | Yes | -- |
| Muscle fatigue (3-compartment model) | Yes | -- |
| Allometric scaling (power laws) | Yes | -- |
| Morphology variation (parametric) | Yes | -- |
| Muscle wrapping & proprioception | 2.3 | -- |
| Respiratory system (VO₂, gas exchange) | 2.4 | -- |
| Circulatory system (HR, blood flow) | 2.5 | -- |
| Injury & damage model | 2.6 | -- |
| Multi-body coordination | 2.7 | -- |
| Bioenergetics coupling (fatigue rates) | Yes (`[lib.bio]`, `[lib.bio64]`) | rasayan |
| Cross-library bridges | Yes | -- |
| Soorat visualization data | Yes | -- |
| Physics simulation (forces) | -- | impetus |
| Creature behavior/AI | -- | jantu |
| Material science (bone stress) | -- | dravya |
| Rendering (mesh/skeleton) | -- | soorat/kiran |
| Math (vectors, transforms) | own vector layer until hisab's value-type tier (D16) | hisab |
| Thermal physiology | -- | ushma |
