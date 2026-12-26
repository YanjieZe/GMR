"""LAFAN1 -> Unitree G1 with GMR on the CPU, compared with what the paper states.

retarget: all walk/run/sprint/jumps/dance/fight sequences (34, or --only), in parallel
report:   checks C2-C6 (see docker/README.md) and tables; needs the output of retarget
"""

import argparse
import json
import multiprocessing as mp
import re
import sys
from pathlib import Path

import mujoco
import numpy as np
from gmr_common import (
    FEET,
    WAIST,
    joint_column,
    limit_violation,
    planted_sliding,
    render,
    run_ik,
    scene_metrics,
    waist_jump_mask,
)

from general_motion_retargeting import ROBOT_XML_DICT
from general_motion_retargeting.utils.lafan1 import load_bvh_file

HERE = Path(__file__).resolve().parent
FAMILY = re.compile(r"^(walk|run|sprint|jumps|dance|fight)")
WALKS = ("walk1_subject1", "walk1_subject2", "walk3_subject1")
SPEED = ("walk1_subject1", "run2_subject1", "dance2_subject4")
FIG3 = "dance2_subject4"


def sequences(data, only):
    names = sorted(
        p.stem for p in (data / "lafan").glob("*.bvh") if FAMILY.match(p.stem)
    )
    return [n for n in names if not only or n in only]


def load(data, name):
    frames, height = load_bvh_file(str(data / "lafan" / f"{name}.bvh"))
    ankles = np.array([[f[h][0] for h, _ in FEET] for f in frames])
    return frames, height, ankles


def retarget_one(job):
    data, out, name = job
    path = out / f"{name}.npz"
    if path.exists():
        return f"{name}: kept"
    frames, height, ankles = load(data, name)
    qpos, err, seconds, _ = run_ik(frames, height=height)
    np.savez_compressed(path, qpos=qpos, err=err, ankles=ankles, seconds=seconds)
    return f"{name}: {len(qpos)} frames, {len(qpos) / seconds:.0f} FPS"


def unitree(data, name):
    """Unitree's CSV (xyz, quaternion xyzw, 29 joints) in MuJoCo order, or None."""
    path = data / "unitree" / f"{name}.csv"
    if not path.exists():
        return None
    raw = np.loadtxt(path, delimiter=",")
    return np.concatenate([raw[:, :3], raw[:, [6, 3, 4, 5]], raw[:, 7:]], axis=1)


def quality(model, qpos, ankles):
    m = scene_metrics(model, qpos)
    return {
        "ground_max_cm": 100 * m["ground"].max(),
        "sole_min_cm": 100 * m["sole"].min(),
        "sole_med_cm": 100 * np.median(m["sole"]),
        "self_1cm_pct": 100 * np.mean(m["self_pen"] > 0.01),
        "legs_1cm_pct": 100 * np.mean(m["legs_pen"] > 0.01),
        "waist_jump_pct": 100 * waist_jump_mask(model, qpos).mean(),
        "joint_step_max": float(np.abs(np.diff(qpos[:, 7:], axis=0)).max()),
        "body_min_cm": 100 * m["body_min"].min(),
        "slide_cm_s": 100 * float(np.median(planted_sliding(ankles, m["ankles"]))),
    }


def metrics_one(job):
    data, out, name = job
    model = mujoco.MjModel.from_xml_path(str(ROBOT_XML_DICT["unitree_g1"]))
    z = np.load(out / f"{name}.npz")
    row = {
        "name": name,
        "frames": len(z["qpos"]),
        "finite": bool(np.isfinite(z["qpos"]).all()),
    }
    row["limit"] = limit_violation(model, z["qpos"])
    row["jumps"] = int(waist_jump_mask(model, z["qpos"]).sum())
    row["key_err_mm"] = 1000 * float(np.median(z["err"]))
    row["gmr"] = quality(model, z["qpos"], z["ankles"])
    ref = unitree(data, name)
    if ref is not None:
        row["unitree"] = quality(model, ref, z["ankles"])
    return row


def figure3(model, qpos):
    """Best place of the paper's Fig. 3(c) in the waist angles of a whole sequence."""
    fig = np.loadtxt(HERE / "paper_fig3c.csv", delimiter=",")[:, 1:]
    ours = qpos[:, [joint_column(model, n) for n in WAIST]]
    n = len(fig)
    rmse = np.array(
        [
            np.sqrt(np.mean((ours[i : i + n] - fig) ** 2))
            for i in range(len(ours) - n + 1)
        ]
    )
    best = int(rmse.argmin())
    away = np.abs(np.arange(len(rmse)) - best) > 30
    window = ours[best : best + n]
    each = np.sqrt(np.mean((window - fig) ** 2, axis=0))
    corr = [float(np.corrcoef(window[:, k], fig[:, k])[0, 1]) for k in range(2)]
    return best, each, corr, float(rmse[away].min()), window, fig


