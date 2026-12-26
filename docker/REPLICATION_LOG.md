---
venue: ICRA
year: 2026
repo: YanjieZe__GMR
url: https://github.com/YanjieZe/GMR
commit: "25f56db"
paper: "Retargeting Matters: General Motion Retargeting for Humanoid Motion Tracking"
languages: Python
ros: none
upstream_docker: none
replication_files: Dockerfile, Dockerfile.dockerignore, docker/README.md, docker/run_demo.sh, docker/quick_demo.py, docker/lafan1_eval.py, docker/gmr_common.py, docker/fetch_lafan1.sh, docker/paper_fig3c.csv
base_image: python:3.13-slim-bookworm
gpu_required: "no"
data: "downloaded: LAFAN1 from Ubisoft's repository (144 MB zip, CC BY-NC-ND 4.0, local use only, not in the image) and Unitree's public G1 retarget of it (78 MB); bundled Xsens clip for the quick demo"
demo: "repository tests, then headless retargeting; with LAFAN1, 34 sequences (236,662 frames) to the Unitree G1, compared with Fig. 3(c) and the statements of the paper; no RL policy is trained or run"
run_command: "docker build -t osrr/yanjieze__gmr:demo . && bash docker/fetch_lafan1.sh <data> && docker run --rm -v <data>:/data:ro -v <out>:/out osrr/yanjieze__gmr:demo lafan1"
result: partial
result_detail: "Fig. 3(c) reproduced: waist roll/pitch RMSE 0.021/0.008 rad, correlation 0.995/0.996 (next best window 0.135 rad); 34 LAFAN1 sequences, 0 joint-limit violations, waist jumps in 0.12 % of frames (paper: under 2 %), 300-380 FPS IK on 1 core, uniform root scaling cuts foot sliding from 3.5-7.8 to 0.6-1.7 cm/s; 7 upstream tests pass, demo RESULT: PASS; Tables I-III (RL policies in Isaac Sim) and the user study not tested"
fixes: "CPU build of torch in place of the CUDA one of uv.lock; PyQt6 and matplotlib added (Xsens BVH loader imports them, pyproject.toml does not list them); own headless script because bvh_to_robot.py opens a window and bvh_to_robot_dataset.py needs cuda:0; OSMesa rendering"
image_size: 2.95 GB
build_minutes: 35
work_minutes: 150
date: "2026-12-26"
---

## Summary

GMR maps human motion to humanoid robots, frame by frame, with two-stage inverse kinematics (mink on MuJoCo). The paper
compares it with PHC, ProtoMotions and Unitree's own retarget by training a BeyondMimic policy for each motion.

**The retargeting works and matches the paper where it can be compared:**

- **Fig. 3(c) is reproduced.** It plots the waist roll and pitch of GMR's "Dance 5". Our output for `dance2_subject4.bvh`
  follows both curves to 0.021 and 0.008 rad.
- **The poses look the same as in the authors' own GMR clips**, in the four clips we could place with confidence.
- **Statements about the method hold** on 34 LAFAN1 sequences: joint limits are respected, sudden waist jumps are rare, and
  uniform scaling of the root reduces foot sliding.

**Not verified: the paper's tables.** Table I (success rates), Table II (tracking errors) and Table III (start frames) are
results of RL policies trained in Isaac Sim. No policy, reference motion or evaluation script is public, and we do not
train. The user study (Fig. 4) and the PHC and ProtoMotions retargets (which need SMPL models behind a registration) were
not tested either. This is why the result is partial although the demo prints PASS.

## Repository

