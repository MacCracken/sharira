//! Soorat integration — visualization data structures for physiology/biomechanics.
//!
//! Provides structured types that soorat can render: skeleton wireframes,
//! muscle overlays, gait cycle timelines, and body plan meshes.

use serde::{Deserialize, Serialize};

// ── Skeleton visualization ─────────────────────────────────────────────────

/// Skeleton data for wireframe/debug rendering.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct SkeletonVisualization {
    /// One segment per bone, from its origin (proximal joint) to its far end.
    pub bones: Vec<BoneSegment>,
    /// Joint positions with constraint info.
    pub joints: Vec<JointViz>,
}

/// A bone segment for line rendering.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct BoneSegment {
    /// World-space start position `[x, y, z]`: the bone's origin.
    pub start: [f32; 3],
    /// World-space end position `[x, y, z]`: origin + bone length along the
    /// bone's direction ([`Skeleton::bone_direction`](crate::skeleton::Skeleton::bone_direction)).
    pub end: [f32; 3],
    /// Bone name.
    pub name: String,
    /// Bone mass (kg) for thickness scaling.
    pub mass: f32,
}

/// Joint visualization data.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct JointViz {
    /// World-space position `[x, y, z]`.
    pub position: [f32; 3],
    /// Joint type name (e.g. "Ball", "Hinge").
    pub joint_type: String,
    /// Degrees of freedom.
    pub dof: u8,
}

impl SkeletonVisualization {
    /// Create from a sharira `Skeleton` and computed `WorldTransforms`.
    ///
    /// Each bone becomes a segment from its world origin, extending its length
    /// along its direction, labeled with its own name and mass. Bones without
    /// a transform are placed at the origin with zero length.
    #[must_use]
    pub fn from_skeleton(
        skeleton: &crate::skeleton::Skeleton,
        transforms: &crate::kinematics::WorldTransforms,
    ) -> Self {
        let mut bones = Vec::with_capacity(skeleton.bones.len());

        for bone in &skeleton.bones {
            let (start, end) = match transforms.matrix(bone.id) {
                Some(m) => {
                    let dir = skeleton.bone_direction(bone.id).unwrap_or(hisab::Vec3::Y);
                    (
                        m.transform_point3(hisab::Vec3::ZERO),
                        m.transform_point3(dir * bone.length),
                    )
                }
                None => (hisab::Vec3::ZERO, hisab::Vec3::ZERO),
            };

            bones.push(BoneSegment {
                start: start.to_array(),
                end: end.to_array(),
                name: bone.name.clone(),
                mass: bone.mass,
            });
        }

        Self {
            bones,
            joints: Vec::new(), // populated separately with joint data
        }
    }

    /// Add joint visualization data from a list of joints.
    pub fn add_joints(
        &mut self,
        joints: &[crate::joint::Joint],
        transforms: &crate::kinematics::WorldTransforms,
    ) {
        for joint in joints {
            let position = transforms
                .position(joint.child_bone)
                .map(|v| [v.x, v.y, v.z])
                .unwrap_or([0.0; 3]);

            self.joints.push(JointViz {
                position,
                joint_type: format!("{:?}", joint.joint_type),
                dof: joint.joint_type.degrees_of_freedom(),
            });
        }
    }
}

// ── Muscle overlay ─────────────────────────────────────────────────────────

/// Muscle data for colored overlay rendering.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct MuscleOverlay {
    /// Muscles with attachment points and activation.
    pub muscles: Vec<MuscleViz>,
}

/// A single muscle for rendering.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct MuscleViz {
    /// World-space origin attachment point `[x, y, z]`.
    pub origin: [f32; 3],
    /// World-space insertion attachment point `[x, y, z]`.
    pub insertion: [f32; 3],
    /// Current activation level (0.0–1.0) for color intensity.
    pub activation: f32,
    /// Muscle group name.
    pub group: String,
    /// Maximum force (N) for thickness scaling.
    pub max_force: f32,
}

impl MuscleOverlay {
    /// Create from sharira muscles and world transforms.
    ///
    /// Attachment points are the muscles' `origin_offset` / `insertion_offset`
    /// carried into world space by their bones' transforms (origin `[0; 3]`
    /// for a bone without a transform).
    #[must_use]
    pub fn from_muscles(
        muscles: &[crate::muscle::Muscle],
        transforms: &crate::kinematics::WorldTransforms,
    ) -> Self {
        let attach = |bone, offset: hisab::Vec3| {
            transforms
                .matrix(bone)
                .map_or([0.0; 3], |m| m.transform_point3(offset).to_array())
        };
        let vizs: Vec<MuscleViz> = muscles
            .iter()
            .map(|m| {
                let origin = attach(m.origin_bone, m.origin_offset);
                let insertion = attach(m.insertion_bone, m.insertion_offset);

                MuscleViz {
                    origin,
                    insertion,
                    activation: m.activation,
                    group: format!("{:?}", m.group),
                    max_force: m.max_force_n,
                }
            })
            .collect();

        Self { muscles: vizs }
    }
}

