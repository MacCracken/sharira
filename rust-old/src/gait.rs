use hisab::Vec3;
use serde::{Deserialize, Serialize};

/// Gait phase within a cycle.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[non_exhaustive]
pub enum GaitPhase {
    Stance,
    Swing,
    DoubleSupport,
    Flight,
}

/// Locomotion gait type.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[non_exhaustive]
pub enum GaitType {
    Walk,
    Run,
    Trot,
    Canter,
    Gallop,
    Crawl,
    Slither,
    Hop,
    Fly,
    Swim,
}

/// A gait cycle definition.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GaitCycle {
    pub gait_type: GaitType,
    pub cycle_duration_s: f32, // one full cycle (seconds)
    pub duty_factor: f32,      // fraction of cycle foot is on ground (0-1)
    pub stride_length_m: f32,  // distance covered per cycle (meters)
    /// Footfall (touchdown) time of each limb as a fraction of the cycle
    /// (0.0-1.0), Hildebrand's convention: a limb with offset `φ` touches down
    /// at `φ × cycle_duration_s` and stays in stance for `duty_factor` of the
    /// cycle. Quadruped order is `[LF, RF, LH, RH]`.
    pub limb_phase_offsets: Vec<f32>,
}

impl GaitCycle {
    /// Speed from stride length and cycle time (m/s).
    #[must_use]
    #[inline]
    pub fn speed(&self) -> f32 {
        if self.cycle_duration_s <= 0.0 {
            return 0.0;
        }
        self.stride_length_m / self.cycle_duration_s
    }
}

/// A complete gait definition.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Gait {
    pub name: String,
    pub gait_type: GaitType,
    pub speed_range: (f32, f32), // min/max speed in m/s
    pub cycle: GaitCycle,
}

impl Gait {
    /// Human walk (~1.4 m/s, duty factor ~0.6).
    #[must_use]
    pub fn human_walk() -> Self {
        Self {
            name: "walk".into(),
            gait_type: GaitType::Walk,
            speed_range: (0.5, 2.0),
            cycle: GaitCycle {
                gait_type: GaitType::Walk,
                cycle_duration_s: 1.0,
                duty_factor: 0.6,
                stride_length_m: 1.4,
                limb_phase_offsets: vec![0.0, 0.5], // left, right
            },
        }
    }

    /// Human run (~3 m/s, duty factor ~0.35, includes flight phase).
    #[must_use]
    pub fn human_run() -> Self {
        Self {
            name: "run".into(),
            gait_type: GaitType::Run,
            speed_range: (2.0, 10.0),
            cycle: GaitCycle {
                gait_type: GaitType::Run,
                cycle_duration_s: 0.7,
                duty_factor: 0.35,
                stride_length_m: 2.5,
                limb_phase_offsets: vec![0.0, 0.5],
            },
        }
    }

    /// Quadruped walk (horse, duty factor ~0.75).
    #[must_use]
    pub fn quadruped_walk() -> Self {
        Self {
            name: "quadruped_walk".into(),
            gait_type: GaitType::Walk,
            speed_range: (0.5, 2.0),
            cycle: GaitCycle {
                gait_type: GaitType::Walk,
                cycle_duration_s: 1.2,
                duty_factor: 0.75,
                stride_length_m: 1.8,
                // Lateral-sequence walk: LH → LF → RH → RF, a quarter cycle apart.
                limb_phase_offsets: vec![0.0, 0.5, 0.75, 0.25], // LF, RF, LH, RH
            },
        }
    }

    /// Quadruped trot (diagonal pairs move together).
    #[must_use]
    pub fn quadruped_trot() -> Self {
        Self {
            name: "trot".into(),
            gait_type: GaitType::Trot,
            speed_range: (2.0, 5.0),
            cycle: GaitCycle {
                gait_type: GaitType::Trot,
                cycle_duration_s: 0.8,
                duty_factor: 0.5,
                stride_length_m: 2.5,
                limb_phase_offsets: vec![0.0, 0.5, 0.5, 0.0], // LF+RH, RF+LH
            },
        }
    }

    /// Current phase for a limb at given time (seconds; any sign — the cycle
    /// is periodic).
    ///
    /// Returns [`GaitPhase::Stance`] for an unknown limb or a non-positive /
    /// non-finite cycle duration.
    #[must_use]
    pub fn limb_phase(&self, limb_index: usize, time_s: f32) -> GaitPhase {
        match self.limb_cycle_position(limb_index, time_s) {
            Some(pos) if pos >= self.cycle.duty_factor => GaitPhase::Swing,
            _ => GaitPhase::Stance,
        }
    }

