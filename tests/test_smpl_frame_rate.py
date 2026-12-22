"""Keep converted motion timing consistent with the frames actually returned."""

from types import SimpleNamespace

import numpy as np
import pytest
import torch
from smplx.utils import SMPLXOutput

from general_motion_retargeting.utils.smpl import (
    get_gvhmr_data_offline_fast,
    get_smplx_data_offline_fast,
)


def _motion(source_fps):
    times = torch.arange(6, dtype=torch.float64) / source_fps
    joints = torch.zeros((6, 3, 3), dtype=torch.float64)
    joints[..., 0] = times[:, None]
    joints[:, 1, 1] = 0.2
    joints[:, 2, 1] = -0.2
    global_orient = torch.zeros((6, 3), dtype=torch.float64)
    global_orient[:, 2] = 0.25 * times
    full_pose = torch.zeros((6, 3, 3), dtype=torch.float64)
    full_pose[:, 0] = global_orient
    full_pose[:, 1, 1] = 0.1 * times
    full_pose[:, 2, 1] = -0.1 * times
    return (
        {"mocap_frame_rate": np.array(source_fps), "pose_body": np.zeros((6, 63))},
        SimpleNamespace(parents=np.array([-1, 0, 0])),
        SMPLXOutput(
            global_orient=global_orient,
            full_pose=full_pose.reshape(6, -1),
            joints=joints,
        ),
    )


@pytest.mark.parametrize(
    "converter", [get_smplx_data_offline_fast, get_gvhmr_data_offline_fast]
)
@pytest.mark.parametrize("source_fps", [20.0, 30.0, 59.94])
@pytest.mark.parametrize("rate_multiplier", [1.0, 1.5, 2.0])
def test_unchanged_frames_keep_source_rate(converter, source_fps, rate_multiplier):
    motion = _motion(source_fps)
    original_joints = motion[2].joints.clone()
    reference, _ = converter(*motion, tgt_fps=source_fps)
    frames, aligned_fps = converter(*motion, tgt_fps=source_fps * rate_multiplier)

    assert len(frames) == len(reference) == 6
    for actual, expected in zip(frames, reference, strict=True):
        assert actual.keys() == expected.keys()
        for name in expected:
            np.testing.assert_array_equal(actual[name][0], expected[name][0])
            np.testing.assert_array_equal(actual[name][1], expected[name][1])
    torch.testing.assert_close(motion[2].joints, original_joints)
    assert aligned_fps == source_fps
    positions = np.stack([frame["pelvis"][0] for frame in frames])
    np.testing.assert_allclose(np.diff(positions[:, 0]) * aligned_fps, 1.0)


@pytest.mark.parametrize(
    "converter", [get_smplx_data_offline_fast, get_gvhmr_data_offline_fast]
)
def test_default_target_still_downsamples(converter):
    frames, aligned_fps = converter(*_motion(60.0))

    assert len(frames) == 3
    assert aligned_fps == 30.0
    positions = np.stack([frame["pelvis"][0] for frame in frames])
    np.testing.assert_allclose(positions[:, 0], np.linspace(0.0, 5.0 / 60.0, 3))