- HEAD `25f56db` of `master` (23 October 2026), MIT. Another branch, `yanjie-dev`, is 115 commits behind. No releases.
- The paper is of 2 October 2025; the commit of that day is `0129ab06`. Up to HEAD, the G1 configuration for LAFAN1 was only
  renamed, and the solver file changed in formatting and in how limits are passed to mink (#138, #186). With the same
  library versions, both files give identical output on 2,000 frames of `dance2_subject4`.
- The motions used in the paper are not listed by file and frame. The first author's public repository
  `jaraujo98/retargeting_eval_videos` has 5 s clips of the 21 motions for each method, with names such as
  `12_dance2_subject4_salsa_and_various`.

## Steps

1. **Criterion** (`CRITERION.txt`, written before the first run, not changed):
   C1 upstream tests pass; C2 Fig. 3(c) within 0.05 rad RMSE and 0.95 correlation for roll and pitch; C3 no joint more than
   1e-3 rad outside its limits; C4 waist jumps above 0.2 rad per frame in under 2 % of the frames; C5 at least 30 FPS; C6
   less planted-foot sliding than with an unscaled root, on each of three walks. The file says the figure is read from the
   vector PDF; it is in fact an embedded 1800 x 1200 image, so the curves were read from its pixels.
2. **Image.** The versions of `uv.lock` on Python 3.13 (mujoco 3.13.0, mink 1.3.0, daqp 0.9.1), with torch 2.14.0 from the CPU
   index. The first build took about 25 min on a slow network.
3. **First quick run failed** on the bundled Xsens clip:
   ```
   general_motion_retargeting/utils/xsens_vendor/bvh_edit/CurveEditor.py, line 3
   ModuleNotFoundError: No module named 'PyQt6'
   ```
   The loader takes a small JSON class from a file that also holds a Qt window. The README asks to install PyQt6 for the viewer that is
   to be run before `xsens_bvh_to_robot.py`; matplotlib is also needed and is not mentioned. Both are installed in the image.
4. **LAFAN1**, 34 sequences (walk, run, sprint, jumps, dance, fight, fightAndSports) with `docker/lafan1_eval.py`. It calls
   the same functions as `scripts/bvh_to_robot_dataset.py`, without the CUDA kinematics at the end.
5. **Upstream scripts**, tried as they are: `bvh_to_robot.py` runs under Xvfb and writes pickle and video;
   `bvh_to_robot_dataset.py` stops with `Torch not compiled with CUDA enabled` (line 106, `device = "cuda:0"`).
6. **Authors' clips.** Unitree's motion was rendered with MuJoCo and matched with the authors' Unitree clips to find sequence
   and frame. With one fixed camera, four of 21 clips have a clear match; the others were not used. Our GMR output was then
   rendered at the same frames (turned by 90 degrees, the difference between the two world frames).

All runs: `--cpus=3 --memory=24g -e NVIDIA_VISIBLE_DEVICES=void`, no GPU. The host is shared, so times are indicative.

## Result

Final image, second full run:

```
7 passed, 1 warning in 4.73s
[C2] Fig. 3(c) found at frame 5715 of dance2_subject4 (its frame 1026 => clip starts at 4689): RMSE roll 0.021 pitch 0.008 rad, correlation 0.995 0.996; next best window 0.135 rad
[C5] walk1_subject1: 376.3 FPS; second run identical to the first: True
[C5] run2_subject1: 300.2 FPS; second run identical to the first: True
[C5] dance2_subject4: 300.7 FPS; second run identical to the first: True
[C6] walk1_subject1: planted-foot sliding 1.7 cm/s, root not scaled 7.8 cm/s
[C6] walk1_subject2: planted-foot sliding 1.0 cm/s, root not scaled 3.5 cm/s
[C6] walk3_subject1: planted-foot sliding 0.6 cm/s, root not scaled 3.9 cm/s
[info] dance2_subject4 two stages: key-body error mean 95.5 mm, 99 % 251.0 mm, waist jumps 27
[info] dance2_subject4 stage 2 only: key-body error mean 95.9 mm, 99 % 252.6 mm, waist jumps 66
[C3] 34 sequences, 236662 frames, all finite, worst joint limit excess 1.8e-07 rad
[C4] waist jumps > 0.2 rad: 288 of 236662 frames = 0.12 %
[demo] C2: PASS
[demo] C3: PASS
[demo] C4: PASS
[demo] C5: PASS
[demo] C6: PASS
[demo] RESULT: PASS
```

| Quantity | Paper / README | Here |
| --- | --- | --- |
| Fig. 3(c), waist roll | curve, 205 frames | RMSE 0.021 rad, correlation 0.995 |
| Fig. 3(c), waist pitch | curve, 205 frames | RMSE 0.008 rad, correlation 0.996 |
| Best other window in the same sequence | - | 0.135 rad (both joints) |
| Jumps in "Dance 5" | in a 10 s segment | 21 jumps > 0.2 rad, all between 33.4 and 46.1 s of the clip |
| Jumps in all data | a 10 s segment, under 2 % of the data (21 clips) | 0.12 % of 236,662 single frames (34 whole sequences); not the same measure |
| Speed (README) | 60-70 FPS (Threadripper 7960X), 35-45 FPS (i9-13900K) | 300-381 FPS, IK only, one process, i7-11700KF |
| Foot sliding, uniform / unscaled root | "crucial" (no number) | 1.7 / 7.8, 1.0 / 3.5, 0.6 / 3.9 cm/s |
| Tables I, II, III, Fig. 4 | RL policies, user study | not tested |

- **Clip limits.** Frame 1026 of the figure is frame 5715 of the BVH file, so "Dance 5" starts at frame 4689. Its 68.4 s
  (2,052 frames) end at 6741 of 6771, which fits.
- **Speed.** The README does not say how its speeds were measured. Ours leave out loading and the viewer.
- **Two runs** of all sequences gave identical joint values.
- **Authors' clips**: in all four, the agreement of the images is highest at exactly the expected frame (shift 0 out of -3 to
  +3 frames). This is a check of poses by image, not a measurement of joint angles.

Quality of GMR and of Unitree's retarget on the same 34 sequences (median over sequences; our own measures, not the paper's):

| Measure | GMR | Unitree |
| --- | --- | --- |
| Height of the lowest sole point, median | 2.1 cm | 0.4 cm |
| Lowest sole point in a sequence | -5.7 cm | -2.5 cm |
| Sliding of planted feet | 2.4 cm/s | 4.6 cm/s |
| Frames with self-contact deeper than 1 cm (convex hulls) | 3.4 % | 7.2 % |
| Largest joint step in one frame | 0.94 rad | 0.60 rad |