    /// Position of a limb within its own step cycle (0-1): 0 at touchdown,
    /// `duty_factor` at lift-off. `None` for an unknown limb or invalid cycle.
    #[inline]
    fn limb_cycle_position(&self, limb_index: usize, time_s: f32) -> Option<f32> {
        let offset = *self.cycle.limb_phase_offsets.get(limb_index)?;
        let duration = self.cycle.cycle_duration_s;
        if !(duration.is_finite() && duration > 0.0 && time_s.is_finite()) {
            return None;
        }
        let cycle_pos = time_s / duration;
        // rem_euclid keeps negative times in [0, 1); fract() does not.
        // The result can round up to exactly 1.0 for tiny negative inputs.
        let pos = (cycle_pos - offset).rem_euclid(1.0);
        Some(if pos >= 1.0 { 0.0 } else { pos })
    }

    /// Quadruped canter (3-beat asymmetric gait, 4-8 m/s).
    ///
    /// Right lead: LH → RH+LF (diagonal pair) → RF (lead fore) → suspension.
    #[must_use]
    pub fn quadruped_canter() -> Self {
        Self {
            name: "canter".into(),
            gait_type: GaitType::Canter,
            speed_range: (4.0, 8.0),
            cycle: GaitCycle {
                gait_type: GaitType::Canter,
                cycle_duration_s: 0.6,
                duty_factor: 0.4,
                stride_length_m: 3.5,
                limb_phase_offsets: vec![0.2, 0.4, 0.0, 0.2], // LF, RF, LH, RH (right lead)
            },
        }
    }

    /// Quadruped gallop (4-beat, duty ~0.3, 8-15 m/s).
    ///
    /// Transverse gallop (left lead): RH → LH → RF → LF → suspension, the
    /// gathered flight phase following lift-off of the lead fore.
    #[must_use]
    pub fn quadruped_gallop() -> Self {
        Self {
            name: "gallop".into(),
            gait_type: GaitType::Gallop,
            speed_range: (8.0, 15.0),
            cycle: GaitCycle {
                gait_type: GaitType::Gallop,
                cycle_duration_s: 0.45,
                duty_factor: 0.3,
                stride_length_m: 5.0,
                limb_phase_offsets: vec![0.42, 0.32, 0.12, 0.0], // LF, RF, LH, RH
            },
        }
    }

    /// Speed from stride length and cycle time.
    #[must_use]
    #[inline]
    pub fn speed(&self) -> f32 {
        if self.cycle.cycle_duration_s <= 0.0 {
            return 0.0;
        }
        self.cycle.stride_length_m / self.cycle.cycle_duration_s
    }

    /// Compute foot placements at a given time in the gait cycle.
    ///
    /// `stride_origin`: world-space position of the stride center
    /// `heading`: direction of travel; projected onto the XZ ground plane
    /// (defaults to +X if it has no horizontal component)
    ///
    /// Returns a `FootPlacement` per limb with ground contact info. With an
    /// invalid cycle (non-positive duration) every foot is planted at the
    /// stride center.
    #[must_use]
    pub fn foot_placements(
        &self,
        time_s: f32,
        stride_origin: Vec3,
        heading: Vec3,
    ) -> Vec<FootPlacement> {
        let heading_norm = Vec3::new(heading.x, 0.0, heading.z)
            .try_normalize()
            .unwrap_or(Vec3::X);
        // Perpendicular (lateral) direction
        let lateral = Vec3::new(-heading_norm.z, 0.0, heading_norm.x);
        let limb_count = self.cycle.limb_phase_offsets.len();
        let half_stride = self.cycle.stride_length_m * 0.5;

        (0..limb_count)
            .map(|i| {
                let phase = self.limb_phase(i, time_s);
                let Some(limb_pos) = self.limb_cycle_position(i, time_s) else {
                    return FootPlacement {
                        limb_index: i,
                        ground_position: stride_origin,
                        contact_normal: Vec3::Y,
                        phase,
                    };
                };

                // Forward position along stride
                let forward_t = if limb_pos < self.cycle.duty_factor {
                    // Stance: foot moves backward relative to body
                    -(limb_pos / self.cycle.duty_factor - 0.5)
                } else {
                    // Swing: foot moves forward
                    let swing_t =
                        (limb_pos - self.cycle.duty_factor) / (1.0 - self.cycle.duty_factor);
                    swing_t - 0.5
                };
                let forward_offset = heading_norm * (forward_t * half_stride);

                // Lateral offset: alternate sides for bipedal, spread for quadrupeds
                let side = if i % 2 == 0 { -1.0 } else { 1.0 };
                let lateral_spread = 0.1; // default 10cm lateral spread
                let lateral_offset = lateral * (side * lateral_spread);

                // Height: on ground during stance, arced during swing
                let height = if phase == GaitPhase::Stance {
                    0.0
                } else {
                    let swing_t =
                        (limb_pos - self.cycle.duty_factor) / (1.0 - self.cycle.duty_factor);
                    // Parabolic arc: max height at midswing
                    0.05 * 4.0 * swing_t * (1.0 - swing_t)
                };

                let ground_position =
                    stride_origin + forward_offset + lateral_offset + Vec3::new(0.0, height, 0.0);

                FootPlacement {
                    limb_index: i,
                    ground_position,
                    contact_normal: Vec3::Y,
                    phase,
                }
            })
            .collect()
    }
}

