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
from .baseScenarioManager import BaseScenarioManager
import src.logWrapper as logWrapper
import cosim_middleware.protoc_generated.coSim_pb2 as coSim_pb2
import cosim_middleware.protoc_generated.coSim_pb2_grpc as coSim_pb2_grpc
from google.protobuf.empty_pb2 import Empty
class SumoScenarioManager(BaseScenarioManager):
    def __init__(self, stub, federate_config):
        super().__init__(stub, federate_config)
        # Initialization code specific to SumoScenarioManager
        print("working somehow reached the sumoschenario manager  class", flush=True)
        logWrapper.debug("working somehow reached the sumoscenario manager  class", True)

    def execute_one_time_step(self, time):
        try:
            response = self._stub.ExecuteOneTimeStep(coSim_pb2.StepRequest(simTime=time))
            logWrapper.debug(f"One time step executed in sumo for time {time}")
        except grpc.RpcError as e:
            print("Error: Executing one time step in sumo", e)
            print("Details: ", e.details)
            sys.exit("Error in executing one step in sumo")

    def get_managed_hosts(self):
        try:
            response = self._stub.GetManagedHosts(Empty())
            logWrapper.debug(f" SUMO Host size = {len(response.vehicles)}")
            return response.vehicles
        except grpc.RpcError as e:
            print("Error: ", e)
            print("Details: ", e.details)
            logWrapper.debug(f"Details:  e.details")
            logWrapper.error("Error getting managed vehicles from sumo", True)
            sys.exit("Error getting managed vehicles from sumo")

    def query_request(self):
        pass

    def execute_requests(self, request: coSim_pb2.Request):
        if (request.type == coSim_pb2.Request.RequestType.SET or request.type == coSim_pb2.Request.RequestType.CHANGE):
            logWrapper.debug("Received set request forwarding.....", True)
            if request.type == coSim_pb2.Request.RequestType.SET:
                logWrapper.debug("Received set request", True)
            elif request.type == coSim_pb2.Request.RequestType.CHANGE:
                logWrapper.debug("Received change request", True)
            logWrapper.debug(f"Request ID: {request.id}", True)
            
            setRequest = coSim_pb2.Request()
            
            setRequest.CopyFrom(request)
            
            try:
                response = self._stub.SetAttribute(setRequest)
                return None
            except grpc.RpcError as e:
                print("Error in executing_application_request", e)
                sys.exit("Error Executing application request")

        elif request.type == coSim_pb2.Request.RequestType.GET:
            if request.category == coSim_pb2.Request.Category.POLYGON :
                if request.attribute == coSim_pb2.Request.Attribute.SHAPE:
                    if request.forAll == True:
                        try:
                            response = self._stub.GetAttribute(request)
                            # response_back = stub_omnet.SetAttribute(response)
                            return response
                        except grpc.RpcError as e:
                            logWrapper.error(f"Error in getting polygon shape from sumo: {e}, details: {e.details}", True)
                            sys.exit("Error in getting polygon shape from sumo")
                    
                    else:
                        raise NotImplemented
                else:
                    raise NotImplemented
            elif request.category == coSim_pb2.Request.Category.MAP:
                if request.attribute == coSim_pb2.Request.Attribute.BOUNDARIES:
                    try:
                        response = self._stub.GetAttribute(request)
                        logWrapper.debug(f"Response received from sumo protocol")
                        return response
                        # response_back = stub_omnet.SetAttribute(response)
                        print(f"forwarded response to kernel")
                    except grpc.RpcError as e:
                        logWrapper.error(f"Error in getting network boundary from sumo: {e}, details: {e.details}", True)
                        sys.exit("Error in getting network boundary from sumo")
            elif request.category == coSim_pb2.Request.Category.LANE:
                if request.attribute == coSim_pb2.Request.Attribute.SHAPE:
                    if request.forAll == True:
                        try:
                            response = self._stub.GetAttribute(request)
                            return response
                            # response_back = stub_omnet.SetAttribute(response)
                        except grpc.RpcError as e:
                            logWrapper.error(f"Error in getting lane shape from sumo: {e}, details: {e.details}", True)
                            sys.exit("Error in getting lane shape from sumo")
                    else:
                        raise NotImplemented
                else:
                    raise NotImplemented

            else:
                raise NotImplemented


        else:
            raise NotImplemented
        
    def finish(self):
        try:
            response = self._stub.Finish(Empty())
            logWrapper.info(f"Sumo instance ended properly")

        except grpc.RpcError as e:
            logWrapper.error(f"Error: {e}, Details: {e.details}", True)
            sys.exit("Sumo instance is not ended properly")
