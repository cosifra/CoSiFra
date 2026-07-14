#
# Copyright (C) 2026 Paul Hempel <paul.hempel@mailbox.org>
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

# ---------------------------
# 1) Load OMNeT++ configuration if needed (e.g., for consistent compiler flags).
include $(shell opp_configfilepath)
# Minimal Makefile for gRPC
# ---------------------------

# 1) Set the variable GRPC_SRC to point to an existing or new path
#    where gRPC source should be located. Example usage:
#
#    make GRPC_SRC=/path/to/grpc all
#
ifndef GRPC_SRC
$(error Please set 'GRPC_SRC' to a path where the gRPC source tree is or should be downloaded.)
endif

# 2) Where to install gRPC (libs, headers, etc.).
export INSTALL_DIR := $(abspath install)

# 3) By default, build the "grpc" target.
.PHONY: all clean grpc
all: grpc

# 4) This ensures commands in a single recipe run in one shell session.
.ONESHELL:

# 5) Our final "installed" marker is the include folder.
GRPC_TARGET := $(INSTALL_DIR)/include/grpc

# 6) Where we'll do the gRPC build (CMake build directory).
GRPC_BUILD := build/grpc

#
# --- Download gRPC sources if needed ---
#
.PHONY: grpc-src
grpc-src: $(GRPC_SRC)

$(GRPC_SRC):
	@echo "Cloning gRPC into '$(GRPC_SRC)'..."
	git clone --branch v1.71.0 --recurse-submodules --depth 1 --shallow-submodules \
		https://github.com/grpc/grpc "$(GRPC_SRC)"

#
# --- Build & Install gRPC ---
#
grpc: $(GRPC_TARGET)

$(GRPC_TARGET): $(GRPC_SRC)
	@echo "Building and installing gRPC..."
	cmake -B "$(GRPC_BUILD)" -S "$(GRPC_SRC)" \
		-D ABSL_PROPAGATE_CXX_STD=1 \
		-D BUILD_SHARED_LIBS=1 \
		-D BUILD_TESTING=0 \
		-D CARES_BUILD_TOOLS=0 \
		-D CARES_SHARED=1 \
		-D CARES_STATIC=0 \
		-D CMAKE_BUILD_TYPE=Release \
		-D CMAKE_C_COMPILER="$(CC)" \
		-D CMAKE_C_FLAGS="$(CFLAGS)" \
		-D CMAKE_CXX_COMPILER="$(CXX)" \
		-D CMAKE_CXX_FLAGS="$(CFLAGS)" \
		-D CMAKE_CXX_STANDARD=17 \
		-D CMAKE_INSTALL_PREFIX="$(INSTALL_DIR)" \
		-D CMAKE_INSTALL_RPATH="$(abspath $(INSTALL_DIR)/lib)" \
		-D RE2_BUILD_TESTING=0 \
		-D gRPC_BUILD_GRPC_CSHARP_PLUGIN=0 \
		-D gRPC_BUILD_GRPC_NODE_PLUGIN=0 \
		-D gRPC_BUILD_GRPC_OBJECTIVE_C_PLUGIN=0 \
		-D gRPC_BUILD_GRPC_PHP_PLUGIN=0 \
		-D gRPC_BUILD_GRPC_PYTHON_PLUGIN=0 \
		-D gRPC_BUILD_GRPC_RUBY_PLUGIN=0 \
		-D protobuf_BUILD_SHARED_LIBS=1

	$(MAKE) -C "$(GRPC_BUILD)"
	$(MAKE) -C "$(GRPC_BUILD)" install

#
# --- Cleanup ---
#
clean:
	rm -rf "$(GRPC_BUILD)" "$(INSTALL_DIR)"
