# UAV-placement functional model + its gRPC protocol translator.
#
#   docker build -t uav-fm .
#   docker run --rm -p 50054:50054 uav-fm
#
# Starting the container starts fm_protocol_translator.py, which serves the
# CoSim service of coSim.proto on $COSIM_FM_PORT (default 50054).
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    COSIM_FM_PORT=50054

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Stubs are generated from the proto at build time, so they always match it
# (this layer, and everything after it, rebuilds when coSim.proto changes).
COPY coSim.proto compile_proto.sh ./
RUN bash compile_proto.sh

COPY fm_protocol_translator.py functional_model.py heuristic.py fm_config.py fm_config.yaml ./

RUN useradd --no-create-home --shell /usr/sbin/nologin fm
USER fm

EXPOSE 50054
CMD ["python", "fm_protocol_translator.py"]
