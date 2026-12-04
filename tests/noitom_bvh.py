"""Synthetic BVH files laid out like Noitom (Perception Neuron) exports.

Noitom's Axis Studio and Axis Neuron write BVH files in centimetres, Y-up,
with the actor facing +Z. The rest pose is a T-pose with zero rotations on
every joint, and the rotation channels are in YXZ order. Axis Studio
skeletons have ``Spine, Spine1, Spine2, Neck, Neck1, Head``; Axis Neuron
(Perception Neuron Pro) skeletons have ``Spine .. Spine3, Neck, Head``. Both
have no toe joint (the foot ends in an end site) and add finger joints under
each hand.

The bone lengths below are made up for a ~1.75 m actor.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TypeAlias

import numpy as np
from scipy.spatial.transform import Rotation as R

Vector: TypeAlias = tuple[float, float, float]


@dataclass
class Joint:
    name: str
    offset: Vector
    children: list["Joint"] = field(default_factory=list)
    end_site: Vector | None = None


def _chain(
    links: Sequence[tuple[str, Vector]],
    end_site: Vector | None = None,
    children: Sequence[Joint] = (),
) -> Joint:
    """Build a chain of joints; the last one gets ``children`` or an end site."""
    name, offset = links[-1]
    joint = Joint(name, offset, list(children), end_site)
    for name, offset in reversed(links[:-1]):
        joint = Joint(name, offset, [joint])
    return joint


def _leg(side: str, sign: float) -> Joint:
    links = [
        (f"{side}UpLeg", (sign * 9.0, 0.0, 0.0)),
        (f"{side}Leg", (0.0, -42.0, 0.0)),
        (f"{side}Foot", (0.0, -42.0, 0.0)),
    ]
    return _chain(links, end_site=(0.0, -7.0, 14.0))


def _arm(side: str, sign: float) -> Joint:
    thumb = _chain(
        [
            (f"{side}HandThumb1", (sign * 2.5, 0.0, 3.0)),
            (f"{side}HandThumb2", (sign * 3.5, 0.0, 0.0)),
        ],
        end_site=(sign * 2.5, 0.0, 0.0),
    )
    index = _chain(
        [
            (f"{side}InHandIndex", (sign * 3.5, 0.5, 2.0)),
            (f"{side}HandIndex1", (sign * 5.0, 0.0, 1.0)),
        ],
        end_site=(sign * 4.0, 0.0, 0.0),
    )
    links = [
        (f"{side}Shoulder", (sign * 3.0, 13.0, 0.0)),
        (f"{side}Arm", (sign * 13.0, 0.0, 0.0)),
        (f"{side}ForeArm", (sign * 26.0, 0.0, 0.0)),
        (f"{side}Hand", (sign * 25.0, 0.0, 0.0)),
    ]
    return _chain(links, children=[thumb, index])


def build_skeleton(variant: str = "axis_studio") -> Joint:
    """Build a Noitom skeleton (``"axis_studio"`` or ``"axis_neuron"``)."""
    if variant == "axis_studio":
        spine = [
            ("Spine", (0.0, 8.0, 0.0)),
            ("Spine1", (0.0, 17.0, 0.0)),
            ("Spine2", (0.0, 12.0, 0.0)),
        ]
        neck = [
            ("Neck", (0.0, 18.0, 0.0)),
            ("Neck1", (0.0, 5.0, 0.0)),
            ("Head", (0.0, 5.0, 0.0)),
        ]
    elif variant == "axis_neuron":
        spine = [
            ("Spine", (0.0, 8.0, 0.0)),
            ("Spine1", (0.0, 11.0, 0.0)),
            ("Spine2", (0.0, 12.0, 0.0)),
            ("Spine3", (0.0, 6.0, 0.0)),
        ]
        neck = [("Neck", (0.0, 18.0, 0.0)), ("Head", (0.0, 10.0, 0.0))]
    else:
        raise ValueError(f"Unknown Noitom skeleton variant: {variant}")
    head = _chain(neck, end_site=(0.0, 16.0, 0.0))
    torso = _chain(spine, children=[head, _arm("Right", -1.0), _arm("Left", 1.0)])
    legs = [_leg("Right", -1.0), _leg("Left", 1.0)]
    return Joint("Hips", (0.0, 92.0, 0.0), [*legs, torso])


def _walk(joint: Joint, parent: str | None = None):
    yield joint, parent
    for child in joint.children:
        yield from _walk(child, joint.name)


@dataclass
class Pose:
    """One frame: root position (cm) and global joint rotations (BVH frame).

    Joints missing from ``rotations`` keep their parent's rotation, i.e. a
    zero local rotation.
    """

    root_position: Vector = (0.0, 92.0, 0.0)
    rotations: Mapping[str, R] = field(default_factory=dict)


def write_bvh(
    path,
    poses: Sequence[Pose],
    variant: str = "axis_studio",
    displacement: bool = True,
    frame_time: float = 1.0 / 60.0,
) -> None:
    """Write poses as a Noitom-style BVH file.

    With ``displacement`` every joint has six channels, as in Noitom's own
    skeleton files; without it only the root has position channels.
    """
    root = build_skeleton(variant)
    joints = list(_walk(root))
    rot_channels = "Yrotation Xrotation Zrotation"
    pos_channels = "Xposition Yposition Zposition"

    lines = ["HIERARCHY"]

    def emit(joint: Joint, depth: int, is_root: bool) -> None:
        pad = "\t" * depth
        lines.append(f"{pad}{'ROOT' if is_root else 'JOINT'} {joint.name}")
        lines.append(f"{pad}{{")
        lines.append(f"{pad}\tOFFSET {' '.join(f'{v:.3f}' for v in joint.offset)}")
        if is_root or displacement:
            lines.append(f"{pad}\tCHANNELS 6 {pos_channels} {rot_channels}")
        else:
            lines.append(f"{pad}\tCHANNELS 3 {rot_channels}")
        for child in joint.children:
            emit(child, depth + 1, False)
        if joint.end_site is not None:
            lines.append(f"{pad}\tEnd Site")
            lines.append(f"{pad}\t{{")
            end = " ".join(f"{v:.3f}" for v in joint.end_site)
            lines.append(f"{pad}\t\tOFFSET {end}")
            lines.append(f"{pad}\t}}")
        lines.append(f"{pad}}}")

    emit(root, 0, True)
    lines.append("MOTION")
    lines.append(f"Frames: {len(poses)}")
    lines.append(f"Frame Time: {frame_time:.6f}")

    for pose in poses:
        world: dict[str, R] = {}
        values: list[float] = []
        for joint, parent in joints:
            parent_rot = world[parent] if parent is not None else R.identity()
            world[joint.name] = pose.rotations.get(joint.name, parent_rot)
            local = parent_rot.inv() * world[joint.name]
            # BVH YXZ channels are intrinsic rotations: R = Ry * Rx * Rz.
            euler = local.as_euler("YXZ", degrees=True)
            if parent is None:
                values.extend(pose.root_position)
            elif displacement:
                values.extend(joint.offset)
            values.extend(euler)
        lines.append(" ".join(f"{v:.6f}" for v in values))

    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


def rot(axis: str, degrees: float) -> R:
    """Rotation about a BVH world axis."""
    return R.from_euler(axis, degrees, degrees=True)


def t_pose() -> Pose:
    """The Noitom rest pose: every joint at zero rotation."""
    return Pose()


def arms_down_pose() -> Pose:
    """Arms hanging down, elbows bent 90 deg forward, palms facing inward.

    This is the zero pose of the Unitree G1's arms.
    """
    left_upper = rot("z", -90.0)
    right_upper = rot("z", 90.0)
    left_lower = rot("x", -90.0) * left_upper
    right_lower = rot("x", -90.0) * right_upper
    return Pose(
        rotations={
            "LeftArm": left_upper,
            "LeftForeArm": left_lower,
            "RightArm": right_upper,
            "RightForeArm": right_lower,
        }
    )


def walking_poses(num_frames: int = 60, fps: float = 30.0) -> list[Pose]:
    """A short march: legs and arms swinging while the root moves forward."""
    poses = []
    for i in range(num_frames):
        t = i / fps
        phase = 2.0 * np.pi * t
        swing = float(np.sin(phase))
        hip = 25.0 * swing
        left_knee = 30.0 * max(0.0, swing)
        right_knee = 30.0 * max(0.0, -swing)
        # Hip flexion (thigh forward, towards +Z) is a negative X rotation.
        rotations = {
            "LeftUpLeg": rot("x", -hip),
            "LeftLeg": rot("x", -hip + left_knee),
            "LeftFoot": R.identity(),
            "RightUpLeg": rot("x", hip),
            "RightLeg": rot("x", hip + right_knee),
            "RightFoot": R.identity(),
            "LeftArm": rot("x", 20.0 * swing) * rot("z", -75.0),
            "RightArm": rot("x", -20.0 * swing) * rot("z", 75.0),
        }
        root = (0.0, 90.0 + 1.5 * float(np.cos(2.0 * phase)), 40.0 * t)
        poses.append(Pose(root_position=root, rotations=rotations))
    return poses
