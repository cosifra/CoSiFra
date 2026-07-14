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

set -e
export PATH=/opt/omnetpp/bin:$PATH
export PATH=/usr/lib/ccache:$PATH
    

if [ -f /opt/docker-env-space.sh ]; then
    . /opt/docker-env-space.sh && \
    echo "Docker environment variables loaded from /opt/docker-env-space.sh."
else
    echo "Docker environment variables not found at /opt/docker-env-space.sh"
    
fi

# check protoc generated files ---------
cd /workspace/co_sim_framework/lib/space_veins/protocol_translator/omnet
if [ ! -f protoc_generated/coSim_pb2_grpc.py ] || \
    [ ! -f protoc_generated/coSim_pb2.py ] || \
    [ ! -f protoc_generated/veinsserver_pb2_grpc.py ] || \
    [ ! -f protoc_generated/veinsserver_pb2.py ]; then
    echo "Protoc generated files for coSim and veinsserver are not found, generating them... "
    mkdir -p protoc_generated
    # ln -sfn /workspace/co_sim_framework/protos/coSim.proto protoc_generated/coSim.proto
    # ln -sfn /workspace/co_sim_framework/lib/space_veins/lib/veins/src/veins_server/veinsserver.proto protoc_generated/veinsserver.proto

    poetry run python -m grpc_tools.protoc \
        -I /workspace/co_sim_framework/protos \
        --python_out="protoc_generated" \
        --pyi_out="protoc_generated" \
        --grpc_python_out="protoc_generated" \
        /workspace/co_sim_framework/protos/coSim.proto

    poetry run python -m grpc_tools.protoc \
        -I /workspace/co_sim_framework/lib/space_veins/lib/veins/src/veins_server \
        --python_out="protoc_generated" \
        --pyi_out="protoc_generated" \
        --grpc_python_out="protoc_generated" \
        /workspace/co_sim_framework/lib/space_veins/lib/veins/src/veins_server/veinsserver.proto

    echo "Protoc generation completed."
    poetry run python protoc_generated/fix_imports.py
else
    echo "Protoc generated files for coSim and veinsserver already exist, skipping generation."
fi

if [ -f /opt/omnetpp/setenv ]; then
    cd /opt/omnetpp 
    source setenv || true
    echo "OMNeT++ environment loaded from /opt/omnetpp/setenv."
else
    echo "OMNeT++ environment not found at /opt/omnetpp/setenv"
fi



VEINS_SRC="/workspace/co_sim_framework/lib/space_veins"

# if [ ! -f /workspace/co_sim_framework/lib/space_veins/out/clang-13-release/src/libspace_veins.so ]; then
#     echo "First build: compiling space_veins..."
#     cd /opt && \
#     if [ -f /opt/compile-project.sh ]; then
#         echo "Found compile-project.sh, executing it..."
#         chmod +x /opt/compile-project.sh && \
#         /opt/compile-project.sh
#         echo "compile-project.sh execution completed."
#     else
#         echo "compile-project.sh not found at /opt/compile-project.sh"
#     fi
# else
#     echo "Build artifacts found, skipping compilation."
# fi


cd /opt && \
    if [ -f /opt/compile-project.sh ]; then
        echo "Found compile-project.sh, executing it..."
        chmod +x /opt/compile-project.sh && \
        /opt/compile-project.sh
        echo "compile-project.sh execution completed."
    else
        echo "compile-project.sh not found at /opt/compile-project.sh this is an error, exiting."
        exit 1
    fi

# cd /opt && \
#     if [ -f /opt/compile-project.sh ]; then
#         echo "Found compile-project.sh, executing it..."
#         chmod +x /opt/compile-project.sh && \
#         /opt/compile-project.sh
#         echo "compile-project.sh execution completed."
#     else
#         echo "compile-project.sh not found at /opt/compile-project.sh"
#     fi
# echo "[veins-simu5g] First run: compiling veins-simu5g (OMNeT++ is in PATH)..."
# cd "$VEINS_SRC"
# python3 configure
# make -j$(nproc)
echo "[space_veins] Build complete."
# echo " grpc source: $GRPC_SRC"  
# echo " grpc install dir: $GRPC_INSTALL_DIR"

cd /workspace/co_sim_framework/lib/space_veins/protocol_translator/omnet

exec "$@"
