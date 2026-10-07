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

from io import BytesIO
import os
import subprocess
import sys
from time import sleep
import threading
from concurrent import futures
import argparse
import zipfile
import logWrapper as logWrapper
from typing import Optional
from xml.sax.saxutils import escape
from shapely.geometry import Point


import grpc
from protoc_generated import coSim_pb2 as coSim_pb2
from protoc_generated import coSim_pb2_grpc as coSim_pb2_grpc
from google.protobuf import struct_pb2
from google.protobuf.empty_pb2 import Empty
from constants import *
from TraCIBufferWithWrapper import TraCIBuffer

# sumo-launchd_helper.py implements functions for interacting with sumo-launchd
# from sumo_scenario_manager import * 
# import sumo_scenario_manager as sumo_scenario_manager
import traCI_connection as traCI_connection
from sumo_scenario_manager import SumoScenarioManager
from traCI_connection import TraCIConnection
from traCI_command_interface import TraCICommandInterface





# Global variable to hold the subprocess
process: Optional[subprocess.Popen] = None


SUMO_LAUNCHD_CONFIG = "sumoconfig.launchd.xml"
SUMO_LAUNCHD_TEMPLATE = """<?xml version="1.0"?>

<!--
// Copyright (C) 2011 Christoph Sommer <sommer@ccs-labs.org>
//
// Documentation for these modules is at http://veins.car2x.org/
//
// SPDX-License-Identifier: (GPL-2.0-or-later OR CC-BY-SA-4.0)
//
// This program is free software; you can redistribute and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation; either version 2 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program; if not, write to the Free Software
// Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
//
// At your option, you can also redistribute and/or modify this file
// under a
// Creative Commons Attribution-ShareAlike 4.0 International License.
//
// You should have received a copy of the license along with this
// work.  If not, see <http://creativecommons.org/licenses/by-sa/4.0/>.
-->

<!-- debug config -->
<launch>
{copy_entries}
</launch>
"""


def _safe_zip_file_names(zf: zipfile.ZipFile):
    file_names = []
    for info in zf.infolist():
        file_name = info.filename.replace("\\", "/")
        if info.is_dir() or not file_name:
            continue
        normalized_path = os.path.normpath(file_name)
        if os.path.isabs(file_name) or normalized_path.startswith(".."):
            raise ValueError(f"Unsafe path in SUMO configuration zip: {info.filename}")
        file_names.append(file_name)
    return file_names


def _find_sumo_config_files(file_names):
    expected_suffixes = ((".net.xml",), (".rou.xml",), (".poly.xml",), (".sumo.cfg", ".sumocfg"))
    config_files = []

    for suffixes in expected_suffixes:
        matches = sorted(file_name for file_name in file_names if file_name.endswith(suffixes))
        if not matches:
            expected_files = " or ".join(f"*{suffix}" for suffix in suffixes)
            raise ValueError(f"SUMO configuration zip does not contain a {expected_files} file")
        config_files.append(matches[0])

    return config_files


def _write_sumo_launchd_config(save_dir, file_names):
    config_files = _find_sumo_config_files(file_names)
    copy_entries = []

    for file_name in config_files:
        file_attr = escape(file_name, {'"': "&quot;"})
        if file_name.endswith((".sumo.cfg", ".sumocfg")):
            copy_entries.append(f'    <copy file="{file_attr}" type="config" />')
        else:
            copy_entries.append(f'    <copy file="{file_attr}" />')

    launchd_path = os.path.join(save_dir, SUMO_LAUNCHD_CONFIG)
    with open(launchd_path, "w", encoding="utf-8") as file:
        file.write(SUMO_LAUNCHD_TEMPLATE.format(copy_entries="\n".join(copy_entries)))

    return launchd_path


