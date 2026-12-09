# Sharira Roadmap

> **Sharira** (Sanskrit: body) — physiology engine for skeletal structures, musculature, locomotion, and biomechanics.

## Where it stands

**2.1.2** (2026-12-08) is current. The Cyrius port of the Rust crate 1.2.0 is complete, in two precision tiers:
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
  bundles; a deprecation notice for crates.io 1.2.x, which is never yanked: bhava 2.x on crates.io (secureyeoman stays
  on it) resolves `sharira = "1"` behind its optional `physiology` feature, and a yank would break its fresh resolves.
- [ ] **Upstream** (the maintainer): file the drafted large-static-data advisory issue
  (`docs/development/issues/2026-12-03-large-static-data-advisory-counts-read-only-tables.md`) in cyrius, and commit
  the 13 filed requests sitting in the sibling repos' working trees. Since 2.1.2 sharira's own tables are `const`
  string literals (kimiya 2.0.2's form), which the advisory does not count: `[lib]` holds about 22 KB, and of the
  five suites on rasayan 2.0.1's bundle only the parity harness still crosses (both tiers, rasayan's `var` tables
  and its own data: 176,568 B on ELF, from 244,328). The draft says so, and stands for the `var` tables other
  libraries still carry.

## 2.2 — joints, IK, mass and muscle

1.2.0's model backlog (D11), reshaped by the research ([`research-2.1.md`](research-2.1.md)). Every item changes
outputs, so each needs a reference model from its literature, an ADR (a new default or opt-in; a change to 1.x's JSON
waits for 3.0), its golden rows in both tiers and its tests. 2.2.0 ships when both parts are done; 2.2.x patches carry
repairs.

**Part 1: joints and IK**
- [ ] **Swing-twist joint limits.**
  - The mechanism: a joint frame, twist about the bone axis or the hinge axis, swing within an ellipse tested on the
    quaternion, and each degree of freedom locked, limited or free (Baerlocher & Boulic 2001; PhysX D6; Jolt).
  - It delivers D11's DOF enforcement for `Hinge`, `Pivot` and `Saddle` in one mechanism, and replaces the per-axis
    Euler clamp, whose gimbal lock splits the two tiers and leaves the shoulder preset's y limit unbindable.
  - With it: a geodesic violation measure, and a `Condyloid` type (the wrist, which "Planar" mislabels).
- [ ] **Hinge-aware two-bone IK**: the knee angle about the hinge axis, then a swivel toward the pole (Tolani,
  Goswami & Badler 2000).
- [ ] **FABRIK:**
  - pole vectors, by projecting the interior joints onto the bend plane (Aristidou & Lasenby 2011);
  - joint limits applied in every pass;
  - a perturbation that bends a collinear chain (Aristidou, Chrysanthou & Lasenby 2016);
  - a stall test, and the remaining error reported;
  - an optional warm start.
- [ ] **`rotation_between` in the half-way form**: today an aim under 1.41 mrad is returned as the identity.
- [ ] **Range-of-motion presets** for the hip, elbow (with pronation), ankle, wrist and spine (Soucie 2011).

**Part 2: mass and muscle**
- [ ] **Segment centers of mass and inertia from de Leva 1996**, Dempster / Winter as the alternative, in
  `shar_world_center_of_mass`. Per-segment inertia tensors for the physics consumers.
- [ ] **Activation dynamics:** Thelen's activation-dependent time constants (D11). An ADR decides the
  activation-scaled maximum velocity.
- [ ] **Pennation and length:** fixed-width pennation (D11), and a musculotendon-length front end (rigid tendon,
  Millard 2013).
- [ ] **The muscle's constants against their sources**, in an ADR:
  - the passive shape factor (4 is De Groote's, 5 Thelen's);
  - a tendon parameterized by its strain at max force;
  - per-muscle slack lengths and presets (Arnold 2010, Rajagopal 2016, scaled by Handsfield 2014).
- [ ] **A signed moment arm**, and joint torque capacity (Σ F_max × moment arm).
- [ ] **Allometry:**
  - make the stride coefficients consistent with the gait presets (Heglund & Taylor 1988);
  - correct the bone-length citation, and add an elastic-similarity preset;
  - verify the bird heart rate (Calder 1968), Kleiber's coefficient and the bird skeletal mass. Kleiber's 3.5 stays in
    `bridge::body_mass_to_bmr` (both tiers) and in `AllometricParams::mammalian`: bhava's `metabolic_load` (bhava 2.1.0,
    and its Cyrius port's `physiology` bridge) returns the bridge's value, and bhava's golden rows and doc example
    (70 kg: about 84.7 W) depend on it. `tests/bridge.tcyr` pins its bits (2.1.2). A corrected coefficient
    (`research-2.1.md`: 3.39 W) is opt-in, a new function or preset; if an ADR ever makes it the bridge's default, the
    CHANGELOG says so, so bhava can keep its pin or record the change;
  - bone strength from one source (Carter & Hayes).

