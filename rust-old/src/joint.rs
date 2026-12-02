use hisab::Quat;
use serde::{Deserialize, Serialize};

/// Joint type classification.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[non_exhaustive]
pub enum JointType {
    Ball,   // 3 DOF (shoulder, hip)
    Hinge,  // 1 DOF (elbow, knee)
    Pivot,  // 1 DOF rotation (neck atlas)
    Saddle, // 2 DOF (thumb)
    Fixed,  // 0 DOF (skull sutures)
    Planar, // 2 DOF sliding (wrist)
}

impl JointType {
    /// Degrees of freedom for this joint type.
    #[must_use]
    pub fn degrees_of_freedom(&self) -> u8 {
        match self {
            Self::Ball => 3,
            Self::Hinge => 1,
            Self::Pivot => 1,
            Self::Saddle => 2,
            Self::Fixed => 0,
            Self::Planar => 2,
        }
    }
}

/// Angular limits for a joint axis (radians).
#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct AxisLimit {
    pub min_rad: f32,
    pub max_rad: f32,
}

impl AxisLimit {
    #[must_use]
    pub fn new(min_deg: f32, max_deg: f32) -> Self {
        Self {
            min_rad: min_deg.to_radians(),
            max_rad: max_deg.to_radians(),
        }
    }

    /// Clamp an angle (radians) to this limit.
    ///
    /// Never panics (unlike `f32::clamp`): inverted limits (`min_rad > max_rad`,
    /// e.g. from deserialized data) are treated as the same range in the right
    /// order, a NaN bound leaves that side unbounded, and a NaN angle maps to
    /// the neutral angle 0 clamped into the range.
    #[must_use]
    #[inline]
    pub fn clamp(&self, angle_rad: f32) -> f32 {
        let lo = if self.min_rad.is_nan() {
            f32::NEG_INFINITY
        } else {
            self.min_rad
        };
        let hi = if self.max_rad.is_nan() {
            f32::INFINITY
        } else {
            self.max_rad
        };
        let (lo, hi) = if lo <= hi { (lo, hi) } else { (hi, lo) };
        let angle = if angle_rad.is_nan() { 0.0 } else { angle_rad };
        angle.max(lo).min(hi)
    }

    /// Range of motion in degrees.
    #[must_use]
    #[inline]
    pub fn range_degrees(&self) -> f32 {
        (self.max_rad - self.min_rad).to_degrees()
    }
}

/// Joint limits for all axes.
#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct JointLimits {
    pub x: Option<AxisLimit>, // pitch / flexion-extension
    pub y: Option<AxisLimit>, // yaw / abduction-adduction
    pub z: Option<AxisLimit>, // roll / rotation
}

impl JointLimits {
    /// Fully free (no limits).
    #[must_use]
    pub fn free() -> Self {
        Self {
            x: None,
            y: None,
            z: None,
        }
    }

    /// Hinge joint (one axis limited).
    #[must_use]
    pub fn hinge(min_deg: f32, max_deg: f32) -> Self {
        Self {
            x: Some(AxisLimit::new(min_deg, max_deg)),
            y: None,
            z: None,
        }
    }

    /// Clamp a rotation quaternion to these joint limits.
    ///
    /// Decomposes the quaternion into XYZ Euler angles, clamps each axis
    /// to its limit (if set), and recomposes. Unconstrained axes pass through.
    #[must_use]
    pub fn clamp_rotation(&self, rotation: Quat) -> Quat {
        let (x, y, z) = rotation.to_euler(hisab::transforms::glam::EulerRot::XYZ);
        let cx = self.x.map_or(x, |lim| lim.clamp(x));
        let cy = self.y.map_or(y, |lim| lim.clamp(y));
        let cz = self.z.map_or(z, |lim| lim.clamp(z));
        Quat::from_euler(hisab::transforms::glam::EulerRot::XYZ, cx, cy, cz)
    }

    /// Compute the total angular violation (radians) of a rotation against these limits.
    ///
    /// Returns 0.0 if the rotation is within limits. Otherwise returns the sum
    /// of per-axis violations (how far each axis exceeds its limit).
    #[must_use]
    pub fn violation(&self, rotation: Quat) -> f32 {
        let (x, y, z) = rotation.to_euler(hisab::transforms::glam::EulerRot::XYZ);
        let mut total = 0.0_f32;
        if let Some(lim) = &self.x {
            let clamped = lim.clamp(x);
            total += (x - clamped).abs();
        }
        if let Some(lim) = &self.y {
            let clamped = lim.clamp(y);
            total += (y - clamped).abs();
        }
        if let Some(lim) = &self.z {
            let clamped = lim.clamp(z);
            total += (z - clamped).abs();
        }
        total
    }
}

