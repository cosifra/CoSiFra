# SPDX-FileCopyrightText: 2021 Mario Franke <research@m-franke.net>
#
# SPDX-License-Identifier: GPL-2.0-or-later

.PHONY: all space_veins clean_space_veins cleanall_space_veins inet clean_inet cleanall_inet veins_inet clean cleanall makefiles spaceVeinsMakefiles inetMakefiles veinsInetMakefiles checkmakefiles checkInetMakefiles checkVeinsInetMakefiles veins veinsMakefiles checkVeinsMakefiles cleanVncDotfiles grpc_deps


GRPC_DEP_MANAGER_DIR ?= $(abspath ./lib/veins/grpc_dependency_manager)
GRPC_SRC ?= $(GRPC_DEP_MANAGER_DIR)/grpc
GRPC_INSTALL_DIR ?= $(GRPC_DEP_MANAGER_DIR)/install
GRPC_INSTALL_MARKER ?= $(GRPC_INSTALL_DIR)/include/grpc

# if lib/veins/out/config.py exists, we can also create command line scripts for running Veins simulations
VEINS_ADDL_TARGETS =
ifeq ($(wildcard lib/veins/out/config.py),)
else
    VEINS_ADDL_TARGETS += lib/veins/bin/veins_run
endif

# if out/config.py exists, we can also create command line scripts for running space_Veins simulations
SPACE_VEINS_ADDL_TARGETS=
ifeq ($(wildcard out/config.py),)
else
    SPACE_VEINS_ADDL_TARGETS += bin/space_veins_run
endif

all: grpc_deps space_veins $(SPACE_VEINS_ADDL_TARGETS)
	@echo 'space_Veins compiled successfully'

space_veins: checkmakefiles lib/veins/subprojects/veins_inet/libveins_inet_dbg.so lib/veins/subprojects/veins_inet/libveins_inet.so
	cd src && $(MAKE) MODE=release
	cd src && $(MAKE) MODE=debug

# space_Veins command line scripts
bin/space_veins_run: src/scripts/space_veins_run.in.py
	@echo "Creating script \"$@\""
	@mkdir -p bin
	@sed '/# v-- contents of out\/config.py go here/r out/config.py' "$<" > "$@"
	@chmod a+x "$@"

# Veins_INET
lib/veins/subprojects/veins_inet/libveins_inet_dbg.so: checkVeinsInetMakefiles lib/veins/src/libveins_dbg.so lib/inet/src/libINET_dbg.so
	cd lib/veins/subprojects/veins_inet/src && $(MAKE) MODE=debug

lib/veins/subprojects/veins_inet/libveins_inet.so: checkVeinsInetMakefiles lib/veins/src/libveins.so lib/inet/src/libINET.so
	cd lib/veins/subprojects/veins_inet/src && $(MAKE) MODE=release

veins_inet: lib/veins/subprojects/veins_inet/libveins_inet_dbg.so lib/veins/subprojects/veins_inet/libveins_inet.so

# Veins
lib/veins/src/libveins_dbg.so: checkVeinsMakefiles $(VEINS_ADDL_TARGETS)
	cd lib/veins/src && $(MAKE) MODE=debug

lib/veins/src/libveins.so: checkVeinsMakefiles $(VEINS_ADDL_TARGETS)
	cd lib/veins/src && $(MAKE) MODE=release

lib/veins/bin/veins_run:
	cd lib/veins && $(MAKE) bin/veins_run

veins: grpc_deps lib/veins/src/libveins_dbg.so lib/veins/src/libveins.so 

# grpc dependency
grpc_deps: $(GRPC_INSTALL_MARKER)/grpc.h
	@echo 'gRPC dependencies already available at $(GRPC_INSTALL_DIR)'
$(GRPC_INSTALL_MARKER)/grpc.h:
	@echo 'gRPC dependencies not found. Building in $(GRPC_DEP_MANAGER_DIR)...'
	$(MAKE) -j$(nproc) -C "$(GRPC_DEP_MANAGER_DIR)" GRPC_SRC="$(GRPC_SRC)" GRPC_INSTALL_DIR="$(GRPC_INSTALL_DIR)"
