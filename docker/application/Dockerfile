FROM python:3.12.2

RUN apt-get update && apt-get install -y --no-install-recommends \
        lsof \
        time \
    && rm -rf /var/lib/apt/lists/*

ENV POETRY_VERSION=1.8.4 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_IN_PROJECT=false \
    POETRY_VIRTUALENVS_PATH=/opt/poetry-venvs \
    POETRY_KEYRING_ENABLED=false

RUN pip install --no-cache-dir "poetry==$POETRY_VERSION" && \
    mkdir -p /opt/poetry-venvs

COPY docker/application/docker-env.sh /opt/docker-env.sh
COPY docker/application/install-docker-env.sh /opt/install-docker-env.sh
COPY docker/application/entrypoint-with-env.sh /usr/local/bin/entrypoint-with-env.sh
RUN chmod +x /opt/install-docker-env.sh /usr/local/bin/entrypoint-with-env.sh && \
    /opt/install-docker-env.sh && \
    rm /opt/install-docker-env.sh

WORKDIR /workspace/co_sim_framework
COPY . .

RUN cd /workspace/co_sim_framework/lib/application_sim && \
    poetry config --local keyring.enabled false && \
    poetry install --with dev --no-root

WORKDIR /workspace/co_sim_framework/lib/application_sim
ENTRYPOINT ["/usr/local/bin/entrypoint-with-env.sh"]
CMD ["poetry", "run", "python", "application_protocol_translator.py"]
