#!/usr/bin/env python3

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

import argparse
import os
import sys
import logging 
import src.logWrapper as logWrapper
import json
# from src.kernel import Kernel
import pathlib
from pathlib import Path
from src.simulation import Simulation
# from lib.application_sim.src.rpc.application_protocol_translator import serve
from src.rpc.server import serve

# kernel: Kernel
def main():
    # global kernel

    parser = argparse.ArgumentParser(description="Run application simulation for co-simulation framework.")
    parser.add_argument('--config', action='store', type=str, default="example/simpleCoSimulation/sim_config.json", help="Path to the simulation configuration JSON file.")
    parser.add_argument('--cosimserver', action='store_true', help="Run the co-simulation framework as a server.")
    parser.add_argument('--r', type=int, default=0, help='Specifies the runnumber that is used as the seed')

    args = parser.parse_args()

    # for logging
    log_level = "DEBUG"
    logWrapper.set_console_logging(False)
    # log_dir = os.path.join(os.getcwd(), "app_log")
    # os.makedirs(log_dir, exist_ok=True)
    # log_file = os.path.join(log_dir, "logfile.log")
    log_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logfile.log")

    # Delete existing log file 
    if os.path.exists(log_file):
        os.remove(log_file)
        print(f"Existing log file {log_file} has been deleted.")

    logWrapper.basicConfig(filename=log_file, encoding='utf-8', level=log_level)

    # ticks are abstract; with step_len=1, max_t=200 ticks
    sim = Simulation(step_len=0.1, sim_time_limit=2000)
    serve(sim, host="0.0.0.0", port=50055)

    

if __name__ == "__main__":
    main()