def report(data, out, names, workers):
    model = mujoco.MjModel.from_xml_path(str(ROBOT_XML_DICT["unitree_g1"]))
    checks = {}
    qpos = np.load(out / f"{FIG3}.npz")["qpos"]
    best, rmse, corr, other, window, fig = figure3(model, qpos)
    np.savetxt(
        out / "fig3c_ours.csv",
        np.c_[window, fig],
        delimiter=",",
        fmt="%.4f",
        header="ours_roll,ours_pitch,paper_roll,paper_pitch",
    )
    checks["C2"] = bool((rmse <= 0.05).all() and min(corr) >= 0.95)
    print(
        f"[C2] Fig. 3(c) found at frame {best} of {FIG3} (its frame 1026 => clip starts at {best - 1026}): "
        f"RMSE roll {rmse[0]:.3f} pitch {rmse[1]:.3f} rad, correlation {corr[0]:.3f} {corr[1]:.3f}; "
        f"next best window {other:.3f} rad"
    )

    # Speed first, while no other process of this script runs.
    fps = []
    for name in SPEED:
        frames, height, _ = load(data, name)
        q, _, seconds, _ = run_ik(frames[:1000], height=height)
        same = np.array_equal(q, np.load(out / f"{name}.npz")["qpos"][:1000])
        fps.append(1000 / seconds)
        print(
            f"[C5] {name}: {fps[-1]:.1f} FPS; second run identical to the first: {same}"
        )
    checks["C5"] = bool(np.median(fps) >= 30)

    less = []
    for name in WALKS:
        frames, height, ankles = load(data, name)
        n = min(2000, len(frames))
        slides = []
        for kwargs in ({}, {"unscaled_root": True}):
            q = run_ik(frames[:n], height=height, **kwargs)[0]
            slides.append(
                100
                * np.median(
                    planted_sliding(ankles[:n], scene_metrics(model, q)["ankles"])
                )
            )
        less.append(slides[0] < slides[1])
        print(
            f"[C6] {name}: planted-foot sliding {slides[0]:.1f} cm/s, root not scaled {slides[1]:.1f} cm/s"
        )
    checks["C6"] = all(less)

    frames, height, _ = load(data, FIG3)
    for stage1 in (True, False):
        q, err, _, _ = run_ik(frames, height=height, stage1=stage1)
        print(
            f"[info] {FIG3} {'two stages' if stage1 else 'stage 2 only'}: key-body error mean "
            f"{1000 * err.mean():.1f} mm, 99 % {1000 * np.percentile(err, 99):.1f} mm, waist jumps "
            f"{int(waist_jump_mask(model, q).sum())}"
        )

    with mp.Pool(workers) as pool:
        rows = pool.map(metrics_one, [(data, out, n) for n in names], chunksize=1)
    (out / "metrics.json").write_text(json.dumps(rows, indent=1))
    worst = max(r["limit"] for r in rows)
    checks["C3"] = all(r["finite"] for r in rows) and worst <= 1e-3
    total = sum(r["frames"] for r in rows)
    jumps = sum(r["jumps"] for r in rows)
    checks["C4"] = jumps / total < 0.02
    print(
        f"[C3] {len(rows)} sequences, {total} frames, all finite, worst joint limit excess {worst:.1e} rad"
    )
    print(
        f"[C4] waist jumps > 0.2 rad: {jumps} of {total} frames = {100 * jumps / total:.2f} %"
    )
    keys = (
        "ground_max_cm",
        "sole_min_cm",
        "sole_med_cm",
        "body_min_cm",
        "slide_cm_s",
        "self_1cm_pct",
        "legs_1cm_pct",
        "waist_jump_pct",
        "joint_step_max",
    )
    print("sequence who " + " ".join(keys))
    for r in rows:
        for who in ("gmr", "unitree"):
            if who in r:
                print(
                    f"{r['name']:26s} {who:8s}"
                    + " ".join(f"{r[who][k]:8.2f}" for k in keys)
                )
    for who in ("gmr", "unitree"):
        part = [r[who] for r in rows if who in r]
        if part:
            print(
                f"{'MEDIAN':26s} {who:8s}"
                + " ".join(f"{np.median([p[k] for p in part]):8.2f}" for k in keys)
            )
    render(model, qpos[best : best + 205 : 41], out / "fig3c_poses.png")
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("retarget", "report", "all"))
    parser.add_argument("--data", type=Path, default=Path("/data"))
    parser.add_argument("--out", type=Path, default=Path("/out"))
    parser.add_argument(
        "--only", nargs="*", help="sequence names; the checks need the default list"
    )
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    names = sequences(args.data, args.only)
    if not names:
        print(
            f"no LAFAN1 BVH files in {args.data / 'lafan'}: see docker/fetch_lafan1.sh"
        )
        return 2
    if args.stage in ("retarget", "all"):
        with mp.Pool(args.workers) as pool:
            for line in pool.imap_unordered(
                retarget_one, [(args.data, args.out, n) for n in names]
            ):
                print(line, flush=True)
    if args.stage in ("report", "all"):
        checks = report(args.data, args.out, names, args.workers)
        for key in sorted(checks):
            print(f"[demo] {key}: {'PASS' if checks[key] else 'FAIL'}")
        return 0 if all(checks.values()) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
