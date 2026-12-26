# The models against their literature (P(-1) part 3, 2026-12-05)

Step 5 of `CLAUDE.md`'s P(-1) process: sharira 2.1.0's models checked against their sources and current practice.

**How it was done.** Four reviews, each run cold by an agent with web access:
- the muscle;
- fatigue and energetics;
- gait and balance;
- joints, IK, segment parameters and scaling.

Each was given sharira's formulas and parameters, as `rust-old/src` and `src/` state them, and the roadmap's planned items. Each tagged every claim **read** (the source, its abstract or a reliable reproduction was fetched) or **recalled** (unverified).

The load-bearing claims were checked here against the downloaded text, OpenSim's source, the Rust source or by arithmetic, and are marked **checked**. A recalled claim reaches the roadmap only as "to verify".

Nothing here changes a computation. Part 3 corrected the doc comments these findings disprove (listed at the end); everything else is a roadmap item. A change to an output is a behaviour change and needs an ADR (the roadmap's "How new work lands").

## The muscle (`muscle`)

| Component | sharira (1.2.0's) | The source | Status |
|---|---|---|---|
| Active force-length | `exp(−(L/L₀ − 1)²/0.45)` | Thelen 2003, Eq. 4: the same, γ = 0.45 | matches (checked) |
| Passive force-length | `(e^{4(L/L₀−1)/0.6} − 1)/(e^4 − 1)`, cited as Thelen 2003 | Thelen 2003, Eq. 3: "kPE was set equal to five", ε₀ = 0.6 (young) and 0.5 (old). OpenSim's `Thelen2003Muscle` defaults to 5.0; its `DeGrooteFregly2016Muscle` has `kPE = 4.0` | **k_PE = 4 is De Groote 2016's**, not Thelen's (checked: Thelen's text, OpenSim's source). At 1.4·L₀ it gives 0.25·F₀ where Thelen gives 0.18 |
| Concentric force-velocity | Hill `(1 + v)/(1 − v/0.25)`, v over a fixed V_max of 10 L₀/s | Thelen 2003, Eq. 6: `V = (0.25 + 0.75a)·V_max·…`, V_max 10 young, 8 old. Hill 1938, Table III: a/P₀ ≈ 0.257 | **no activation-scaled V_max** (checked: Thelen Eq. 6). At a = 0.2 and v = −0.2·V_max, sharira gives 0.444 and Thelen 0.167. Millard 2013 and De Groote 2016 don't scale V_max either |
| Eccentric force-velocity | hyperbola toward 1.4·F₀; slope at v = 0 twice the concentric slope, cited as Katz 1939 | Thelen 2003, Eq. 7: the same curve. The 2× ratio is Thelen's assumption, "assumed to be twice as large", citing Katz, who measured a steeper one (recalled, about 6×). F_len 1.4 young, 1.8 old. In vivo, humans reach about 1.3·P₀ (Alcazar 2019) | the curve matches. **The 2× is Thelen's, not Katz's measurement** |
| Activation dynamics | first order, implicit, τ 15 ms up and 50 ms down, constant | Thelen 2003, Eqs. 1–2: τ_act·(0.5 + 1.5a) and τ_deact/(0.5 + 1.5a), citing Winters 1995 | values match, the form does not (already 2.3) |
| Tendon | `(e^{35ε} − 1)/(e^{35·0.033} − 1)` to 3.3 % strain, then the tangent; slack length 0.5·L₀ | k = 35 is De Groote 2016's k_T, which reaches F₀ at 4.74 % strain (OpenSim's header: "0.049 … rather than 0.0474"). Zajac 1989's 3.3 % is recalled; Arnold 2010 uses 0.033. Thelen's tendon is a different curve (Eq. 5, ε₀ = 0.04). Arnold 2010's ratio of slack length to optimal fiber length has a median of about 1.3 | **a combination no source has**: De Groote's stiffness at Zajac's strain (checked: OpenSim's header). **The slack length of 0.5·L₀ has no source** |
| Pennation | constant | the fixed-width model, `l·sin α = l₀·sin α₀` (Millard 2013, Eqs. 11–12) | already 2.3 |
| Moment arm | `|(r × d̂)·â|`, documented as the distance to the joint center | the axial moment of the line of action, −∂l/∂θ for a straight path | **unsigned**; it is not the distance to the center unless the line is perpendicular to the axis |

