//! Inverse kinematics — compute joint rotations to reach a target position.
//!
//! Provides both analytic (two-bone) and iterative (FABRIK) solvers.
//! The analytic solver uses the law of cosines for exact closed-form solutions
//! on two-bone chains (arms, legs). FABRIK handles arbitrary-length chains.

use hisab::{Quat, Vec3};
use tracing::{instrument, trace};

use crate::joint::{Joint, JointLimits, JointType};
#[cfg(test)]
use crate::kinematics::forward_kinematics;
use crate::pose::Pose;
use crate::skeleton::{BoneId, Skeleton};

/// An IK chain: ordered sequence of bones from root to effector.
#[derive(Debug, Clone)]
pub struct IKChain {
    /// Bone IDs ordered from root to effector.
    pub bone_ids: Vec<BoneId>,
    /// Joint constraints per bone (parallel to `bone_ids`).
    pub joints: Vec<Joint>,
}

/// Target specification for an IK solve.
#[derive(Debug, Clone)]
pub struct IKTarget {
    /// World-space target position for the effector tip (meters).
    pub position: Vec3,
    /// Optional world-space rotation for the effector bone.
    /// Honored by [`solve_fabrik`]; ignored by [`solve_two_bone`].
    pub orientation: Option<Quat>,
    /// Optional world-space point the middle joint (elbow/knee) bends toward.
    /// Honored by [`solve_two_bone`]; ignored by [`solve_fabrik`].
    pub pole_vector: Option<Vec3>,
}

impl IKChain {
    /// Create a new IK chain from explicit bone IDs and joints.
    #[must_use]
    pub fn new(bone_ids: Vec<BoneId>, joints: Vec<Joint>) -> Self {
        Self { bone_ids, joints }
    }

    /// Build an IK chain by walking the skeleton hierarchy from `effector` up to `root`.
    ///
    /// Returns `None` if `root` is not an ancestor of `effector`, or if either bone is missing.
    /// Joints are created with free limits for each bone in the chain.
    #[must_use]
    pub fn from_skeleton(skeleton: &Skeleton, root: BoneId, effector: BoneId) -> Option<Self> {
        // Walk from effector to root, collecting bone IDs and creating a free
        // ball joint per bone.
        let mut path = Vec::new();
        let mut joints = Vec::new();
        let mut current = effector;
        loop {
            // A valid path visits each bone at most once; more means a parent cycle.
            if path.len() >= skeleton.bone_count() {
                return None;
            }
            let bone = skeleton.get_bone(current)?;
            path.push(current);
            joints.push(Joint {
                name: bone.name.clone(),
                joint_type: JointType::Ball,
                parent_bone: bone.parent.unwrap_or(current),
                child_bone: current,
                limits: JointLimits::free(),
                stiffness: 0.0,
                damping: 0.0,
            });
            if current == root {
                break;
            }
            current = bone.parent?;
        }
        // Walked effector→root; chains run root→effector.
        path.reverse();
        joints.reverse();

        Some(Self {
            bone_ids: path,
            joints,
        })
    }

    /// Total chain length (sum of bone lengths).
    #[must_use]
    pub fn total_length(&self, skeleton: &Skeleton) -> f32 {
        self.bone_ids
            .iter()
            .filter_map(|&id| skeleton.get_bone(id))
            .map(|b| b.length)
            .sum()
    }
}

/// Rest-pose geometry of an IK chain, expressed in the frames the solvers
/// write pose rotations into.
///
/// Derived from the skeleton itself (child offsets and
/// [`Skeleton::bone_direction`]), so a solved pose reproduces the target under
/// [`forward_kinematics`] whichever way the bones point (+Y, −Y, …).
struct ChainGeometry {
    /// Rest world positions: chain bone origins followed by the effector tip (n + 1).
    positions: Vec<Vec3>,
    /// Segment lengths between consecutive `positions` (meters, n).
    lengths: Vec<f32>,
    /// Unit axis of each bone in its own pose frame (n).
    axes: Vec<Vec3>,
    /// World rotation of the chain root's parent frame at rest.
    parent_rotation: Quat,
}

impl ChainGeometry {
    /// Build the rest geometry. Returns `None` if a bone is missing, the
    /// chain is empty, or consecutive bones are not parent → child.
    fn new(
        chain: &IKChain,
        skeleton: &Skeleton,
        root_position: Vec3,
        root_rotation: Quat,
    ) -> Option<Self> {
        let (&first, rest) = chain.bone_ids.split_first()?;
        for (pair_parent, pair_child) in chain.bone_ids.iter().zip(rest) {
            if skeleton.get_bone(*pair_child)?.parent != Some(*pair_parent) {
                trace!(
                    parent = pair_parent.0,
                    child = pair_child.0,
                    "IK chain bones are not parent → child"
                );
                return None;
            }
        }

        // Rest world frame of the chain root's parent: walk up to the skeleton root.
        let first_bone = skeleton.get_bone(first)?;
        let mut parent_rotation = root_rotation;
        let mut parent_position = root_position;
        if let Some(parent) = first_bone.parent {
            let ancestry = skeleton.chain_to_root(parent);
            // chain_to_root yields parent → … → root; apply root first. A
            // dangling parent ID ends the walk; like forward_kinematics, the
            // bone below it then hangs off the skeleton root frame.
            for &id in ancestry.iter().rev() {
                let Some(bone) = skeleton.get_bone(id) else {
                    continue;
                };
                parent_position += parent_rotation * bone.local_position;
                parent_rotation *= bone.local_rotation;
            }
        }

        let n = chain.bone_ids.len();
        let mut positions = Vec::with_capacity(n + 1);
        let mut lengths = Vec::with_capacity(n);
        let mut axes = Vec::with_capacity(n);
        let mut origin = parent_position + parent_rotation * first_bone.local_position;
        let mut frame = parent_rotation;
        for (i, &id) in chain.bone_ids.iter().enumerate() {
            let bone = skeleton.get_bone(id)?;
            frame *= bone.local_rotation; // rest pose: pose rotation = identity
            // Segment to the next chain joint, or to the effector tip.
            let segment = match chain.bone_ids.get(i + 1) {
                Some(&next) => skeleton.get_bone(next)?.local_position,
                None => skeleton.bone_direction(id)? * bone.length,
            };
            let length = segment.length();
            let axis = segment
                .try_normalize()
                .or_else(|| skeleton.bone_direction(id))?;
            positions.push(origin);
            lengths.push(length);
            axes.push(axis);
            origin += frame * segment;
        }
        positions.push(origin);

        Some(Self {
            positions,
            lengths,
            axes,
            parent_rotation,
        })
    }

