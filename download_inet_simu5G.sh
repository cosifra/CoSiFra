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

# Set the relative path where the repos will be cloned (relative to script location)
CLONE_DIR="./lib"

# INET and Simu5G repo URLs and tags
INET_REPO="https://github.com/inet-framework/inet.git"
INET_TAG="v4.5.4"
SIMU5G_REPO="https://github.com/Unipisa/Simu5G.git"
SIMU5G_TAG="v1.3.0"

# Create the clone directory if it doesn't exist: but it must exist already otheerwise the project won't compile
mkdir -p "$CLONE_DIR"

# Clone INET
if [ ! -d "$CLONE_DIR/inet" ]; then
    git clone "$INET_REPO" "$CLONE_DIR/inet"
    cd "$CLONE_DIR/inet" && git checkout "$INET_TAG"
    cd - >/dev/null
else
    echo "INET already exists at $CLONE_DIR/inet"
fi

# Clone Simu5G
if [ ! -d "$CLONE_DIR/Simu5G" ]; then
    git clone "$SIMU5G_REPO" "$CLONE_DIR/Simu5G"
    cd "$CLONE_DIR/Simu5G" && git checkout "$SIMU5G_TAG"
    cd - >/dev/null
else
    echo "Simu5G already exists at $CLONE_DIR/Simu5G"
fi

echo "Cloning and checkout complete."