class CoSim(coSim_pb2_grpc.CoSimServicer):
    def __init__(self, sumo_launchd_port:int):
        self._sumo_launchd_port = sumo_launchd_port
        self._scenario_manager : Optional[SumoScenarioManager] = None
        self._connection : Optional[traCI_connection.TraCIConnection] = None
        self._traci_command_interface : Optional[TraCICommandInterface] = None


    def Start(self, request, context):
        global process
        # print("Config file received for sumo simulator: %s" % request.path) #FIXME: client pass a proper config file path           
        # ----- receive config file
        if request.configFile:
            logWrapper.info("Received configuration file from client. Starting simulation with provided configuration.", True)
            # Here you would parse the configuration and set up the simulation accordingly.
            # For simplicity, we are just logging the received configuration.
            # logWrapper.debug(f"Received configuration file content: {request.configFile}", True)
            

            save_dir = os.path.join(os.environ.get('CO_SIM_FRAMEWORK_DIR'), "federates", "sumo")

            with zipfile.ZipFile(BytesIO(request.configFile), 'r') as zf:
                file_names = _safe_zip_file_names(zf)
                zf.extractall(save_dir)
                logWrapper.info(f"Extracted configuration files to {save_dir}", True)
                launchd_path = _write_sumo_launchd_config(save_dir, file_names)
                logWrapper.info(f"Generated SUMO launchd configuration at {launchd_path}", True)
            
        
        else:
            logWrapper.info("No configuration file received from client. Starting simulation with default configuration.", True)
            sys.exit("No configuration file received from client. Please provide a configuration file to start the simulation.")
        
        # ----------------------    
        self._connection = TraCIConnection(self._sumo_launchd_port)
        self._connection.connect()
        self._traci_command_interface = TraCICommandInterface(self._connection)
        # print("Reconnection to SUMO-launchd established in port: ", LAUNCHD_PORT)
        logWrapper.debug("Connection to sumo-launchd is established.")

        self._scenario_manager = SumoScenarioManager(self._connection, self._traci_command_interface)     

        try: 
            self._scenario_manager.send_launch_config()
            print("Launch configuration sent successfully.")
            logWrapper.debug("Launch configuration sent successfully.")
            
            # set_api_version and set_api_version should always be called after send_launch_config
            sumo_api_version = self._scenario_manager.get_command_interface().get_api_version()
            self._scenario_manager.get_command_interface().set_api_version(sumo_api_version)

            self._scenario_manager.subscribe_variables()
            logWrapper.debug("Subscribed to desired attributes successfully.")
            
        except Exception as e:
            print(f"Error in sumo Srart while send launch config: {e}")

        # finally:
            # testing testing 
            # p1, p2 = self._scenario_manager.get_command_interface().get_network_boundaries()
            # print(f"Network boundaries: {p1}, {p2}")
            # print(f"Network boundaries: {p1.x}, {p1.y} and {p2.x}, {p2.y}")

            
        return struct_pb2.Value()
    
    
    def ExecuteOneTimeStep(self, request, context):
        simulation_time = request.simTime
        logWrapper.debug(f"ExecuteOneTimeStep method called. Requested simulation time: {simulation_time}")
        
        try:
            self._scenario_manager.send_simstep_command(simulation_time)
            print("Simulation step sent successfully.")
            logWrapper.debug(f"Simulation step sent successfully.Requested simulation time: = {simulation_time}")
            
        except Exception as e:
            print(f"Error in sumo ExecuteOneTimeStep while send simstep command: {e}")

        return struct_pb2.Value()

    def reset(self):
        self._scenario_manager = None
        self._connection = None
        self._traci_command_interface = None
    
    
    def DeleteHost(self, request, context):
        global connection
        try:
            # vehicle_to_delete = "testVehicle0"
            vehicleId_to_delete = request.id
            self._scenario_manager.removeVehicle(vehicleId_to_delete)
            print(f"Vehicle with id {vehicleId_to_delete} removed successfully.")
        
        except Exception as e:
            print(f"Error in sumo DeleteHost while removeVehicle: {e}")

        return Empty() #struct_pb2.Value()
    
    def InsertHost(self, request, context):
        global connection
        vehicleId_to_insert = request.id
        try:
            self._scenario_manager.addVehicle(vehicleId_to_insert, "vtype0", "route0", 10.0) #FIXME: client pass proper values
            # addVehicle(client_socket, "testVehicle0", "vtype0", "route0", 10.0)

        except Exception as e:
            print(f"Error in sumo InsertHost while addVehicle: {e}")


        return Empty() #struct_pb2.Value()
    
    def GetAttribute(self, request: coSim_pb2.Request, context: grpc.ServicerContext):
        if request.type == coSim_pb2.Request.RequestType.GET:
            if request.category == coSim_pb2.Request.Category.POLYGON :
                if request.attribute == coSim_pb2.Request.Attribute.SHAPE:
                    if request.forAll == True:
                        try:
                            polygon_list_response = self.getAllPolygonShapeList()
                            forward_response = coSim_pb2.Request()
                            forward_response.CopyFrom(request)

                            # set forward_response value field with polygon_list_response
                            forward_response.value.polygonList.CopyFrom(polygon_list_response)
                            # logWrapper.debug(f"GetAttribute for polygon shape with forAll=True returning {len(forward_response.requestId)} polygons.", True)
                            return forward_response
                            
                        except grpc.RpcError as e:
                            logWrapper.error(f"Error in getting polygon shape from sumo in GetAttribute rpc: {e}, details: {e.details}", True)
                            sys.exit("Error in getting polygon shape from sumo")
                    else:
                        raise NotImplementedError("GetAttribute for polygon shape with forAll=False is not implemented yet.")
                else:
                    raise NotImplementedError(f"GetAttribute for polygon attribute {request.attribute} is not implemented yet.")
            elif request.category == coSim_pb2.Request.Category.LANE:
                if request.attribute == coSim_pb2.Request.Attribute.SHAPE:
                    if request.forAll == True:
                        try:
                            lane_list_response = self.getAllLaneShapeList()
                            forward_response = coSim_pb2.Request()
                            forward_response.CopyFrom(request)
                            forward_response.value.laneList.CopyFrom(lane_list_response)
                            
                            return forward_response
                        except grpc.RpcError as e:
                            logWrapper.error(f"Error in getting lane shape from sumo in GetAttribute rpc: {e}, details: {e.details}", True)
                            sys.exit("Error in getting lane shape from sumo")
                    else:
                        raise NotImplementedError("GetAttribute for lane shape with forAll=False is not implemented yet.")
                else:
                    raise NotImplementedError(f"GetAttribute for lane attribute {request.attribute} is not implemented yet.")

            elif request.category == coSim_pb2.Request.Category.MAP:
                if request.attribute == coSim_pb2.Request.Attribute.BOUNDARIES:
                    try:
                        boundary_response = self.getPlayGroundBoundary()
                        forward_response = coSim_pb2.Request()
                        forward_response.CopyFrom(request)
                        # forward_response.value.pgBoundary.CopyFrom(boundary_response)
                        forward_response.value.CopyFrom(coSim_pb2.ValueType(pgBoundary=boundary_response))
                        # print("boundary_response:", boundary_response)
                        # print("forward_response:", forward_response)
                        return forward_response
                    except grpc.RpcError as e:
                        logWrapper.error(f"Error in getting network boundary from sumo in GetAttribute rpc: {e}, details: {e.details}", True)
                        sys.exit("Error in getting network boundary from sumo")
                else:
                    raise NotImplementedError(f"GetAttribute for network attribute {request.attribute} is not implemented yet.")
            else:
                raise NotImplementedError(f"GetAttribute for category {request.category} is not implemented yet.")
        else:
            raise NotImplementedError(f"GetAttribute for request type {request.type} is not implemented yet.")



    def SetAttribute(self, request: coSim_pb2.Request, context: grpc.ServicerContext):
        # print("set attribute is called")
        if request.type ==coSim_pb2.Request.RequestType.SET:
            if request.category == coSim_pb2.Request.Category.VEHICLE:
                print("received vehicle command")
                if request.attribute == coSim_pb2.Request.Attribute.SPEED:
                    print("received set speed")
                    if(not request.value.HasField("doubleValue")):
                        logWrapper.error("Set speed value is not double value")
                        sys.exit("set Speed value is not double value")
                    print(f"setting speed to {request.value.doubleValue}");
                    self._scenario_manager.set_vahicle_speed(id=request.id, speed=request.value.doubleValue )
            elif request.category == coSim_pb2.Request.Category.POLYGON:
                polyId = request.value.polygonDescription.id
                polyType = request.value.polygonDescription.polyType
                filled = request.value.polygonDescription.filled
                layer = request.value.polygonDescription.layer
                color_red = request.value.polygonDescription.color_red
                color_green = request.value.polygonDescription.color_green
                color_blue = request.value.polygonDescription.color_blue
                color_alpha = request.value.polygonDescription.color_alpha
                points = []
                for coord in request.value.polygonDescription.coords:
                    point = Point(coord.x, coord.y)
                    points.append(point)
                
                self._scenario_manager.add_polygon(polyId, polyType, color_red, color_green, color_blue, color_alpha , filled, layer, points) 
                return Empty() 
            else:
                logWrapper.error("Unknown Request  Category  received")
                sys.exit("Unknown  Request Category received")

        
        elif request.type == coSim_pb2.Request.RequestType.CHANGE:
            print("received change command")
            if request.category == coSim_pb2.Request.Category.VEHICLE:
                if request.attribute == coSim_pb2.Request.Attribute.ROUTE:
                    if(not request.value.HasField("doubleValue")):
                        logWrapper.error("Route value is not double value")
                        sys.exit("Route value is not double value")
                    travel_time = request.value.doubleValue
                    route_id = request.subAttributeId
                    node_id = request.id
                    self._scenario_manager.change_route(node_id, route_id, travel_time)


                
            else:
                logWrapper.error("Unknown Request  Category  received")
                sys.exit("Unknown  Request Category received")
        
        else:
            logWrapper.error("Unknown request type received")
            sys.exit("Unknown request type received")


        return Empty() 
    

    
    def Finish(self, request, context):
        
        print("Finishing the simulation.")
        # print("Printing versions before closing sumo################")
        # get_version(client_socket)
        try:
            self.close_sumo()
            print("Closing connection to SUMO commented.")
            
        except Exception as e:
            print(f"Error in sumo Finish while close sumo: {e}")

        finally:
            self.reset()
    
        

        return struct_pb2.Value()
    

    
    def GetManagedHosts(self, request, context):
        response = coSim_pb2.VehicleList()
        try:
            vehicle_list = self._scenario_manager._hosts
            for id, vehicle in vehicle_list.items():
                response.vehicles.append(coSim_pb2.Vehicle(objectId=id, px=vehicle.get_postion_x(), py=vehicle.get_postion_y(), edge=vehicle.get_edge(), speed=vehicle.get_speed(), angle=vehicle.get_angle_traci(), signal=vehicle.get_signal(), length=vehicle.get_length(), height=vehicle.get_height(), width=vehicle.get_width(), entity_type=coSim_pb2.EntityType.CAR ))
            
        except Exception as e:
            print(f"Error in sumo GetManagedHosts while getVehicleList: {e}")

        return response
    
    def getPlayGroundBoundary(self)->coSim_pb2.PGBoundary:
        """
        Get the playground boundary from the scenario manager.
        """
        response = coSim_pb2.PGBoundary()
        try:
            p1, p2 = self._scenario_manager.get_command_interface().get_network_boundaries()
            response.first.x = p1.x
            response.first.y = p1.y
            response.second.x = p2.x
            response.second.y = p2.y
            
            return response

        except Exception as e:
            print(f"Error in sumo getPlayGroundBoundary while get_playground_boundary: {e}")
            sys.exit()

    
    def GetPlayGroundBoundary(self, request, context):
        response =coSim_pb2.PGBoundary()
        try:
            p1, p2 = self._scenario_manager.get_command_interface().get_network_boundaries()
            response.first.x = p1.x
            response.first.y = p1.y
            response.second.x = p2.x
            response.second.y = p2.y
            
            # print(f"Network boundaries: {p1}, {p2}")
            # print(f"Network boundaries: {p1.x}, {p1.y} and {p2.x}, {p2.y}")

            return response

        except Exception as e:
            print(f"Error in sumo GetPlayGroundBoundary while get_playground_boundary: {e}")
            sys.exit()
   

    def getAllPolygonShapeList(self)-> coSim_pb2.PolygonList: 
        """ 
        Get all polygons' id and shape in the scenario.
        """
        response = coSim_pb2.PolygonList()
        try:
            polygonIdList: list[str] = self._scenario_manager.get_command_interface().get_polygon_ids()
            for id in polygonIdList:
                polygon = response.polygons.add()
                polygon.id = id
                polygon.typeId = self._scenario_manager.get_command_interface().polygon(id).get_type_id()
                coordsList: list[Point] = self._scenario_manager.get_command_interface().polygon(id).get_shape()
                for point in coordsList:
                    polygon.coords.append(coSim_pb2.Coord2D(x=point.x, y=point.y))     
            return response

        except Exception as e:
            print(f"Error in sumo GetPolygon while get_polygon: {e}")     

    
    def GetPolygon(self, request, context):
        response = coSim_pb2.PolygonList()
        try:
            polygonIdList: list[str] = self._scenario_manager.get_command_interface().get_polygon_ids()
            for id in polygonIdList:
                polygon = response.polygons.add()
                polygon.id = id
                polygon.typeId = self._scenario_manager.get_command_interface().polygon(id).get_type_id()
                coordsList: list[Point] = self._scenario_manager.get_command_interface().polygon(id).get_shape()
                for point in coordsList:
                    polygon.coords.append(coSim_pb2.Coord2D(x=point.x, y=point.y))     
            return response

        except Exception as e:
            print(f"Error in sumo GetPolygon while get_polygon: {e}")

    def getAllLaneShapeList(self) -> coSim_pb2.LaneList:
        """
        Get all lanes' id and shape in the scenario.
        """
        response = coSim_pb2.LaneList()
        try:
            laneIdList: list[str] = self._scenario_manager.get_command_interface().get_lane_ids()
            for id in laneIdList:
                lane = response.lanes.add()
                lane.id = id
                coordsList: list[Point] = self._scenario_manager.get_command_interface().lane(id).get_shape()
                for point in coordsList:
                    lane.coords.append(coSim_pb2.Coord2D(x=point.x, y=point.y))
            return response

        except Exception as e:
            print(f"Error in sumo GetLaneShape while get_lane_shape: {e}")
            sys.exit()

    def GetLaneShape(self, request, context):
        print("GetLaneShape method called.")
        response = coSim_pb2.LaneList()
        try:
            laneIdList: list[str] = self._scenario_manager.get_command_interface().get_lane_ids()
            for id in laneIdList:
                lane = response.lanes.add()
                lane.id = id
                # print(f"Lane ID: {id}")
                coordsList: list[Point] = self._scenario_manager.get_command_interface().lane(id).get_shape()
                for point in coordsList:
                    lane.coords.append(coSim_pb2.Coord2D(x=point.x, y=point.y))
                    # print(f"Lane Point: {point.x}, {point.y}")
            return response
            
        except Exception as e:
            print(f"Error in sumo GetRoadShape while get_road_shape: {e}")
            sys.exit()

    
    # # Function to check if the subprocess is running
    # def is_process_running(self, process):
    #     return process.poll() is None
    
    
    def read_output(self,pipe):
        
        try:
            for line in iter(pipe.readline, ''):
                print(line, end='')
            
        except Exception as e:
            print(f"Error reading output: {e}")
        finally:
            pipe.close()


    
    def close_sumo(self):
        """
        Close the connection to the TraCI server.
        """
        obuf, result_code = self._connection.query_traCI(CMD_CLOSE, TraCIBuffer())
        
        if result_code != RTYPE_OK:
            logWrapper.critical(f"Non-OK result code received while sending CMD_CLOSE command to close sumo. Received result code =: {result_code}")
            # client_socket.close()
            self._connection.close_socket()
            sys.exit()
        
        # client_socket.close()
        self._connection.close_socket()
        logWrapper.info("Connection to SUMO closed successfully.")
        # print("Connection to SUMO closed successfully.")




