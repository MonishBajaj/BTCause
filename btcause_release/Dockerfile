# Python 3.12 and the system libraries PyBullet imports.
FROM python:3.12.3-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 \
        libglib2.0-0 \
        libx11-6 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /release
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PYTHONPATH=/release/coral_pipeline \
    PYTHONHASHSEED=0 \
    BTCAUSE_PYTHON=python \
    BTCAUSE_PHYSICS_PYTHON=python
CMD ["python", "-m", "experiments.reproduce_all"]
