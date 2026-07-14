
#
# Copyright (C) 2026 Touhid Hossain Pritom <pritom.touhid@gmail.com>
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

.PHONY: all core first_time everything veins_simu5g clean_veins_simu5g cleanall_veins_simu5g inet clean_inet cleanall_inet simu5g clean_simu5g cleanall_simu5g veins_server clean_veins_server cleanall_veins_server veins_inet clean cleanall cleaneverything makefiles allmakefiles veinsSimu5gMakefiles inetMakefiles simu5gMakefiles veinsServerMakefiles veinsInetMakefiles grpc_deps checkmakefiles checkInetMakefiles checkSimu5GMakefiles checkVeinsServerMakefiles checkVeinsInetMakefiles doxy

INET_PROJ ?= $(abspath ../inet)
GRPC_DEP_MANAGER_DIR ?= $(abspath ../veins_server/grpc_dependency_manager)
GRPC_SRC ?= $(GRPC_DEP_MANAGER_DIR)/grpc
GRPC_INSTALL_DIR ?= $(GRPC_DEP_MANAGER_DIR)/install
GRPC_INSTALL_MARKER ?= $(GRPC_INSTALL_DIR)/include/grpc

# if out/config.py exists, we can also create command line scripts for running simulations
ADDL_TARGETS =
ifeq ($(wildcard out/config.py),)
else
	ADDL_TARGETS += bin/run
endif

# default target
all: core
	@echo 'Core  compiled successfully (veins_server, veins_inet, veins-simu5g)'

core: veins_server veins_inet veins_simu5g $(ADDL_TARGETS)
	@echo 'Core targets compiled successfully (veins_server, veins_inet, veins-simu5g)'

first_time: inet simu5g core
	@echo 'First-time setup completed (inet, Simu5G, veins_server, veins_inet, veins-simu5g)'

everything: first_time

veins_simu5g: veins_server veins_inet checkmakefiles checkVeinsServerMakefiles checkVeinsInetMakefiles
ifdef MODE
	@cd src && $(MAKE)
else
	@cd src && $(MAKE) MODE=release
	@cd src && $(MAKE) MODE=debug
endif

inet: checkInetMakefiles
ifdef MODE
	@cd ../inet && $(MAKE) MODE=$(MODE)
else
	@cd ../inet && $(MAKE) MODE=release
	@cd ../inet && $(MAKE) MODE=debug
endif

simu5g: inet checkSimu5GMakefiles
ifdef MODE
	@cd ../Simu5G && $(MAKE) MODE=$(MODE) INET_PROJ=$(INET_PROJ)
else
	@cd ../Simu5G && $(MAKE) MODE=release INET_PROJ=$(INET_PROJ)
	@cd ../Simu5G && $(MAKE) MODE=debug INET_PROJ=$(INET_PROJ)
endif

veins_server: grpc_deps checkVeinsServerMakefiles
ifdef MODE
	@cd ../veins_server && $(MAKE) MODE=$(MODE)
else
	@cd ../veins_server && $(MAKE) MODE=release
	@cd ../veins_server && $(MAKE) MODE=debug
endif

grpc_deps:
	@if [ -d "$(GRPC_INSTALL_MARKER)" ]; then \
		echo 'gRPC dependencies already available at $(GRPC_INSTALL_DIR)'; \
	else \
		echo 'gRPC dependencies not found. Building in $(GRPC_DEP_MANAGER_DIR)...'; \
		$(MAKE) -C "$(GRPC_DEP_MANAGER_DIR)" GRPC_SRC="$(GRPC_SRC)" GRPC_INSTALL_DIR="$(GRPC_INSTALL_DIR)"; \
	fi

veins_inet: veins_server checkVeinsInetMakefiles
ifdef MODE
	@cd ../veins_server/subprojects/veins_inet && $(MAKE) MODE=$(MODE)
else
	@cd ../veins_server/subprojects/veins_inet && $(MAKE) MODE=release
	@cd ../veins_server/subprojects/veins_inet && $(MAKE) MODE=debug
endif

# command line scripts
bin/run: src/scripts/run.in.py out/config.py
	@echo "Creating script \"$@\""
	@sed '/# v-- contents of out\/config.py go here/r out/config.py' "$<" > "$@"
	@chmod a+x "$@"

# legacy
makefiles: veinsServerMakefiles veinsInetMakefiles veinsSimu5gMakefiles

#
allmakefiles: inetMakefiles simu5gMakefiles veinsServerMakefiles veinsInetMakefiles veinsSimu5gMakefiles

veinsSimu5gMakefiles:
	@echo
	@echo '====================================================================='
	@echo 'Warning: make makefiles has been deprecated in favor of ./configure'
	@echo '====================================================================='
	@echo
	./configure
	@echo
	@echo '====================================================================='
	@echo 'Warning: make makefiles has been deprecated in favor of ./configure'
	@echo '====================================================================='
	@echo

