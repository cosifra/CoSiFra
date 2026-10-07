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

# C++17 (hard override; removes any earlier -std)
CXXSTD ?= gnu++17
CXXFLAGS := $(filter-out -std=%,$(CXXFLAGS))
override CXXFLAGS += -std=$(CXXSTD)

# grpc_flags.mk  --- adjust GRPC_PREFIX to where grpcpp/grpcpp.h actually is
# GRPC_PREFIX ?=/workspace/space_veins/lib/veins/grpc_dependency_manager/install
GRPC_INSTALL_DIR ?=/workspace/co_sim_framework/lib/space_veins/lib/veins/grpc_dependency_manager/install

# headers (compile-time)
INCLUDE_PATH += -I$(GRPC_INSTALL_DIR)/include

# libs (link-time) – harmless if a target doesn’t actually reference gRPC symbols
LIBS += -L$(GRPC_INSTALL_DIR)/lib \
        -Wl,-rpath,$(abspath $(GRPC_INSTALL_DIR)/lib) \
        -lgrpc++ 
# 		-lgrpc -lprotobuf -lz -lpthread -ldl