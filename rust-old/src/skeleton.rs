use hisab::{Quat, Vec3};
use serde::{Deserialize, Serialize};
use tracing::{instrument, trace, warn};

use crate::error::{Result, ShariraError};

/// Unique bone identifier within a skeleton.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct BoneId(pub u16);

/// A bone in a skeleton hierarchy.
///
/// A bone's origin is its proximal joint. `local_position` places that origin
/// in the parent bone's frame, and `local_rotation` orients the bone's own frame
/// relative to the parent. The direction the bone extends in is inferred from
/// its geometry — see [`Skeleton::bone_direction`].
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Bone {
    pub id: BoneId,
    pub name: String,
    pub parent: Option<BoneId>,
    pub length: f32,          // meters
    pub mass: f32,            // kg
    pub local_position: Vec3, // offset from parent joint (meters)
    pub local_rotation: Quat, // local orientation relative to parent
}

/// A complete skeleton (bone hierarchy).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Skeleton {
    pub name: String,
    pub bones: Vec<Bone>,
}

impl Bone {
    /// Create a new bone.
    #[must_use]
    pub fn new(
        id: BoneId,
        name: impl Into<String>,
        length: f32,
        mass: f32,
        parent: Option<BoneId>,
    ) -> Self {
        Self {
            id,
            name: name.into(),
            parent,
            length,
            mass,
            local_position: Vec3::ZERO,
            local_rotation: Quat::IDENTITY,
        }
    }

    /// Create a new bone with position.
    #[must_use]
    pub fn with_position(mut self, position: Vec3) -> Self {
        self.local_position = position;
        self
    }

    /// Create a new bone with rotation.
    #[must_use]
    pub fn with_rotation(mut self, rotation: Quat) -> Self {
        self.local_rotation = rotation;
        self
    }
}

impl Skeleton {
    /// Create an empty skeleton.
    #[must_use]
    pub fn new(name: impl Into<String>) -> Self {
        Self {
            name: name.into(),
            bones: Vec::new(),
        }
    }

    /// Add a bone to the skeleton.
    pub fn add_bone(&mut self, bone: Bone) {
        trace!(bone_id = bone.id.0, name = %bone.name, "adding bone");
        self.bones.push(bone);
    }

    /// Immutable access to bones.
    #[must_use]
    #[inline]
    pub fn bones(&self) -> &[Bone] {
        &self.bones
    }

    /// Find a bone by name.
    #[must_use]
    #[inline]
    pub fn find_bone(&self, name: &str) -> Option<&Bone> {
        self.bones.iter().find(|b| b.name == name)
    }

    /// Find a bone by ID.
    ///
    /// O(1) when bones are stored at the index matching their ID (the layout
    /// produced by every constructor in this crate); falls back to a linear scan
    /// otherwise.
    #[must_use]
    #[inline]
    pub fn get_bone(&self, id: BoneId) -> Option<&Bone> {
        match self.bones.get(usize::from(id.0)) {
            Some(bone) if bone.id == id => Some(bone),
            _ => self.bones.iter().find(|b| b.id == id),
        }
    }

    /// Total mass of all bones.
    #[must_use]
    pub fn total_mass(&self) -> f32 {
        self.bones.iter().map(|b| b.mass).sum()
    }

    /// Number of bones.
    #[must_use]
    #[inline]
    pub fn bone_count(&self) -> usize {
        self.bones.len()
    }

    /// Get all root bones (no parent).
    #[must_use]
    pub fn roots(&self) -> Vec<&Bone> {
        self.bones.iter().filter(|b| b.parent.is_none()).collect()
    }

    /// Get children of a bone.
    #[must_use]
    pub fn children(&self, parent_id: BoneId) -> Vec<&Bone> {
        self.bones
            .iter()
            .filter(|b| b.parent == Some(parent_id))
            .collect()
    }

