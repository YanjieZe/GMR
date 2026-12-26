# GMR (General Motion Retargeting): headless CPU demo.
#
#   docker build -t gmr-demo .
#   docker run --rm gmr-demo                     # tests + bundled Xsens clip (no download)
#
# With LAFAN1 (CC BY-NC-ND 4.0, not redistributed here; download it yourself):
#   bash docker/fetch_lafan1.sh <data>
#   docker run --rm -v <data>:/data:ro -v <out>:/out gmr-demo lafan1
#
# <out> must be writable by uid 1000. No GPU is needed; on a host whose default
# runtime is nvidia add: -e NVIDIA_VISIBLE_DEVICES=void
FROM python:3.13-slim-bookworm

RUN apt-get update \
 && apt-get install -y --no-install-recommends git libegl1 libgl1 libgles2 libglib2.0-0 \
      libosmesa6 xvfb xauth \
 && rm -rf /var/lib/apt/lists/*

ENV MUJOCO_GL=osmesa PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 OMP_NUM_THREADS=1

WORKDIR /opt/GMR
COPY pyproject.toml uv.lock README.md ./

# The versions of uv.lock, with the CPU build of torch in place of the CUDA one.
RUN pip install uv==0.9.18 \
 && uv export --frozen --no-emit-project --no-hashes --python 3.13 -o /tmp/all.txt \
 && grep -vE '^(nvidia-|cuda-|triton|torch==)' /tmp/all.txt > /tmp/req.txt \
 && TORCH="$(grep -oE '^torch==[0-9.]+' /tmp/all.txt)" \
 && pip install --index-url https://download.pytorch.org/whl/cpu "$TORCH" \
 && pip install -r /tmp/req.txt \
 && rm /tmp/all.txt /tmp/req.txt

COPY general_motion_retargeting general_motion_retargeting
COPY scripts scripts
COPY tests tests
# Only the robots that have a BVH (LAFAN1 or Xsens) configuration.
COPY assets/unitree_g1 assets/unitree_g1
COPY assets/unitree_h1_2 assets/unitree_h1_2
COPY assets/unitree_h2 assets/unitree_h2
COPY assets/booster_t1 assets/booster_t1
COPY assets/booster_t1_29dof assets/booster_t1_29dof
COPY assets/fourier_n1 assets/fourier_n1
COPY assets/stanford_toddy assets/stanford_toddy
COPY assets/engineai_pm01 assets/engineai_pm01
COPY assets/pal_talos assets/pal_talos
COPY assets/xsens_bvh_test assets/xsens_bvh_test
RUN pip install --no-deps -e .

ENV QT_QPA_PLATFORM=offscreen
# Needed by the Xsens BVH loader (PyQt6 as in the README, and matplotlib).
RUN apt-get update \
 && apt-get install -y --no-install-recommends libdbus-1-3 libfontconfig1 libxkbcommon0 \
 && rm -rf /var/lib/apt/lists/* \
 && pip install PyQt6==6.10.1 PyQt6-Qt6==6.10.1 matplotlib==3.10.8

COPY docker docker
RUN useradd -m -u 1000 gmr && mkdir -p /out && chown gmr /out
USER gmr
ENTRYPOINT ["bash", "docker/run_demo.sh"]
CMD ["quick"]
