"""Tests for loading Noitom (Perception Neuron) BVH files and retargeting them."""

import pathlib
from collections.abc import Sequence

import numpy as np
import pytest
from noitom_bvh import (
    Pose,
    arms_down_pose,
    t_pose,
    walking_poses,
    write_bvh,
)

from general_motion_retargeting import GeneralMotionRetargeting
from general_motion_retargeting.utils.lafan1 import load_bvh_file

ROBOT: str = "unitree_g1"

# Bodies GMR needs from a Noitom frame for the G1 IK config.
REQUIRED_BODIES: tuple[str, ...] = (
    "Hips",
    "Spine2",
    "LeftUpLeg",
    "LeftLeg",
    "LeftFootMod",
    "RightUpLeg",
    "RightLeg",
    "RightFootMod",
    "LeftArm",
    "LeftForeArm",
    "LeftHand",
    "RightArm",
    "RightForeArm",
    "RightHand",
)

ARM_JOINTS: tuple[str, ...] = tuple(
    f"{side}_{joint}_joint"
    for side in ("left", "right")
    for joint in (
        "shoulder_pitch",
        "shoulder_roll",
        "shoulder_yaw",
        "elbow",
        "wrist_roll",
        "wrist_pitch",
        "wrist_yaw",
    )
)

# Maximum joint error in radians when holding a static pose.
POSE_ATOL: float = 0.05

# Maximum position error in meters for required IK tasks.
TRACKING_ATOL: float = 0.05


def load(path: pathlib.Path):
    return load_bvh_file(str(path), format="noitom")


def hold_pose(pose: Pose, tmp_path: pathlib.Path, num_steps: int = 40) -> dict:
    """Retarget one static pose until the IK settles; return joint angles."""
    bvh_file = tmp_path / "pose.bvh"
    write_bvh(bvh_file, [pose])
    frames, human_height = load(bvh_file)
    retargeter = GeneralMotionRetargeting(
        "bvh_noitom", ROBOT, actual_human_height=human_height, verbose=False
    )
    for _ in range(num_steps):
        qpos = retargeter.retarget(dict(frames[0]))
    model = retargeter.model
    return {
        model.joint(j).name: float(qpos[model.jnt_qposadr[j]])
        for j in range(model.njnt)
        if model.joint(j).name in ARM_JOINTS
    }


@pytest.mark.parametrize("variant", ["axis_studio", "axis_neuron"])
@pytest.mark.parametrize("displacement", [True, False])
def test_load_noitom_t_pose(
    variant: str, displacement: bool, tmp_path: pathlib.Path
) -> None:
    bvh_file = tmp_path / "t_pose.bvh"
    write_bvh(bvh_file, [t_pose()], variant=variant, displacement=displacement)
    frames, human_height = load(bvh_file)

    assert len(frames) == 1
    frame = frames[0]
    missing = [body for body in REQUIRED_BODIES if body not in frame]
    assert not missing, f"missing bodies: {missing}"
    assert human_height > 0

    # Centimetres become metres and Y-up becomes Z-up.
    np.testing.assert_allclose(frame["Hips"][0], [0.0, 0.0, 0.92], atol=1e-6)
    np.testing.assert_allclose(frame["LeftFoot"][0], [0.09, 0.0, 0.08], atol=1e-6)
    # Arms point sideways along X, at shoulder height.
    np.testing.assert_allclose(frame["LeftHand"][0], [0.67, 0.0, 1.42], atol=1e-6)
    np.testing.assert_allclose(frame["RightHand"][0], [-0.67, 0.0, 1.42], atol=1e-6)

    # There is no toe joint: the foot targets are the foot bones themselves.
    for side in ("Left", "Right"):
        np.testing.assert_allclose(frame[f"{side}FootMod"][0], frame[f"{side}Foot"][0])
        np.testing.assert_allclose(frame[f"{side}FootMod"][1], frame[f"{side}Foot"][1])


def test_t_pose_maps_to_robot_t_pose(tmp_path: pathlib.Path) -> None:
    joints = hold_pose(t_pose(), tmp_path)
    expected = dict.fromkeys(ARM_JOINTS, 0.0)
    expected["left_shoulder_roll_joint"] = np.pi / 2
    expected["right_shoulder_roll_joint"] = -np.pi / 2
    expected["left_elbow_joint"] = np.pi / 2
    expected["right_elbow_joint"] = np.pi / 2
    errors = {name: abs(joints[name] - value) for name, value in expected.items()}
    assert max(errors.values()) < POSE_ATOL, errors


def test_arms_down_pose_maps_to_robot_zero_arms(tmp_path: pathlib.Path) -> None:
    # Arms down with the elbows bent forward is the G1's zero arm pose.
    joints = hold_pose(arms_down_pose(), tmp_path)
    errors = {name: abs(value) for name, value in joints.items()}
    assert max(errors.values()) < POSE_ATOL, errors


@pytest.fixture(scope="module")
def walking_frames(tmp_path_factory: pytest.TempPathFactory) -> tuple[Sequence, float]:
    bvh_file = tmp_path_factory.mktemp("noitom") / "walk.bvh"
    write_bvh(bvh_file, walking_poses())
    return load(bvh_file)


def test_walking_motion_retargets_within_limits(walking_frames) -> None:
    frames, human_height = walking_frames
    retargeter = GeneralMotionRetargeting(
        "bvh_noitom", ROBOT, actual_human_height=human_height, verbose=False
    )
    model = retargeter.model
    tasks = {
        body: retargeter.human_body_to_task2[body]
        for body in ("Hips", "LeftFootMod", "RightFootMod")
    }
    worst_errors = dict.fromkeys(tasks, 0.0)
    qpos = []
    for frame in frames:
        qpos.append(retargeter.retarget(dict(frame)))
        for body, task in tasks.items():
            error = task.compute_error(retargeter.configuration)
            worst_errors[body] = max(
                worst_errors[body], float(np.linalg.norm(error[:3]))
            )
    qpos = np.stack(qpos)

    assert np.isfinite(qpos).all()
    assert (qpos[:, 2] > 0.3).all() and (qpos[:, 2] < 1.5).all()
    for j in range(1, model.njnt):
        if not model.jnt_limited[j]:
            continue
        lower, upper = model.jnt_range[j]
        values = qpos[:, model.jnt_qposadr[j]]
        assert (values >= lower - 1e-6).all() and (values <= upper + 1e-6).all(), (
            model.joint(j).name
        )

    # The root follows the actor forward (BVH +Z is GMR -Y).
    assert qpos[-1, 1] - qpos[0, 1] < -0.5

    failures = {body: e for body, e in worst_errors.items() if e >= TRACKING_ATOL}
    assert not failures, failures
