use sharira::hisab::{Quat, Vec3};
use sharira::{
    Body, Bone, BoneId, FatigueState, Gait, IKChain, IKTarget, Joint, Muscle, MuscleGroup,
    Skeleton, solve_two_bone,
};

fn main() {
    // Build a minimal biped skeleton
    let mut skeleton = Skeleton::new("human");
    skeleton.add_bone(Bone::new(BoneId(0), "pelvis", 0.2, 10.0, None));
    skeleton.add_bone(
        Bone::new(BoneId(1), "femur_l", 0.45, 8.0, Some(BoneId(0)))
            .with_position(Vec3::new(-0.1, -0.1, 0.0)),
    );
    skeleton.add_bone(
        Bone::new(BoneId(2), "tibia_l", 0.4, 5.0, Some(BoneId(1)))
            .with_position(Vec3::new(0.0, -0.45, 0.0)),
    );

    println!(
        "Skeleton: {} ({} bones, {:.1} kg)",
        skeleton.name,
        skeleton.bone_count(),
        skeleton.total_mass()
    );

    // Attach a joint
    let knee = Joint::human_knee(BoneId(1), BoneId(2));
    println!(
        "Knee: {:?}, {} DOF",
        knee.joint_type,
        knee.joint_type.degrees_of_freedom()
    );

    // Attach a muscle with full Hill model
    let mut quad = Muscle::new(
        "quadriceps",
        BoneId(1),
        BoneId(2),
        MuscleGroup::Extensor,
        5000.0,
        0.3,
    );
    quad.set_activation(0.8);
    let force = quad.current_force(0.3);
    println!("Quadriceps force at rest length: {:.0} N", force);

    // Force-velocity: shortening reduces force
    let shortening_force = quad.force_at(0.3, -3.0);
    println!(
        "Quadriceps force while shortening: {:.0} N",
        shortening_force
    );

    // Walk gait
    let walk = Gait::human_walk();
    println!("Walk speed: {:.2} m/s", walk.speed());
    println!("Limb phase at t=0.0: {:?}", walk.limb_phase(0, 0.0));
    println!("Limb phase at t=0.8: {:?}", walk.limb_phase(0, 0.8));

    // Fatigue: how long can the quadriceps hold 50% of maximum?
    let fatigue = FatigueState::fresh();
    println!(
        "Endurance at 50% MVC: {:.0} s",
        fatigue.time_to_exhaustion(0.5)
    );

    // Two-bone IK: place the foot (tip of the tibia) 30 cm forward of the hip.
    skeleton.validate().expect("well-formed skeleton");
    let chain = IKChain::from_skeleton(&skeleton, BoneId(1), BoneId(2)).expect("leg chain");
    let hip_height = 1.0;
    let target = IKTarget {
        position: Vec3::new(-0.1, hip_height - 0.1 - 0.7, 0.3),
        orientation: None,
        pole_vector: Some(Vec3::new(-0.1, hip_height, 1.0)), // knee bends forward (+Z)
    };
    let root = Vec3::new(0.0, hip_height, 0.0);
    let pose = solve_two_bone(&chain, &target, &skeleton, root, Quat::IDENTITY)
        .expect("target within reach");

    // World-space center of mass of the posed body (forward kinematics).
    let mut body = Body::new(skeleton);
    body.add_joint(knee);
    body.set_pose(pose);
    body.update(root, Quat::IDENTITY);
    if let Some(com) = body.center_of_mass() {
        println!("Center of mass: [{:.3}, {:.3}, {:.3}]", com.x, com.y, com.z);
    }
    if let Some(knee_pos) = body.bone_world_position(BoneId(2)) {
        println!(
            "Knee after IK: [{:.3}, {:.3}, {:.3}]",
            knee_pos.x, knee_pos.y, knee_pos.z
        );
    }
}
