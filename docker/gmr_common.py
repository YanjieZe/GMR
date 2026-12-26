"""Shared helpers of the headless GMR demo: retargeting without a viewer and quality metrics."""

import contextlib
import io
import time

import mujoco
import numpy as np

from general_motion_retargeting import GeneralMotionRetargeting

FPS = 30
WAIST = ("waist_roll_joint", "waist_pitch_joint")
FEET = (
    ("LeftFootMod", "left_ankle_roll_link"),
    ("RightFootMod", "right_ankle_roll_link"),
)


def make_retargeter(src, robot, height):
    """Build a retargeter; its long listing of joints and bodies is dropped."""
    with contextlib.redirect_stdout(io.StringIO()):
        return GeneralMotionRetargeting(src, robot, height, verbose=False)


def run_ik(
    frames,
    src="bvh_lafan1",
    robot="unitree_g1",
    height=1.75,
    unscaled_root=False,
    stage1=True,
):
    """Retarget all frames in order. Returns qpos, position errors (m), IK seconds, retargeter.

    unscaled_root moves each human frame so that the horizontal root translation
    reaches the robot with scale 1 while every body keeps its scaled offset.
    """
    ret = make_retargeter(src, robot, height)
    if not stage1:
        ret.use_ik_match_table1 = False
    root = ret.human_root_name
    scale = ret.human_scale_table[root]
    qpos, errors, seconds = [], [], 0.0
    for frame in frames:
        data = {
            k: [np.array(v[0], float), np.array(v[1], float)] for k, v in frame.items()
        }
        if unscaled_root:
            shift = data[root][0] * (1.0 / scale - 1.0)
            shift[2] = 0.0
            for value in data.values():
                value[0] = value[0] + shift
        start = time.perf_counter()
        q = ret.retarget(data)
        seconds += time.perf_counter() - start
        qpos.append(q)
        errors.append(
            [
                np.linalg.norm(t.compute_error(ret.configuration)[:3])
                for t in ret.tasks2
                if t.cost[0] > 0
            ]
        )
    return np.array(qpos), np.array(errors), seconds, ret


def limit_violation(model, qpos):
    """Largest distance (rad) of any limited hinge outside its range."""
    worst = 0.0
    for j in range(model.njnt):
        if model.jnt_type[j] == mujoco.mjtJoint.mjJNT_HINGE and model.jnt_limited[j]:
            low, high = model.jnt_range[j]
            q = qpos[:, model.jnt_qposadr[j]]
            worst = max(worst, float((low - q).max()), float((q - high).max()))
    return worst


def joint_column(model, name):
    """Index in qpos of a named joint."""
    return int(
        model.jnt_qposadr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, name)]
    )


def waist_jump_mask(model, qpos, threshold=0.2):
    """Frames where waist roll or pitch moves more than threshold (rad) in one step."""
    cols = [joint_column(model, n) for n in WAIST]
    return (np.abs(np.diff(qpos[:, cols], axis=0)) > threshold).any(axis=1)


def _leg_side(name):
    leg = any(part in name for part in ("hip", "knee", "ankle"))
    return name.split("_")[0] if leg else ""


def scene_metrics(model, qpos):
    """Forward kinematics and MuJoCo collision of each frame of a G1 motion.

    sole:    height of the lowest of the 8 contact spheres of the feet
    ground:  deepest penetration of any collision geom into the plane z = 0
    self_pen, legs_pen: deepest contact between two robot bodies / between the two
             legs (MuJoCo uses convex hulls; pairs that touch in the neutral pose are left out)
    """
    data = mujoco.MjData(model)
    floor = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, "floor")
    names = [model.body(i).name for i in range(model.nbody)]
    ankle = [model.body(b).id for _, b in FEET]
    spheres = [
        g
        for g in range(model.ngeom)
        if model.geom_bodyid[g] in ankle
        and model.geom_type[g] == mujoco.mjtGeom.mjGEOM_SPHERE
    ]
    neutral = set()
    out = {
        k: [] for k in ("sole", "ground", "self_pen", "legs_pen", "ankles", "body_min")
    }
    start = np.zeros(model.nq)
    start[2], start[3] = 1.5, 1.0
    for index, q in enumerate([start, *qpos]):
        data.qpos[:] = q
        mujoco.mj_kinematics(model, data)
        mujoco.mj_comPos(model, data)
        mujoco.mj_collision(model, data)
        ground = self_pen = legs_pen = 0.0
        for c in range(data.ncon):
            contact = data.contact[c]
            pair = tuple(sorted((int(contact.geom1), int(contact.geom2))))
            depth = -float(contact.dist)
            if floor in pair:
                ground = max(ground, depth)
                continue
            bodies = tuple(sorted(int(model.geom_bodyid[g]) for g in pair))
            if index == 0:
                neutral.add(bodies)
            if bodies in neutral:
                continue
            self_pen = max(self_pen, depth)
            sides = {_leg_side(names[b]) for b in bodies}
            if sides == {"left", "right"}:
                legs_pen = max(legs_pen, depth)
        if index == 0:
            continue
        out["sole"].append(
            min(data.geom_xpos[g][2] - model.geom_size[g][0] for g in spheres)
        )
        out["ground"].append(ground)
        out["self_pen"].append(self_pen)
        out["legs_pen"].append(legs_pen)
        out["ankles"].append(data.xpos[ankle].copy())
        out["body_min"].append(data.xpos[1:, 2].min())
    return {k: np.array(v) for k, v in out.items()}


def planted_sliding(human_ankles, robot_ankles, threshold=0.15):
    """Horizontal speed (m/s) of the robot's ankles while the human ankle is almost still."""
    human = np.linalg.norm(np.diff(human_ankles, axis=0), axis=2) * FPS
    robot = np.linalg.norm(np.diff(robot_ankles[..., :2], axis=0), axis=2) * FPS
    return robot[human < threshold]


def render(model, qpos_list, path, size=(480, 640)):
    """Save a strip of frames, seen by a camera that follows the root."""
    import imageio.v2 as imageio

    data = mujoco.MjData(model)
    camera = mujoco.MjvCamera()
    camera.distance, camera.elevation, camera.azimuth = 2.5, -10, 135
    images = []
    with mujoco.Renderer(model, *size) as renderer:
        for q in qpos_list:
            data.qpos[:] = q
            mujoco.mj_forward(model, data)
            camera.lookat[:] = q[:3]
            renderer.update_scene(data, camera=camera)
            images.append(renderer.render())
    strip = np.concatenate(images, axis=1)
    imageio.imwrite(path, strip)
    return float(strip.std())
