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

import grpc
import sys
import cosim_middleware.protoc_generated.coSim_pb2 as coSim_pb2
import cosim_middleware.protoc_generated.coSim_pb2_grpc as coSim_pb2_grpc
from google.protobuf.empty_pb2 import Empty
from .baseScenarioManager import BaseScenarioManager
import src.logWrapper as logWrapper
class AirmobisimScenarioManager(BaseScenarioManager):
    def __init__(self, stub, federate_config):
        super().__init__(stub, federate_config)
        # Initialization code specific to SumoScenarioManager
        logWrapper.debug("working somehow reached the Airmobisimscenario manager  class", True)

    def execute_one_time_step(self, time):
        try:
            response = self._stub.ExecuteOneTimeStep(coSim_pb2.StepRequest(simTime=0))
            logWrapper.debug(f"Airmobisim step executed successfully for time {time}")
        except grpc.RpcError as e:
            logWrapper.error(f"Error: {e}, Details: {e.details}", True)
            sys.exit("Error in executing one step in airmobisim")

    
    def query_request(self):
        pass
    def execute_requests(self, request):
        return None
    def get_managed_hosts(self):
        try:
            response = self._stub.GetManagedHosts(Empty())
            logWrapper.debug(f" Airmobisim Host size = {len(response.vehicles)}")
            return response.vehicles
        except grpc.RpcError as e:
            logWrapper.error(f"Error: {e}, Details: {e.details}", True)
            sys.exit("Error getting managed vehicles from airmobisim")

    def finish(self):
        try:
            response = self._stub.Finish(Empty())
            logWrapper.info(f"AirMobiSim simulation ended successfully")
        except grpc.RpcError as e:
            logWrapper.error(f"Error terminating airmobisim error : {e}, details: {e.details}", True)
            sys.exit("Error in ending airmobisim simulation")