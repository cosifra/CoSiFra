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

echo "Compiling veins-simu5g project........"
echo "nameserver 8.8.8.8" > /etc/resolv.conf

if [ -f /opt/omnetpp/setenv ]; then
    cd /opt/omnetpp
    source setenv || true
    echo "OMNeT++ environment loaded from /opt/omnetpp/setenv."
else
    echo "OMNeT++ environment not found at /opt/omnetpp/setenv"
fi



if [ -f /workspace/co_sim_framework/lib/inet/setenv ]; then
    echo "Now inside inet"
    cd /workspace/co_sim_framework/lib/inet 
    source setenv || true
    echo "co_sim_framework inet environment loaded from /workspace/co_sim_framework/lib/inet/setenv."
else
    echo "co_sim_framework inet environment not found at /workspace/co_sim_framework/lib/inet/setenv"
fi

if [ -f /workspace/co_sim_framework/lib/Simu5G/setenv ]; then
    echo "Now inside simu5g"
    cd /workspace/co_sim_framework/lib/Simu5G
    source setenv -f || true
    echo "co_sim_framework Simu5G environment loaded from /workspace/co_sim_framework/lib/Simu5G/setenv."
else
    echo "co_sim_framework Simu5G environment not found at /workspace/co_sim_framework/lib/Simu5G/setenv"
fi


if [ -f $GRPC_INSTALL_DIR/include/grpc/grpc.h ]; then
    echo "gRPC headers found at $GRPC_INSTALL_DIR/include/grpc/grpc.h"
else
    echo "gRPC headers not found at $GRPC_INSTALL_DIR/include/grpc/grpc.h. Now compiling gRPC dependencies..."
    cd $GRPC_DEP_MANAGER_DIR && \
    make -j$(nproc)
    echo "gRPC dependencies compilation completed."
    echo "sleep for 10 sec"
    sleep 10
    echo "sleeping done after gRPC compilation"
fi





VEINS_SRC="/workspace/co_sim_framework/lib/veins-simu5g"
LIB_DIR="/workspace/co_sim_framework/lib"

# echo "[veins-simu5g] First run: compiling veins-simu5g (OMNeT++ is in PATH)..."

echo "compile inet..............."
if [ ! -f "$LIB_DIR/inet/src/Makefile" ]; then
    echo "Makefile not found in $LIB_DIR/inet/src. Running 'make makefiles' first..."
    cd "$VEINS_SRC" && make inetMakefiles
    echo "Makefiles for inet generated. Now compiling inet..."
    make inet -j$(nproc)
    echo "Finished compiling inet"
else
    echo "Makefile already exists in $LIB_DIR/inet/src. Skipping 'make inetMakefiles'. Now checking for inet libraries..."

    if [ ! -f "$LIB_DIR/inet/src/libINET.so" ]; then
        echo "inet library not found at $LIB_DIR/inet/src/libINET.so. Either it should be present or something wrong happened in the previous step======== ERROR! ERROR! ========="
        exit 1

    else
        echo "inet library is found at $LIB_DIR/inet/src/libINET.so. As expected."
        
        echo "Finished compiling inet"
    fi


fi

echo "compile simu5g..............."
if [ ! -f "$LIB_DIR/Simu5G/src/Makefile" ]; then
    echo "Makefile not found in $LIB_DIR/Simu5G/src. Running 'make simu5gMakefiles' first..."
    cd "$VEINS_SRC" && make simu5gMakefiles
    echo "Makefiles for simu5g generated. Now compiling simu5g..."
    make simu5g -j$(nproc)
    echo "Finished compiling simu5g"
else
    echo "Makefile already exists in $LIB_DIR/Simu5G/src. Skipping 'make simu5gMakefiles'. Now checking for simu5g libraries..."
    if [ ! -f "$LIB_DIR/Simu5G/src/libsimu5g.so" ]; then
        echo "Simu5G library not found at $LIB_DIR/Simu5G/src/libsimu5g.so. Either it should be present or something wrong happened in the previous step======== ERROR! ERROR! ========="
        exit 1

    else
        echo "Simu5G library is found at $LIB_DIR/Simu5G/src/libsimu5g.so. As expected."
        
        echo "Finished compiling simu5g"
    fi
fi

echo "compile core ..............."

echo "Checking veinsVerserver Makfiles"

if [ ! -f "$LIB_DIR/veins_server/src/Makefile" ]; then
    echo "Makefile not found in $LIB_DIR/veins_server/src. Running 'make veinsServerMakefiles' first..."
    cd "$VEINS_SRC" && make veinsServerMakefiles
    echo "Makefiles for veins_server is generated."
    
else
    echo "Makefile already exists in $LIB_DIR/veins_server/src. Skipping 'make veinsServerMakefiles'. Now checking for veins_inet Makefiles..."
    
fi

if [ ! -f "$LIB_DIR/veins_server/subprojects/veins_inet/src/Makefile" ]; then
    echo "Makefile not found in $LIB_DIR/veins_server/subprojects/veins_inet/src. Running 'make veinsInetMakefiles' first..."
    cd "$VEINS_SRC" && make veinsInetMakefiles
    echo "Makefiles for veins_inet is generated."
    
else
    echo "Makefile already exists in $LIB_DIR/veins_server/subprojects/veins_inet/src. Skipping 'make veinsInetMakefiles'. Now checking for veins-simu5g Makefiles..."
    
fi

echo "Checking veins-simu5g Makefiles"
if [ ! -f "$VEINS_SRC/src/Makefile" ]; then
    echo "Makefile not found in $VEINS_SRC/src. Running 'make veinsSimu5gMakefiles' first..."
    cd "$VEINS_SRC" && make veinsSimu5gMakefiles
    echo "Makefiles for veins-simu5g is generated."
    
else
    echo "Makefile already exists in $VEINS_SRC/src. Skipping 'make veinsSimu5gMakefiles'."
    
fi

echo "Now compiling core..."

cd "$VEINS_SRC" && make all -j$(nproc)


# cd "$VEINS_SRC"
# make allmakefiles
# make cleaneverything
# make allmakefiles
# make inet -j$(nproc)
# echo "Finished compiling inet"
# make simu5g -j$(nproc)
# echo "Finished compiling simu5g"
# make core -j$(nproc)
# echo "Finished compiling core"
# # make everything -j$(nproc)
echo "===== veins-simu5g compiled successfully only if the above line contains this message : *** Core  compiled successfully (veins_server, veins_inet, veins-simu5g) *** ====="



# cd /workspace/co_sim_framework/lib/veins-simu5g && \
#     make allmakefiles && \
#     make -j$(nproc) 