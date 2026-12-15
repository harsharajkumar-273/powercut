# Engine image: runs the crash campaign inside Linux. Target code never sees the
# host filesystem, the network or a Docker socket; only /run is writable.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir --require-hashes -r requirements.txt

COPY powercut/ ./powercut/

# The engine writes its report into the single bind-mounted /run directory and
# traces only children it forked. The container boundary provides the isolation;
# no capability is added and no host path is reachable.
ENTRYPOINT ["python", "-B", "-m"]
CMD ["powercut.engine.runner", "/run/job.json"]
