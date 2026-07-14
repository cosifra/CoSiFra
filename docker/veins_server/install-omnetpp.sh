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
#   - OPP_VERSION: the version of OMNeT++ to install (e.g. 6.0.1)

# abort if one of the environment variables is not set
if [ -z "$OPP_VERSION" ]; then
    echo "OPP_VERSION is not set"
    exit 1
fi

set -e

# install dependencies (needed before java will install)
apt-get update && export DEBIAN_FRONTEND=noninteractive && apt-get -y install --no-install-recommends \
    ca-certificates \
    ca-certificates-java \
    ;

# install dependencies
# clang-14 used for consistency with the SUMO container.
  # ccache \
    # clang-14 \
apt-get update && export DEBIAN_FRONTEND=noninteractive && apt-get -y install --no-install-recommends \
    bison \
    build-essential \
    curl \
    doxygen \
    flex \
    g++ \
    gcc \
    gdb \
    git \
    graphviz \
    libopenscenegraph-dev \
    libqt5opengl5-dev \
    libswt-gtk-4-java \
    libswt-webkit-gtk-4-jni \
    libxml2-dev \
    lld \
    make \
    openjdk-17-jre \
    perl \
    qtbase5-dev \
    libqt5svg5 \
    tcl-dev \
    tk-dev \
    wget \
    xdg-utils \
    zlib1g-dev \
    ;
 
# ensure xdg-utils is happy with the system
mkdir -p /usr/share/desktop-directories/

# Install Python packages needed by OMNeT++ Python bindings and analysis scripts.
# These are installed via pip (not apt) because the base image is 'FROM python:3.12.2',
# whose Python lives at /usr/local/bin/python3 — completely separate from the system
# python3 that apt's 'python3-*' packages target (/usr/bin/python3).  Installing via
# apt would silently put the packages into the wrong interpreter and they would never
# be importable by the code running in this container.
python3 -m pip install --no-cache-dir \
    posix_ipc \
    matplotlib \
    numpy \
    pandas \
    scipy \
    seaborn

# get architecture (x86_64 or aarch64)
ARCH=$(uname -m)

# download and unpack OMNeT++ if not already done
cd /opt
if [ ! -d omnetpp-${OPP_VERSION} ]; then
    mkdir -p omnetpp-${OPP_VERSION}
    cd omnetpp-${OPP_VERSION}
    curl --location https://github.com/omnetpp/omnetpp/releases/download/omnetpp-${OPP_VERSION}/omnetpp-${OPP_VERSION}-linux-${ARCH}.tgz | tar -xzv --strip-components=1
fi

cd /opt
ln -sf omnetpp-${OPP_VERSION} omnetpp

# enable ccache
# export PATH=/usr/lib/ccache:$PATH

# ensure /opt/omnetpp/configure.user has WITH_OSG=yes changed to WITH_OSG=no (OMNeT++ Qtenv in Docker has problems creating OpenGL contexts, so better we don't even offer the option)
# Note: On MacOS, LIBGL_ALWAYS_INDIRECT=1 in Docker env and `defaults write org.xquartz.X11 enable_iglx -bool YES` on host are needed to run OpenGL apps like glxgears in Docker, but this is not enough for OMNeT++ Qtenv
sed -i 's/WITH_OSG=yes/WITH_OSG=no/g' /opt/omnetpp/configure.user

# build OMNeT++
cd /opt/omnetpp
export PATH=$PATH:/opt/omnetpp/bin
source setenv
# Respect CC/CXX from calling environment (e.g. Docker ENV); fall back to clang-14.
CC=${CC:-clang-14} CXX=${CXX:-clang++-14} ./configure
make -j$(nproc) MODE=debug
make -j$(nproc) MODE=release

# make directory world-writable (as the IDE writes to its install location)
chmod -R a+wX /opt/omnetpp/