inetMakefiles:
	@cd ../inet && opp_featuretool reset
	@cd ../inet && $(MAKE) src/inet/features.h
	@cd ../inet && $(MAKE) makefiles

simu5gMakefiles:
	@cd ../Simu5G && $(MAKE) makefiles INET_PROJ=$(INET_PROJ)

veinsServerMakefiles:
	@cd ../veins_server && ./configure

veinsInetMakefiles:
	@cd ../veins_server/subprojects/veins_inet && ./configure

clean_veins_simu5g: checkmakefiles
ifdef MODE
	@cd src && $(MAKE) clean
else
	@cd src && $(MAKE) MODE=release clean
	@cd src && $(MAKE) MODE=debug clean
endif

cleanall_veins_simu5g: checkmakefiles
	@cd src && $(MAKE) MODE=release clean
	@cd src && $(MAKE) MODE=debug clean
	rm -f src/Makefile
	rm -f out/config.py
	rm -f bin/run

clean_inet: checkInetMakefiles
	@cd ../inet && $(MAKE) clean

cleanall_inet: checkInetMakefiles
	@cd ../inet && $(MAKE) cleanall

clean_simu5g: checkSimu5GMakefiles
	@cd ../Simu5G && $(MAKE) clean INET_PROJ=$(INET_PROJ)

cleanall_simu5g: checkSimu5GMakefiles
	@cd ../Simu5G && $(MAKE) cleanall INET_PROJ=$(INET_PROJ)

clean_veins_server: checkVeinsServerMakefiles
	@cd ../veins_server && $(MAKE) clean

cleanall_veins_server: checkVeinsServerMakefiles
	@cd ../veins_server && $(MAKE) cleanall

clean: checkmakefiles checkInetMakefiles checkSimu5GMakefiles checkVeinsServerMakefiles checkVeinsInetMakefiles
	@cd src && $(MAKE) clean
	@cd ../inet && $(MAKE) clean
	@cd ../Simu5G && $(MAKE) clean
	@cd ../veins_server && $(MAKE) clean
	@cd ../veins_server/subprojects/veins_inet && $(MAKE) clean

cleanall: checkmakefiles checkVeinsServerMakefiles checkVeinsInetMakefiles
	@cd src && $(MAKE) MODE=release clean
	@cd src && $(MAKE) MODE=debug clean
	rm -f src/Makefile
	rm -f out/config.py
	rm -f bin/run
	@cd ../veins_server && $(MAKE) cleanall
	@cd ../veins_server/subprojects/veins_inet && $(MAKE) cleanall

cleaneverything: checkmakefiles checkInetMakefiles checkSimu5GMakefiles checkVeinsServerMakefiles checkVeinsInetMakefiles
	@cd src && $(MAKE) MODE=release clean
	@cd src && $(MAKE) MODE=debug clean
	rm -f src/Makefile
	rm -f out/config.py
	rm -f bin/run
	@cd ../inet && $(MAKE) cleanall
	@cd ../Simu5G && $(MAKE) cleanall INET_PROJ=$(INET_PROJ)
	@cd ../veins_server && $(MAKE) cleanall
	@cd ../veins_server/subprojects/veins_inet && $(MAKE) cleanall

src/Makefile:
	@echo
	@echo '====================================================================='
	@echo '$@ does not exist.'
	@echo 'Please run "./configure" or use the OMNeT++ IDE to generate it.'
	@echo '====================================================================='
	@echo
	@exit 1

checkmakefiles:
	@if [ ! -f src/Makefile ]; then \
	echo; \
	echo '======================================================================='; \
	echo 'src/Makefile does not exist. Please use "make makefiles" to generate it!'; \
	echo '======================================================================='; \
	echo; \
	exit 1; \
	fi

checkInetMakefiles:
	@cd ../inet && $(MAKE) checkmakefiles

checkSimu5GMakefiles:
	@cd ../Simu5G && $(MAKE) checkmakefiles

checkVeinsServerMakefiles:
	@if [ ! -f ../veins_server/src/Makefile ]; then \
	echo; \
	echo '======================================================================='; \
	echo '../veins_server/src/Makefile does not exist. Please use "make veinsServerMakefiles" to generate it!'; \
	echo '======================================================================='; \
	echo; \
	exit 1; \
	fi

checkVeinsInetMakefiles:
	@if [ ! -f ../veins_server/subprojects/veins_inet/src/Makefile ]; then \
	echo; \
	echo '======================================================================='; \
	echo '../veins_server/subprojects/veins_inet/src/Makefile does not exist.'; \
	echo 'Please use "make veinsInetMakefiles" to generate it!'; \
	echo '======================================================================='; \
	echo; \
	exit 1; \
	fi

out/config.py:
	@echo
	@echo '====================================================================='
	@echo '$@ does not exist.'
	@echo 'Please run "./configure" to generate it.'
	@echo '====================================================================='
	@echo
	@exit 1

# autogenerated documentation
doxy:
	doxygen doxy.cfg

doxyshow: doxy
	xdg-open doc/doxy/index.html

