# Headless Docker demo

```bash
docker build -t gmr-demo .
docker run --rm gmr-demo          # quick, about 20 s, no download
```

`quick` runs the repository's tests and retargets the bundled Xsens clip to the
Unitree G1 and H1-2 without a viewer.

```bash
bash docker/fetch_lafan1.sh <data>               # LAFAN1 + Unitree's public G1 retarget, about 0.6 GB
mkdir -p <out> && chmod 777 <out>                # written by uid 1000
docker run --rm -v <data>:/data:ro -v <out>:/out gmr-demo lafan1
```

LAFAN1 is CC BY-NC-ND 4.0: it is downloaded by the user and is never part of the image
or of this repository.

`lafan1` retargets 34 sequences (236,662 frames, about 7 min on 3 cores) and checks:

| | Check |
|---|---|
| C2 | Fig. 3(c) of the paper: waist roll and pitch of the "Dance 5" retarget (`paper_fig3c.csv`: 205 points that we read from the pixels of the figure) |
| C3 | finite output, joint limits respected |
| C4 | waist jumps above 0.2 rad in one frame are below 2 % of the frames |
| C5 | IK faster than 30 frames/s |
| C6 | uniform root scaling gives less foot sliding than an unscaled root |

It also prints ground penetration, foot sliding, self-contact and joint steps for
GMR and for Unitree's retarget. The RL policy results of the paper (Tables I-III)
and the user study are not covered.

Files: `run_demo.sh` (entry point), `quick_demo.py`, `lafan1_eval.py`,
`gmr_common.py`, `fetch_lafan1.sh`, `paper_fig3c.csv`.

Notes

- PyTorch is the CPU build of the version in `uv.lock`; everything else has the locked version.
- PyQt6 (as in the main README) and matplotlib are added for the Xsens BVH loader.
- C5 times the inverse kinematics only, without viewer, so it cannot be compared with the
  speed table of the main README.
- The limits of C2-C6 are our choice, except the 2 % of C4, which follows a sentence of the
  paper. The paper counts a 10 s segment there; C4 counts single frames.