/// A joint connecting two bones.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Joint {
    pub name: String,
    pub joint_type: JointType,
    pub parent_bone: super::skeleton::BoneId,
    pub child_bone: super::skeleton::BoneId,
    pub limits: JointLimits,
    pub stiffness: f32, // resistance to movement (0=free, 1=rigid)
    pub damping: f32,   // velocity decay (0=none, 1=full)
}

impl Joint {
    /// Human knee (hinge, 0° to ~135° flexion).
    #[must_use]
    pub fn human_knee(parent: super::skeleton::BoneId, child: super::skeleton::BoneId) -> Self {
        Self {
            name: "knee".into(),
            joint_type: JointType::Hinge,
            parent_bone: parent,
            child_bone: child,
            limits: JointLimits::hinge(0.0, 135.0),
            stiffness: 0.1,
            damping: 0.3,
        }
    }

    /// Clamp a rotation quaternion to this joint's limits.
    ///
    /// A [`JointType::Fixed`] joint has no degrees of freedom and always
    /// returns the identity rotation, whatever its `limits` say.
    #[must_use]
    #[inline]
    pub fn clamp_rotation(&self, rotation: Quat) -> Quat {
        if self.joint_type == JointType::Fixed {
            return Quat::IDENTITY;
        }
        self.limits.clamp_rotation(rotation)
    }

    /// Compute angular violation (radians) of a rotation against this joint's limits.
    /// Returns 0.0 if within limits.
    ///
    /// For a [`JointType::Fixed`] joint, any rotation is a violation equal to
    /// its rotation angle.
    #[must_use]
    #[inline]
    pub fn violation(&self, rotation: Quat) -> f32 {
        if self.joint_type == JointType::Fixed {
            // Angle of the shortest-arc rotation; `abs` folds the q / -q double cover.
            return 2.0 * rotation.w.abs().min(1.0).acos();
        }
        self.limits.violation(rotation)
    }