    /// Chain from bone to root (inclusive).
    ///
    /// A malformed hierarchy containing a parent cycle (e.g. from untrusted
    /// deserialized data) cannot loop forever: the walk stops once it has
    /// visited as many bones as the skeleton holds. Use [`Skeleton::validate`]
    /// to reject such skeletons up front.
    #[must_use]
    #[instrument(skip(self), fields(skeleton = %self.name))]
    pub fn chain_to_root(&self, bone_id: BoneId) -> Vec<BoneId> {
        let mut chain = vec![bone_id];
        let mut current = bone_id;
        while let Some(parent) = self.get_bone(current).and_then(|b| b.parent) {
            if chain.len() > self.bones.len() {
                warn!(
                    bone_id = bone_id.0,
                    "parent cycle detected; chain truncated"
                );
                break;
            }
            chain.push(parent);
            current = parent;
        }
        chain
    }

    /// Unit direction (in the bone's own frame) that a bone extends along.
    ///
    /// Bones carry a length but no explicit axis, so the axis is inferred from
    /// the hierarchy, in order of preference:
    /// 1. the mean direction of its children's `local_position` offsets
    ///    (where the bone's far end actually is);
    /// 2. for a leaf, the direction of its own offset from its parent —
    ///    the limb continues the way it was heading (e.g. a foot below a shin);
    /// 3. local +Y.
    ///
    /// Returns `None` if the bone does not exist.
    #[must_use]
    pub fn bone_direction(&self, id: BoneId) -> Option<Vec3> {
        let bone = self.get_bone(id)?;
        let child_sum: Vec3 = self
            .bones
            .iter()
            .filter(|b| b.parent == Some(id))
            .map(|b| b.local_position.normalize_or_zero())
            .sum();
        if let Some(dir) = child_sum.try_normalize() {
            return Some(dir);
        }
        if bone.parent.is_some()
            && let Some(dir) = (bone.local_rotation.inverse() * bone.local_position).try_normalize()
        {
            return Some(dir);
        }
        Some(Vec3::Y)
    }

