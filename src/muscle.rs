use hisab::Vec3;
use serde::{Deserialize, Serialize};
use tracing::trace;

/// Muscle group classification.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[non_exhaustive]
pub enum MuscleGroup {
    Flexor,
    Extensor,
    Abductor,
    Adductor,
    Rotator,
    Sphincter,
}

/// A muscle connecting two bones.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Muscle {
    pub name: String,
    pub group: MuscleGroup,
    pub origin_bone: super::skeleton::BoneId,
    pub insertion_bone: super::skeleton::BoneId,
    pub max_force_n: f32,     // maximum isometric force (Newtons)
    pub rest_length: f32,     // optimal fiber length (meters)
    pub activation: f32,      // 0.0 = relaxed, 1.0 = fully contracted
    pub max_velocity: f32,    // maximum shortening velocity (lengths/s, typ. 10.0)
    pub passive_strain: f32,  // strain at which passive force equals max_force (typ. 0.6)
    pub pennation_angle: f32, // fiber pennation angle at rest (radians, typ. 0.0)
    // Attachment geometry
    pub origin_offset: Vec3, // attachment point relative to origin bone (meters)
    pub insertion_offset: Vec3, // attachment point relative to insertion bone (meters)
    // Activation dynamics
    pub excitation: f32,       // neural drive signal (0-1)
    pub tau_activation: f32,   // activation time constant (s, typ. 0.015)
    pub tau_deactivation: f32, // deactivation time constant (s, typ. 0.050)
    // Tendon
    pub tendon_slack_length: f32, // length at which tendon begins to bear load (meters)
    pub tendon_stiffness: f32,    // normalized stiffness (typ. 35.0)
}

impl Muscle {
    /// Create a new muscle with default dynamics parameters.
    #[must_use]
    pub fn new(
        name: impl Into<String>,
        origin_bone: super::skeleton::BoneId,
        insertion_bone: super::skeleton::BoneId,
        group: MuscleGroup,
        max_force_n: f32,
        rest_length: f32,
    ) -> Self {
        Self {
            name: name.into(),
            group,
            origin_bone,
            insertion_bone,
            max_force_n,
            rest_length,
            activation: 0.0,
            max_velocity: 10.0,
            passive_strain: 0.6,
            pennation_angle: 0.0,
            origin_offset: Vec3::ZERO,
            insertion_offset: Vec3::ZERO,
            excitation: 0.0,
            tau_activation: 0.015,
            tau_deactivation: 0.050,
            tendon_slack_length: rest_length * 0.5,
            tendon_stiffness: 35.0,
        }
    }

    /// Active force-length factor (Gaussian, Thelen 2003).
    ///
    /// Width parameter γ=0.45 matches published muscle physiology data.
    #[must_use]
    #[inline]
    fn active_force_length(length_ratio: f32) -> f32 {
        (-(length_ratio - 1.0).powi(2) / 0.45).exp()
    }

    /// Passive force-length factor (exponential, engages beyond rest length).
    ///
    /// Returns force as fraction of max isometric force.
    #[must_use]
    #[inline]
    fn passive_force_length(length_ratio: f32, passive_strain: f32) -> f32 {
        if length_ratio <= 1.0 || passive_strain <= 0.0 {
            return 0.0;
        }
        let k_pe = 4.0;
        let normalized = (length_ratio - 1.0) / passive_strain;
        ((k_pe * normalized).exp() - 1.0) / (k_pe.exp() - 1.0)
    }