// ── Gait cycle data ────────────────────────────────────────────────────────

/// Gait cycle timeline for animation rendering.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct GaitCycleVisualization {
    /// Gait type name.
    pub gait_type: String,
    /// Cycle duration (seconds).
    pub duration: f32,
    /// Stride length (meters).
    pub stride_length: f32,
    /// Speed (m/s).
    pub speed: f32,
    /// Per-limb phase tracks.
    pub limb_tracks: Vec<LimbTrack>,
}

/// Phase timeline for a single limb.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct LimbTrack {
    /// Limb index.
    pub limb_index: usize,
    /// Phase offset (0.0–1.0) within the cycle.
    pub phase_offset: f32,
    /// Duty factor (fraction of cycle in stance).
    pub duty_factor: f32,
}

impl GaitCycleVisualization {
    /// Create from a sharira `Gait`.
    #[must_use]
    pub fn from_gait(gait: &crate::gait::Gait) -> Self {
        let limb_tracks: Vec<LimbTrack> = gait
            .cycle
            .limb_phase_offsets
            .iter()
            .enumerate()
            .map(|(i, &offset)| LimbTrack {
                limb_index: i,
                phase_offset: offset,
                duty_factor: gait.cycle.duty_factor,
            })
            .collect();

        Self {
            gait_type: format!("{:?}", gait.gait_type),
            duration: gait.cycle.cycle_duration_s,
            stride_length: gait.cycle.stride_length_m,
            speed: gait.speed(),
            limb_tracks,
        }
    }
}

// ── Body plan mesh data ────────────────────────────────────────────────────

/// Body plan dimensions for procedural mesh generation.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct BodyPlanVisualization {
    /// Body plan type name.
    pub plan_type: String,
    /// Number of limbs.
    pub limb_count: u8,
    /// Whether this body can fly.
    pub can_fly: bool,
    /// Whether this body can swim.
    pub can_swim: bool,
    /// Typical joint count.
    pub joint_count: u16,
}