def run_sumo_launchd(sumo_command:str, launchd_port:str):
    global process
    try:
        # Run the external script using subprocess
        
        process = subprocess.Popen(
            # ["poetry", "run", "./sumo-launchd.py", "-vv", "-c", sumo_command],
            ["./sumo-launchd.py", "-vv", "-c", sumo_command, "-p", launchd_port, "-L", "sumo_launchd.log"],
            # ["./sumo-launchd.py", "-vv","-s", "-c", "sumo-guiD --osg-view {}", "-p", launchd_port],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        sleep(2)
        print("sumo started successfully")

        # Start threads to read stdout and stderr
        threading.Thread(target=read_output, args=(process.stdout,)).start()
        threading.Thread(target=read_output, args=(process.stderr,)).start()


    except Exception as e:
        print(f"Error running sumo-launchd.py: {e}")
        exit(1)

    sleep(2)

def read_output(pipe):
        
        try:
            for line in iter(pipe.readline, ''):
                print(line, end='')
            
        except Exception as e:
            print(f"Error reading output: {e}")
        finally:
            pipe.close()





def serve(sumo_launchd_port:int):
    port = "50051"
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    coSim_pb2_grpc.add_CoSimServicer_to_server(CoSim(sumo_launchd_port), server)
    server.add_insecure_port("[::]:" + port)
    server.start()
    print("Sumo protocol transslator Server started, listening on " + port)
    logWrapper.info("Sumo protocol transslator Server started, listening on " + port)
    server.wait_for_termination()



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Importing sumo commands')
    parser.add_argument('-c', type=str, default="sumoD", help='sumo commands')
    parser.add_argument("-p", "--port", dest="port", type=str, default="9998", action="store", help="listen for connections on PORT ", metavar="PORT")
    args = parser.parse_args()

   
    

    log_level = "DEBUG" # FIXME: Default log level: INFO, WARNING, ERROR, CRITICAL
    #define the lof file and path
    log_file = os.path.join(os.getcwd(), 'logfile.log')


    # Delete existing log file 
    if os.path.exists(log_file):
        os.remove(log_file)
        print(f"Existing log file {log_file} has been deleted.")

    logWrapper.basicConfig(filename=log_file,
                       encoding='utf-8', level=log_level)
    
    try:
        sumo_cmd = args.c 
        launchd_port = args.port
        run_sumo_launchd(sumo_cmd, launchd_port)
        logWrapper.debug("sumo-launchd started successfully in a subprocess.")
    except Exception as e:
        print(f"Error running sumo-launchd.py: {e}")
        logWrapper.critical(f"Error running sumo-launchd.py: {e}")
        sys.exit()
    
    try:   
        serve(int(launchd_port))
    except Exception as e:
        print("Sumo_protocol_translator server could not start: ", e)
        
    finally:
        
        if process is not None:
            process.terminate()
            process.wait()
            print("Subprocess running SUMO is terminated.")
            logWrapper.info("Subprocess running SUMO is terminated.")

        logWrapper.debug("Exiting the sumo protocol translator server.")




       
