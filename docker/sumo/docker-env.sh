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

# SUMO runtime paths.
export SUMO_HOME="${SUMO_HOME:-/opt/sumo}"
export SUMOHOME="${SUMOHOME:-/opt/sumo}"
export PYTHONPATH="$SUMO_HOME/tools:$PYTHONPATH"
export PATH="$PATH:/opt/sumo/bin:/opt/vnc/"

# Keep Poetry environments outside bind-mounted project directories.
export POETRY_VIRTUALENVS_IN_PROJECT="${POETRY_VIRTUALENVS_IN_PROJECT:-false}"
export POETRY_VIRTUALENVS_PATH="${POETRY_VIRTUALENVS_PATH:-/opt/poetry-venvs-sumo}"
