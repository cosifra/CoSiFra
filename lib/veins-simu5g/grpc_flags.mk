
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


# where gRPC is installed
# GRPC_INSTALL_DIR ?= /home/topr868f/project/co_sim_framework/lib/veins_server/grpc_dependency_manager/install

ifeq ($(origin GRPC_INSTALL_DIR), undefined)
  $(warning GRPC_INSTALL_DIR is not set; please export your gRPC install dir like export GRPC_INSTALL_DIR=/path/to/where/grpc/will/be/install) 
  $(error Aborting because GRPC_INSTALL_DIR is required and no default hard-coded path is allowed)
else
  GRPC_INSTALL_DIR := $(GRPC_INSTALL_DIR)
endif

# INCLUDE_PATH += -I$(GRPC_INSTALL_DIR)/include \
#                 -I/home/topr868f/project/co_sim_framework/lib/veins_server/src/veins_server   # where *.pb.h live
INCLUDE_PATH += -I$(GRPC_INSTALL_DIR)/include \
                -I$(CO_SIM_FRAMEWORK_DIR)/lib/veins_server/src/veins_server   # where *.pb.h live

LIBS += -L$(GRPC_INSTALL_DIR)/lib \
        -Wl,-rpath,$(abspath $(GRPC_INSTALL_DIR)/lib) \
        -lgrpc++ 
#         -lprotobuf -lz -lpthread -ldl