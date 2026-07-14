#!/usr/bin/env sh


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

# Default paths for co_sim_framework runtime.
export CO_SIM_FRAMEWORK_DIR="${CO_SIM_FRAMEWORK_DIR:-/workspace/co_sim_framework}"
export PYTHONPATH="${PYTHONPATH:-/workspace/co_sim_framework}"
export CO_SIM_FRAMEWORK_DIR="${CO_SIM_FRAMEWORK_DIR:-/workspace/co_sim_framework}"
export AIRMOBISIMHOME="${AIRMOBISIMHOME:-/workspace/co_sim_framework/lib/AirMobiSim}"
export GRPC_SRC="/workspace/co_sim_framework/lib/veins_server/grpc_dependency_manager/grpc"
export GRPC_INSTALL_DIR="/workspace/co_sim_framework/lib/veins_server/grpc_dependency_manager/install"


# OMNeT++ tools only need to be on PATH for configure/make and runtime helpers.
# export PATH="$PATH:/opt/omnetpp/bin"
export OMNET_DIR="/opt/omnetpp"

# Keep Poetry environments outside bind-mounted project directories.
export POETRY_VIRTUALENVS_IN_PROJECT="${POETRY_VIRTUALENVS_IN_PROJECT:-false}"
export POETRY_VIRTUALENVS_PATH="${POETRY_VIRTUALENVS_PATH:-/opt/poetry-venvs-veins}"
export PATH=/usr/lib/ccache:$PATH
export CCACHE_DIR=/ccache
export CCACHE_BASEDIR=/workspace/co_sim_framework
export CC="ccache clang-14"
export CXX="ccache clang++-14"
