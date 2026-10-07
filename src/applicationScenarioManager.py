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
class ApplicationScenarioManager(BaseScenarioManager):
    def __init__(self, stub, federate_config):
        super().__init__(stub, federate_config)
        # Initialization code specific to ApplicationScenarioManager
        logWrapper.debug("working somehow reached the ApplicationScenarioManager class", True)

    def execute_one_time_step(self, step_request):
        try:
            response = self._stub.ExecuteOneTimeStep(step_request)
            logWrapper.debug(f"Application step executed successfully for time")
        except grpc.RpcError as e:
            logWrapper.error(f"Error: {e}, Details: {e.details}", True)
            sys.exit("Error in executing one step in application")
    # def start(self):
    #     super().start()
    def query_request(self):
        try:
            response = self._stub.QueryRequest(Empty())
            print(f"Application requests received from ApplicationSim")
            
            print(f"Size of request list = {len(response.requests)}")
        
            # for request in response.requests:
            #     execute_application_requests(request)
            return response
           
    
        except grpc.RpcError as e:
            print("Error: ", e)
            print("Details: ", e.details)
            sys.exit("Error getting application requests from application simulator")

    def execute_requests(self, request):
        try:
            response = self._stub.SetAttribute(request)
            logWrapper.debug(f"Application requests executed successfully")
            # return response
        except grpc.RpcError as e:
            logWrapper.error(f"Error: {e}, Details: {e.details}", True)
            sys.exit("Error in executing application requests in applicationScenarioManager")
        return None
    
    def set_attribute(self, response: coSim_pb2.Request):
        raise NotImplementedError("This method is not implemented for ApplicationSim")
    def get_managed_hosts(self):
        raise NotImplementedError("This method not implemented for ApplicationSim")
    def finish(self):
        try:
            response = self._stub.Finish(Empty())
            logWrapper.debug(f"Application simulation ended successfully")
        except grpc.RpcError as e:
            logWrapper.error(f"Error: {e}, Details: {e.details}", True)
            sys.exit("Error in ending application simulation")