## 2.3 — locomotion and balance

From the research's gait findings. Each is additive (a new function, or one an ADR makes the default).
- [ ] **A phase accumulator.** A limb's phase is `t/T(t)`, so it spins while the controller blends durations: 43
  cycles in 0.3 s at t = 100 s.
- [ ] **Skate-free foot placements:**
  - the stance foot sweeps β·L, where today it sweeps L/2 and slides except in the trot;
  - the swing lands at zero vertical speed;
  - step width and swing height scale with leg length (Donelan, Kram & Kuo 2001; Winter 1992).
- [ ] **Speed drives the cycle:** stride and frequency from the Froude number, and the duty factor falling with speed
  (Heglund & Taylor 1988; Patoz 2022).
- [ ] **A Froude-scaled gait controller:** hysteresis, switching at a touchdown, and blending over cycles rather than a
  fixed 0.3 s (Kram, Domingo & Ferris 1997).
- [ ] **Balance:**
  - the extrapolated center of mass (capture point) and the margin of stability (Hof, Gazendam & Sinke 2005);
  - capture-point dynamics (Koolen 2012);
  - a multi-segment ZMP, on 2.2's segment masses;
  - the ZMP's None when g + a_y < 0 (an ADR 002 row).
- [ ] **Loads per limb:** load shares and force profiles per limb (dogs carry 60 % on the forelimbs), and separate
  fore and hind duty factors.
- [ ] **Presets:** the quadruped duty factors against the literature (all four are high); asymmetric gaits (rotary
  gallop, bound, pace, tölt) and leads; a support-state query returning `DoubleSupport` and `Flight`.
- [ ] **A cost-of-transport estimator** (Nudds, Codd & Sellers 2009).

## 2.4 — fatigue and energetics

From the research's fatigue findings. 1.2.0's default rates come from no source found, and give a sustainable load of
18 % MVC where the fitted data give 6–9 %.
- [ ] **Joint-region fatigue presets** from Frey-Law, Looft & Heitsman 2012 (seven regions). An ADR decides whether
  `fresh` moves to the general set (0.00970 / 0.00091).
- [ ] **3CC-r:** a rest multiplier r (Looft, Herkert & Frey-Law 2018), in the conserving form. With r = 1 the
  current outputs are reproduced bit for bit.
- [ ] **A coupling that keeps the caller's rates.** Today `tick` rebuilds them from the defaults. Optionally PCr
  recovery drives r.
- [ ] **Endurance tools:** the load sustainable for t seconds (the closed form inverted), and the per-joint power-law
  curves (Frey Law & Avin 2010).
- [ ] **Muscle energetics:** Margaria or Minetti & Alexander first, then Umberger 2003 / 2010. The energy rate feeds
  rasayan's ATP demand (Koelewijn 2019 compares the models).

## 2.5 onward — the 1.x roadmap's milestones

New physiology, each in both tiers, with a reference model from the cited literature. Type and function names below
are sketches in D4's form, settled in each milestone's ADR.

### 2.5 — Muscle wrapping and proprioception (was 1.3.0)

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
- [ ] Reflex control on the sensors: the muscle-reflex walker of Geyer & Herr 2010

### 2.6 — Respiratory system (was 1.4.0)

- [ ] Lung state: tidal volume, residual volume, vital capacity
- [ ] The breath cycle: inhale and exhale phases, respiratory rate, cycle duration
- [ ] Gas exchange: O₂ uptake and CO₂ output from alveolar ventilation
- [ ] VO₂ from metabolic demand (ml/kg/min), VO₂max from mass and fitness, the respiratory quotient (diet-dependent),
  minute ventilation from gas exchange
- [ ] Breath-by-breath dynamics: the lung state stepped by dt at a demand
- [ ] VO₂ drives the fatigue model's aerobic supply
- [ ] Whole-body stamina: the W′-balance model (Skiba 2012)

### 2.7 — Circulatory system (was 1.5.0)