    /// Force-velocity factor.
    ///
    /// `velocity` is in optimal-fiber-lengths per second (negative = shortening).
    /// Returns a force multiplier in `[0, 1.4)`:
    ///
    /// - **Concentric** (Hill 1938): `(1 + v) / (1 − v/k)`, `k = a/F₀ = 0.25`,
    ///   with `v = velocity / max_velocity`. Zero at (and beyond) `max_velocity`
    ///   — a muscle cannot push, so it never goes negative.
    /// - **Eccentric**: hyperbola `1 + (F_len − 1)·v / (v + c)` rising toward
    ///   `F_len = 1.4` (Thelen 2003). `c` is chosen so the slope at `v = 0` is
    ///   twice the concentric slope (Katz 1939), keeping the curve continuous
    ///   and monotonic through isometric.
    #[must_use]
    #[inline]
    fn force_velocity(velocity_normalized: f32, max_velocity: f32) -> f32 {
        /// Hill curvature constant a/F₀ (dimensionless).
        const K: f32 = 0.25;
        /// Asymptotic lengthening force (× F_max, Thelen 2003).
        const F_LEN: f32 = 1.4;
        /// Eccentric/concentric slope ratio at isometric (Katz 1939).
        const SLOPE_RATIO: f32 = 2.0;
        /// Eccentric hyperbola constant: slope at v=0⁺ = SLOPE_RATIO × (1 + 1/K).
        const C_ECC: f32 = (F_LEN - 1.0) / (SLOPE_RATIO * (1.0 + 1.0 / K));

        if max_velocity.is_nan() || max_velocity <= 0.0 {
            return 1.0;
        }
        let v_norm = velocity_normalized / max_velocity;
        if v_norm.is_nan() {
            return 1.0;
        }
        if v_norm <= 0.0 {
            // Concentric (shortening): force falls to zero at max velocity.
            ((1.0 + v_norm) / (1.0 - v_norm / K)).max(0.0)
        } else {
            // Eccentric (lengthening): force rises steeply, saturating at F_LEN.
            1.0 + (F_LEN - 1.0) * v_norm / (v_norm + C_ECC)
        }
    }

    /// Force output based on current activation, length, and velocity.
    ///
    /// Full Hill muscle model: F = F_max × (activation × fl_active × fv + fl_passive)
    /// Pennation angle reduces effective force by cos(pennation).
    #[must_use]
    pub fn current_force(&self, current_length: f32) -> f32 {
        self.force_at(current_length, 0.0)
    }

    /// Force output with explicit velocity (lengths/s, negative = shortening).
    ///
    /// Full Hill model: F = F_max × (activation × fl_active × fv + fl_passive) × cos(pennation)
    #[must_use]
    pub fn force_at(&self, current_length: f32, velocity: f32) -> f32 {
        if self.rest_length <= 0.0 {
            return 0.0;
        }
        let length_ratio = current_length / self.rest_length;

        let fl_active = Self::active_force_length(length_ratio);
        let fl_passive = Self::passive_force_length(length_ratio, self.passive_strain);
        let fv = Self::force_velocity(velocity, self.max_velocity);
        let pennation_cos = self.pennation_angle.cos();

        self.max_force_n * (self.activation * fl_active * fv + fl_passive) * pennation_cos
    }

    /// Set activation level (clamped 0-1; NaN is treated as 0).
    pub fn set_activation(&mut self, level: f32) {
        self.activation = unit_clamp(level);
        trace!(muscle = %self.name, activation = self.activation, "activation set");
    }

    /// Is this muscle an antagonist to the other? (opposite group)
    #[must_use]
    pub fn is_antagonist(&self, other: &Self) -> bool {
        matches!(
            (self.group, other.group),
            (MuscleGroup::Flexor, MuscleGroup::Extensor)
                | (MuscleGroup::Extensor, MuscleGroup::Flexor)
                | (MuscleGroup::Abductor, MuscleGroup::Adductor)
                | (MuscleGroup::Adductor, MuscleGroup::Abductor)
        )
    }

    /// Set attachment offsets (origin and insertion points relative to their bones).
    #[must_use]
    pub fn with_attachments(mut self, origin_offset: Vec3, insertion_offset: Vec3) -> Self {
        self.origin_offset = origin_offset;
        self.insertion_offset = insertion_offset;
        self
    }

    /// Update activation from excitation using first-order dynamics.
    ///
    /// Uses implicit Euler integration: unconditionally stable at any timestep.
    /// `a_new = (a + dt/tau * u) / (1 + dt/tau)`
    /// where tau = tau_activation if excitation > activation, else tau_deactivation.
    pub fn update_activation(&mut self, dt: f32) {
        if dt.is_nan() || dt <= 0.0 {
            return;
        }
        let tau = if self.excitation > self.activation {
            self.tau_activation
        } else {
            self.tau_deactivation
        };
        if tau.is_nan() || tau <= 0.0 {
            self.activation = unit_clamp(self.excitation);
            return;
        }
        let ratio = dt / tau;
        self.activation = unit_clamp((self.activation + ratio * self.excitation) / (1.0 + ratio));
    }

    /// Set excitation level (neural drive, clamped 0-1; NaN is treated as 0).
    pub fn set_excitation(&mut self, level: f32) {
        self.excitation = unit_clamp(level);
    }

    /// Tendon strain (dimensionless) at which tendon force equals `max_force_n`
    /// (Zajac 1989).
    pub const TENDON_STRAIN_AT_MAX_FORCE: f32 = 0.033;