As in the paper, Unitree's motions are smoother and have no waist jumps. GMR's feet are about 2 cm above the ground most
of the time and go below it for short moments; nothing is near the 60 cm the paper reports for PHC. A comment in issue #192
reports the same 2 cm. It also reports a foot slip of 38 cm/s for a 10 s clip of `walk1_subject1`, against 1.7 cm/s here. Our
measure only counts moments when the human ankle is almost still (below 0.15 m/s); we did not compare the two definitions.

The second stage alone (without the first) gives nearly the same key-body error on `dance2_subject4` (95.9 against
95.5 mm) but 66 waist jumps instead of 27, in line with the paper's reason for two stages.

### Differences between paper and code

- **Height step.** The paper subtracts the lowest body height from the whole motion. The script has this code, but
  switched off (`HEIGHT_ADJUST = False`, `bvh_to_robot_dataset.py:126`, also at the paper's date). Applied to whole
  sequences it would raise most of them, because one low frame sets the offset (`dance2_subject4`: soles at 11.6 cm in the
  median). The effect on the paper's shorter clips was not measured.
- **Last frame.** `bvh_to_robot.py` leaves its loop before it stores the last frame: 60 frames in, 59 saved.
  `smplx_to_robot.py` adds 1 to the index before the first frame, so by reading it leaves out the first one.
- **Quaternion order.** `xsens_bvh_to_robot.py` saves wxyz (the README says so); the other scripts save xyzw, and
  `load_robot_motion` expects xyzw, so Xsens pickles need a conversion before `vis_robot_motion.py`. Read in the code, not run.

## How to reproduce

```bash
git clone -b osrr-replication https://github.com/OpenSourceRoboticsRepos/YanjieZe__GMR.git
cd YanjieZe__GMR
docker build -t osrr/yanjieze__gmr:demo .
docker run --rm osrr/yanjieze__gmr:demo                       # tests + bundled clip, 20 s

bash docker/fetch_lafan1.sh <data>                            # about 0.6 GB on disk
mkdir -p <out> && chmod 777 <out>
docker run --rm -v <data>:/data:ro -v <out>:/out osrr/yanjieze__gmr:demo lafan1   # about 7 min on 3 cores
```

Add `-e NVIDIA_VISIBLE_DEVICES=void` if the default Docker runtime is nvidia.

## Limitations / notes

- Tables I-III, Fig. 4, PHC and ProtoMotions were not tested (see Summary). SMPL-X, AMASS and OMOMO input was not run: the
  body models need a registration. The motions in `TEST_MOTIONS.md` are AMASS files, except LAFAN1's `dance1_subject2`, which
  is among the 34.
- The curves of Fig. 3(c) were read from an image; steep parts are less exact, so part of the 0.021 rad is reading error.
- Whole sequences were used, including parts with crawling or push-ups that the paper leaves out. The ground
  penetration of whole sequences is therefore not that of the paper's clips.
- MuJoCo uses convex hulls for contacts, so self-contact is overestimated.
- All eight robots with a LAFAN1 configuration ran on 1,000 frames of a walk with finite output inside the joint limits
  (G1, G1 with hands, H2, T1 29 DoF, N1, ToddlerBot, PM01, Talos).
- The matching of the authors' clips and other extra checks are not in the image; they used scripts kept outside the repository.
- LAFAN1 is CC BY-NC-ND 4.0: neither the data nor motions made from it are in the image or in the repository files.
  `docker/paper_fig3c.csv` holds 205 points read from the paper's figure.

## Reviewer note (2026-12-26)

Computed again from the 34 saved motions with separate code: best window of Fig. 3(c) at frame 5715 (RMSE 0.0208 and 0.0082 rad, correlation 0.995 and
0.996, next best window 0.135 rad), 288 waist jumps in 236,662 frames, no joint outside its limits. The criterion file is older than the
runs. `partial` is correct: the paper's tables are results of trained policies and were not tested.

## Test of this branch

26 December 2026, from a fresh clone of this branch (upstream `master` was still `25f56db`), `--cpus=3 --memory=24g`, no GPU:

- `docker build` works; the quick demo ends with `RESULT: PASS`.
- `docker/fetch_lafan1.sh` checked and unpacked the archive that was already on disk (it was not downloaded again), and fetched
  one missing CSV file.
- `lafan1`: `RESULT: PASS`, with the values of the table above. The joint values of all 34 sequences are identical to those of
  the first replication. The speed was lower, 170-226 FPS, on the shared computer.
- The Python files were formatted with ruff and the settings of this repository after the first replication; the image was built again
  after that.

Extra tests for the differences above, in temporary copies of the scripts:

- With only the packages of `uv.lock`, the Xsens loader stops at PyQt6. After the `pip install` line of the README it stops at
  matplotlib, and after `pip install matplotlib` it loads the bundled clip. With `OffsetManager` and `channel_names` in their own file it
  needs neither package.
- `bvh_to_robot.py` with the two `qpos_list.append` lines above `if args.loop:` saves 60 of 60 frames; the first 59 are identical.
- `bvh_to_robot_dataset.py` runs on the CPU if `device` falls back to `"cpu"`; its joint values agree with the single-motion script.
