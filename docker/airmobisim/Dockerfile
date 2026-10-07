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


RUN apt-get update && apt-get install -y --no-install-recommends \
        libgdal-dev \
        gdal-bin \
        libgeos-dev \
        libproj-dev \
        time \
        lsof \
    && rm -rf /var/lib/apt/lists/*


#Create gnutime alias for the time command 
RUN ln -sf /usr/bin/time /usr/local/bin/gnutime

# ── Poetry -------------------------------------------------------------------
ENV POETRY_VERSION=1.8.4 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_IN_PROJECT=false \
    POETRY_VIRTUALENVS_PATH=/opt/poetry-venvs \
    POETRY_KEYRING_ENABLED=false

RUN pip install --no-cache-dir "poetry==$POETRY_VERSION"
RUN mkdir -p /opt/poetry-venvs

# ── shared environment script ------------------------------------------------
COPY docker/airmobisim/docker-env.sh /opt/docker-env.sh
COPY docker/airmobisim/install-docker-env.sh /opt/install-docker-env.sh
COPY docker/airmobisim/entrypoint-with-env.sh /usr/local/bin/entrypoint-with-env.sh
RUN chmod +x /opt/install-docker-env.sh /usr/local/bin/entrypoint-with-env.sh && \
    /opt/install-docker-env.sh && \
    rm /opt/install-docker-env.sh

# ── copy repository ----------------------------------------------------------
WORKDIR /workspace/co_sim_framework
COPY . .
# WORKDIR /workspace/co_sim_framework/lib/AirMobiSim
# COPY lib/AirMobiSim /workspace/co_sim_framework/lib/AirMobiSim

# ── install co_sim_framework root dependencies --------------------------------

RUN poetry install --with dev

# ── install AirMobiSim dependencies ------------------------------------------
# so we need AirMobiSim's own venv populated here.
RUN cd /workspace/co_sim_framework/lib/AirMobiSim && \
    poetry config --local keyring.enabled false && \
    poetry install

# ── launch -------------------------------------------------------------------

WORKDIR /workspace/co_sim_framework/federates/airmobisim

# Use the root co_sim_framework venv (provides grpcio / protobuf).
ENTRYPOINT ["/usr/local/bin/entrypoint-with-env.sh"]
CMD ["poetry", "--directory", "/workspace/co_sim_framework", "run", "python", \
     "airmobisim_protocol_translator.py", "-p", "50053"]