**Flaws the literature names:**
- **A rigid tendon, with the fiber length the caller supplies.** Millard 2013 found a rigid tendon accurate only where tendon slack length < optimal fiber length; about 60 % of Arnold 2010's lower-limb compartments exceed it, the plantarflexors 6–8×.
- **The Gaussian never reaches zero** (0.57 at 0.5·L₀).
- **No history dependence, fiber types or temperature** (Millard 2013's own list).

**Missing, for games and simulation:**
- joint torque capacity: Σ F_max × moment arm, as Arnold 2010 reports maximal joint moments;
- per-muscle energetics (below);
- co-contraction stiffness (Cui 2008);
- reflexes on 2.6's proprioception (Geyer & Herr 2010);
- age and fiber-type presets (Thelen's older-adult set);
- per-muscle presets from Arnold 2010 (Table 1), Rajagopal 2016, Holzbaur 2005, scaled by Handsfield 2014.

## Fatigue and energetics (`fatigue`, `bioenergetics`)

**What matches.**
- The three-compartment equations and both regimes are Xia & Frey-Law 2008's, as Xia 2018 reproduces them and as Frey-Law 2012's appendix gives them. Xia 2008 itself is closed access; its abstract was read.
- sharira's regime test is per step (the implicit step would make M_R negative), where Xia's is on the state (M_R < TL − M_A). They differ in a band about F·TL/(L + F) wide. Endurance agrees with an RK4 solution of Xia's rule to 0.02 s, and the state after an hour to 6 digits.
- L = 10 is the papers' value.
- `time_to_exhaustion`'s closed form is within 0.6 s of RK4 at 30–80 % MVC.

**The rates.** sharira's defaults are F = 0.009/s and R = 0.002/s. **Neither appears in Frey-Law, Looft & Heitsman 2012's Table 1** (checked, from its PubMed Central record):

| Region | F (1/s) | R (1/s) | Sustainable load (% MVC) |
|---|---|---|---|
| General | 0.00970 | 0.00091 | 8.6 |
| Ankle | 0.00589 | 0.00058 | 9.0 |
| Knee | 0.01500 | 0.00149 | 9.0 |
| Trunk | 0.00755 | 0.00075 | 9.0 |
| Shoulder | 0.01820 | 0.00168 | 8.5 |
| Elbow | 0.00912 | 0.00094 | 9.4 |
| Hand / grip | 0.00980 | 0.00064 | 6.1 |

sharira's sustainable load, R/(F + R), is 18.2 %. Its endurance at 20 % MVC is 1,099 s, where the general set gives 517 s and Frey Law & Avin 2010's power law 531 s. Whether Xia 2008 used 0.009 and 0.002 is unverified: the paper is closed access, and the Rust records no source.

**Refinements now in use.**
- **The 3CC-r model** (Looft, Herkert & Frey-Law 2018) multiplies R by r = 15 during rest (TL = 0; r = 30 for the hand). Over 351 data points, the general set's error fell from 23.9 % to 8.2 %. The paper's text leaves open whether r enters one equation or both. Read with r in one, the pools stop summing to 1; Rakshit 2022 and Michaud 2024 put it in both.
- **Power-law endurance curves** per joint: Frey Law & Avin 2010, a meta-analysis of 194 studies; general ET = 21.92·f^−1.98.

**Flaws.**
- a hard sustainable threshold, whose existence is unclear;
- under-prediction above about 80 % MVC;
- recovery fitted to sustained holds over-predicts intermittent fatigue by 19–29 %;
- F is far better identified than R;
- the 3CC-r cliff at TL = 0: a 1 % MVC idle loses the rest multiplier.

The binary32 offset ADR 005 measures (MF 0.012 % low) is far below the model's own error, which is 29–47 % between subject groups.

**The coupling.** `MetabolicCoupling::tick` rebuilds F and R from the defaults (its doc says custom rates are replaced), so a per-joint preset would be lost. Its linear energy-to-rate multiplier and its ×0.3 anaerobic recovery have no literature basis the reviewer could find.

**Energetics.** OpenSim documents the models:
- **Umberger 2003, 2010:** activation and maintenance heat, shortening heat, and work;
- **Bhargava 2004.**

Koelewijn 2019 compared seven models: all correlate with measured cost at 0.9 or better, Bhargava and Lichtwark–Wilson best (0.95–0.96). Margaria 1968's constant efficiencies predicted absolute changes best. A per-muscle energy rate could drive rasayan's ATP demand, and PCr recovery could drive 3CC-r's r.

## Gait and balance (`gait`, `biomechanics`)

| Preset or formula | sharira | The literature (reviewer read unless marked) | Status |
|---|---|---|---|
| Human walk | T 1.0 s, β 0.60, L 1.4 m | β 0.64, L 1.36 m, T 1.04 s at 1.31 m/s (Donelan & Kram 1997) | good |
| Human run | T 0.7 s, β 0.35, L 2.5 m | β 0.326, T ≈ 0.70 s, L ≈ 2.5 m at 3.61 m/s (Patoz 2022) | good |
| Walk-to-run bracket | 2.0 m/s | Froude ≈ 0.5 (Kram, Domingo & Ferris 1997): 2.1 m/s for a 0.9 m leg | right for an adult human only |
| Quadruped walk, trot, canter, gallop | β 0.75 / 0.5 / 0.4 / 0.3 | horse walk β about 0.62 fore, 0.58 hind; trot 0.39–0.49; canter 0.31 at 7 m/s; gallop 0.26 at 10 m/s and about 0.18 at 17 m/s (Rhodin 2022, Takahashi 2023, Witte 2006) | β too high in every quadruped gait |
| Offsets | Hildebrand touchdown fractions | Hildebrand's convention (through Renous 2004) | correct |
| Mean GRF per limb | m·g/(n·β) | weight support over a stride (Usherwood 2018) | correct |
| Peak GRF (doc) | π/2 × the mean | half-sine π·m·g/(4β) for a biped. Measured human running 2.4–2.6 BW, which the half-sine underestimates by 8–12 %. Walking is M-shaped | the half-sine fits running, not walking |
| ZMP | point-mass `x − y·aₓ/(g + a_y)`, documented as neglecting angular momentum | equals the CMP for a point mass (Popovic, Goswami & Herr 2005); "fictitious" outside the support polygon (Vukobratović & Borovac 2004) | **returns a point when g + a_y < 0**, where no support is possible |
| Stability margin | CoM projection to the hull's edge | a static criterion (McGhee & Frank 1968), "not sufficient in dynamic situations" (Hof 2005) | static only |

**Flaws** (each checked against `gait.rs` by arithmetic):
1. **The phase spins during a blend.** A limb's phase is `t/T(t) − offset`. When the controller blends durations, the phase moves by t·Δ(1/T): a walk-to-run blend (T 1.0 → 0.7 s) begun at t = 100 s turns the phase 43 cycles in 0.3 s. The error grows with session time, as P6's clock finding does.
2. **Stance feet skate.** A stance foot sweeps L/2 in the body frame (`-(pos/β − ½)·L/2`), but it must sweep β·L to stay planted, so it slides at v·(1 − 1/(2β)): +0.23 m/s in the walk and −1.5 m/s in the run. Only the trot (β = ½) is free of it.
3. **The controller's speed never reaches the cycle.** A walk set to 1.0 m/s still plays its 1.4 m/s cycle; the literature has stride length and frequency both rising with speed.
4. **Gait brackets in absolute m/s** (horse-sized), with no hysteresis and a fixed 0.3 s blend.
5. **The swing arc** is a fixed 5 cm parabola that lands moving vertically (about 0.5 m/s in the walk) and peaks where a human toe is lowest (Winter 1992).
6. **Equal load per limb.** Dogs carry 60 % on their forelimbs.
7. **A fixed step width of 0.20 m**, where the human preferred width is about 0.13 × leg length.
8. **`DoubleSupport` and `Flight` are never returned.**

**Stability measures to add** (Hof, Gazendam & Sinke 2005; Pratt 2006, not accessed; Koolen 2012):
- the extrapolated CoM / instantaneous capture point, ξ = r + v/ω₀ with ω₀ = √(g/l);
- the margin of stability: ξ's signed distance to the support polygon, which `shar_stability_margin` can already compute;
- capture-point dynamics, ξ(t) = p + (ξ₀ − p)·e^{ω₀t};
- a multi-segment ZMP, once 2.3 gives segment centers of mass.

## Joints, IK, segments and scaling (`joint`, `ik`, `kinematics`, `allometry`, `bridge`)

**Joint limits.** sharira clamps each XYZ Euler angle, which the literature calls an outdated form.
- Baerlocher & Boulic 2001: per-axis Euler limits "can hardly match real motion ranges", and the Euler swing has two singularities.
- Their recommendation, and what physics engines do: **swing-twist**. Twist about the bone's axis gets a range; swing is limited by an ellipse or polygon; each degree of freedom is locked, limited or free (PhysX D6, Jolt's swing-twist constraint).

The f32 and f64 tiers split the angles differently at the gimbal lock (class F (2)). That is a property of the Euler method: glam's lock branch begins at a threshold that differs by nine orders of magnitude between the tiers.

The shoulder preset limits y to −45 … 180° (checked: `joint.rs`). Its y is the middle Euler angle, an `asin`, so it lies in [−90°, 90°] and the 180° can never bind. The preset's comments name axes that fit a bone along Z, while sharira's bones run along Y. A swing-twist joint with per-DOF modes also delivers 2.3's DOF enforcement for Hinge, Pivot and Saddle in one mechanism, at no transcendental cost for the range test.

**IK.**
- `rotation_between` returns the identity whenever the vectors' dot product exceeds 0.999999 (checked: `ik.rs`). An aim under 1.41 mrad is lost, so FABRIK tolerances finer than about 10⁻³ of a bone's length cannot show in the pose; P6 measured those tolerances.
- FABRIK clamps only after converging, where Aristidou & Lasenby 2011 clamp in every pass.
- It cannot bend a collinear chain; Aristidou, Chrysanthou & Lasenby 2016 perturb it by about 2°. The port records this case: `port-parity.md` §30.
- Its slow approach near full reach is inherent. A stall test, or a few Newton steps from FABRIK's seed (Xu 2022), bounds it.
- Hinge-constrained two-bone IK is analytic: the knee angle about the hinge axis, then a swivel about the root-target axis (Tolani, Goswami & Badler 2000).

**Segment parameters.** Point masses at bone origins put the CoM wrong for every segment. For 2.3, de Leva 1996 is the better table: its segments run joint center to joint center, as sharira's bones do, it is sex-specific, and it gives three radii of gyration, so inertia tensors follow. Its CoM fractions (thigh 40.95 %, shank 43.95 %, upper arm 57.72 % from the proximal joint, male) were read from the BMClab reproduction. Dempster / Winter is the alternative: thigh 43.3 %, one radius per segment.

**Allometry** (sharira's defaults checked in `allometry.rs`):
- Bone length 0.30·M^0.33 is cited to McMahon 1975, but its exponent is geometric similarity: McMahon's elastic similarity gives M^0.25. Alexander 1979 found mammals near geometric similarity as a whole, and bovids elastic.
- Stride 1.1·M^0.38 m at 1.0·M^−0.17 Hz gives a 70 kg animal a 5.5 m stride at 0.49 Hz, against sharira's own human walk of 1.4 m at 1.0 Hz (checked by arithmetic). Heglund & Taylor 1988 give speed ∝ M^0.2 and frequency ∝ M^−0.15 at equivalent speeds.
- **To verify:**
  - the bird heart rate of 480·M^−0.23, which may be inverted: Calder 1968's resting birds are lower than mammals, 155.8·M^−0.282 (recalled);
  - Kleiber's coefficient, 3.39 W against sharira's 3.5 (recalled);
  - the bird skeletal-mass coefficient against Prange 1979 (recalled).
- **Bone strength:**
  - The bridge drops Carter & Hayes's strain-rate factor ε̇^0.06, so ε̇ = 1/s is assumed.
  - Keller 1994's "137·ρ^1.88" was not found in any source the reviewer could read, and it is an ultimate strength, not a yield one. With E ∝ ρ³ it implies a yield strain of 1.8–14 %, where 0.7–0.85 % is measured.
  - One consistent source (Carter & Hayes's E and σ_ult) is recommended. *(Done in 2.2.0, both tiers: 68 ρ² MPa, the
    strain at failure 0.0179 / ρ. The fit's source was found too: Keyak et al., for the ash density. ADR 002 row 24.)*

**Missing:**
- joint torques: a rest angle, a passive moment that stiffens near the limits (Riener & Edrich 1999), damping, soft limits;
- per-segment inertia tensors;
- range-of-motion presets beyond the knee and shoulder (CDC, Soucie 2011);
- multi-effector FABRIK, CCD and damped least squares;
- a best-effort pose for unreachable targets;
- coupled limits (twist range as a function of swing);
- a Condyloid joint type ("Planar" is mislabelled as the wrist).

## Doc comments corrected in part 3

These describe sharira's own code, whose computations are unchanged:
- **`muscle`:**
  - the passive curve's k_PE = 4 is De Groote 2016's (Thelen's is 5);
  - the concentric curve leaves out Thelen's activation-scaled V_max;
  - the eccentric 2× slope is Thelen's assumption;
  - the tendon is De Groote's stiffness at Zajac's strain;
  - the moment arm is unsigned, and is the moment about the axis, not the distance to the center.
- **`fatigue`:** the default rates are not Frey-Law 2012's; its general set is given.
- **`allometry`:** the bone-length exponent is geometric similarity.
- **`biomechanics`:** the ZMP returns a point even when g + a_y < 0.
- **`bridge`:** Carter & Hayes's strain rate is taken as 1/s, and the Keller fit's source is unverified.

## References

**Muscle**
- Thelen 2003, J Biomech Eng 125:70, doi:10.1115/1.1531112
- Millard et al. 2013, J Biomech Eng 135:021005, doi:10.1115/1.4023390
- De Groote et al. 2016, Ann Biomed Eng 44:2922, doi:10.1007/s10439-016-1591-9
- Hill 1938, Proc R Soc B 126:136, doi:10.1098/rspb.1938.0050
- Katz 1939, J Physiol 96:45, doi:10.1113/jphysiol.1939.sp003756 (not obtained)
- Zajac 1989, Crit Rev Biomed Eng 17:359 (not obtained)
- Arnold et al. 2010, doi:10.1007/s10439-009-9852-5
- Rajagopal et al. 2016, doi:10.1109/TBME.2016.2586891
- Holzbaur et al. 2005, doi:10.1007/s10439-005-3320-7
- Handsfield et al. 2014, doi:10.1016/j.jbiomech.2013.12.002
- Alcazar et al. 2019, doi:10.3389/fphys.2019.00769
- Cui et al. 2008, doi:10.1016/j.jbiomech.2008.03.024
- Geyer & Herr 2010, doi:10.1109/TNSRE.2010.2047592
- OpenSim's source, opensim-org/opensim-core, OpenSim/Actuators

**Fatigue and energetics**
- Xia & Frey-Law 2008, J Biomech 41:3046, doi:10.1016/j.jbiomech.2008.07.013
- Frey-Law, Looft & Heitsman 2012, J Biomech 45:1803, doi:10.1016/j.jbiomech.2012.04.018
- Frey Law & Avin 2010, Ergonomics 53:109, doi:10.1080/00140130903389068
- Looft, Herkert & Frey-Law 2018, J Biomech 77:16, doi:10.1016/j.jbiomech.2018.06.005
- Rakshit et al. 2022, doi:10.1016/j.jbiomech.2022.111224
- Michaud et al. 2024, doi:10.3389/fphys.2024.1366172
- Umberger, Gerritsen & Martin 2003, doi:10.1080/1025584031000091678
- Bhargava, Pandy & Anderson 2004, doi:10.1016/S0021-9290(03)00239-2
- Koelewijn, Heinrich & van den Bogert 2019, doi:10.1371/journal.pone.0222037

**Gait and balance**
- Donelan & Kram 1997, J Exp Biol 200:3193
- Patoz et al. 2022, doi:10.3389/fphys.2022.1044363
- Kram, Domingo & Ferris 1997, doi:10.1242/jeb.200.4.821
- Rhodin et al. 2022, doi:10.3390/ani12213053
- Takahashi et al. 2023, doi:10.1371/journal.pone.0286409
- Witte, Hirst & Wilson 2006, doi:10.1242/jeb.02518
- Heglund & Taylor 1988, doi:10.1242/jeb.138.1.301
- Usherwood et al. 2018, doi:10.1016/j.jbiomech.2018.09.004
- Popovic, Goswami & Herr 2005, doi:10.1177/0278364905058363
- Vukobratović & Borovac 2004, Int J Humanoid Robot 1:157
- Hof, Gazendam & Sinke 2005, doi:10.1016/j.jbiomech.2004.03.025
- Koolen et al. 2012, IJRR 31:1094
- Winter 1992, Phys Ther 72:45
- Donelan, Kram & Kuo 2001, doi:10.1098/rspb.2001.1761
- Nudds, Codd & Sellers 2009, doi:10.1371/journal.pone.0006927

**Joints, IK, segments and scaling**
- Baerlocher & Boulic 2001, doi:10.1007/978-0-306-47002-8_16
- Wilhelms & Van Gelder 2001, doi:10.1080/10867651.2001.10487539
- Aristidou & Lasenby 2011, doi:10.1016/j.gmod.2011.05.003
- Aristidou, Chrysanthou & Lasenby 2016, doi:10.1002/cav.1630
- Tolani, Goswami & Badler 2000, Graphical Models 62:353
- de Leva 1996, doi:10.1016/0021-9290(95)00178-6
- Biewener 2005, J Exp Biol 208:1665
- White & Seymour 2003, doi:10.1073/pnas.0436428100
- Savage et al. 2004, Funct Ecol 18:257
- Keller 1994, doi:10.1016/0021-9290(94)90056-6
- Riener & Edrich 1999, doi:10.1016/S0021-9290(99)00009-3
- Soucie et al. 2011, Haemophilia 17:500
- PhysX D6 joint and Jolt swing-twist documentation

**The gates** after part 3: every step exits 0 in 1,821 s, with the corrected comments in both tiers and the five
bundles.