# INET
# 	@if [ -f "$(GRPC_INSTALL_MARKER)/grpc.h" ]; then \
# 		echo 'gRPC dependencies already available at $(GRPC_INSTALL_DIR)'; \
# 	else \
# 		echo 'gRPC dependencies not found. Building in $(GRPC_DEP_MANAGER_DIR)...'; \
# 		$(MAKE) -j$(nproc) -C "$(GRPC_DEP_MANAGER_DIR)" GRPC_SRC="$(GRPC_SRC)" GRPC_INSTALL_DIR="$(GRPC_INSTALL_DIR)"; \
# 	fi
	
lib/inet/src/libINET_dbg.so: checkInetMakefiles
	cd lib/inet/src && $(MAKE) MODE=debug

lib/inet/src/libINET.so: checkInetMakefiles
	cd lib/inet/src && $(MAKE) MODE=release

inet: lib/inet/src/libINET_dbg.so lib/inet/src/libINET.so

# Clean
clean_space_veins: checkmakefiles
	cd src && $(MAKE) clean

cleanall_space_veins: checkmakefiles
	cd src && $(MAKE) MODE=release clean
	cd src && $(MAKE) MODE=debug clean
	rm -f src/Makefile
	rm -rf out/config.py
	rm -rf build/

clean_inet: checkInetMakefiles
	cd lib/inet && $(MAKE) clean

cleanall_inet: checkInetMakefiles
	cd lib/inet && $(MAKE) cleanall

clean: checkmakefiles checkInetMakefiles checkVeinsInetMakefiles
	cd src && $(MAKE) clean
	cd lib/inet && $(MAKE) clean
	cd lib/veins/subprojects/veins_inet/src && $(MAKE) clean

cleanall: checkmakefiles checkInetMakefiles checkVeinsInetMakefiles
	rm -rf out/config.py
	rm -rf bin
	cd src && $(MAKE) MODE=release clean
	cd src && $(MAKE) MODE=debug clean
	rm -f src/Makefile
	cd lib/inet && $(MAKE) cleanall
	rm -rf lib/inet/out
	cd lib/veins && $(MAKE) cleanall
	cd lib/veins/subprojects/veins_inet && $(MAKE) cleanall

# Create Makefiles
makefiles: inetMakefiles veinsMakefiles veinsInetMakefiles spaceVeinsMakefiles

spaceVeinsMakefiles:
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
	cd lib/inet && opp_featuretool reset
	cd lib/inet && $(MAKE) src/inet/features.h
	cd lib/inet && $(MAKE) makefiles

veinsMakefiles:
	cd lib/veins && ./configure

veinsInetMakefiles:
	cd lib/veins/subprojects/veins_inet && ./configure

# Check if Makefiles exists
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
	cd lib/inet && $(MAKE) checkmakefiles

checkVeinsMakefiles:
	@if [ ! -f lib/veins/src/Makefile ]; then \
	echo; \
	echo '======================================================================='; \
	echo 'lib/veins/src/Makefile does not exist. Please use "make veinsMakefiles" to generate it!'; \
	echo '======================================================================='; \
	echo; \
	exit 1; \
	fi

checkVeinsInetMakefiles:
	@if [ ! -f lib/veins/subprojects/veins_inet/src/Makefile ]; then \
	echo; \
	echo '======================================================================='; \
	echo 'lib/veins/subprojects/veins_inet/src/Makefile does not exist.';\
	echo 'Please use "make veinsInetMakefiles" to generate it!'; \
	echo '======================================================================='; \
	echo; \
	exit 1; \
	fi

cleanVncDotfiles:
	rm -rf \
	.config \
	.zcompdump \
	.eclipse \
	.local \
	.cache \
	.swt \
	.opp_ide_error.log \
	.fluxbox \
	.Xauthority \
	.vnc \
	.xsession-errors \
	.bash_history \
	.vnc-passwd \