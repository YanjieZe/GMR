"""Retarget the Xsens clip bundled with the repository, without display or download."""

import argparse
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
from gmr_common import limit_violation, render, run_ik

from general_motion_retargeting.utils.xsens import load_xsens_file

ROOT = Path(__file__).resolve().parents[1]
CLIP = ROOT / "assets/xsens_bvh_test/251021_04_boxing_120Hz_cm_3DsMax.bvh"


def main():
    out = Path(os.environ.get("GMR_OUT") or tempfile.mkdtemp(prefix="gmr_"))
    args = argparse.Namespace(
        bvh_file=str(CLIP),
        scale=0.01,
        start=None,
        end=None,
        reset_to_zero=True,
        bvh_format="3DSM",
    )
    frames, height, frame_time = load_xsens_file(args)
    frames = frames[:: max(1, round(1 / (30 * frame_time)))]
    ok = True
    for robot in ("unitree_g1", "unitree_h1_2"):
        qpos, err, seconds, ret = run_ik(frames, "bvh_xsens", robot, height)
        limit = limit_violation(ret.model, qpos)
        good = bool(np.isfinite(qpos).all() and limit < 1e-3)
        ok &= good
        image = out / f"xsens_{robot}.png"
        std = render(ret.model, qpos[:: max(1, len(qpos) // 5)][:5], image)
        ok &= std > 5
        print(
            f"[demo] {robot}: {len(qpos)} frames at 30 Hz, {len(qpos) / seconds:.0f} FPS, key-body error "
            f"median {np.median(err) * 1000:.0f} mm, outside joint limits {limit:.1e} rad, image {image}"
        )
    print(f"[demo] quick retargeting: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