    /// Tendon force from current tendon length (series elastic element).
    ///
    /// Returns force in Newtons. Zero if tendon is slack (below slack length).
    ///
    /// Exponential toe region normalized so that force equals `max_force_n` at
    /// 3.3% strain (Zajac 1989):
    /// `F = F_max · (e^{kε} − 1) / (e^{k·0.033} − 1)`, `k = tendon_stiffness`.
    /// Beyond 3.3% strain the tendon is in its linear region: force continues
    /// along the tangent at that point (C¹-continuous) instead of growing
    /// exponentially, so it stays finite for any finite length.
    #[must_use]
    #[inline]
    pub fn tendon_force(&self, tendon_length: f32) -> f32 {
        const EPS0: f32 = Muscle::TENDON_STRAIN_AT_MAX_FORCE;
        let slack = self.tendon_slack_length;
        if slack.is_nan() || slack <= 0.0 || tendon_length.is_nan() || tendon_length <= slack {
            return 0.0;
        }
        let strain = (tendon_length - self.tendon_slack_length) / self.tendon_slack_length;
        let k = self.tendon_stiffness;
        let norm = (k * EPS0).exp() - 1.0;
        if norm.is_nan() || norm <= 0.0 {
            return 0.0;
        }
        if strain <= EPS0 {
            self.max_force_n * ((k * strain).exp() - 1.0) / norm
        } else {
            // Linear region: F_max at EPS0, slope dF/dε = F_max · k·e^{k·EPS0} / norm.
            let slope = k * (k * EPS0).exp() / norm;
            self.max_force_n * (1.0 + slope * (strain - EPS0))
        }
    }

    /// Compute moment arm about a joint axis.
    ///
    /// Given world-space origin/insertion positions and a joint axis,
    /// returns the perpendicular distance (meters) from the muscle line
    /// of action to the joint center.
    ///
    /// `joint_pos`: world-space joint center
    /// `joint_axis`: world-space rotation axis (must be normalized)
    /// `origin_world`: world-space muscle origin point
    /// `insertion_world`: world-space muscle insertion point
    #[must_use]
    pub fn moment_arm(
        joint_pos: Vec3,
        joint_axis: Vec3,
        origin_world: Vec3,
        insertion_world: Vec3,
    ) -> f32 {
        let muscle_dir = (insertion_world - origin_world).normalize_or_zero();
        let joint_to_origin = origin_world - joint_pos;
        // Moment arm = |(r × F_dir) · axis| where r is joint-to-attachment
        let cross = joint_to_origin.cross(muscle_dir);
        cross.dot(joint_axis).abs()
    }
}

