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

echo "Compiling space_veins project........"


echo "nameserver 8.8.8.8" > /etc/resolv.conf


# if [ -f /workspace/co_sim_framework/lib/space_veins/lib/inet/setenv ]; then
#     echo "Now inside inet"
#     cd /workspace/co_sim_framework/lib/space_veins/lib/inet 
#     source setenv || true
#     echo "co_sim_framework inet environment loaded from /workspace/co_sim_framework/lib/space_veins/lib/inet/setenv."
# else
#     echo "co_sim_framework inet environment not found at /workspace/co_sim_framework/lib/space_veins/lib/inet/setenv"
# fi

# export GRPC_SRC = /workspace/co_sim_framework/lib/space_veins/lib/veins/grpc_dependency_manager/grpc
# export GRPC_INSTALL_DIR = /workspace/co_sim_framework/lib/space_veins/lib/veins/grpc_dependency_manager/install
# export GRPC_DEP_MANAGER_DIR = /workspace/co_sim_framework/lib/space_veins/lib/veins/grpc_dependency_manager

if [ -f $GRPC_INSTALL_DIR/include/grpc/grpc.h ]; then
    echo "gRPC headers found at $GRPC_INSTALL_DIR/include/grpc/grpc.h"
else
    echo "gRPC headers not found at $GRPC_INSTALL_DIR/include/grpc/grpc.h. Now compiling gRPC dependencies..."
    cd $GRPC_DEP_MANAGER_DIR && \
    make -j$(nproc)
    echo "gRPC dependencies compilation completed."
fi





VEINS_SRC="/workspace/co_sim_framework/lib/space_veins"

echo "[space_veins] First run: compiling space_veins (OMNeT++ is in PATH)..."
if [ ! -f "$VEINS_SRC/src/Makefile" ]; then
    echo "Makefile not found in $VEINS_SRC/src. Running 'make makefiles' first..."
    cd "$VEINS_SRC" && make makefiles
else
    echo "Makefile already exists in $VEINS_SRC/src. Skipping 'make makefiles'."
fi
cd "$VEINS_SRC"
# make makefiles
# make cleanall
# make makefiles
make all -j$(nproc)
echo "===== space_veins compiled successfully only if the above line contains this message : ***space_Veins compiled successfully*** ====="



