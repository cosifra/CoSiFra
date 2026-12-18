# 6G-TWIN functional model - DRL route planner, gRPC federate (CoSiFra coSim.proto)
#
# The image contains the policy, the coverage maps and the road network, so the
# container is self-sufficient: `docker run` and query it, nothing to mount.
#
# Note what is NOT installed: the SUMO simulator. The routing environment walks
# the road graph through the sumolib Python library, with no SUMO process and no
# TraCI connection, which is why the image needs no apt packages at all.

FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    # Ray prints an import banner and probes for a cluster; neither is useful
    # for a single in-process policy.
    RAY_DISABLE_IMPORT_WARNING=1

WORKDIR /app

# Torch first, from the CPU-only index: the default PyPI wheel pulls in the CUDA
# runtime and adds several gigabytes for a GPU this container will never use.
# PyPI stays as a secondary index because the torch index does not carry wheels
# for all of torch's own dependencies.
RUN pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu \
        --extra-index-url https://pypi.org/simple \
        torch==2.5.1

# constraints.txt pins the full resolved dependency set, transitive ones
# included, so this build produces the environment that was actually tested
# rather than whatever pip resolves on the day it runs.
COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir -c constraints.txt -r requirements.txt

# Service code
COPY grpc_server.py grpc_service.py route_engine.py proto_adapter.py ./
COPY coSim.proto coSim_pb2.py coSim_pb2_grpc.py ./
COPY test_client.py selftest.py expected_routes.json ./

# Environment shared with training: one observation code path for both.
COPY env ./env
COPY coverage ./coverage
COPY models ./models
COPY tools ./tools
COPY coverage_prediction ./coverage_prediction

# Data: road network, baked coverage maps, trained policy.
COPY sumo ./sumo
COPY coverage_cache ./coverage_cache
COPY checkpoints ./checkpoints

EXPOSE 50051

# The server binds before loading Ray, so an open port does not yet mean the
# policy is ready; the first request pays roughly 15 s of one-off startup.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import socket,sys; s=socket.create_connection(('127.0.0.1',50051),3); s.close()" \
        || exit 1

# --checkpoint default resolves to checkpoints/policy_shape_both and reads its
# obs_config.json and run_meta.json, so the observation layout and the objective
# weights come from the checkpoint rather than from this command line.
CMD ["python", "grpc_server.py", \
     "--checkpoint", "default", \
     "--coverage-map", "coverage_cache/giuseppe17_train25.npz", \
     "--port", "50051", \
     "--bind", "0.0.0.0"]
