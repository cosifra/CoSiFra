
#
# Copyright (C) 2023 Christoph Sommer <sommer@cms-labs.org>
#
# Documentation for these modules is at http://veins.car2x.org/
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

# The following list shows changes made by Mario Franke
# Copyright (C) 2023 Mario Franke <research@m-franke.net>
# Documentation for space_Veins is at http://sat.car2x.org/
# SPDX-License-Identifier: GPL-2.0-or-later
#
# 2023-08-17 change OS from Debian Bookworm to Ubuntu Jammy
#            change OPP version from 6.0.1 to 5.7
#            install snakemake
#
# 2024-11-12 Install desktop lite for noVNC support
#            Move install-docker-env.sh to the end of the Dockerfile
#            Move install-misc.sh to the beginning because it installs ccache
#
# 2024-12-09 Do not install snakemake
#            change SUMO version from 1.18.0 to 1.11.0
#
# 2024-12-11 Move install-misc.sh to the end, to easily add new packages

FROM mcr.microsoft.com/devcontainers/base:jammy

RUN \
    apt-get update && export DEBIAN_FRONTEND=noninteractive && apt-get -y install --no-install-recommends \
    bash \
    ;

WORKDIR /workspace/co_sim_framework
# COPY . .
# WORKDIR /workspace/co_sim_framework/docker/space_veins
WORKDIR /opt
ARG OPP_VERSION=5.7
COPY docker/space_veins/install-omnetpp.sh /opt
RUN ./install-omnetpp.sh && rm ./install-omnetpp.sh

ARG SUMO_VERSION=1.11.0
COPY docker/space_veins/install-sumo.sh /opt
RUN ./install-sumo.sh && rm ./install-sumo.sh

COPY docker/space_veins/install-noVNC.sh /opt
RUN ./install-noVNC.sh && rm ./install-noVNC.sh

COPY docker/space_veins/install-misc.sh /opt
RUN ./install-misc.sh && rm ./install-misc.sh

COPY docker/space_veins/docker-env.sh  /opt
COPY docker/space_veins/install-docker-env.sh /opt
RUN ./install-docker-env.sh && rm ./install-docker-env.sh

COPY docker/space_veins/install-pythonDeps.sh /opt
RUN ./install-pythonDeps.sh && rm ./install-pythonDeps.sh

ARG POETRY_VERSION=2.1.3
COPY docker/space_veins/install-poetry.sh /opt
RUN ./install-poetry.sh && rm ./install-poetry.sh


#python dependencies
ENV POETRY_NO_INTERACTION=1 \
    POETRY_KEYRING_ENABLED=false \
    POETRY_VIRTUALENVS_IN_PROJECT=false \
    POETRY_VIRTUALENVS_PATH=/opt/poetry-venvs-space
RUN pip install --no-cache-dir "poetry==${POETRY_VERSION}" && \
    mkdir -p /opt/poetry-venvs-space

WORKDIR /workspace/co_sim_framework
# COPY . .
COPY docker/space_veins/docker-env.sh /opt/docker-env-space.sh
COPY docker/space_veins/entrypoint-with-env.sh /usr/local/bin/entrypoint-with-env-veins.sh
COPY docker/space_veins/compile-project.sh /opt/compile-project.sh
RUN chmod +x /opt/compile-project.sh
RUN chmod +x /opt/docker-env-space.sh /usr/local/bin/entrypoint-with-env-veins.sh
COPY lib/space_veins/protocol_translator/omnet /workspace/co_sim_framework/lib/space_veins/protocol_translator/omnet
WORKDIR /workspace/co_sim_framework/lib/space_veins/protocol_translator/omnet
RUN poetry install --with dev

ENV PATH=/usr/lib/ccache:$PATH

ENTRYPOINT ["/usr/local/bin/entrypoint-with-env-veins.sh"]
CMD ["poetry", "--directory", "/workspace/co_sim_framework/lib/space_veins/protocol_translator/omnet", "run", "python", \
     "omnet_protocol_translator.py", "-p", "50056"]