    /// Check the structural invariants that kinematics, IK and the bridges rely on.
    ///
    /// - bone IDs are unique;
    /// - every parent exists and is stored before its children (which also
    ///   rules out parent cycles);
    /// - lengths and masses are finite and non-negative (meters, kg);
    /// - local positions and rotations are finite.
    ///
    /// # Errors
    ///
    /// [`ShariraError::InvalidSkeleton`] describing the first violation found,
    /// or [`ShariraError::BoneNotFound`] for a parent ID that no bone has.
    pub fn validate(&self) -> Result<()> {
        let max_id = self.bones.iter().map(|b| usize::from(b.id.0)).max();
        let mut seen = vec![false; max_id.map_or(0, |m| m + 1)];
        for bone in &self.bones {
            let id = bone.id.0;
            let idx = usize::from(id);
            if seen[idx] {
                return Err(ShariraError::InvalidSkeleton(format!(
                    "duplicate bone id {id} ('{}')",
                    bone.name
                )));
            }
            if let Some(parent) = bone.parent {
                let pidx = usize::from(parent.0);
                if !seen.get(pidx).copied().unwrap_or(false) {
                    if self.bones.iter().any(|b| b.id == parent) {
                        return Err(ShariraError::InvalidSkeleton(format!(
                            "bone {id} ('{}') is stored before its parent {}",
                            bone.name, parent.0
                        )));
                    }
                    return Err(ShariraError::BoneNotFound(format!(
                        "parent {} of bone {id} ('{}')",
                        parent.0, bone.name
                    )));
                }
            }
            if !(bone.length.is_finite() && bone.length >= 0.0) {
                return Err(ShariraError::InvalidSkeleton(format!(
                    "bone {id} ('{}') has invalid length {}",
                    bone.name, bone.length
                )));
            }
            if !(bone.mass.is_finite() && bone.mass >= 0.0) {
                return Err(ShariraError::InvalidSkeleton(format!(
                    "bone {id} ('{}') has invalid mass {}",
                    bone.name, bone.mass
                )));
            }
            if !bone.local_position.is_finite() || !bone.local_rotation.is_finite() {
                return Err(ShariraError::InvalidSkeleton(format!(
                    "bone {id} ('{}') has a non-finite local transform",
                    bone.name
                )));
            }
            seen[idx] = true;
        }
        trace!(skeleton = %self.name, bones = self.bones.len(), "skeleton validated");
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn test_skeleton() -> Skeleton {
        Skeleton {
            name: "test".into(),
            bones: vec![
                Bone {
                    id: BoneId(0),
                    name: "root".into(),
                    parent: None,
                    length: 0.5,
                    mass: 10.0,
                    local_position: Vec3::ZERO,
                    local_rotation: Quat::IDENTITY,
                },
                Bone {
                    id: BoneId(1),
                    name: "spine".into(),
                    parent: Some(BoneId(0)),
                    length: 0.4,
                    mass: 8.0,
                    local_position: Vec3::new(0.0, 0.5, 0.0),
                    local_rotation: Quat::IDENTITY,
                },
                Bone {
                    id: BoneId(2),
                    name: "head".into(),
                    parent: Some(BoneId(1)),
                    length: 0.2,
                    mass: 5.0,
                    local_position: Vec3::new(0.0, 0.4, 0.0),
                    local_rotation: Quat::IDENTITY,
                },
                Bone {
                    id: BoneId(3),
                    name: "left_arm".into(),
                    parent: Some(BoneId(1)),
                    length: 0.6,
                    mass: 4.0,
                    local_position: Vec3::new(-0.2, 0.3, 0.0),
                    local_rotation: Quat::IDENTITY,
                },
                Bone {
                    id: BoneId(4),
                    name: "right_arm".into(),
                    parent: Some(BoneId(1)),
                    length: 0.6,
                    mass: 4.0,
                    local_position: Vec3::new(0.2, 0.3, 0.0),
                    local_rotation: Quat::IDENTITY,
                },
            ],
        }
    }

    #[test]
    fn find_bone_by_name() {
        let s = test_skeleton();
        assert!(s.find_bone("spine").is_some());
        assert!(s.find_bone("tail").is_none());
    }

    #[test]
    fn total_mass() {
        let s = test_skeleton();
        assert!((s.total_mass() - 31.0).abs() < 0.01);
    }

    #[test]
    fn bone_count() {
        assert_eq!(test_skeleton().bone_count(), 5);
    }

    #[test]
    fn single_root() {
        let s = test_skeleton();
        assert_eq!(s.roots().len(), 1);
        assert_eq!(s.roots()[0].name, "root");
    }

    #[test]
    fn spine_has_children() {
        let s = test_skeleton();
        let children = s.children(BoneId(1));
        assert_eq!(children.len(), 3); // head, left_arm, right_arm
    }

    #[test]
    fn chain_to_root() {
        let s = test_skeleton();
        let chain = s.chain_to_root(BoneId(2)); // head → spine → root
        assert_eq!(chain, vec![BoneId(2), BoneId(1), BoneId(0)]);
    }

    #[test]
    fn root_chain_is_self() {
        let s = test_skeleton();
        let chain = s.chain_to_root(BoneId(0));
        assert_eq!(chain, vec![BoneId(0)]);
    }

    #[test]
    fn get_bone_with_sparse_ids_falls_back_to_scan() {
        let mut s = Skeleton::new("sparse");
        s.add_bone(Bone::new(BoneId(10), "a", 1.0, 1.0, None));
        s.add_bone(Bone::new(BoneId(3), "b", 1.0, 1.0, Some(BoneId(10))));
        assert_eq!(s.get_bone(BoneId(3)).map(|b| b.name.as_str()), Some("b"));
        assert_eq!(s.get_bone(BoneId(10)).map(|b| b.name.as_str()), Some("a"));
        assert!(s.get_bone(BoneId(0)).is_none());
        assert_eq!(s.chain_to_root(BoneId(3)), vec![BoneId(3), BoneId(10)]);
    }

    #[test]
    fn chain_to_root_terminates_on_cycle() {
        // Regression: a parent cycle (possible via deserialization) looped forever.
        let mut s = Skeleton::new("cycle");
        s.add_bone(Bone::new(BoneId(0), "a", 1.0, 1.0, Some(BoneId(1))));
        s.add_bone(Bone::new(BoneId(1), "b", 1.0, 1.0, Some(BoneId(0))));
        let chain = s.chain_to_root(BoneId(0));
        assert!(chain.len() <= s.bone_count() + 1, "got {chain:?}");
        let mut selfie = Skeleton::new("self");
        selfie.add_bone(Bone::new(BoneId(0), "a", 1.0, 1.0, Some(BoneId(0))));
        assert!(selfie.chain_to_root(BoneId(0)).len() <= 2);
    }

    #[test]
    fn validate_accepts_well_formed() {
        assert!(test_skeleton().validate().is_ok());
        assert!(Skeleton::new("empty").validate().is_ok());
    }

    #[test]
    fn validate_rejects_malformed() {
        let mut dup = test_skeleton();
        dup.bones[2].id = BoneId(1);
        assert!(matches!(
            dup.validate(),
            Err(ShariraError::InvalidSkeleton(_))
        ));

        let mut missing = test_skeleton();
        missing.bones[2].parent = Some(BoneId(42));
        assert!(matches!(
            missing.validate(),
            Err(ShariraError::BoneNotFound(_))
        ));

        let mut order = test_skeleton();
        order.bones.swap(0, 1); // spine now stored before its parent
        assert!(matches!(
            order.validate(),
            Err(ShariraError::InvalidSkeleton(_))
        ));

        let mut cycle = Skeleton::new("cycle");
        cycle.add_bone(Bone::new(BoneId(0), "a", 1.0, 1.0, Some(BoneId(1))));
        cycle.add_bone(Bone::new(BoneId(1), "b", 1.0, 1.0, Some(BoneId(0))));
        assert!(cycle.validate().is_err());

        let mut nan = test_skeleton();
        nan.bones[1].mass = f32::NAN;
        assert!(nan.validate().is_err());
        let mut neg = test_skeleton();
        neg.bones[1].length = -1.0;
        assert!(neg.validate().is_err());
        let mut inf = test_skeleton();
        inf.bones[1].local_position = Vec3::new(f32::INFINITY, 0.0, 0.0);
        assert!(inf.validate().is_err());
    }

    #[test]
    fn bone_direction_follows_geometry() {
        let s = test_skeleton();
        // root → single child (spine) straight up
        let root = s.bone_direction(BoneId(0)).unwrap();
        assert!((root - Vec3::Y).length() < 1e-5);
        // leaf arm continues away from the spine along its own offset
        let left = s.bone_direction(BoneId(3)).unwrap();
        assert!((left - Vec3::new(-0.2, 0.3, 0.0).normalize()).length() < 1e-5);
        assert!(s.bone_direction(BoneId(99)).is_none());

        // Downward limb: thigh points at the shin, and the shin keeps going down.
        let mut leg = Skeleton::new("leg");
        leg.add_bone(Bone::new(BoneId(0), "hip", 0.1, 1.0, None));
        leg.add_bone(
            Bone::new(BoneId(1), "thigh", 0.45, 1.0, Some(BoneId(0)))
                .with_position(Vec3::new(0.0, -0.1, 0.0)),
        );
        leg.add_bone(
            Bone::new(BoneId(2), "shin", 0.4, 1.0, Some(BoneId(1)))
                .with_position(Vec3::new(0.0, -0.45, 0.0)),
        );
        assert!((leg.bone_direction(BoneId(1)).unwrap() + Vec3::Y).length() < 1e-5);
        assert!((leg.bone_direction(BoneId(2)).unwrap() + Vec3::Y).length() < 1e-5);

        // Lone root with no geometry falls back to +Y.
        let mut lone = Skeleton::new("lone");
        lone.add_bone(Bone::new(BoneId(0), "a", 1.0, 1.0, None));
        assert_eq!(lone.bone_direction(BoneId(0)), Some(Vec3::Y));
    }
}
