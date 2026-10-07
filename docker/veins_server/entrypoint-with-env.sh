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

if [ -f /opt/docker-env-veins.sh ]; then
    . /opt/docker-env-veins.sh && \
    echo "Docker environment variables loaded from /opt/docker-env-veins.sh."
else
    echo "Docker environment variables not found at /opt/docker-env-veins.sh"
    
fi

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





VEINS_SRC="/workspace/co_sim_framework/lib/veins-simu5g"

# if [ ! -f /workspace/co_sim_framework/lib/veins-simu5g/out/clang-14-release/src/libveins_simu5g.so ]; then
#     echo "First build: compiling veins-simu5g..."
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
# echo "[veins-simu5g] First run: compiling veins-simu5g (OMNeT++ is in PATH)..."
# cd "$VEINS_SRC"
# python3 configure
# make -j$(nproc)
echo "[veins-simu5g] Build complete."

cd /workspace/co_sim_framework/federates/omnet

exec "$@"