- [ ] Heart state: heart rate, stroke volume, cardiac output (HR × stroke volume, L/min)
- [ ] Blood pressure: systolic, diastolic, mean arterial
- [ ] Heart rate from metabolic demand and fitness
- [ ] Blood flow's distribution between muscles and organs; O₂ delivery to muscles from flow and hemoglobin
- [ ] The lactate threshold: the aerobic to anaerobic transition
- [ ] The baroreceptor reflex: blood pressure regulated through heart rate and vessel tone
- [ ] Coupled to 2.6: O₂ uptake → blood O₂ → muscle delivery
- [ ] Heart rate and cardiac output scaled with body mass (through allometry)

### 2.8 — Injury and damage (was 1.6.0)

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

### 2.9 — Multi-body coordination (was 1.7.0)

- [ ] Contact constraints: two bodies linked at contact points
- [ ] Grasp state: a hand or foot gripping an object (position, force, slip margin)
- [ ] Load carrying: an object's mass distributed across attachment points
- [ ] Bimanual tasks: two arms coordinated to carry, push, pull or throw
- [ ] A carried load shifts the center of mass and the support polygon
- [ ] Gait under load: stride shortening, frequency increase
- [ ] Loads attached to and detached from a body at a bone and offset
- [ ] Load carrying accelerates fatigue
- [ ] A carried load lowers the trot-gallop speed at the same peak force (Farley & Taylor 1991): a peak-GRF gait trigger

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
  | L18 | the freelist's failure hook and live count, or a freelist `Allocator` | the hook in `src/owned.cyr` (the sweeps keep running on the stdlib's) |

- **SIMD**: batched FK and pose updates on Cyrius's `f32v4` / `f32v8` types, only where bit-identical to the scalar
  order. P9's part two found `Mat4 * Mat4` bit-identical in four f32v4 forms, but 2.5–7× slower than the scalar one at
  the pin, because building the operands costs more than the arithmetic saves (port-parity §17; the ask is filed
  upstream). Waits on that.
- **Later capabilities** the research found missing ([`research-2.1.md`](research-2.1.md)):
  - joint torques: a rest angle, a passive moment that stiffens near the limits (Riener & Edrich 1999), damping, soft
    limits; co-contraction stiffness (Cui 2008);
  - IK: multi-effector FABRIK, CCD and damped least squares, a best-effort pose for an unreachable target, and twist
    limits that depend on swing;
  - the muscle: history dependence, temperature, age and fiber-type presets (Thelen's older-adult set);
  - animal segment data, a translational degree of freedom for gliding joints.
- **Consumers**: integration guides for kiran and impetus, when each takes the Cyrius library. bhava's Cyrius port is
  the first Cyrius consumer (it pins sharira 2.1.1 under `physiology`, and re-pins 2.1.2), so the condition impetus
  2.0.0 set for its deferred sharira bridge, a Cyrius consumer, is met. kiran, and bhava 2.x on crates.io, use 1.x.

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
- **2.1.1** (P(-1), 2026-12-06) — the audit of 2.1.0: BoneIds edited in place read as `validate` reads them, the
  review's other repairs, the gates and CI widened, the models checked against their literature
  ([`research-2.1.md`](research-2.1.md)), bit-identical speedups proven by A/B, and every out-of-memory promise tested
  through an allocation hook (`port-parity.md` §47–§50)
- **2.1.2** (2026-12-08) — for bhava's re-pin: kimiya 2.0.2 re-vendored and the Debug escape table written in its form,
  so sharira's read-only tables are `const` string literals and leave the static-data count (90 KB → 22 KB for a
  program on `[lib]`); a signaling NaN is quieted by the binary64 primitives; Kleiber's 3.5 pinned for bhava; bhava's
  Cyrius port listed as a consumer (`port-parity.md` §52)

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
| Muscle wrapping & proprioception | 2.5 | -- |
| Respiratory system (VO₂, gas exchange) | 2.6 | -- |
| Circulatory system (HR, blood flow) | 2.7 | -- |
| Injury & damage model | 2.8 | -- |
| Multi-body coordination | 2.9 | -- |
| Bioenergetics coupling (fatigue rates) | Yes (`[lib.bio]`, `[lib.bio64]`) | rasayan |
| Cross-library bridges | Yes | -- |
| Soorat visualization data | Yes | -- |
| Physics simulation (forces) | -- | impetus |
| Creature behavior/AI | -- | jantu |
| Material science (bone stress) | -- | dravya |
| Rendering (mesh/skeleton) | -- | soorat/kiran |
| Math (vectors, transforms) | own vector layer until hisab's value-type tier (D16) | hisab |
| Thermal physiology | -- | ushma |