impl Gait {
    /// Blend two gaits by interpolating all cycle parameters.
    /// `t=0.0` returns `a`, `t=1.0` returns `b`.
    ///
    /// Limb phase offsets are circular, so they interpolate along the shorter
    /// way round the cycle (0.75 → 0.0 passes through 0.875, not 0.375);
    /// offsets exactly half a cycle apart move forward. A limb missing from one
    /// gait is treated as offset 0.0.
    #[must_use]
    pub fn blend(a: &Gait, b: &Gait, t: f32) -> Gait {
        let t = if t.is_nan() { 0.0 } else { t.clamp(0.0, 1.0) };
        let inv = 1.0 - t;

        let max_limbs = a
            .cycle
            .limb_phase_offsets
            .len()
            .max(b.cycle.limb_phase_offsets.len());
        let limb_phase_offsets: Vec<f32> = (0..max_limbs)
            .map(|i| {
                let a_val = a.cycle.limb_phase_offsets.get(i).copied().unwrap_or(0.0);
                let b_val = b.cycle.limb_phase_offsets.get(i).copied().unwrap_or(0.0);
                wrap_unit(a_val + t * shortest_arc(a_val, b_val))
            })
            .collect();

        let gait_type = if t < 0.5 { a.gait_type } else { b.gait_type };

        Gait {
            name: format!("blend({},{})", a.name, b.name),
            gait_type,
            speed_range: (
                inv * a.speed_range.0 + t * b.speed_range.0,
                inv * a.speed_range.1 + t * b.speed_range.1,
            ),
            cycle: GaitCycle {
                gait_type,
                cycle_duration_s: inv * a.cycle.cycle_duration_s + t * b.cycle.cycle_duration_s,
                duty_factor: inv * a.cycle.duty_factor + t * b.cycle.duty_factor,
                stride_length_m: inv * a.cycle.stride_length_m + t * b.cycle.stride_length_m,
                limb_phase_offsets,
            },
        }
    }
}

/// Signed shortest arc (cycles) from phase `a` to phase `b`, in (-0.5, 0.5];
/// a tie (exactly half a cycle) goes forward.
#[inline]
fn shortest_arc(a: f32, b: f32) -> f32 {
    let d = b - a;
    if d > -0.5 && d <= 0.5 {
        d // fast path: phases already in [0, 1) and within half a cycle
    } else {
        d - (d - 0.5).ceil()
    }
}

/// Wrap a phase into [0, 1).
#[inline]
fn wrap_unit(x: f32) -> f32 {
    if (0.0..1.0).contains(&x) {
        return x;
    }
    let w = x - x.floor();
    // `x - floor(x)` rounds up to 1.0 for tiny negative x.
    if w >= 1.0 { 0.0 } else { w }
}

/// State machine for speed-dependent gait selection and smooth transitions.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GaitController {
    gaits: Vec<(f32, Gait)>,
    current_speed: f32,
    transition_progress: f32,
    transition_duration: f32,
    previous_gait_index: usize,
    current_gait_index: usize,
}

impl GaitController {
    /// Create from a list of `(max_speed, Gait)` pairs (m/s). Sorted internally by speed.
    ///
    /// `transition_duration` is in seconds; zero (or negative/NaN) switches
    /// gaits instantly.
    #[must_use]
    pub fn new(mut gaits: Vec<(f32, Gait)>, transition_duration: f32) -> Self {
        gaits.sort_by(|a, b| a.0.total_cmp(&b.0));
        Self {
            gaits,
            current_speed: 0.0,
            transition_progress: 1.0,
            transition_duration,
            previous_gait_index: 0,
            current_gait_index: 0,
        }
    }