    /// Human shoulder (ball, wide range).
    #[must_use]
    pub fn human_shoulder(parent: super::skeleton::BoneId, child: super::skeleton::BoneId) -> Self {
        Self {
            name: "shoulder".into(),
            joint_type: JointType::Ball,
            parent_bone: parent,
            child_bone: child,
            limits: JointLimits {
                x: Some(AxisLimit::new(-60.0, 180.0)),
                y: Some(AxisLimit::new(-45.0, 180.0)),
                z: Some(AxisLimit::new(-90.0, 90.0)),
            },
            stiffness: 0.05,
            damping: 0.2,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn joint_dof() {
        assert_eq!(JointType::Ball.degrees_of_freedom(), 3);
        assert_eq!(JointType::Hinge.degrees_of_freedom(), 1);
        assert_eq!(JointType::Fixed.degrees_of_freedom(), 0);
    }

    #[test]
    fn axis_limit_clamp() {
        let limit = AxisLimit::new(0.0, 90.0);
        let clamped = limit.clamp(2.0); // ~114.6°, should clamp to ~90° = 1.5708
        assert!(clamped <= limit.max_rad + 0.001);
    }

    #[test]
    fn axis_range() {
        let limit = AxisLimit::new(-45.0, 135.0);
        assert!((limit.range_degrees() - 180.0).abs() < 0.1);
    }

    #[test]
    fn knee_is_hinge() {
        let knee = Joint::human_knee(
            super::super::skeleton::BoneId(0),
            super::super::skeleton::BoneId(1),
        );
        assert_eq!(knee.joint_type, JointType::Hinge);
        assert!(knee.limits.x.is_some());
        assert!(knee.limits.y.is_none());
    }

    #[test]
    fn shoulder_is_ball() {
        let shoulder = Joint::human_shoulder(
            super::super::skeleton::BoneId(0),
            super::super::skeleton::BoneId(1),
        );
        assert_eq!(shoulder.joint_type, JointType::Ball);
        assert_eq!(shoulder.joint_type.degrees_of_freedom(), 3);
    }

    #[test]
    fn hinge_limits() {
        let limits = JointLimits::hinge(0.0, 135.0);
        assert!(limits.x.is_some());
        assert!((limits.x.unwrap().range_degrees() - 135.0).abs() < 0.1);
    }

    #[test]
    fn clamp_rotation_within_limits() {
        let limits = JointLimits::hinge(0.0, 90.0);
        let rot = Quat::from_rotation_x(0.5); // ~28.6°, within 0-90°
        let clamped = limits.clamp_rotation(rot);
        assert!(
            rot.dot(clamped).abs() > 0.999,
            "rotation within limits should not change"
        );
    }

    #[test]
    fn clamp_rotation_exceeds_limits() {
        let limits = JointLimits::hinge(0.0, 90.0);
        let rot = Quat::from_rotation_x(2.5); // ~143°, exceeds 90°
        let clamped = limits.clamp_rotation(rot);
        let (x, _, _) = clamped.to_euler(hisab::transforms::glam::EulerRot::XYZ);
        let max_rad = 90.0_f32.to_radians();
        assert!(
            (x - max_rad).abs() < 0.01,
            "should clamp to 90°, got {:.1}°",
            x.to_degrees()
        );
    }

    #[test]
    fn violation_zero_within_limits() {
        let limits = JointLimits::hinge(0.0, 90.0);
        let rot = Quat::from_rotation_x(0.5);
        assert!(
            limits.violation(rot) < 0.01,
            "should have zero violation within limits"
        );
    }

    #[test]
    fn violation_positive_outside_limits() {
        let limits = JointLimits::hinge(0.0, 90.0);
        let rot = Quat::from_rotation_x(2.0); // ~115°, exceeds by ~25°
        let v = limits.violation(rot);
        assert!(v > 0.1, "should have positive violation, got {v}");
    }

    #[test]
    fn free_limits_no_clamping() {
        let limits = JointLimits::free();
        let rot = Quat::from_rotation_x(3.0);
        let clamped = limits.clamp_rotation(rot);
        assert!(
            rot.dot(clamped).abs() > 0.999,
            "free limits should not clamp"
        );
    }

    #[test]
    fn axis_clamp_never_panics() {
        // Regression: `f32::clamp` panics when min > max or a bound is NaN.
        let inverted = AxisLimit {
            min_rad: 1.0,
            max_rad: -1.0,
        };
        assert!((inverted.clamp(2.0) - 1.0).abs() < 1e-6);
        assert!((inverted.clamp(-2.0) + 1.0).abs() < 1e-6);
        assert!((inverted.clamp(0.5) - 0.5).abs() < 1e-6);
        let nan_bound = AxisLimit {
            min_rad: f32::NAN,
            max_rad: 1.0,
        };
        assert!(nan_bound.clamp(2.0) <= 1.0);
        let ok = AxisLimit::new(0.0, 90.0);
        assert!(ok.clamp(f32::NAN).is_finite());
        // Through the quaternion path as well.
        let limits = JointLimits {
            x: Some(inverted),
            y: Some(nan_bound),
            z: None,
        };
        let q = limits.clamp_rotation(Quat::from_rotation_x(2.0));
        assert!(q.is_finite());
        assert!(limits.violation(Quat::from_rotation_x(2.0)).is_finite());
    }

    #[test]
    fn fixed_joint_allows_no_rotation() {
        let fixed = Joint {
            name: "suture".into(),
            joint_type: JointType::Fixed,
            parent_bone: super::super::skeleton::BoneId(0),
            child_bone: super::super::skeleton::BoneId(1),
            limits: JointLimits::free(),
            stiffness: 1.0,
            damping: 1.0,
        };
        let rot = Quat::from_rotation_y(0.4);
        assert_eq!(fixed.clamp_rotation(rot), Quat::IDENTITY);
        assert!((fixed.violation(rot) - 0.4).abs() < 1e-4);
        assert!(fixed.violation(Quat::IDENTITY) < 1e-6);
        assert!(fixed.violation(-Quat::IDENTITY) < 1e-6);
    }

    #[test]
    fn joint_clamp_delegates_to_limits() {
        let knee = Joint::human_knee(
            super::super::skeleton::BoneId(0),
            super::super::skeleton::BoneId(1),
        );
        // Knee is 0-135° hinge. -0.5 rad ≈ -28.6° should clamp to 0°
        let rot = Quat::from_rotation_x(-0.5);
        let clamped = knee.clamp_rotation(rot);
        let (x, _, _) = clamped.to_euler(hisab::transforms::glam::EulerRot::XYZ);
        assert!(x.abs() < 0.01, "knee should clamp negative angle to 0°");
    }
}
