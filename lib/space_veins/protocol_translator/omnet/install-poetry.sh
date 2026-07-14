#!/bin/bash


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

# # abort if one of the environment variables is not set
# if [ -z "$POETRY_VERSION" ]; then
#     echo "POETRY_VERSION is not set"
#     exit 1
# fi

# set -e

# # set POETRY_HOME so poetry installs to a known location
# export POETRY_HOME="/home/containerHome/.local"

# create poetry install directory
mkdir -p /home/containerHome/.local/bin



# install poetry
curl -sSL https://install.python-poetry.org | python3 - --version 2.1.3 #$POETRY_VERSION