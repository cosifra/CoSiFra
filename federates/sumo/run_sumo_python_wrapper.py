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

import traci
import traci.constants as tc
from time import sleep

MAX_RETRIES = 5
RETRY_DELAY = 2
SIM_STEP = 1.0  # Simulation step in seconds

def run():
    step = 0
    for attempt in range(MAX_RETRIES):
        try:
            traci.init(9998)
            break
        except traci.exceptions.FatalTraCIError as e:
            print(f"Connection attempt {attempt + 1} failed: {e}")
            if attempt < MAX_RETRIES - 1:
                print(f"Retrying in {RETRY_DELAY} seconds...")
                sleep(RETRY_DELAY)
            else:
                print("Max retries reached. Exiting.")
                return

    max_simulation_steps = 10
    while step < max_simulation_steps:
        try:
            traci.simulationStep(step)
            sleep(1)
            vehicle_ids = traci.vehicle.getIDList()
            print(f"Step {step}: {len(vehicle_ids)} vehicles in the simulation.------------")
            for vehicle_id in vehicle_ids:
                speed = traci.vehicle.getSpeed(vehicle_id)
                print(f"Vehicle {vehicle_id} speed: {speed}")
                # print(f"vehicleID = {vehicle_id} is aninstance of {type(vehicle_id)}")
                if vehicle_id == "flow0.0" and step == 4:
                    print("Removing vehicle flow0.0#######")
                    traci.vehicle.remove(vehicle_id)
            step += 1
        except traci.exceptions.FatalTraCIError as e:
            print(f"Simulation step failed: {e}")
            break
        # if step == max_simulation_steps-1:
        #     traci.close()
        #     print("Max simulation steps reached. Exiting.")
        #     break

    traci.close()

if __name__ == "__main__":
    import traci.constants as tc

    # Display constants and their values
    # for name in dir(tc):
    #     if not name.startswith("__"):  # Skip internal attributes
    #         value = getattr(tc, name)
    #         print(f"{name}: {value}")
    run()