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
# GRPC_PREFIX ?= /home/topr868f/project/co_sim_framework/lib/veins_server/grpc_dependency_manager/install
# setting grpc installed dir------

ifeq ($(origin GRPC_INSTALL_DIR), undefined)
  $(warning GRPC_INSTALLED_DIR is not set; please export your gRPC install dir like export GRPC_INSTALLED_DIR=/path/to/grpc/install) 
  $(error Aborting because GRPC_INSTALLED_DIR is required and no default hard-coded path is allowed)
else
  GRPC_PREFIX := $(GRPC_INSTALL_DIR)
endif


# headers (compile-time)
INCLUDE_PATH += -I$(GRPC_PREFIX)/include

# libs (link-time) – harmless if a target doesn’t actually reference gRPC symbols
LIBS += -L$(GRPC_PREFIX)/lib \
        -Wl,-rpath,$(abspath $(GRPC_PREFIX)/lib) \
        -lgrpc++ 
# 		-lgrpc -lprotobuf -lz -lpthread -ldl