    /// Convert solved world positions (origins + tip) into a pose.
    ///
    /// Each bone gets the shortest-arc rotation (no added twist) that points
    /// its axis at the next solved position, clamped to its joint limits; the
    /// clamped result feeds the frames of the bones below it. If
    /// `effector_rotation` is given, the last bone's world rotation is set to
    /// it instead of being aimed.
    fn to_pose(
        &self,
        chain: &IKChain,
        skeleton: &Skeleton,
        positions: &[Vec3],
        effector_rotation: Option<Quat>,
    ) -> Option<Pose> {
        let n = chain.bone_ids.len();
        let mut pose = Pose::rest(skeleton.bone_count());
        let mut parent_rotation = self.parent_rotation;
        for (i, &bone_id) in chain.bone_ids.iter().enumerate() {
            let bone = skeleton.get_bone(bone_id)?;
            let frame = parent_rotation * bone.local_rotation;
            let local = match effector_rotation {
                Some(world) if i + 1 == n => frame.inverse() * world,
                _ => {
                    let desired = (positions[i + 1] - positions[i]).normalize_or_zero();
                    let local_desired = frame.inverse() * desired;
                    if local_desired == Vec3::ZERO {
                        Quat::IDENTITY
                    } else {
                        rotation_between(self.axes[i], local_desired)
                    }
                }
            };
            let clamped = chain
                .joints
                .get(i)
                .map_or(local, |j| j.clamp_rotation(local));
            pose.set_joint(bone_id, clamped);
            parent_rotation = frame * clamped;
        }
        Some(pose)
    }

    /// Rest world direction of chain bone `i`.
    fn rest_direction(&self, i: usize) -> Vec3 {
        (self.positions[i + 1] - self.positions[i]).normalize_or_zero()
    }
}

/// Analytic two-bone IK solver using the law of cosines.
///
/// For chains of exactly two bones, parent → child (e.g. upper arm + forearm,
/// thigh + shin). Places the middle joint in closed form, then aims both bones;
/// the second bone's tip lands on the target.
///
/// The bend plane comes from `target.pole_vector` when given: the middle joint
/// (elbow/knee) bends toward the pole. Without a pole vector the plane contains
/// the first bone's rest direction and the middle joint bends away from it —
/// e.g. a knee bends forward when the foot target is in front of a leg hanging
/// along −Y. `target.orientation` is not used by this solver (two bones cannot
/// satisfy both a tip position and a tip orientation); use [`solve_fabrik`]
/// with a longer chain for that.
///
/// Returns `None` if the chain doesn't have exactly 2 bones forming a
/// parent → child pair, a bone is missing, the target is not finite, or the
/// target is unreachable (beyond the sum of segment lengths). Targets closer
/// than the two segments can fold to yield a best-effort fold toward them.
#[must_use]
#[instrument(skip_all)]
pub fn solve_two_bone(
    chain: &IKChain,
    target: &IKTarget,
    skeleton: &Skeleton,
    root_position: Vec3,
    root_rotation: Quat,
) -> Option<Pose> {
    if chain.bone_ids.len() != 2 || !target.position.is_finite() {
        return None;
    }
    let geometry = ChainGeometry::new(chain, skeleton, root_position, root_rotation)?;
    let (len_a, len_b) = (geometry.lengths[0], geometry.lengths[1]);
    let root = geometry.positions[0];

    // Vector from root joint to target.
    let to_target = target.position - root;
    let dist = to_target.length();

    // Unreachable check.
    if dist > len_a + len_b - 1e-6 {
        trace!(
            dist,
            total_len = len_a + len_b,
            "target unreachable for two-bone solver"
        );
        return None;
    }

    // Target direction; a target at the root folds along the rest direction.
    let rest_dir = geometry.rest_direction(0);
    let target_dir = to_target.try_normalize().unwrap_or(rest_dir);

    // Bend direction: unit vector ⟂ target_dir, on the side the middle joint goes.
    let perpendicular = |v: Vec3| (v - target_dir * v.dot(target_dir)).try_normalize();
    let bend_dir = target
        .pole_vector
        .filter(|p| p.is_finite())
        .and_then(|pole| perpendicular(pole - root))
        .or_else(|| perpendicular(rest_dir).map(|v| -v))
        .unwrap_or_else(|| any_perpendicular(target_dir));

    // Law of cosines: angle at the root joint between target_dir and bone A.
    // cos(angle_a) = (a² + d² − b²) / (2·a·d)
    let cos_a = if dist > 1e-6 && len_a > 1e-6 {
        ((len_a * len_a + dist * dist - len_b * len_b) / (2.0 * len_a * dist)).clamp(-1.0, 1.0)
    } else {
        0.0
    };
    let sin_a = (1.0 - cos_a * cos_a).max(0.0).sqrt();
    let elbow = root + len_a * (cos_a * target_dir + sin_a * bend_dir);

    let pose = geometry.to_pose(chain, skeleton, &[root, elbow, target.position], None)?;
    trace!("two-bone IK solved");
    Some(pose)
}

