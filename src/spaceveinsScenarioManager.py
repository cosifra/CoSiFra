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

from .baseScenarioManager import BaseScenarioManager
import src.logWrapper as logWrapper
from google.protobuf.empty_pb2 import Empty
import cosim_middleware.protoc_generated.coSim_pb2 as coSim_pb2
import cosim_middleware.protoc_generated.coSim_pb2_grpc as coSim_pb2_grpc
import grpc
import sys
class SpaceveinsScenarioManager(BaseScenarioManager):
    def __init__(self, stub, federate_config):
        super().__init__(stub, federate_config)
        # Initialization code specific to SumoScenarioManager
        logWrapper.debug("working somehow reached the SpaceveinsScenarioManager class", True)
    def execute_one_time_step(self, step_request):
        try:
            response = self._stub.ExecuteOneTimeStep(step_request)
            logWrapper.debug(f"Spaceveins step executed successfully for time")
        except grpc.RpcError as e:
            logWrapper.error(f"Error: {e}, Details: {e.details}", True)
            sys.exit("Error in executing one step in spaceveins")
    # def start(self):
    #     super().start()
    def query_request(self):
        try:
            response = self._stub.QueryRequest(Empty())
            print(f"Application requests received from spaceveins")
            
            print(f"Size of request list = {len(response.requests)}")
        
            # for request in response.requests:
            #     execute_application_requests(request)
            return response
           
    
        except grpc.RpcError as e:
            print("Error: ", e)
            print("Details: ", e.details)
            sys.exit("Error getting application requests from spaceveins")

    def execute_requests(self, request : coSim_pb2.Request):
        # check if it is of type Requests
        if isinstance(request, coSim_pb2.Request):
            # self._stub.TxMessages(request)
            try:
                self._stub.SetAttribute(request)
                return None
            
            except grpc.RpcError as e:
                print("Error: ", e)
                print("Details: ", e.details)
                logWrapper.error("Error executing request in SpaceveinsScenarioManager", True)
                sys.exit("Error executing requests in SpaceveinsScenarioManager")


        else:
            logWrapper.error("Invalid request type passed to execute_requests in SpaceveinsScenarioManager", True)
            sys.exit("Invalid request type passed to execute_requests in SpaceveinsScenarioManager")

        return None
    
    def set_attribute(self, request: coSim_pb2.Request):
        try:
            self._stub.SetAttribute(request)
        except grpc.RpcError as e:
            print("Error: ", e)
            print("Details: ", e.details)
            logWrapper.error("Error setting attributes in spaceveins", True)
            sys.exit("Error setting attributes in spaceveins")

    def get_managed_hosts(self):
        try:
            print(f"Getting managed hosts from spaceveins scenario manager")
            response = self._stub.GetManagedHosts(Empty())
            print(f"Spaceveins Host size = {len(response.vehicles)}")
            return response.vehicles
        except grpc.RpcError as e:
            print("Error: ", e)
            print("Details: ", e.details)
            logWrapper.error("Error getting managed hosts in spaceveins", True)
            sys.exit("Error getting managed hosts in spaceveins")

    def finish(self):
        try:
            response = self._stub.Finish(Empty())
            logWrapper.debug(f"Spaceveins simulation ended successfully")
        except grpc.RpcError as e:
            logWrapper.error(f"Error: {e}, Details: {e.details}", True)
            sys.exit("Error in ending omnet simulation")