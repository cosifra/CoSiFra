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
from src.masterScenarioManager import MasterScenarioManager
import pathlib
from pathlib import Path

masterScenarioManager: MasterScenarioManager

def main():
    global kernel
    global masterScenarioManager

    parser = argparse.ArgumentParser(description="Run the co-simulation middleware with the specified configuration file.")
    parser.add_argument('--config', action='store', type=str, default="example/simpleCoSimulation/sim_config.json", help="Path to the simulation configuration JSON file.")
    parser.add_argument('--cosimserver', action='store_true', help="Run the co-simulation framework as a server.")
    parser.add_argument('--r', type=int, default=0, help='Specifies the runnumber that is used as the seed')

    args = parser.parse_args()



    try:
        home_dir = os.environ['CO_SIM_FRAMEWORK_DIR']
    except KeyError:
        print("CO_SIM_FRAMEWORK_DIR-Variable missing. Please do run 'export CO_SIM_FRAMEWORK_DIR=" + str(pathlib.Path().resolve()) + "' or copy the statement to your .bashrc, .profile, or .zshrc", flush=True)
        sys.exit()
    config_file = home_dir + "/" + args.config
    
    if not os.path.isfile(config_file):
        print("The configuration file " + config_file + " does not exist. Please check the availability of the config file in the coinfig argument directory ", flush=True)
        sys.exit()


    CONFIG = load_config(config_file)
    log_number = 0
    is_log_number_free = False
    while not is_log_number_free:
        if (os.path.exists(os.path.dirname(args.config) + '/logfile'+ str(log_number) + '.log')):
            log_number += 1
        else:
            is_log_number_free = True

    # read the log_level from the config file
    log_level = CONFIG.get("logging", {}).get("log_level", "DEBUG").upper()
    if log_level not in ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]:
        print(f"Invalid log level '{log_level}' in config file. Defaulting to 'DEBUG'.", flush=True)
        log_level = "DEBUG"

    
    logWrapper.basicConfig(filename=os.path.dirname(args.config) + '/logfile'+ str(log_number) + '.log', encoding='utf-8', level=log_level)
   
    config_dir = pathlib.Path(args.config).parent.resolve()
    initializeSimulation(CONFIG, config_dir, args.r)

    # Start the DroCI Bridge - Listen to OmNet++ incomes
    if args.cosimserver:
        
        logWrapper.info("Start the Co-Sim Server.....", True)
        # startServer(simulation)
        #TODO implement the server interface
        raise NotImplementedError("Co-Simulation Server is not implemented yet.")
    else:
        masterScenarioManager.startSimulation()
        logWrapper.info('FINISH', True)
    
def initializeSimulation(config, directory, runnumber=0):
    global masterScenarioManager
    # select participants of federates
    sumo_flag = False
    veinssesrver_flag = False
    airmobisim_flag = False
    spaceveins_flag = False
    application_flag = False
    federates = config.get('federates', [])
    for fed in federates:
        name = fed.get('name', '').lower()
        active = fed.get('active', False)
        if name == 'sumo':
            sumo_flag = active
        elif name == 'veins_server':
            veinssesrver_flag = active
        elif name == 'airmobisim':
            airmobisim_flag = active
        elif name == 'space_veins':
            spaceveins_flag = active
        elif name == 'application':
            application_flag = active
            
        else:
            logWrapper.error(f"Unknown federate name '{name}' in configuration. Supported names are 'sumo', 'omnetpp', 'airmobisim', and 'application'.", True)
            sys.exit(f"Error: Unknown federate name '{name}' in configuration.")

    
    

    masterScenarioManager = MasterScenarioManager(config, directory, config.get("simulation_step_length", 1), config.get("simulation_max_time", 100), runnumber, veinsserver_flag=veinssesrver_flag, sumo_flag=sumo_flag, airmobisim_flag=airmobisim_flag, spaceveins_flag=spaceveins_flag, application_flag=application_flag)


    print(f" directory = {directory}")
    logWrapper.debug("Simulation initialized", True)

def load_config(path: str | Path) -> dict:
    with open(path, 'r', encoding = 'utf-8') as file:
        config = json.load(file)
        return config

if __name__ == "__main__":
    main()
