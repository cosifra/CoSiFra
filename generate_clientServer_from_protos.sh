#!/usr/bin/env bash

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

# Ensure directories exist before running protoc
mkdir -p ./cosim_middleware/protoc_generated
mkdir -p ./federates/omnet/protoc_generated
mkdir -p ./federates/sumo/protoc_generated
mkdir -p ./federates/airmobisim/protoc_generated

# for middleware
poetry run python -m grpc_tools.protoc -I./protos \
    --python_out=./cosim_middleware/protoc_generated \
    --pyi_out=./cosim_middleware/protoc_generated \
    --grpc_python_out=./cosim_middleware/protoc_generated \
    ./protos/coSim.proto


# # for poliba
# poetry run python -m grpc_tools.protoc -I./protos \
#     --python_out=./polibaSumoServer/protoc_generated \
#     --pyi_out=./polibaSumoServer/protoc_generated \
#     --grpc_python_out=./polibaSumoServer/protoc_generated \
#     ./protos/coSim.proto

# for omnet
poetry run python -m grpc_tools.protoc -I./protos \
    --python_out=./federates/omnet/protoc_generated \
    --pyi_out=./federates/omnet/protoc_generated \
    --grpc_python_out=./federates/omnet/protoc_generated \
    ./protos/coSim.proto

# for veinsserver protofile
poetry run python -m grpc_tools.protoc -I./lib/veins_server/src/veins_server \
    --python_out=./federates/omnet/protoc_generated \
    --pyi_out=./federates/omnet/protoc_generated \
    --grpc_python_out=./federates/omnet/protoc_generated \
    ./lib/veins_server/src/veins_server/veinsserver.proto

# for sumo
poetry run python -m grpc_tools.protoc -I./protos \
    --python_out=./federates/sumo/protoc_generated \
    --pyi_out=./federates/sumo/protoc_generated \
    --grpc_python_out=./federates/sumo/protoc_generated \
    ./protos/coSim.proto






# for airmobisim
poetry run python -m grpc_tools.protoc -I./protos \
    --python_out=./federates/airmobisim/protoc_generated \
    --pyi_out=./federates/airmobisim/protoc_generated \
    --grpc_python_out=./federates/airmobisim/protoc_generated \
    ./protos/coSim.proto

# for airmobisim protofile
poetry run python -m grpc_tools.protoc -I./lib/AirMobiSim/proto \
    --python_out=./federates/airmobisim/protoc_generated \
    --pyi_out=./federates/airmobisim/protoc_generated \
    --grpc_python_out=./federates/airmobisim/protoc_generated \
    ./lib/AirMobiSim/proto/airmobisim.proto

# for application sim
poetry run python -m grpc_tools.protoc -I./protos \
    --python_out=./lib/application_sim/src/rpc/pb \
    --pyi_out=./lib/application_sim/src/rpc/pb \
    --grpc_python_out=./lib/application_sim/src/rpc/pb \
    ./protos/coSim.proto

# for replace import statements
poetry run python fix_imports.py