    /// Default bipedal controller: idle(0) -> walk(2) -> run(10).
    #[must_use]
    pub fn bipedal_default() -> Self {
        let idle = Gait {
            name: "idle".into(),
            gait_type: GaitType::Walk,
            speed_range: (0.0, 0.5),
            cycle: GaitCycle {
                gait_type: GaitType::Walk,
                cycle_duration_s: 1.0,
                duty_factor: 1.0,
                stride_length_m: 0.0,
                limb_phase_offsets: vec![0.0, 0.5],
            },
        };
        Self::new(
            vec![
                (0.5, idle),
                (2.0, Gait::human_walk()),
                (10.0, Gait::human_run()),
            ],
            0.3,
        )
    }

    /// Default quadrupedal controller: walk(2) -> trot(5) -> canter(8) -> gallop(15).
    #[must_use]
    pub fn quadrupedal_default() -> Self {
        Self::new(
            vec![
                (2.0, Gait::quadruped_walk()),
                (5.0, Gait::quadruped_trot()),
                (8.0, Gait::quadruped_canter()),
                (15.0, Gait::quadruped_gallop()),
            ],
            0.3,
        )
    }

    /// Set target speed. Triggers a transition if the gait bracket changes.
    pub fn set_speed(&mut self, speed: f32) {
        self.current_speed = speed;
        let new_index = self.gait_index_for_speed(speed);
        if new_index != self.current_gait_index {
            self.previous_gait_index = self.current_gait_index;
            self.current_gait_index = new_index;
            // A zero-length transition completes immediately.
            self.transition_progress = if self.transition_duration > 0.0 {
                0.0
            } else {
                1.0
            };
        }
    }

    /// Advance transition state by `dt` seconds. Non-positive or NaN `dt` is a no-op.
    pub fn update(&mut self, dt: f32) {
        if dt.is_nan() || dt <= 0.0 || self.transition_progress >= 1.0 {
            return;
        }
        self.transition_progress = if self.transition_duration > 0.0 {
            (self.transition_progress + dt / self.transition_duration).min(1.0)
        } else {
            1.0
        };
    }

    /// Get the current effective gait (blended during transitions).
    #[must_use]
    pub fn current_gait(&self) -> Gait {
        if self.gaits.is_empty() {
            return Gait::human_walk();
        }
        if self.transition_progress >= 1.0 || self.previous_gait_index == self.current_gait_index {
            return self.gaits[self.current_gait_index].1.clone();
        }
        Gait::blend(
            &self.gaits[self.previous_gait_index].1,
            &self.gaits[self.current_gait_index].1,
            self.transition_progress,
        )
    }

    /// Whether a transition is in progress.
    #[must_use]
    pub fn is_transitioning(&self) -> bool {
        self.transition_progress < 1.0 && self.previous_gait_index != self.current_gait_index
    }

    /// Current speed.
    #[must_use]
    pub fn speed(&self) -> f32 {
        self.current_speed
    }

    /// Find which gait bracket a given speed falls into.
    fn gait_index_for_speed(&self, speed: f32) -> usize {
        for (i, (max_speed, _)) in self.gaits.iter().enumerate() {
            if speed <= *max_speed {
                return i;
            }
        }
        self.gaits.len().saturating_sub(1)
    }
}