/// FABRIK (Forward And Backward Reaching Inverse Kinematics) solver.
///
/// Works for chains of arbitrary length (bones ordered root → effector, each
/// the parent of the next). Iteratively adjusts joint positions by alternating
/// forward (effector→root) and backward (root→effector) passes, starting from
/// the rest pose, until the effector tip is within `tolerance` (meters) of the
/// target or `max_iterations` is reached; the positions are then converted to
/// joint rotations and clamped to each joint's limits.
///
/// If `target.orientation` is given, it is the effector bone's world rotation:
/// the chain above positions the effector's origin so that, with that rotation,
/// its tip lands on the target. `target.pole_vector` is not used by this
/// solver.
///
/// Returns `None` if the chain is empty or not a parent → child sequence, a
/// bone is missing, the target is not finite, or the target is unreachable
/// (beyond the chain's reach).
#[must_use]
#[instrument(skip_all, fields(chain_len = chain.bone_ids.len(), max_iterations))]
pub fn solve_fabrik(
    chain: &IKChain,
    target: &IKTarget,
    skeleton: &Skeleton,
    root_position: Vec3,
    root_rotation: Quat,
    max_iterations: u32,
    tolerance: f32,
) -> Option<Pose> {
    if !target.position.is_finite() {
        return None;
    }
    let geometry = ChainGeometry::new(chain, skeleton, root_position, root_rotation)?;
    let n = chain.bone_ids.len();

    // With an orientation constraint the effector's rotation is fixed, so
    // solve the joints above it to put the effector's origin in place.
    let orientation = target
        .orientation
        .filter(|q| q.is_finite())
        .map(Quat::normalize);
    let (goal, segments) = match orientation {
        Some(q) => {
            // World rotation `q` puts the tip at origin + q · (axis · length).
            let tip_offset = q * (geometry.axes[n - 1] * geometry.lengths[n - 1]);
            (target.position - tip_offset, n - 1)
        }
        None => (target.position, n),
    };

    let mut positions = geometry.positions.clone();
    let lengths = &geometry.lengths[..segments];
    let reach: f32 = lengths.iter().sum();
    let root_pos = positions[0];

    // Unreachable check.
    let dist_to_goal = (goal - root_pos).length();
    if dist_to_goal > reach + tolerance.max(1e-6) && (segments > 0 || dist_to_goal > 1e-6) {
        trace!(dist_to_goal, reach, "target unreachable for FABRIK");
        return None;
    }

    // FABRIK iteration over joints 0..=segments.
    for iteration in 0..max_iterations {
        if segments == 0 {
            break;
        }
        let err = (positions[segments] - goal).length();
        if err < tolerance {
            trace!(iteration, err, "FABRIK converged");
            break;
        }

        // Forward pass: move effector to goal, propagate to root.
        positions[segments] = goal;
        for i in (0..segments).rev() {
            let dir = (positions[i] - positions[i + 1]).normalize_or_zero();
            positions[i] = positions[i + 1] + dir * lengths[i];
        }

        // Backward pass: move root back to its original position, propagate to effector.
        positions[0] = root_pos;
        for i in 0..segments {
            let dir = (positions[i + 1] - positions[i]).normalize_or_zero();
            positions[i + 1] = positions[i] + dir * lengths[i];
        }
    }
    if orientation.is_some() {
        positions[n] = target.position;
    }

    // Convert positions back to joint rotations.
    geometry.to_pose(chain, skeleton, &positions, orientation)
}

/// Compute a quaternion that rotates vector `from` to vector `to`.
/// Both should be normalized.
fn rotation_between(from: Vec3, to: Vec3) -> Quat {
    let dot = from.dot(to).clamp(-1.0, 1.0);
    if dot > 0.999_999 {
        return Quat::IDENTITY;
    }
    if dot < -0.999_999 {
        // Vectors are anti-parallel; rotate half a turn about any perpendicular.
        return Quat::from_axis_angle(any_perpendicular(from), std::f32::consts::PI);
    }
    let axis = from.cross(to).normalize();
    let angle = dot.acos();
    Quat::from_axis_angle(axis, angle)
}

