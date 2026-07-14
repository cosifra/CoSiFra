#!/bin/bash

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

# This script needs the following environment variables to be set:
#   - SUMO_VERSION: the version of SUMO to install (e.g. 1.18.0)

# abort if one of the environment variables is not set
if [ -z "$SUMO_VERSION" ]; then
    echo "SUMO_VERSION is not set"
    exit 1
fi

set -e

# install dependencies
apt-get update && export DEBIAN_FRONTEND=noninteractive && apt-get -y install --no-install-recommends \
    git \
    ccache \
    curl \
    cmake \
    libxerces-c-dev \
    libgdal-dev \
    libproj-dev \
    libfox-1.6-dev \
    python3-dev \
    ;

# convert dots to underscores in SUMO_VERSION (e.g. 1.21.0 -> 1_21_0)
SUMO_VERSION_UNDERSCORE=$(echo "$SUMO_VERSION" | sed 's/\./_/g')
SUMO_GIT_TAG="v${SUMO_VERSION_UNDERSCORE}"

# clone SUMO from git and checkout requested tag if not already done
cd /opt
if [ ! -d sumo-$SUMO_VERSION ]; then
    git clone --depth 1 --branch "$SUMO_GIT_TAG" https://github.com/eclipse-sumo/sumo.git "sumo-$SUMO_VERSION"
fi

cd /opt
ln -sf sumo-$SUMO_VERSION sumo

# enable ccache
export PATH=/usr/lib/ccache:$PATH
# leake issue-----------
# # build SUMO
# cd /opt/sumo
# # cd build
# cmake -D CMAKE_BUILD_TYPE=Debug -B build .
# # cmake ..
# cmake --build build -j $(nproc)
# # make -j$(nproc)
# ----------------

export SUMO_HOME=/opt/sumo
export SUMOHOME="$SUMO_HOME"
export PYTHONPATH="$SUMO_HOME/tools:${PYTHONPATH:-}"
export PATH="$SUMO_HOME/bin:$PATH"

export LSAN_OPTIONS="${LSAN_OPTIONS:-detect_leaks=0}"
export UBSAN_OPTIONS="${UBSAN_OPTIONS:-halt_on_error=0}"

# make sure no sanitizer flags leak in from the environment
unset CFLAGS CXXFLAGS LDFLAGS

cd /opt/sumo
rm -rf build

cmake -S . -B build \
    -DCMAKE_BUILD_TYPE=Debug \
    -DCMAKE_C_FLAGS_DEBUG="-g -O0" \
    -DCMAKE_CXX_FLAGS_DEBUG="-g -O0"

cmake --build build -j $(nproc)