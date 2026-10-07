#
# Copyright (C) 2026 Touhid Hossain Pritom <pritom.touhid@gmail.com>
#
# Documentation for these modules is at https://www.cms-labs.org/research/software/cosifra/
#
# SPDX-License-Identifier: GPL-2.0-or-later
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
#

FROM python:3.12.2

ARG SUMO_VERSION=1.21.0
ARG POETRY_VERSION=1.8.4

# Build tools for SUMO and optional clang-14 support.
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        clang-14 \
        libclang-rt-14-dev \
        lld-14 \
        time \
        lsof \
    && rm -rf /var/lib/apt/lists/*

# Create gnutime alias for the time command (needed by sumo-launchd)
RUN ln -sf /usr/bin/time /usr/local/bin/gnutime

RUN update-alternatives --install /usr/bin/cc cc /usr/bin/clang-14 100 && \
    update-alternatives --install /usr/bin/c++ c++ /usr/bin/clang++-14 100

# Build and install SUMO from source using provided installer script.
ENV CC=clang-14 \
    CXX=clang++-14
COPY docker/sumo/install-sumo.sh /opt/install-sumo.sh
RUN chmod +x /opt/install-sumo.sh && \
    SUMO_VERSION=${SUMO_VERSION} /opt/install-sumo.sh && \
    rm /opt/install-sumo.sh

# Poetry for protocol translator dependencies.
ENV POETRY_NO_INTERACTION=1 \
    POETRY_KEYRING_ENABLED=false \
    POETRY_VIRTUALENVS_IN_PROJECT=false \
    POETRY_VIRTUALENVS_PATH=/opt/poetry-venvs-sumo
RUN pip install --no-cache-dir "poetry==${POETRY_VERSION}" && mkdir -p /opt/poetry-venvs-sumo

# Shared env scripts for runtime and interactive shells.
COPY docker/sumo/docker-env.sh /opt/docker-env-sumo.sh
COPY docker/sumo/install-docker-env.sh /opt/install-docker-env.sh
COPY docker/sumo/entrypoint-with-env.sh /usr/local/bin/entrypoint-with-env-sumo.sh
RUN chmod +x /opt/install-docker-env.sh /usr/local/bin/entrypoint-with-env-sumo.sh && \
    /opt/install-docker-env.sh && \
    rm /opt/install-docker-env.sh

WORKDIR /workspace/co_sim_framework
COPY . .

# Root deps provide grpc/protobuf/traci/shapely used by SUMO translator.
RUN poetry install --with dev

WORKDIR /workspace/co_sim_framework/federates/sumo

ENTRYPOINT ["/usr/local/bin/entrypoint-with-env-sumo.sh"]
CMD ["poetry", "--directory", "/workspace/co_sim_framework", "run", "python", "sumo_protocol_translator.py", "-c", "sumoD", "-p", "9998"]