/// Foot placement data for a single limb at a point in time.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FootPlacement {
    pub limb_index: usize,
    pub ground_position: Vec3,
    pub contact_normal: Vec3,
    pub phase: GaitPhase,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn human_walk_speed() {
        let w = Gait::human_walk();
        assert!(
            (w.speed() - 1.4).abs() < 0.01,
            "walk speed should be ~1.4 m/s, got {}",
            w.speed()
        );
    }

    #[test]
    fn run_faster_than_walk() {
        assert!(Gait::human_run().speed() > Gait::human_walk().speed());
    }

    #[test]
    fn stance_and_swing_alternate() {
        let w = Gait::human_walk();
        let stance = w.limb_phase(0, 0.0);
        let swing = w.limb_phase(0, 0.8); // past duty factor
        assert_eq!(stance, GaitPhase::Stance);
        assert_eq!(swing, GaitPhase::Swing);
    }

    #[test]
    fn left_right_offset() {
        let w = Gait::human_walk();
        // At t=0, left is stance. At t=0, right should be swing (offset 0.5, duty 0.6)
        let left = w.limb_phase(0, 0.0);
        let right = w.limb_phase(1, 0.0);
        // Left at 0.0 → stance (0.0 < 0.6)
        // Right at 0.5 → stance (0.5 < 0.6)
        assert_eq!(left, GaitPhase::Stance);
        assert_eq!(right, GaitPhase::Stance); // both in stance during double support
    }

    #[test]
    fn quadruped_four_limbs() {
        let t = Gait::quadruped_trot();
        assert_eq!(t.cycle.limb_phase_offsets.len(), 4);
    }

    #[test]
    fn trot_diagonal_pairs() {
        let t = Gait::quadruped_trot();
        // LF and RH should have same phase (both 0.0)
        assert_eq!(t.cycle.limb_phase_offsets[0], t.cycle.limb_phase_offsets[3]);
        // RF and LH should have same phase (both 0.5)
        assert_eq!(t.cycle.limb_phase_offsets[1], t.cycle.limb_phase_offsets[2]);
    }

    #[test]
    fn canter_speed() {
        let c = Gait::quadruped_canter();
        let speed = c.speed();
        assert!(
            speed > 4.0 && speed < 8.0,
            "canter speed ~5.8 m/s, got {speed}"
        );
        assert_eq!(c.cycle.limb_phase_offsets.len(), 4);
    }

    #[test]
    fn gallop_faster_than_canter() {
        assert!(Gait::quadruped_gallop().speed() > Gait::quadruped_canter().speed());
    }

    #[test]
    fn gallop_four_beat() {
        let g = Gait::quadruped_gallop();
        let offsets = &g.cycle.limb_phase_offsets;
        // All four offsets should be different (4-beat gait)
        for i in 0..4 {
            for j in (i + 1)..4 {
                assert!(
                    (offsets[i] - offsets[j]).abs() > 0.01,
                    "gallop should be 4-beat: limb {} and {} have same phase",
                    i,
                    j
                );
            }
        }
    }

    #[test]
    fn foot_placements_count() {
        let walk = Gait::human_walk();
        let placements = walk.foot_placements(0.0, Vec3::ZERO, Vec3::X);
        assert_eq!(placements.len(), 2, "biped should have 2 foot placements");

        let trot = Gait::quadruped_trot();
        let placements = trot.foot_placements(0.0, Vec3::ZERO, Vec3::X);
        assert_eq!(
            placements.len(),
            4,
            "quadruped should have 4 foot placements"
        );
    }

    #[test]
    fn foot_placements_stance_on_ground() {
        let walk = Gait::human_walk();
        let placements = walk.foot_placements(0.0, Vec3::ZERO, Vec3::X);
        for fp in &placements {
            if fp.phase == GaitPhase::Stance {
                assert!(
                    fp.ground_position.y.abs() < 0.001,
                    "stance foot should be on ground, y={}",
                    fp.ground_position.y
                );
            }
        }
    }

    #[test]
    fn foot_placements_swing_elevated() {
        let walk = Gait::human_walk();
        // Find a time where left foot is in swing
        let placements = walk.foot_placements(0.75, Vec3::ZERO, Vec3::X);
        for fp in &placements {
            if fp.phase == GaitPhase::Swing {
                assert!(
                    fp.ground_position.y > 0.0,
                    "swing foot should be elevated, y={}",
                    fp.ground_position.y
                );
            }
        }
    }

    // ── Blend tests ──

    #[test]
    fn blend_endpoints() {
        let a = Gait::human_walk();
        let b = Gait::human_run();
        let at0 = Gait::blend(&a, &b, 0.0);
        let at1 = Gait::blend(&a, &b, 1.0);
        assert!((at0.cycle.cycle_duration_s - a.cycle.cycle_duration_s).abs() < 1e-6);
        assert!((at0.cycle.duty_factor - a.cycle.duty_factor).abs() < 1e-6);
        assert!((at0.cycle.stride_length_m - a.cycle.stride_length_m).abs() < 1e-6);
        assert!((at1.cycle.cycle_duration_s - b.cycle.cycle_duration_s).abs() < 1e-6);
        assert!((at1.cycle.duty_factor - b.cycle.duty_factor).abs() < 1e-6);
        assert!((at1.cycle.stride_length_m - b.cycle.stride_length_m).abs() < 1e-6);
    }

    #[test]
    fn blend_midpoint() {
        let a = Gait::human_walk();
        let b = Gait::human_run();
        let mid = Gait::blend(&a, &b, 0.5);
        let expected_dur = (a.cycle.cycle_duration_s + b.cycle.cycle_duration_s) / 2.0;
        let expected_duty = (a.cycle.duty_factor + b.cycle.duty_factor) / 2.0;
        let expected_stride = (a.cycle.stride_length_m + b.cycle.stride_length_m) / 2.0;
        assert!((mid.cycle.cycle_duration_s - expected_dur).abs() < 1e-6);
        assert!((mid.cycle.duty_factor - expected_duty).abs() < 1e-6);
        assert!((mid.cycle.stride_length_m - expected_stride).abs() < 1e-6);
    }

    #[test]
    fn blend_different_limb_counts() {
        let biped = Gait::human_walk(); // 2 limbs
        let quad = Gait::quadruped_trot(); // 4 limbs
        let blended = Gait::blend(&biped, &quad, 0.5);
        assert_eq!(blended.cycle.limb_phase_offsets.len(), 4);
        // Third limb: biped padded with 0.0, quad has 0.5 → blended = 0.25
        assert!((blended.cycle.limb_phase_offsets[2] - 0.25).abs() < 1e-6);
    }

    // ── GaitController tests ──

    #[test]
    fn controller_selects_walk_at_low_speed() {
        let mut ctrl = GaitController::bipedal_default();
        ctrl.set_speed(1.0);
        ctrl.update(1.0); // complete any transition
        let gait = ctrl.current_gait();
        assert_eq!(gait.gait_type, GaitType::Walk);
        assert_eq!(gait.name, "walk");
    }

    #[test]
    fn controller_selects_run_at_high_speed() {
        let mut ctrl = GaitController::bipedal_default();
        ctrl.set_speed(5.0);
        ctrl.update(1.0);
        let gait = ctrl.current_gait();
        assert_eq!(gait.gait_type, GaitType::Run);
        assert_eq!(gait.name, "run");
    }

    #[test]
    fn controller_transitions_smoothly() {
        let mut ctrl = GaitController::bipedal_default();
        ctrl.set_speed(1.0);
        ctrl.update(1.0);
        // Now change to run
        ctrl.set_speed(5.0);
        assert!(ctrl.is_transitioning());
    }

    #[test]
    fn controller_update_completes_transition() {
        let mut ctrl = GaitController::bipedal_default();
        ctrl.set_speed(1.0);
        ctrl.update(1.0);
        ctrl.set_speed(5.0);
        assert!(ctrl.is_transitioning());
        ctrl.update(0.5); // transition_duration is 0.3, so 0.5 should complete it
        assert!(!ctrl.is_transitioning());
    }

    #[test]
    fn controller_current_gait_blended() {
        let mut ctrl = GaitController::bipedal_default();
        ctrl.set_speed(1.0);
        ctrl.update(1.0);
        let walk_dur = ctrl.current_gait().cycle.cycle_duration_s;
        ctrl.set_speed(5.0);
        ctrl.update(0.15); // half of 0.3s transition
        let blended = ctrl.current_gait();
        let run_dur = Gait::human_run().cycle.cycle_duration_s;
        // Should be between walk and run durations
        assert!(blended.cycle.cycle_duration_s < walk_dur);
        assert!(blended.cycle.cycle_duration_s > run_dur);
    }

    #[test]
    fn bipedal_default_preset() {
        let ctrl = GaitController::bipedal_default();
        // 3 gaits: idle(0.5), walk(2.0), run(10.0)
        assert_eq!(ctrl.gaits.len(), 3);
        assert!((ctrl.gaits[0].0 - 0.5).abs() < 1e-6);
        assert!((ctrl.gaits[1].0 - 2.0).abs() < 1e-6);
        assert!((ctrl.gaits[2].0 - 10.0).abs() < 1e-6);
    }

    #[test]
    fn quadrupedal_default_preset() {
        let ctrl = GaitController::quadrupedal_default();
        assert_eq!(ctrl.gaits.len(), 4);
        // Verify sorted ascending
        for i in 1..ctrl.gaits.len() {
            assert!(ctrl.gaits[i].0 > ctrl.gaits[i - 1].0);
        }
        assert!((ctrl.gaits[0].0 - 2.0).abs() < 1e-6);
        assert!((ctrl.gaits[1].0 - 5.0).abs() < 1e-6);
        assert!((ctrl.gaits[2].0 - 8.0).abs() < 1e-6);
        assert!((ctrl.gaits[3].0 - 15.0).abs() < 1e-6);
    }

    #[test]
    fn all_presets_valid() {
        let gaits = [
            Gait::human_walk(),
            Gait::human_run(),
            Gait::quadruped_walk(),
            Gait::quadruped_trot(),
            Gait::quadruped_canter(),
            Gait::quadruped_gallop(),
        ];
        for gait in &gaits {
            assert!(
                gait.cycle.cycle_duration_s > 0.0,
                "{}: invalid duration",
                gait.name
            );
            assert!(gait.cycle.duty_factor > 0.0, "{}: invalid duty", gait.name);
            assert!(
                gait.cycle.stride_length_m > 0.0,
                "{}: invalid stride",
                gait.name
            );
            assert!(gait.speed() > 0.0, "{}: invalid speed", gait.name);
            assert!(
                gait.speed_range.0 < gait.speed_range.1,
                "{}: invalid range",
                gait.name
            );
        }
    }

    // ── Footfall sequences (derived from limb_phase, not from the offsets) ──

    const LF: usize = 0;
    const RF: usize = 1;
    const LH: usize = 2;
    const RH: usize = 3;

    /// Touchdown time of each limb as a fraction of the cycle, found by
    /// scanning `limb_phase` for Swing → Stance transitions.
    fn touchdowns(gait: &Gait) -> Vec<f32> {
        let period = gait.cycle.cycle_duration_s;
        let steps = 1000;
        (0..gait.cycle.limb_phase_offsets.len())
            .map(|limb| {
                (0..steps)
                    .find(|&k| {
                        let t0 = (k as f32 - 1.0) / steps as f32 * period;
                        let t1 = k as f32 / steps as f32 * period;
                        gait.limb_phase(limb, t0) == GaitPhase::Swing
                            && gait.limb_phase(limb, t1) == GaitPhase::Stance
                    })
                    .map_or(f32::NAN, |k| k as f32 / steps as f32)
            })
            .collect()
    }

    /// Fraction of the cycle with no limb on the ground.
    fn flight_fraction(gait: &Gait) -> f32 {
        let period = gait.cycle.cycle_duration_s;
        let steps = 1000;
        let airborne = (0..steps)
            .filter(|&k| {
                let t = k as f32 / steps as f32 * period;
                (0..gait.cycle.limb_phase_offsets.len())
                    .all(|limb| gait.limb_phase(limb, t) == GaitPhase::Swing)
            })
            .count();
        airborne as f32 / steps as f32
    }

    /// Cycle-relative delay from limb `a`'s touchdown to limb `b`'s.
    fn lag(td: &[f32], a: usize, b: usize) -> f32 {
        (td[b] - td[a]).rem_euclid(1.0)
    }

    #[test]
    fn offsets_are_touchdown_times() {
        // An offset is the fraction of the cycle at which the limb touches down.
        let gait = Gait::quadruped_gallop();
        let td = touchdowns(&gait);
        for (limb, &offset) in gait.cycle.limb_phase_offsets.iter().enumerate() {
            assert!(
                (td[limb] - offset).abs() < 0.002,
                "limb {limb}: touchdown {} vs offset {offset}",
                td[limb]
            );
        }
    }

    #[test]
    fn quadruped_walk_is_lateral_sequence() {
        // Horse walk: LH → LF → RH → RF, evenly spaced.
        let td = touchdowns(&Gait::quadruped_walk());
        assert!((lag(&td, LH, LF) - 0.25).abs() < 0.01, "{td:?}");
        assert!((lag(&td, LF, RH) - 0.25).abs() < 0.01, "{td:?}");
        assert!((lag(&td, RH, RF) - 0.25).abs() < 0.01, "{td:?}");
        assert_eq!(flight_fraction(&Gait::quadruped_walk()), 0.0);
    }

    #[test]
    fn canter_right_lead_sequence() {
        // Right-lead canter: LH → (RH + LF diagonal together) → RF → suspension.
        let gait = Gait::quadruped_canter();
        let td = touchdowns(&gait);
        assert!(
            lag(&td, RH, LF).min(lag(&td, LF, RH)) < 0.01,
            "diagonal pair {td:?}"
        );
        assert!(
            lag(&td, LH, RH) > 0.0 && lag(&td, LH, RH) < lag(&td, LH, RF),
            "{td:?}"
        );
        assert!(
            flight_fraction(&gait) > 0.05,
            "canter has a suspension phase"
        );
    }

    #[test]
    fn gallop_transverse_sequence() {
        // Documented: RH → LH → RF → LF → flight (suspension after the lead fore).
        let gait = Gait::quadruped_gallop();
        let td = touchdowns(&gait);
        let (lh, rf, lf) = (lag(&td, RH, LH), lag(&td, RH, RF), lag(&td, RH, LF));
        assert!(0.0 < lh && lh < rf && rf < lf, "sequence {td:?}");
        assert!(
            flight_fraction(&gait) > 0.1,
            "gallop has a suspension phase"
        );
        // The suspension follows the lead fore lift-off, before RH lands again.
        let lift_off = td[LF] + gait.cycle.duty_factor;
        let t = (lift_off + 0.02).rem_euclid(1.0) * gait.cycle.cycle_duration_s;
        assert!((0..4).all(|limb| gait.limb_phase(limb, t) == GaitPhase::Swing));
    }

    #[test]
    fn limb_phase_handles_negative_time_and_bad_duration() {
        let w = Gait::human_walk();
        // Negative time wraps like positive time (periodic).
        for t in [-0.2_f32, -0.75, -3.1] {
            assert_eq!(w.limb_phase(0, t), w.limb_phase(0, t + 1.0), "t={t}");
            assert_eq!(w.limb_phase(1, t), w.limb_phase(1, t + 2.0), "t={t}");
        }
        let mut broken = Gait::human_walk();
        broken.cycle.cycle_duration_s = 0.0;
        assert_eq!(broken.limb_phase(0, 1.0), GaitPhase::Stance);
        let placements = broken.foot_placements(1.0, Vec3::ZERO, Vec3::X);
        assert!(placements.iter().all(|p| p.ground_position.is_finite()));
        let placements = w.foot_placements(-0.3, Vec3::ZERO, Vec3::X);
        assert!(placements.iter().all(|p| p.ground_position.is_finite()));
    }

    #[test]
    fn foot_placements_stay_on_ground_plane_for_tilted_heading() {
        let w = Gait::human_walk();
        let placements = w.foot_placements(0.1, Vec3::ZERO, Vec3::new(1.0, 0.8, 0.0));
        for p in placements.iter().filter(|p| p.phase == GaitPhase::Stance) {
            assert!(
                p.ground_position.y.abs() < 1e-6,
                "stance foot lifted: {p:?}"
            );
        }
    }

    #[test]
    fn blend_phase_offsets_take_shortest_arc() {
        // RH: 0.25 (walk) → 0.0 (trot) should pass through 0.125, not wrap
        // the long way round; 0.75 → 0.0 should pass through 0.875.
        let walk = Gait::quadruped_walk();
        let trot = Gait::quadruped_trot();
        let mid = Gait::blend(&walk, &trot, 0.5);
        for limb in 0..4 {
            let a = walk.cycle.limb_phase_offsets[limb];
            let b = trot.cycle.limb_phase_offsets[limb];
            let d = (b - a).rem_euclid(1.0);
            let d = if d > 0.5 { d - 1.0 } else { d };
            let expected = (a + 0.5 * d).rem_euclid(1.0);
            let got = mid.cycle.limb_phase_offsets[limb];
            assert!(
                (got - expected).abs() < 1e-6,
                "limb {limb}: {got} vs {expected}"
            );
            assert!((0.0..1.0).contains(&got));
        }
    }

    #[test]
    fn phase_helpers_wrap_any_input() {
        for (a, b, expected) in [
            (0.75_f32, 0.0_f32, 0.25_f32),
            (0.0, 0.75, -0.25),
            (0.0, 0.5, 0.5),
            (0.5, 0.0, 0.5),
            (0.1, 0.3, 0.2),
            (2.25, -0.5, 0.25), // out-of-range inputs take the slow path
        ] {
            assert!((shortest_arc(a, b) - expected).abs() < 1e-6, "{a} -> {b}");
        }
        for (x, expected) in [(0.25_f32, 0.25_f32), (1.0, 0.0), (-0.25, 0.75), (3.5, 0.5)] {
            assert!((wrap_unit(x) - expected).abs() < 1e-6, "{x}");
        }
        let w = wrap_unit(-1e-9);
        assert!((0.0..1.0).contains(&w));
    }

    #[test]
    fn controller_zero_duration_switches_instantly() {
        // Regression: with transition_duration = 0 a transition never completed.
        let mut ctrl = GaitController::new(
            vec![(2.0, Gait::human_walk()), (10.0, Gait::human_run())],
            0.0,
        );
        ctrl.set_speed(1.0);
        ctrl.set_speed(5.0);
        ctrl.update(0.016);
        assert!(!ctrl.is_transitioning());
        assert_eq!(ctrl.current_gait().name, "run");
    }

    #[test]
    fn controller_ignores_invalid_dt() {
        let mut ctrl = GaitController::bipedal_default();
        ctrl.set_speed(5.0);
        ctrl.update(0.1);
        let progress = ctrl.transition_progress;
        ctrl.update(-1.0);
        ctrl.update(f32::NAN);
        assert!((ctrl.transition_progress - progress).abs() < 1e-6);
    }
}