/// A unit vector perpendicular to the unit vector `v`.
fn any_perpendicular(v: Vec3) -> Vec3 {
    let helper = if v.x.abs() < 0.9 { Vec3::X } else { Vec3::Z };
    v.cross(helper).normalize()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::joint::{AxisLimit, JointLimits, JointType};
    use crate::skeleton::Bone;

    /// Build a simple two-bone chain skeleton: bone 0 (upper, length 1.0) → bone 1 (lower, length 1.0).
    /// Bones extend along the Y axis from the origin.
    fn two_bone_skeleton() -> Skeleton {
        Skeleton {
            name: "two_bone".into(),
            bones: vec![
                Bone {
                    id: BoneId(0),
                    name: "upper".into(),
                    parent: None,
                    length: 1.0,
                    mass: 1.0,
                    local_position: Vec3::ZERO,
                    local_rotation: Quat::IDENTITY,
                },
                Bone {
                    id: BoneId(1),
                    name: "lower".into(),
                    parent: Some(BoneId(0)),
                    length: 1.0,
                    mass: 1.0,
                    local_position: Vec3::new(0.0, 1.0, 0.0),
                    local_rotation: Quat::IDENTITY,
                },
            ],
        }
    }

    fn two_bone_chain() -> IKChain {
        IKChain::new(
            vec![BoneId(0), BoneId(1)],
            vec![
                Joint {
                    name: "shoulder".into(),
                    joint_type: JointType::Ball,
                    parent_bone: BoneId(0),
                    child_bone: BoneId(0),
                    limits: JointLimits::free(),
                    stiffness: 0.0,
                    damping: 0.0,
                },
                Joint {
                    name: "elbow".into(),
                    joint_type: JointType::Ball,
                    parent_bone: BoneId(0),
                    child_bone: BoneId(1),
                    limits: JointLimits::free(),
                    stiffness: 0.0,
                    damping: 0.0,
                },
            ],
        )
    }

    /// Build a three-bone chain skeleton for FABRIK tests.
    fn three_bone_skeleton() -> Skeleton {
        Skeleton {
            name: "three_bone".into(),
            bones: vec![
                Bone {
                    id: BoneId(0),
                    name: "a".into(),
                    parent: None,
                    length: 1.0,
                    mass: 1.0,
                    local_position: Vec3::ZERO,
                    local_rotation: Quat::IDENTITY,
                },
                Bone {
                    id: BoneId(1),
                    name: "b".into(),
                    parent: Some(BoneId(0)),
                    length: 1.0,
                    mass: 1.0,
                    local_position: Vec3::new(0.0, 1.0, 0.0),
                    local_rotation: Quat::IDENTITY,
                },
                Bone {
                    id: BoneId(2),
                    name: "c".into(),
                    parent: Some(BoneId(1)),
                    length: 1.0,
                    mass: 1.0,
                    local_position: Vec3::new(0.0, 1.0, 0.0),
                    local_rotation: Quat::IDENTITY,
                },
            ],
        }
    }

    fn three_bone_chain() -> IKChain {
        IKChain::new(
            vec![BoneId(0), BoneId(1), BoneId(2)],
            vec![
                Joint {
                    name: "j0".into(),
                    joint_type: JointType::Ball,
                    parent_bone: BoneId(0),
                    child_bone: BoneId(0),
                    limits: JointLimits::free(),
                    stiffness: 0.0,
                    damping: 0.0,
                },
                Joint {
                    name: "j1".into(),
                    joint_type: JointType::Ball,
                    parent_bone: BoneId(0),
                    child_bone: BoneId(1),
                    limits: JointLimits::free(),
                    stiffness: 0.0,
                    damping: 0.0,
                },
                Joint {
                    name: "j2".into(),
                    joint_type: JointType::Ball,
                    parent_bone: BoneId(1),
                    child_bone: BoneId(2),
                    limits: JointLimits::free(),
                    stiffness: 0.0,
                    damping: 0.0,
                },
            ],
        )
    }

    // ---- FK round-trip helpers ----

    /// World-space tip of `bone` under `pose` (FK, then extend along the bone).
    fn tip_after(
        skeleton: &Skeleton,
        pose: &Pose,
        bone: BoneId,
        root_position: Vec3,
        root_rotation: Quat,
    ) -> Vec3 {
        let t = forward_kinematics(skeleton, pose, root_position, root_rotation);
        let b = skeleton.get_bone(bone).unwrap();
        let dir = skeleton.bone_direction(bone).unwrap();
        t.matrix(bone).unwrap().transform_point3(dir * b.length)
    }

    fn target(position: Vec3) -> IKTarget {
        IKTarget {
            position,
            orientation: None,
            pole_vector: None,
        }
    }

    /// Hip → thigh → shin → foot, all hanging along −Y (the layout
    /// `allometric_skeleton` and typical rigs use), under a rotated pelvis.
    fn downward_leg() -> Skeleton {
        let mut s = Skeleton::new("leg");
        s.add_bone(Bone::new(BoneId(0), "pelvis", 0.2, 10.0, None));
        s.add_bone(
            Bone::new(BoneId(1), "thigh", 0.45, 4.0, Some(BoneId(0)))
                .with_position(Vec3::new(0.1, -0.1, 0.0)),
        );
        s.add_bone(
            Bone::new(BoneId(2), "shin", 0.4, 3.0, Some(BoneId(1)))
                .with_position(Vec3::new(0.0, -0.45, 0.0)),
        );
        s.add_bone(
            Bone::new(BoneId(3), "foot", 0.15, 1.0, Some(BoneId(2)))
                .with_position(Vec3::new(0.0, -0.4, 0.0)),
        );
        s
    }

    fn assert_reaches(tip: Vec3, goal: Vec3, tol: f32) {
        assert!(
            (tip - goal).length() < tol,
            "effector tip {tip:?} misses target {goal:?} by {}",
            (tip - goal).length()
        );
    }

    #[test]
    fn two_bone_fk_round_trip() {
        let skeleton = two_bone_skeleton();
        let chain = two_bone_chain();
        for goal in [
            Vec3::new(1.0, 1.0, 0.0),
            Vec3::new(-0.5, 0.8, 0.6),
            Vec3::new(0.3, -1.2, 0.2),
            Vec3::new(0.0, 1.5, 0.0), // along the rest axis (degenerate bend plane)
        ] {
            let pose = solve_two_bone(&chain, &target(goal), &skeleton, Vec3::ZERO, Quat::IDENTITY)
                .expect("reachable");
            let tip = tip_after(&skeleton, &pose, BoneId(1), Vec3::ZERO, Quat::IDENTITY);
            assert_reaches(tip, goal, 1e-3);
        }
    }

    #[test]
    fn two_bone_pole_vector_sets_bend_side() {
        let skeleton = two_bone_skeleton();
        let chain = two_bone_chain();
        for pole in [
            Vec3::new(0.0, 0.5, 1.0),
            Vec3::new(0.0, 0.5, -1.0),
            Vec3::new(1.0, 0.7, 0.0),
        ] {
            let goal = Vec3::new(0.0, 1.5, 0.0);
            let t = IKTarget {
                position: goal,
                orientation: None,
                pole_vector: Some(pole),
            };
            let pose =
                solve_two_bone(&chain, &t, &skeleton, Vec3::ZERO, Quat::IDENTITY).expect("solve");
            let tip = tip_after(&skeleton, &pose, BoneId(1), Vec3::ZERO, Quat::IDENTITY);
            assert_reaches(tip, goal, 1e-3);
            // The elbow lies on the pole's side of the root→target line.
            let fk = forward_kinematics(&skeleton, &pose, Vec3::ZERO, Quat::IDENTITY);
            let elbow = fk.position(BoneId(1)).unwrap();
            let axis = goal.normalize();
            let elbow_perp = elbow - axis * elbow.dot(axis);
            let pole_perp = pole - axis * pole.dot(axis);
            assert!(
                elbow_perp.dot(pole_perp) > 0.0,
                "elbow {elbow:?} should bend toward pole {pole:?}"
            );
        }
    }

    #[test]
    fn two_bone_downward_leg_under_rotated_root() {
        let skeleton = downward_leg();
        let chain = IKChain::from_skeleton(&skeleton, BoneId(1), BoneId(2)).unwrap();
        let root_pos = Vec3::new(2.0, 1.0, -1.0);
        let root_rot = Quat::from_rotation_y(0.7) * Quat::from_rotation_z(0.2);
        let hip = forward_kinematics(&skeleton, &Pose::rest(4), root_pos, root_rot)
            .position(BoneId(1))
            .unwrap();
        let goal = hip + Vec3::new(0.2, -0.6, 0.25);
        let pose = solve_two_bone(&chain, &target(goal), &skeleton, root_pos, root_rot)
            .expect("reachable");
        let tip = tip_after(&skeleton, &pose, BoneId(2), root_pos, root_rot);
        assert_reaches(tip, goal, 1e-3);
    }

    #[test]
    fn fabrik_fk_round_trip() {
        let skeleton = three_bone_skeleton();
        let chain = three_bone_chain();
        for goal in [
            Vec3::new(1.0, 2.0, 0.0),
            Vec3::new(-1.2, 1.0, 0.9),
            Vec3::new(0.5, -1.5, 0.5),
        ] {
            let pose = solve_fabrik(
                &chain,
                &target(goal),
                &skeleton,
                Vec3::ZERO,
                Quat::IDENTITY,
                100,
                1e-4,
            )
            .expect("reachable");
            let tip = tip_after(&skeleton, &pose, BoneId(2), Vec3::ZERO, Quat::IDENTITY);
            assert_reaches(tip, goal, 1e-2);
        }
    }

    #[test]
    fn fabrik_downward_leg_under_rotated_root() {
        // Regression: FABRIK assumed every bone extends along +Y and that the
        // chain root's parent frame is `root_rotation`, so legs hanging along
        // −Y (or any chain below a rotated parent) were solved backwards.
        let skeleton = downward_leg();
        let chain = IKChain::from_skeleton(&skeleton, BoneId(1), BoneId(3)).unwrap();
        let root_pos = Vec3::new(0.0, 1.0, 0.0);
        let root_rot = Quat::from_rotation_y(-1.1) * Quat::from_rotation_x(0.3);
        let hip = forward_kinematics(&skeleton, &Pose::rest(4), root_pos, root_rot)
            .position(BoneId(1))
            .unwrap();
        let goal = hip + Vec3::new(0.25, -0.7, 0.3);
        let pose = solve_fabrik(
            &chain,
            &target(goal),
            &skeleton,
            root_pos,
            root_rot,
            100,
            1e-4,
        )
        .expect("reachable");
        let tip = tip_after(&skeleton, &pose, BoneId(3), root_pos, root_rot);
        assert_reaches(tip, goal, 1e-2);
    }

    #[test]
    fn fabrik_on_allometric_skeleton() {
        use crate::allometry::{AllometricParams, allometric_skeleton};
        use crate::preset::BodyPlan;
        let skeleton = allometric_skeleton(70.0, BodyPlan::Bipedal, &AllometricParams::mammalian());
        let upper = skeleton.find_bone("limb_0_upper").unwrap().id;
        let ext = skeleton.find_bone("limb_0_extremity").unwrap().id;
        let chain = IKChain::from_skeleton(&skeleton, upper, ext).unwrap();
        let rest = forward_kinematics(&skeleton, &Pose::rest(0), Vec3::ZERO, Quat::IDENTITY);
        let shoulder = rest.position(upper).unwrap();
        let reach = chain.total_length(&skeleton);
        let goal = shoulder + Vec3::new(0.3, -0.5, 0.4).normalize() * (0.7 * reach);
        let pose = solve_fabrik(
            &chain,
            &target(goal),
            &skeleton,
            Vec3::ZERO,
            Quat::IDENTITY,
            100,
            1e-4,
        )
        .expect("reachable");
        let tip = tip_after(&skeleton, &pose, ext, Vec3::ZERO, Quat::IDENTITY);
        assert_reaches(tip, goal, 1e-2);
    }

    #[test]
    fn malformed_chains_do_not_panic() {
        let skeleton = two_bone_skeleton();
        // Regression: `chain.joints[0]` indexed past a short joints vec.
        let no_joints = IKChain::new(vec![BoneId(0), BoneId(1)], Vec::new());
        let t = target(Vec3::new(1.0, 1.0, 0.0));
        assert!(solve_two_bone(&no_joints, &t, &skeleton, Vec3::ZERO, Quat::IDENTITY).is_some());
        assert!(
            solve_fabrik(
                &no_joints,
                &t,
                &skeleton,
                Vec3::ZERO,
                Quat::IDENTITY,
                10,
                1e-3
            )
            .is_some()
        );
        // Bones that don't form a parent chain are rejected, not mis-solved.
        let broken = IKChain::new(vec![BoneId(1), BoneId(0)], Vec::new());
        assert!(solve_two_bone(&broken, &t, &skeleton, Vec3::ZERO, Quat::IDENTITY).is_none());
        assert!(
            solve_fabrik(&broken, &t, &skeleton, Vec3::ZERO, Quat::IDENTITY, 10, 1e-3).is_none()
        );
        // Non-finite targets are rejected.
        let nan = target(Vec3::new(f32::NAN, 0.0, 0.0));
        assert!(
            solve_two_bone(
                &two_bone_chain(),
                &nan,
                &skeleton,
                Vec3::ZERO,
                Quat::IDENTITY
            )
            .is_none()
        );
        assert!(
            solve_fabrik(
                &two_bone_chain(),
                &nan,
                &skeleton,
                Vec3::ZERO,
                Quat::IDENTITY,
                10,
                1e-3
            )
            .is_none()
        );
    }

    #[test]
    fn fabrik_orientation_constraint() {
        let skeleton = three_bone_skeleton();
        let chain = three_bone_chain();
        let goal = Vec3::new(1.0, 1.5, 0.0);
        // Effector bone should point along +X (rest axis +Y rotated −90° about Z).
        let q = Quat::from_rotation_z(-std::f32::consts::FRAC_PI_2);
        let t = IKTarget {
            position: goal,
            orientation: Some(q),
            pole_vector: None,
        };
        let pose = solve_fabrik(&chain, &t, &skeleton, Vec3::ZERO, Quat::IDENTITY, 100, 1e-4)
            .expect("reachable");
        let fk = forward_kinematics(&skeleton, &pose, Vec3::ZERO, Quat::IDENTITY);
        let eff_rot = fk.rotation(BoneId(2)).unwrap();
        assert!(
            eff_rot.dot(q).abs() > 0.9999,
            "effector rotation {eff_rot:?}"
        );
        let tip = tip_after(&skeleton, &pose, BoneId(2), Vec3::ZERO, Quat::IDENTITY);
        assert_reaches(tip, goal, 1e-2);

        // Single-bone chain: only reachable if the orientation alone lands the tip.
        let single = IKChain::new(vec![BoneId(0)], Vec::new());
        let along_x = IKTarget {
            position: Vec3::new(1.0, 0.0, 0.0),
            orientation: Some(q),
            pole_vector: None,
        };
        let pose = solve_fabrik(
            &single,
            &along_x,
            &skeleton,
            Vec3::ZERO,
            Quat::IDENTITY,
            10,
            1e-4,
        )
        .expect("orientation alone reaches");
        assert!(pose.get_joint(BoneId(0)).dot(q).abs() > 0.9999);
        let off = IKTarget {
            position: Vec3::new(0.0, 0.0, 1.0),
            ..along_x
        };
        assert!(
            solve_fabrik(
                &single,
                &off,
                &skeleton,
                Vec3::ZERO,
                Quat::IDENTITY,
                10,
                1e-4
            )
            .is_none()
        );
    }

    #[test]
    fn from_skeleton_terminates_on_cycle() {
        let mut s = Skeleton::new("cycle");
        s.add_bone(Bone::new(BoneId(0), "a", 1.0, 1.0, Some(BoneId(1))));
        s.add_bone(Bone::new(BoneId(1), "b", 1.0, 1.0, Some(BoneId(0))));
        // Root 5 is never reached; the walk must stop instead of looping forever.
        assert!(IKChain::from_skeleton(&s, BoneId(5), BoneId(0)).is_none());
    }

    // ---- Test 1: two_bone_reaches_target ----
    #[test]
    fn two_bone_reaches_target() {
        let skeleton = two_bone_skeleton();
        let chain = two_bone_chain();
        // Target at (1.0, 1.0, 0.0) — reachable (dist = sqrt(2) ≈ 1.414, total = 2.0).
        let target = IKTarget {
            position: Vec3::new(1.0, 1.0, 0.0),
            orientation: None,
            pole_vector: None,
        };
        let result = solve_two_bone(&chain, &target, &skeleton, Vec3::ZERO, Quat::IDENTITY);
        assert!(result.is_some(), "two-bone solver should find a solution");
    }

    // ---- Test 2: two_bone_unreachable ----
    #[test]
    fn two_bone_unreachable() {
        let skeleton = two_bone_skeleton();
        let chain = two_bone_chain();
        // Target at (0, 3, 0) — unreachable (dist 3.0 > total 2.0).
        let target = IKTarget {
            position: Vec3::new(0.0, 3.0, 0.0),
            orientation: None,
            pole_vector: None,
        };
        let result = solve_two_bone(&chain, &target, &skeleton, Vec3::ZERO, Quat::IDENTITY);
        assert!(
            result.is_none(),
            "should return None for unreachable target"
        );
    }

    // ---- Test 3: two_bone_with_pole_vector ----
    #[test]
    fn two_bone_with_pole_vector() {
        let skeleton = two_bone_skeleton();
        let chain = two_bone_chain();
        let target = IKTarget {
            position: Vec3::new(0.0, 1.5, 0.0),
            orientation: None,
            pole_vector: Some(Vec3::new(0.0, 0.5, 1.0)), // bend toward +Z
        };
        let result = solve_two_bone(&chain, &target, &skeleton, Vec3::ZERO, Quat::IDENTITY);
        assert!(
            result.is_some(),
            "two-bone solver with pole vector should find a solution"
        );
        // Verify that the solution produced actual rotations (not rest pose).
        let pose = result.unwrap();
        let rot_a = pose.get_joint(BoneId(0));
        // With a pole vector, the root bone should have a non-trivial rotation.
        assert!(
            rot_a.dot(Quat::IDENTITY).abs() < 0.9999,
            "pole vector should influence the bending plane"
        );
    }

    // ---- Test 4: two_bone_with_joint_limits ----
    #[test]
    fn two_bone_with_joint_limits() {
        let skeleton = two_bone_skeleton();
        let limited_chain = IKChain::new(
            vec![BoneId(0), BoneId(1)],
            vec![
                Joint {
                    name: "shoulder".into(),
                    joint_type: JointType::Ball,
                    parent_bone: BoneId(0),
                    child_bone: BoneId(0),
                    limits: JointLimits {
                        x: Some(AxisLimit::new(-30.0, 30.0)),
                        y: Some(AxisLimit::new(-30.0, 30.0)),
                        z: Some(AxisLimit::new(-30.0, 30.0)),
                    },
                    stiffness: 0.0,
                    damping: 0.0,
                },
                Joint {
                    name: "elbow".into(),
                    joint_type: JointType::Hinge,
                    parent_bone: BoneId(0),
                    child_bone: BoneId(1),
                    limits: JointLimits::hinge(0.0, 90.0),
                    stiffness: 0.0,
                    damping: 0.0,
                },
            ],
        );
        let target = IKTarget {
            position: Vec3::new(1.0, 1.0, 0.0),
            orientation: None,
            pole_vector: None,
        };
        let result = solve_two_bone(
            &limited_chain,
            &target,
            &skeleton,
            Vec3::ZERO,
            Quat::IDENTITY,
        );
        assert!(
            result.is_some(),
            "two-bone solver should return a (clamped) solution"
        );
        // Verify joint limits are respected on the elbow.
        let pose = result.unwrap();
        let rot_b = pose.get_joint(BoneId(1));
        let (x, _, _) = rot_b.to_euler(hisab::transforms::glam::EulerRot::XYZ);
        let max_rad = 90.0_f32.to_radians();
        assert!(
            x <= max_rad + 0.01,
            "elbow rotation should be clamped to 90° max, got {:.1}°",
            x.to_degrees()
        );
    }

    // ---- Test 5: fabrik_reaches_target ----
    #[test]
    fn fabrik_reaches_target() {
        let skeleton = three_bone_skeleton();
        let chain = three_bone_chain();
        // Target at (1, 2, 0) — reachable (dist ≈ 2.24, total = 3.0).
        let target = IKTarget {
            position: Vec3::new(1.0, 2.0, 0.0),
            orientation: None,
            pole_vector: None,
        };
        let result = solve_fabrik(
            &chain,
            &target,
            &skeleton,
            Vec3::ZERO,
            Quat::IDENTITY,
            50,
            0.01,
        );
        assert!(result.is_some(), "FABRIK should find a solution");
    }

    // ---- Test 6: fabrik_unreachable ----
    #[test]
    fn fabrik_unreachable() {
        let skeleton = three_bone_skeleton();
        let chain = three_bone_chain();
        // Target at (0, 5, 0) — unreachable (dist 5.0 > total 3.0).
        let target = IKTarget {
            position: Vec3::new(0.0, 5.0, 0.0),
            orientation: None,
            pole_vector: None,
        };
        let result = solve_fabrik(
            &chain,
            &target,
            &skeleton,
            Vec3::ZERO,
            Quat::IDENTITY,
            50,
            0.01,
        );
        assert!(
            result.is_none(),
            "FABRIK should return None for unreachable target"
        );
    }

    // ---- Test 7: fabrik_respects_joint_limits ----
    #[test]
    fn fabrik_respects_joint_limits() {
        let skeleton = three_bone_skeleton();
        let limited_chain = IKChain::new(
            vec![BoneId(0), BoneId(1), BoneId(2)],
            vec![
                Joint {
                    name: "j0".into(),
                    joint_type: JointType::Ball,
                    parent_bone: BoneId(0),
                    child_bone: BoneId(0),
                    limits: JointLimits {
                        x: Some(AxisLimit::new(-45.0, 45.0)),
                        y: Some(AxisLimit::new(-45.0, 45.0)),
                        z: Some(AxisLimit::new(-45.0, 45.0)),
                    },
                    stiffness: 0.0,
                    damping: 0.0,
                },
                Joint {
                    name: "j1".into(),
                    joint_type: JointType::Ball,
                    parent_bone: BoneId(0),
                    child_bone: BoneId(1),
                    limits: JointLimits {
                        x: Some(AxisLimit::new(-45.0, 45.0)),
                        y: Some(AxisLimit::new(-45.0, 45.0)),
                        z: Some(AxisLimit::new(-45.0, 45.0)),
                    },
                    stiffness: 0.0,
                    damping: 0.0,
                },
                Joint {
                    name: "j2".into(),
                    joint_type: JointType::Ball,
                    parent_bone: BoneId(1),
                    child_bone: BoneId(2),
                    limits: JointLimits {
                        x: Some(AxisLimit::new(-45.0, 45.0)),
                        y: Some(AxisLimit::new(-45.0, 45.0)),
                        z: Some(AxisLimit::new(-45.0, 45.0)),
                    },
                    stiffness: 0.0,
                    damping: 0.0,
                },
            ],
        );
        let target = IKTarget {
            position: Vec3::new(1.0, 2.0, 0.0),
            orientation: None,
            pole_vector: None,
        };
        let result = solve_fabrik(
            &limited_chain,
            &target,
            &skeleton,
            Vec3::ZERO,
            Quat::IDENTITY,
            50,
            0.01,
        );
        assert!(
            result.is_some(),
            "FABRIK with limits should return a solution"
        );
        // Verify all rotations are within limits.
        let pose = result.unwrap();
        let max_rad = 45.0_f32.to_radians();
        for i in 0..3 {
            let rot = pose.get_joint(BoneId(i as u16));
            let (x, y, z) = rot.to_euler(hisab::transforms::glam::EulerRot::XYZ);
            assert!(
                x <= max_rad + 0.01 && x >= -max_rad - 0.01,
                "bone {i} x-rotation {:.1}° exceeds ±45°",
                x.to_degrees()
            );
            assert!(
                y <= max_rad + 0.01 && y >= -max_rad - 0.01,
                "bone {i} y-rotation {:.1}° exceeds ±45°",
                y.to_degrees()
            );
            assert!(
                z <= max_rad + 0.01 && z >= -max_rad - 0.01,
                "bone {i} z-rotation {:.1}° exceeds ±45°",
                z.to_degrees()
            );
        }
    }

    // ---- Test 8: fabrik_converges_within_iterations ----
    #[test]
    fn fabrik_converges_within_iterations() {
        let skeleton = three_bone_skeleton();
        let chain = three_bone_chain();
        // A target that's easily reachable should converge quickly.
        let target = IKTarget {
            position: Vec3::new(0.5, 2.5, 0.0),
            orientation: None,
            pole_vector: None,
        };
        // Give it only 10 iterations with tight tolerance.
        let result = solve_fabrik(
            &chain,
            &target,
            &skeleton,
            Vec3::ZERO,
            Quat::IDENTITY,
            10,
            0.05,
        );
        assert!(
            result.is_some(),
            "FABRIK should converge for a reachable target within 10 iterations"
        );
    }

    // ---- Test 9: chain_from_skeleton ----
    #[test]
    fn chain_from_skeleton() {
        let skeleton = three_bone_skeleton();
        let chain = IKChain::from_skeleton(&skeleton, BoneId(0), BoneId(2));
        assert!(
            chain.is_some(),
            "should build chain from skeleton hierarchy"
        );
        let chain = chain.unwrap();
        assert_eq!(chain.bone_ids, vec![BoneId(0), BoneId(1), BoneId(2)]);
        assert_eq!(chain.joints.len(), 3);
    }

    // ---- Test 10: chain_total_length ----
    #[test]
    fn chain_total_length() {
        let skeleton = three_bone_skeleton();
        let chain = three_bone_chain();
        let total = chain.total_length(&skeleton);
        assert!(
            (total - 3.0).abs() < 1e-6,
            "total length should be 3.0, got {total}"
        );
    }

    // ---- Test 11: chain_from_skeleton_invalid ----
    #[test]
    fn chain_from_skeleton_invalid() {
        let skeleton = two_bone_skeleton();
        // BoneId(5) doesn't exist.
        let chain = IKChain::from_skeleton(&skeleton, BoneId(0), BoneId(5));
        assert!(chain.is_none(), "should return None for missing bone");
    }

    // ---- Test 12: two_bone_wrong_chain_length ----
    #[test]
    fn two_bone_wrong_chain_length() {
        let skeleton = three_bone_skeleton();
        let chain = three_bone_chain(); // 3 bones, not 2
        let target = IKTarget {
            position: Vec3::new(0.0, 1.0, 0.0),
            orientation: None,
            pole_vector: None,
        };
        let result = solve_two_bone(&chain, &target, &skeleton, Vec3::ZERO, Quat::IDENTITY);
        assert!(
            result.is_none(),
            "two-bone solver should reject non-2-bone chains"
        );
    }
}
