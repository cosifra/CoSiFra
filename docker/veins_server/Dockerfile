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

ARG OPP_VERSION=6.0.2
ARG POETRY_VERSION=1.8.4


RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        clang-14 \
        libclang-rt-14-dev \
        lld-14 \
        time \
        cmake\
        ccache \
        lsof \
    && rm -rf /var/lib/apt/lists/*

# gnutime alias — 
RUN ln -sf /usr/bin/time /usr/local/bin/gnutime

# Make clang-14 the default cc/c++.
RUN update-alternatives --install /usr/bin/cc  cc  /usr/bin/clang-14   100 && \
    update-alternatives --install /usr/bin/c++ c++ /usr/bin/clang++-14 100

ENV CC=clang-14 \
    CXX=clang++-14


COPY docker/veins_server/install-omnetpp.sh /opt/install-omnetpp.sh
RUN chmod +x /opt/install-omnetpp.sh && \
    OPP_VERSION=${OPP_VERSION} /opt/install-omnetpp.sh && \
    rm /opt/install-omnetpp.sh


ENV PATH="/opt/omnetpp/bin:$PATH"

# ---------------------------------------------------------------------------
# Poetry for the Python protocol-translator dependencies.
# ---------------------------------------------------------------------------
ENV POETRY_NO_INTERACTION=1 \
    POETRY_KEYRING_ENABLED=false \
    POETRY_VIRTUALENVS_IN_PROJECT=false \
    POETRY_VIRTUALENVS_PATH=/opt/poetry-venvs-veins
RUN pip install --no-cache-dir "poetry==${POETRY_VERSION}" && \
    mkdir -p /opt/poetry-venvs-veins


WORKDIR /workspace/co_sim_framework
COPY . .

RUN poetry install --with dev


COPY docker/veins_server/docker-env.sh          /opt/docker-env-veins.sh
COPY docker/veins_server/install-docker-env.sh  /opt/install-docker-env-veins.sh
COPY docker/veins_server/entrypoint-with-env.sh /usr/local/bin/entrypoint-with-env-veins.sh
RUN chmod +x /opt/install-docker-env-veins.sh \
             /usr/local/bin/entrypoint-with-env-veins.sh && \
    /opt/install-docker-env-veins.sh && \
    rm /opt/install-docker-env-veins.sh


# compile the project
COPY docker/veins_server/compile-project.sh /opt/compile-project.sh
# RUN ls -l /workspace/co_sim_framework/lib

ENV PATH=/usr/lib/ccache:$PATH

RUN chmod +x /opt/compile-project.sh 
# && \
    # /opt/compile-project.sh 

WORKDIR /workspace/co_sim_framework/federates/omnet

ENTRYPOINT ["/usr/local/bin/entrypoint-with-env-veins.sh"]
CMD ["poetry", "--directory", "/workspace/co_sim_framework", "run", "python", \
     "omnet_protocol_translator.py", "-p", "50052"]