impl BodyPlanVisualization {
    /// Create from a sharira `BodyPlan`.
    #[must_use]
    pub fn from_body_plan(plan: crate::preset::BodyPlan) -> Self {
        Self {
            plan_type: format!("{plan:?}"),
            limb_count: plan.limb_count(),
            can_fly: plan.can_fly(),
            can_swim: plan.can_swim(),
            joint_count: plan.typical_joint_count(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn body_plan_biped() {
        let viz = BodyPlanVisualization::from_body_plan(crate::preset::BodyPlan::Bipedal);
        assert_eq!(viz.limb_count, 2);
        assert!(!viz.can_fly);
        assert!(viz.plan_type.contains("Bipedal"));
    }

    #[test]
    fn body_plan_avian() {
        let viz = BodyPlanVisualization::from_body_plan(crate::preset::BodyPlan::Avian);
        assert!(viz.can_fly);
    }

    #[test]
    fn body_plan_aquatic() {
        let viz = BodyPlanVisualization::from_body_plan(crate::preset::BodyPlan::Aquatic);
        assert!(viz.can_swim);
    }

    #[test]
    fn gait_cycle_human_walk() {
        let gait = crate::gait::Gait::human_walk();
        let viz = GaitCycleVisualization::from_gait(&gait);
        assert_eq!(viz.gait_type, "Walk");
        assert!(viz.duration > 0.0);
        assert!(viz.speed > 0.0);
        assert!(!viz.limb_tracks.is_empty());
    }

    #[test]
    fn gait_cycle_quadruped_trot() {
        let gait = crate::gait::Gait::quadruped_trot();
        let viz = GaitCycleVisualization::from_gait(&gait);
        assert_eq!(viz.gait_type, "Trot");
        assert_eq!(viz.limb_tracks.len(), 4);
    }

    #[test]
    fn muscle_overlay_manual() {
        let overlay = MuscleOverlay {
            muscles: vec![MuscleViz {
                origin: [0.0, 1.0, 0.0],
                insertion: [0.0, 0.5, 0.0],
                activation: 0.7,
                group: "Flexor".into(),
                max_force: 500.0,
            }],
        };
        assert_eq!(overlay.muscles.len(), 1);
        assert!((overlay.muscles[0].activation - 0.7).abs() < 0.01);
    }

    #[test]
    fn skeleton_viz_manual() {
        let viz = SkeletonVisualization {
            bones: vec![BoneSegment {
                start: [0.0, 0.0, 0.0],
                end: [0.0, 0.5, 0.0],
                name: "femur".into(),
                mass: 2.0,
            }],
            joints: vec![JointViz {
                position: [0.0, 0.5, 0.0],
                joint_type: "Hinge".into(),
                dof: 1,
            }],
        };
        assert_eq!(viz.bones.len(), 1);
        assert_eq!(viz.joints.len(), 1);
    }

    fn leg() -> (
        crate::skeleton::Skeleton,
        crate::kinematics::WorldTransforms,
    ) {
        use crate::skeleton::{Bone, BoneId, Skeleton};
        use hisab::{Quat, Vec3};
        let mut s = Skeleton::new("leg");
        s.add_bone(Bone::new(BoneId(0), "pelvis", 0.2, 10.0, None));
        s.add_bone(
            Bone::new(BoneId(1), "femur", 0.45, 4.0, Some(BoneId(0)))
                .with_position(Vec3::new(0.1, -0.1, 0.0)),
        );
        s.add_bone(
            Bone::new(BoneId(2), "tibia", 0.4, 3.0, Some(BoneId(1)))
                .with_position(Vec3::new(0.0, -0.45, 0.0)),
        );
        let t = crate::kinematics::forward_kinematics(
            &s,
            &crate::pose::Pose::rest(3),
            Vec3::new(0.0, 1.0, 0.0),
            Quat::IDENTITY,
        );
        (s, t)
    }

    #[test]
    fn skeleton_viz_segments_span_each_bone() {
        // Regression: segments ran parent-origin → own-origin, so each was
        // labeled with the wrong bone and leaf bones were never drawn.
        let (s, t) = leg();
        let viz = SkeletonVisualization::from_skeleton(&s, &t);
        assert_eq!(viz.bones.len(), 3);
        let femur = &viz.bones[1];
        assert_eq!(femur.name, "femur");
        assert_eq!(femur.mass, 4.0);
        let close = |a: [f32; 3], b: [f32; 3]| a.iter().zip(b).all(|(x, y)| (x - y).abs() < 1e-5);
        assert!(close(femur.start, [0.1, 0.9, 0.0]), "hip {:?}", femur.start);
        assert!(close(femur.end, [0.1, 0.45, 0.0]), "knee {:?}", femur.end);
        // Leaf tibia continues down its own length.
        assert!(
            close(viz.bones[2].end, [0.1, 0.05, 0.0]),
            "{:?}",
            viz.bones[2].end
        );
        // Every segment has its bone's length.
        for (seg, bone) in viz.bones.iter().zip(s.bones()) {
            let len = (hisab::Vec3::from(seg.end) - hisab::Vec3::from(seg.start)).length();
            assert!((len - bone.length).abs() < 1e-5, "{}: {len}", bone.name);
        }
    }

    #[test]
    fn muscle_overlay_uses_attachment_offsets() {
        // Regression: attachment offsets were ignored (muscles drawn joint to joint).
        use crate::muscle::{Muscle, MuscleGroup};
        use crate::skeleton::BoneId;
        let (_, t) = leg();
        let quad = Muscle::new(
            "quad",
            BoneId(1),
            BoneId(2),
            MuscleGroup::Extensor,
            5000.0,
            0.3,
        )
        .with_attachments(
            hisab::Vec3::new(0.0, -0.1, 0.05),
            hisab::Vec3::new(0.0, -0.05, 0.04),
        );
        let overlay = MuscleOverlay::from_muscles(&[quad], &t);
        let m = &overlay.muscles[0];
        assert!((m.origin[1] - 0.8).abs() < 1e-5 && (m.origin[2] - 0.05).abs() < 1e-5);
        assert!((m.insertion[1] - 0.4).abs() < 1e-5 && (m.insertion[2] - 0.04).abs() < 1e-5);
        assert_eq!(m.group, "Extensor");
    }

    #[test]
    fn body_plan_serializes() {
        let viz = BodyPlanVisualization::from_body_plan(crate::preset::BodyPlan::Hexapod);
        let json = serde_json::to_string(&viz);
        assert!(json.is_ok());
    }
}