/// Clamp to `[0, 1]`, mapping NaN to 0 (`f32::clamp` passes NaN through).
#[inline]
fn unit_clamp(x: f32) -> f32 {
    if x.is_nan() { 0.0 } else { x.clamp(0.0, 1.0) }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::skeleton::BoneId;

    fn test_muscle() -> Muscle {
        Muscle::new(
            "biceps",
            BoneId(0),
            BoneId(1),
            MuscleGroup::Flexor,
            300.0,
            0.3,
        )
    }

    #[test]
    fn zero_activation_no_force() {
        let m = test_muscle();
        assert_eq!(m.current_force(0.3), 0.0);
    }

    #[test]
    fn max_force_at_rest_length() {
        let mut m = test_muscle();
        m.activation = 1.0;
        let f = m.current_force(0.3); // at rest length
        assert!((f - 300.0).abs() < 1.0, "max force at rest length, got {f}");
    }

    #[test]
    fn active_force_decreases_when_stretched() {
        // Active force-length factor should decrease away from optimal length
        let fl_at_rest = Muscle::active_force_length(1.0);
        let fl_stretched = Muscle::active_force_length(1.5);
        assert!(
            fl_stretched < fl_at_rest,
            "active fl should decrease when stretched: rest={fl_at_rest}, stretched={fl_stretched}"
        );
    }

    #[test]
    fn passive_tension_when_stretched() {
        let m = test_muscle(); // activation = 0
        // At rest length, no passive force
        assert_eq!(m.current_force(0.3), 0.0);
        // Stretched beyond rest, passive force engages
        let stretched = m.current_force(0.48); // 1.6x rest length
        assert!(
            stretched > 0.0,
            "passive tension should engage when stretched beyond rest"
        );
    }

    #[test]
    fn force_velocity_shortening_reduces_force() {
        let mut m = test_muscle();
        m.activation = 1.0;
        let isometric = m.force_at(0.3, 0.0);
        let shortening = m.force_at(0.3, -5.0); // shortening at 5 lengths/s
        assert!(
            shortening < isometric,
            "shortening should reduce force: isometric={isometric}, shortening={shortening}"
        );
    }

    #[test]
    fn force_velocity_lengthening_increases_force() {
        let mut m = test_muscle();
        m.activation = 1.0;
        let isometric = m.force_at(0.3, 0.0);
        let lengthening = m.force_at(0.3, 2.0); // lengthening at 2 lengths/s
        assert!(
            lengthening > isometric,
            "lengthening should increase force: isometric={isometric}, lengthening={lengthening}"
        );
    }

    #[test]
    fn pennation_reduces_force() {
        let mut m = test_muscle();
        m.activation = 1.0;
        let no_pennation = m.current_force(0.3);
        m.pennation_angle = 0.5; // ~28.6 degrees
        let with_pennation = m.current_force(0.3);
        assert!(
            with_pennation < no_pennation,
            "pennation should reduce force"
        );
    }

    #[test]
    fn flexor_extensor_antagonist() {
        let flexor = test_muscle();
        let extensor = Muscle {
            group: MuscleGroup::Extensor,
            ..test_muscle()
        };
        assert!(flexor.is_antagonist(&extensor));
    }

    #[test]
    fn same_group_not_antagonist() {
        let m1 = test_muscle();
        let m2 = test_muscle();
        assert!(!m1.is_antagonist(&m2));
    }

    #[test]
    fn activation_clamps() {
        let mut m = test_muscle();
        m.set_activation(1.5);
        assert_eq!(m.activation, 1.0);
        m.set_activation(-0.5);
        assert_eq!(m.activation, 0.0);
    }

    #[test]
    fn activation_dynamics_reaches_excitation() {
        let mut m = test_muscle();
        m.set_excitation(1.0);
        // Simulate for 200ms at 1ms steps (>> 3*tau_activation)
        for _ in 0..200 {
            m.update_activation(0.001);
        }
        assert!(
            (m.activation - 1.0).abs() < 0.01,
            "activation should reach excitation, got {}",
            m.activation
        );
    }

    #[test]
    fn activation_dynamics_deactivation_slower() {
        let mut m = test_muscle();
        m.activation = 1.0;
        m.set_excitation(0.0);
        // One step at 15ms
        m.update_activation(0.015);
        let after_one = m.activation;
        assert!(
            after_one > 0.5,
            "deactivation should be slow (tau=50ms), got {after_one}"
        );
    }

    #[test]
    fn activation_dynamics_stable_large_dt() {
        let mut m = test_muscle();
        m.set_excitation(1.0);
        // Huge timestep — should not explode
        m.update_activation(100.0);
        assert!(
            m.activation >= 0.0 && m.activation <= 1.0,
            "implicit Euler should be stable at any dt"
        );
    }

    #[test]
    fn tendon_force_slack() {
        let m = test_muscle();
        // Below slack length → zero force
        assert_eq!(m.tendon_force(0.0), 0.0);
        assert_eq!(m.tendon_force(m.tendon_slack_length * 0.5), 0.0);
    }

    #[test]
    fn tendon_force_increases_with_stretch() {
        let m = test_muscle();
        let slack = m.tendon_slack_length;
        let f1 = m.tendon_force(slack * 1.01);
        let f2 = m.tendon_force(slack * 1.03);
        assert!(f1 > 0.0, "tendon should produce force above slack");
        assert!(
            f2 > f1,
            "tendon force should increase with stretch: {f1} vs {f2}"
        );
    }

    #[test]
    fn moment_arm_perpendicular() {
        // Muscle running parallel to Y-axis, joint on Z-axis at origin
        let origin = Vec3::new(0.05, 0.0, 0.0); // 5cm from joint axis
        let insertion = Vec3::new(0.05, -0.3, 0.0);
        let joint_pos = Vec3::ZERO;
        let joint_axis = Vec3::Z; // rotation around Z

        let ma = Muscle::moment_arm(joint_pos, joint_axis, origin, insertion);
        assert!(
            (ma - 0.05).abs() < 0.001,
            "moment arm should be ~0.05m, got {ma}"
        );
    }

    #[test]
    fn moment_arm_zero_when_aligned() {
        // Muscle line passes through joint axis
        let origin = Vec3::new(0.0, 0.1, 0.0);
        let insertion = Vec3::new(0.0, -0.1, 0.0);
        let joint_pos = Vec3::ZERO;
        let joint_axis = Vec3::Y; // muscle is along the axis

        let ma = Muscle::moment_arm(joint_pos, joint_axis, origin, insertion);
        assert!(ma < 0.001, "moment arm should be ~0 when aligned, got {ma}");
    }

    #[test]
    fn force_velocity_never_negative() {
        // Regression: shortening faster than max_velocity produced a negative
        // (pushing) force.
        let mut m = test_muscle();
        m.activation = 1.0;
        for v in [-10.0, -15.0, -100.0, f32::NEG_INFINITY] {
            let f = m.force_at(0.3, v);
            assert!(f >= 0.0, "force at v={v} should be >= 0, got {f}");
        }
        assert!(m.force_at(0.3, -10.0).abs() < 1e-3, "zero force at v_max");
    }

    #[test]
    fn force_velocity_continuous_and_monotonic() {
        let fv = |v: f32| Muscle::force_velocity(v, 10.0);
        // Continuous through isometric.
        assert!((fv(-1e-4) - 1.0).abs() < 1e-3);
        assert!((fv(1e-4) - 1.0).abs() < 1e-3);
        // Eccentric slope ≈ 2× concentric slope at v = 0 (Katz 1939).
        let h = 1e-3;
        let conc_slope = (fv(0.0) - fv(-h)) / h;
        let ecc_slope = (fv(h) - fv(0.0)) / h;
        assert!(
            (ecc_slope / conc_slope - 2.0).abs() < 0.1,
            "slope ratio {}",
            ecc_slope / conc_slope
        );
        // Monotonic increasing across the whole range, bounded by 1.4.
        let mut prev = fv(-10.0);
        let mut v = -10.0;
        while v <= 50.0 {
            let f = fv(v);
            assert!(f >= prev - 1e-6, "non-monotonic at v={v}");
            assert!(f < 1.4, "eccentric force must stay below F_len, got {f}");
            prev = f;
            v += 0.05;
        }
        // Degenerate parameters fall back to isometric.
        assert_eq!(Muscle::force_velocity(1.0, 0.0), 1.0);
        assert_eq!(Muscle::force_velocity(f32::NAN, 10.0), 1.0);
    }

    #[test]
    fn tendon_force_linear_region_is_finite_and_continuous() {
        let m = test_muscle();
        let slack = m.tendon_slack_length;
        let eps0 = Muscle::TENDON_STRAIN_AT_MAX_FORCE;
        // F_max at 3.3% strain.
        let at_eps0 = m.tendon_force(slack * (1.0 + eps0));
        assert!((at_eps0 - m.max_force_n).abs() / m.max_force_n < 1e-3);
        // Continuous across the toe/linear boundary.
        let below = m.tendon_force(slack * (1.0 + eps0 - 1e-5));
        let above = m.tendon_force(slack * (1.0 + eps0 + 1e-5));
        assert!((above - below).abs() / m.max_force_n < 0.01);
        // Regression: exponential growth overflowed to infinity at large strain.
        let huge = m.tendon_force(slack * 5.0);
        assert!(huge.is_finite() && huge > m.max_force_n);
        // Linear: equal strain increments give equal force increments.
        let f1 = m.tendon_force(slack * 1.10);
        let f2 = m.tendon_force(slack * 1.20);
        let f3 = m.tendon_force(slack * 1.30);
        assert!(((f3 - f2) - (f2 - f1)).abs() / (f2 - f1) < 1e-3);
        assert_eq!(m.tendon_force(f32::NAN), 0.0);
    }

    #[test]
    fn nan_inputs_do_not_poison_state() {
        let mut m = test_muscle();
        m.set_activation(f32::NAN);
        assert_eq!(m.activation, 0.0);
        m.set_excitation(f32::NAN);
        assert_eq!(m.excitation, 0.0);
        m.set_excitation(1.0);
        m.update_activation(f32::NAN);
        assert_eq!(m.activation, 0.0, "NaN dt must be a no-op");
        m.update_activation(0.01);
        assert!(m.activation > 0.0 && m.activation.is_finite());
    }

    #[test]
    fn with_attachments_builder() {
        let m = Muscle::new(
            "test",
            BoneId(0),
            BoneId(1),
            MuscleGroup::Flexor,
            100.0,
            0.2,
        )
        .with_attachments(Vec3::new(0.01, 0.0, 0.0), Vec3::new(-0.01, -0.2, 0.0));
        assert!((m.origin_offset.x - 0.01).abs() < 1e-6);
        assert!((m.insertion_offset.y - -0.2).abs() < 1e-6);
    }
}
