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

# This script took motivation from Veins project  at http://veins.car2x.org/

# import atexit
import math
# import subprocess
import sys
# import time
# import threading
# from concurrent import futures
from vehicle import Vehicle
import logWrapper as logWrapper
from typing import Dict
from typing import Optional
from shapely.geometry import Point

# sumo traci interaction imports
# import socket
# import struct
import os
import xml.etree.ElementTree as ET
# from time import sleep
# import signal

# import TraCI constants
from constants import *
from TraCIBufferWithWrapper import *


from traCI_command_interface import TraCICommandInterface
from traCI_connection import TraCIConnection
# from implementation_tester import ImplementationTester # FIXME: This should be removed later only for testing purpose

# connection: TraCIConnection
# traci_command_interface: TraCICommandInterface 


# Global variables for sumo traci interaction
# LAUNCHD_PORT = 9999

# LAUNCH_CONFIG = "erlangen.launchd.xml"
CMD_FILE_SEND = 0x75


class SumoScenarioManager:
    """
    Class to manage the SUMO scenario: Entry point for the SUMO federate and storing the state of the SUMO scenario.
    """
    def __init__(self, connection: TraCIConnection, command_interface: TraCICommandInterface):
        self._activeVehicleCount = 0        # number of vehicles, be it parking or driving
        self._drivingVehicleCount = 0       # number of driving, as reported by sumo
        self._parkingVehicleCount = 0       # number of parking vehicles, as reported by sumo
        self._subscribedVehicles = set()    # all vehicles we have already subscribed to
        self._arrivedVehicles = set()       # all vehicles arrived at their destination
        self._hosts: Dict[str, Vehicle] = {} # all vehicles or hosts manages by the scenario manager. dict of vehicleId to vehicle object
        self._local_clock_sumo = 0.0        # local clock of the sumo server
        self._connection = connection
        self._traci_command_interface = command_interface
        self.LAUNCH_CONFIG = "sumoconfig.launchd.xml"  #FIXME: This should be configurable
        # self._implementation_tester = ImplementationTester(self._local_clock_sumo, self._traci_command_interface) #FIXME: This should be removed later only for testing purpose
        logWrapper.debug(f"SumoScenarioManager initialized")

    def get_command_interface(self) -> TraCICommandInterface:
        return self._traci_command_interface
    
    def get_connection(self) -> TraCIConnection:
        return self._connection

    # sumo traci interaction functions implemntation
    def read_and_prepare_launch_config(self):
        """
        Read and prepare the launch configuration file.
        """
        with open(self.LAUNCH_CONFIG, "r") as file:
            launch_config = file.read()

        tree = ET.ElementTree(ET.fromstring(launch_config))
        root = tree.getroot()

        basedir = root.find('basedir')
        if basedir is None:
            basedir = ET.SubElement(root, 'basedir')
            basedir.set('path', os.path.dirname(os.path.abspath(self.LAUNCH_CONFIG)))

        seed = root.find('seed')
        if seed is None:
            seed = ET.SubElement(root, 'seed')
            seed.set('value', '0')         #FIXME: Seed value should be configurable and based on the run number 

        launch_config = ET.tostring(root, encoding='utf-8', method='xml').decode('utf-8')
        return launch_config


    def send_launch_config(self):
        """
        Send the launch configuration to sumo-launchd to start the simulation.
        """
    
        global CMD_FILE_SEND

      
        launch_config = self.read_and_prepare_launch_config()
        file_name = "sumo-launchd.launch.xml"     # file name understood by sumo-launchd
        file_data = launch_config

        buf = TraCIBuffer() <<  str_t(file_name)  << str_t(file_data)

        obuf, result_code = self._connection.query_traCI(CMD_FILE_SEND, buf)

        if result_code != RTYPE_OK:
            print(f"Warning: Non-OK response received for fileSend command. Received result code = : {result_code}")
            logWrapper.critical(f"Warning: Non-OK response received for fileSend command. Received result code = : {result_code}")
            sys.exit()
        logWrapper.info(f"Sent launch configuration to TraCI server.")

    


    def send_simstep_command(self, target_time:float):
        """
        Send a simulation step command to the TraCI server.
        """
        logWrapper.debug(f"Sending simStep command to TraCI server with target time = {target_time} s")
        # try:
        target_time = float(target_time)
        
            
        
        buf = TraCIBuffer() << double_t(target_time)
        obuf , result_code = self._connection.query_traCI(CMD_SIMSTEP2, buf)

        if result_code != RTYPE_OK:
            print(f"Warning: Non-OK response received for simStep command = CMD_SIMSTEP2. Received result code = : {result_code}")
            logWrapper.critical(f"Warning: Non-OK response received for simStep command = CMD_SIMSTEP2. Received result code = : {result_code}")
            sys.exit()

        number_of_subscription = obuf >> uint32_t
        

        for _ in range(number_of_subscription):
            self.process_subscription_result(obuf)
        
        

        #FIXME: remove these two lines of code later. Only for testing purpose
        # self._implementation_tester.perform_operation(target_time)
        # logWrapper.debug(f"Implementation_tester perform_operation() called for target time = {target_time} s")


        
        logWrapper.debug(f"Sent simStep command to TraCI server with target time = {target_time} s. SUMO server time = {self._local_clock_sumo} Response buffer read completely? = {obuf.eof()}. Reamining bytes to read = {obuf.get_unread_bytes_length()}   .number of subscription = {number_of_subscription}")

        logWrapper.debug(f"size of host dict = {len(self._hosts)}  ------------------")
        values = list(self._hosts.values())
        for value in values:
            logWrapper.debug(f"vehicleId = {value.get_id()} position = ({value.get_position().x}, {value.get_position().y}) edge = {value.get_edge()} speed = {value.get_speed()} angle = {value.get_angle_traci()} signal = {value.get_signal()} length = {value.get_length()} height = {value.get_height()} width = {value.get_width()} number of active vehicles = {self._activeVehicleCount} number of subscribed vehicles = {len(self._subscribedVehicles)}")
        
        





        




    # def is_socket_active(sock):
    #     try:
    #         # Try sending a zero-length message with the MSG_DONTWAIT flag
    #         sock.send(b'', socket.MSG_DONTWAIT)
    #         return True
    #     except socket.error:
    #         return False
        





    # works when InserHost is called FIXME: parameters should be configurable
    def addVehicle(self, vehicleId: str, vehicleTypeId: str, routeId: str, emitTime_st: float = 0.0, emitPosition: float = 0.0, emitSpeed: float = 0.0, emitLane: int = 0) -> bool:
            """
            Inserts a vehicle into the simulation.
            """
            variableId = ADD  # 0x80
            variableType = TYPE_COMPOUND  # 0x0F
            count = 6  # Number of items in the compound

            # Convert emitTime_st to a 32-bit integer (ms)
            if emitTime_st < 0:
                emitTime = int(round(emitTime_st))
            else:
                emitTime = int(math.floor(emitTime_st * 1000.0))

            # Build the request buffer
            cmdBuf = TraCIBuffer()
            cmdBuf << uint8_t(variableId)         # Variable ID (0x80)
            cmdBuf << str_t(vehicleId)            # Vehicle ID (e.g., "testVehicle0")
            cmdBuf << uint8_t(variableType)       # Compound type (0x0F)
            cmdBuf << uint32_t(count)              # Number of items in the compound

            # Add the compound elements
            cmdBuf << uint8_t(TYPE_STRING)        # Item 1 type
            cmdBuf << str_t(vehicleTypeId)        # Item 1: vehicleTypeId

            cmdBuf << uint8_t(TYPE_STRING)        # Item 2 type
            cmdBuf << str_t(routeId)              # Item 2: routeId

            cmdBuf << uint8_t(TYPE_INTEGER)       # Item 3 type
            cmdBuf << uint32_t(emitTime)           # Item 3: emitTime

            cmdBuf << uint8_t(TYPE_DOUBLE)        # Item 4 type
            cmdBuf << double_t(emitPosition)      # Item 4: emitPosition

            cmdBuf << uint8_t(TYPE_DOUBLE)        # Item 5 type
            cmdBuf << double_t(emitSpeed)         # Item 5: emitSpeed

            cmdBuf << uint8_t(TYPE_BYTE)          # Item 6 type
            cmdBuf << uint8_t(emitLane)           # Item 6: emitLane

            # Query the TraCI server
            try:
                obuf, result_code = self._connection.query_traCI(CMD_SET_VEHICLE_VARIABLE, cmdBuf)
            except Exception as e:
                print(f"Error while sending addVehicle query#########: {e}")
                logWrapper.debug(f"Error while sending addVehicle query: {e}")
                sys.exit()
        
            if result_code == RTYPE_OK:
                print("success   inserting vehicles -----------------")
            else:
                raise RuntimeError("Command failed with result code: {}".format(result_code))

    # works when DeleteHost is called 
    def removeVehicle(self, vehicleId: str) -> bool:
          
            """
            Removes a vehicle from the simulation.
            """
            # vehicleId = "flow0.0"
            variableId = REMOVE  # Variable ID for "remove"

            # Build the request buffer
            cmdBuf = TraCIBuffer()
            cmdBuf << uint8_t(variableId)  # Variable ID (0x81)
            cmdBuf << str_t(vehicleId)     # Vehicle ID (e.g., "testVehicle0")
            cmdBuf << uint8_t(TYPE_BYTE)   # Type: byte
            cmdBuf << uint8_t(REMOVE_VAPORIZED)  # Remove mode (0x01)
            
            result_code = None
            try:
                # Query the TraCI server
                obuf, result_code = self._connection.query_traCI(CMD_SET_VEHICLE_VARIABLE, cmdBuf)
                
                if result_code == RTYPE_OK:
                    print("success   removing vehicles -----------------")
                else:
                    raise RuntimeError("Command remove vehicles failed with result code: {}".format(result_code))

            except Exception as e:
                print(f"Error while sending removeVehicle query: {e}")
                # return False

            if result_code == RTYPE_OK:
                self._activeVehicleCount -= 1
                self._hosts.pop(vehicleId)
                self._subscribedVehicles.remove(vehicleId)
                self.unsubscribe_from_vehicle_variables(vehicleId)
                print("success   removing vehicles -----------------")
            else:
                raise RuntimeError("Command remove vehicles failed with result code: {}".format(result_code))

            # Return True if the command succeeded
            # return result_code == RTYPE_OK

    def set_vahicle_speed(self, id:str, speed:float):
        """
        Set the speed of a vehicle.
        """
        print(f"Setting speed of vehicle {id} to {speed}")
        vehicle = self._traci_command_interface.vehicle(id)
        vehicle.set_speed(speed)

    def add_polygon(self, polyId: str, polyType: str, color_red : int, color_green: int, color_blue: int, color_alpha: int, filled: bool, layer: int, points: list[Point]):
        """
        Add a polygon to the simulation.
        """
        # print(f"Adding polygon {polyId} of type {polyType} with color ({color_red}, {color_green}, {color_blue}, {color_alpha}) and filled={filled} at layer {layer} with points {points}")
        self._traci_command_interface.add_polygon(polyId, polyType, color_red, color_green, color_blue, color_alpha, filled, layer, points)

    

    
    def change_route(self, node_id: str, route_id: str, travel_time: float):
        """
        Change the route of a vehicle.
        """
        print(f"Changing route of vehicle {node_id} to {route_id} with travel time {travel_time}")
        vehicle = self._traci_command_interface.vehicle(node_id)
        vehicle.change_route(route_id, travel_time)

            
    # subscribing variable to the sumo server : -> from init_traci() in TraCIScenarioMnager.cc
    def subscribe_variables(self):
        """
        Subscribe to the desired attributes from the SUMO server. These are expected to be used in by viens for the simulation.

        """
        
        # subscribe to simulation variables # breakind down init_traci() in TraCIScenarioManager.cc
        self.subscribe_sim_variable_init()
        self.subscribe_vahicle_variable_init()
        # TODO: implement subscribe_traffic_light_variable_init(client_socket)

        logWrapper.debug(f"Subscribed to simulation variables and vehicle variables")
        

    # breakind down traci_init() in TraCIScenarioManager.cc
    def subscribe_sim_variable_init(self):
        """
        Initialize the simulation variable subscription.
        """
        version_config = self._traci_command_interface.get_version_config()
        #   subscribe to list of departed and arrived vehicles, as well as simulation time
        beginTime = 0
        endTime = 9223372.036854775807   # 9223372.036854775807 #FIXME: received from veins max sim time value
        objectId = ""
        variables = []
        variables.append(VAR_DEPARTED_VEHICLES_IDS)
        variables.append(VAR_ARRIVED_VEHICLES_IDS)
        variables.append(version_config.get_time_step_cmd())
        
        if version_config.get_api_version() >= 18:
            variables.append(VAR_COLLIDING_VEHICLES_IDS)

        variables.append(VAR_TELEPORT_STARTING_VEHICLES_IDS)
        variables.append(VAR_TELEPORT_ENDING_VEHICLES_IDS)
        variables.append(VAR_PARKING_STARTING_VEHICLES_IDS)
        variables.append(VAR_PARKING_ENDING_VEHICLES_IDS)
        
        variableNumber = len(variables)

        buf1 = TraCIBuffer()
        buf1 << simtime_t(beginTime) << simtime_t(endTime) << str_t(objectId) << uint8_t(variableNumber)


        # print(f"beingTime = {beginTime}, endTime = {endTime}, objectId = {objectId}, variableNumber = {variableNumber}, variables = {variables}")
        # sys.exit()
        for variable in variables:
            buf1 << uint8_t(variable)

        obuf, result_code = self._connection.query_traCI(CMD_SUBSCRIBE_SIM_VARIABLE, buf1)

        if result_code != RTYPE_OK:
            print(f"Warning: Non-OK response received for subscribe_SIM_VARIABLE command. Received result code = : {result_code}")
            logWrapper.critical(f"Warning: Non-OK response received for subscribe_SIM_VARIABLE command in subscribe_variables() . Received result code = : {result_code}")
            sys.exit()

        
        self.process_subscription_result(obuf)
        # print(f"Subscribed to variables all buf processed? = : {obuf.eof()}")
        assert obuf.eof(), "Buffer not processed completely while processing response to subscribe_SIM_VARIABLE command"

        
    # subscribe to list of vehicle ids specified in the ID_LIST veicle ids
    def subscribe_vahicle_variable_init(self):
        beginTime = 0
        endTime = 9223372.036854775807    #FIXME: received from veins max sim time value taken from veins max sim time value
        objectId = ""
        variableNumber = 1
        variable1 = ID_LIST

        buf = TraCIBuffer() << simtime_t(beginTime) << simtime_t(endTime) << str_t(objectId) << uint8_t(variableNumber) << uint8_t(variable1)
        
        obuf, result_code = self._connection.query_traCI(CMD_SUBSCRIBE_VEHICLE_VARIABLE, buf)

        if result_code != RTYPE_OK:
            print(f"Warning: Non-OK response received for subscribe vehicle vairable command. Received result code = 0x{result_code:02x}")
            logWrapper.critical(f"Warning: Non-OK response received for subscribe vehicle vairable command. Received result code = 0x{result_code:02x}")
            sys.exit()

        self.process_subscription_result(obuf)
        assert obuf.eof(), "Buffer not processed completely while processing response to CMD_SUBSCRIBE_VEHICLE_VARIABLE command"


    def process_subscription_result(self, buf: TraCIBuffer):
        """
        Processing the subscription result from the TraCI server. Called after every subscription command and also after execution of every simulation step.
        """
        cmdLength_resp = buf >> uint8_t
        CmdLengthExt_repp = buf >> uint32_t
        commandId_resp = buf >> uint8_t
        objectId_resp = buf >> str_t

        if commandId_resp == RESPONSE_SUBSCRIBE_VEHICLE_VARIABLE:
            self.process_vehicle_subscription(objectId_resp, buf)
        elif commandId_resp == RESPONSE_SUBSCRIBE_SIM_VARIABLE:
            # print("Received response for sim subscription")
            self.process_sim_subscription(objectId_resp, buf)
        elif commandId_resp == RESPONSE_SUBSCRIBE_TL_VARIABLE:
            self.process_traffic_light_subscription(objectId_resp, buf)
        else:
            raise RuntimeError("Received unhandled subscription result")
        
        # raise RuntimeError("Testing purpose")

    def process_vehicle_subscription(self, objectId:str , buf:TraCIBuffer):
        """
        Process the vehicle subscription result from the TraCI server. 
        """
        
        isSubscribed = objectId in self._subscribedVehicles
        px = 0.0
        py = 0.0
        edge = ""
        speed = 0.0
        angle_traci = 0.0
        signals = 0
        length = 0.0
        height = 0.0
        width = 0.0
        numRead = 0

        variableNumber_reps = buf >> uint8_t
        for i in range(variableNumber_reps):
            variable1_resp = buf >> uint8_t
            isOkay = buf >> uint8_t
            if isOkay != RTYPE_OK:
                varType = buf >> uint8_t
                assert varType == TYPE_STRING, f"Expected varType to be TYPE_STRING, but got 0x{varType:02x}"
                errmsg = buf >> str_t
                if isSubscribed:
                    if isOkay == RTYPE_NOTIMPLEMENTED:
                        raise RuntimeError(f'TraCI server reported subscribing to vehicle variable 0x{variable1_resp:02x} not implemented ("{errmsg}"). Might need newer version.')
                    raise RuntimeError(f'TraCI server reported error subscribing to vehicle variable 0x{variable1_resp:02x} ("{errmsg}").')
                
            elif variable1_resp == ID_LIST:
                varType = buf >> uint8_t
                assert varType == TYPE_STRINGLIST, f"Expected varType to be TYPE_STRINGLIST, but got 0x{varType:02x}"
                count = buf >> uint32_t
                logWrapper.debug(f"TraCI reports {count} vehicles in ID_LIST subscription processing")
                #FIXME: chaeck this arrest later
                # assert count == self._activeVehicleCount, f"Expected vehcile count to be activeVehicleCount= {self._activeVehicleCount}, but got count= {count}"

                driving_vehicles = set()
                for _ in range(count):
                    idstring = buf >> str_t
                    driving_vehicles.add(idstring)

                # check for vehicles that need subscribing to
                need_subscribe = driving_vehicles - self._subscribedVehicles
                for vehicle_id in need_subscribe:
                    self._subscribedVehicles.add(vehicle_id)
                    self.subscribe_to_vehicle_variables(vehicle_id)  #TODO: implement this function

                # check for vehicles that need unsubscribing from
                needUnsubscribe = self._subscribedVehicles - driving_vehicles
                for vehicle_id in needUnsubscribe:
                    self._subscribedVehicles.remove(vehicle_id)
                    self.unsubscribe_from_vehicle_variables(vehicle_id) #TODO: implement this function

            elif variable1_resp == VAR_POSITION:
                varType = buf >> uint8_t
                assert varType == POSITION_2D, f"Expected varType to be POSITION_2D, but got 0x{varType:02x}"
                px = buf >> double_t
                py = buf >> double_t
                numRead += 1
                # logWrapper.debug(f"TraCI reports vehicle position as: ({px}, {py})")

            elif variable1_resp == VAR_ROAD_ID:
                varType = buf >> uint8_t
                assert varType == TYPE_STRING, f"Expected varType to be TYPE_STRING, but got 0x{varType:02x}"
                edge = buf >> str_t
                numRead += 1
                # logWrapper.debug(f"TraCI reports vehicle road ID as: {edge}")

            elif variable1_resp == VAR_SPEED:
                varType = buf >> uint8_t
                assert varType == TYPE_DOUBLE, f"Expected varType to be TYPE_DOUBLE, but got 0x{varType:02x}"
                speed = buf >> double_t
                numRead += 1
                # logWrapper.debug(f"TraCI reports vehicle speed as: {speed}")
            elif variable1_resp == VAR_ANGLE:
                varType = buf >> uint8_t
                assert varType == TYPE_DOUBLE, f"Expected varType to be TYPE_DOUBLE, but got 0x{varType:02x}"
                angle_traci = buf >> double_t
                numRead += 1
            elif variable1_resp == VAR_SIGNALS:
                varType = buf >> uint8_t
                assert varType == TYPE_INTEGER, f"Expected varType to be TYPE_INTEGER, but got 0x{varType:02x}"
                signals = buf >> uint32_t   #FIXME: veins uses int here, but we are using uint32_t type to cast the vaue. Check if it is correct
                numRead += 1

            elif variable1_resp == VAR_LENGTH:
                varType = buf >> uint8_t
                assert varType == TYPE_DOUBLE, f"Expected varType to be TYPE_DOUBLE, but got 0x{varType:02x}"
                length = buf >> double_t
                numRead += 1
            elif variable1_resp == VAR_HEIGHT:
                varType = buf >> uint8_t
                assert varType == TYPE_DOUBLE, f"Expected varType to be TYPE_DOUBLE, but got 0x{varType:02x}"
                height = buf >> double_t
                numRead += 1
            elif variable1_resp == VAR_WIDTH:
                varType = buf >> uint8_t
                assert varType == TYPE_DOUBLE, f"Expected varType to be TYPE_DOUBLE, but got 0x{varType:02x}"
                width = buf >> double_t
                numRead += 1
            #----- '''Ignoring step of veins "else if (ignoreUnknownSubscriptionResults): we are not implementing this-------'''
            else:
                
                raise RuntimeError(f"Received unhandled variable whicle processing vehicle subscription: 0x{variable1_resp:02x}")
        # bail out if we didn't want to receive these subscription results
        if not isSubscribed:
            return
        # make sure we got updates for all attributes
        if numRead != 8:
            logWrapper.warning(f"Received {numRead} vehicle variables or attributes , expected attributes = 8")
            return
        # FIXME: some veins steps are missing and should be handles in the veins itself: LIke whether unEquiped or not or !ROI then it should be deleted from manged modules also from the host disctionary from here also it is now missing

        isVehicleMoudlePresent = objectId in self._hosts

        if not isVehicleMoudlePresent:
            logWrapper.debug(f"######vehich is not in host quue. Adding vehicle {objectId} position to ({px}, {py})")
            self.add_managed_host(objectId, px, py, edge, speed, angle_traci, signals, length, height, width) #TODO: implement this function

        else:
            logWrapper.debug(f"######vehich is already in host quue. Updating vehicle {objectId} position to ({px}, {py})")
            # update the vehicle object in the hosts dictionary
            self.update_managed_host_position(objectId, px, py, edge, speed, angle_traci, signals, length, height, width) 
            

    def add_managed_host(self, vehicleId:str, px:float, py:float, edge:str, speed:float, angle_traci:float, signals:int, length:float, height:float, width:float):
        """
        Add a managed host. inserting the vehicle object in the hosts dictionary
        """
        self._hosts[vehicleId] = Vehicle(vehicleId, px, py, edge, speed, angle_traci, signals, length, height, width)

    def update_managed_host_position(self, vehicleId:str, px:float, py:float, edge:str, speed:float, angle_traci:float, signals:int, length:float, height:float, width:float):
        """
        Update a managed host. Update the vehicle object in the hosts dictionary
        """
        self._hosts[vehicleId].set_position(px,py) 
        self._hosts[vehicleId].set_edge(edge)
        self._hosts[vehicleId].set_speed(speed)
        self._hosts[vehicleId].set_angle_traci(angle_traci)
        self._hosts[vehicleId].set_signal(signals)
        self._hosts[vehicleId].set_length(length)
        self._hosts[vehicleId].set_height(height)
        self._hosts[vehicleId].set_width(width)


            

    # Perform simular action as veins' subscribeToVehicleVariables() function
    def subscribe_to_vehicle_variables(self, vehicleId:str):    
        """
        Mimic veins' subscribeToVehicleVariables() function
        """
        beginTime = 0
        endTime = 9223372.036854775807    #FIXME: received from veins max sim time value taken from veins max sim time value
        objectId = vehicleId
        variables = []
        variables.append(VAR_POSITION)
        variables.append(VAR_ROAD_ID)
        variables.append(VAR_SPEED)
        variables.append(VAR_ANGLE)
        variables.append(VAR_SIGNALS)
        variables.append(VAR_LENGTH)
        variables.append(VAR_HEIGHT)
        variables.append(VAR_WIDTH)
        variableNumber = len(variables)
        
        buf1= TraCIBuffer()
        buf1 << simtime_t(beginTime) << simtime_t(endTime) << str_t(objectId) << uint8_t(variableNumber)
        for variable in variables:
            buf1 << uint8_t(variable)
        
        obuf, result_code = self._connection.query_traCI(CMD_SUBSCRIBE_VEHICLE_VARIABLE, buf1)
        self.process_subscription_result(obuf)
        assert obuf.eof(), "Buffer not processed completely while processing response to CMD_SUBSCRIBE_VEHICLE_VARIABLE command"


    # Perform simular action as veins' unsubscribeFromVehicleVariables() function
    def unsubscribe_from_vehicle_variables(self, vehicleId:str):    #TODO: implement this function
        """
        Mimic veins' unsubscribeFromVehicleVariables() function
        """
        beginTime = 0
        endTime = 9223372.036854775807    #FIXME: received from veins max sim time value taken from veins max sim time value
        objectId = vehicleId
        variableNumber =0

        buf1= TraCIBuffer()
        buf1 << simtime_t(beginTime) << simtime_t(endTime) << str_t(objectId) << uint8_t(variableNumber)

        obuf, result_code = self._connection.query_traCI(CMD_SUBSCRIBE_VEHICLE_VARIABLE, buf1)
        assert obuf.eof(), "Buffer not processed completely while processing response to CMD_SUBSCRIBE_VEHICLE_VARIABLE command"




    def process_sim_subscription(self, objectId:str, buf:TraCIBuffer):
        """
        Process the simulation subscription result from the TraCI server.
        """
        version_config = self._traci_command_interface.get_version_config()
        variableNumber_reps = buf >> uint8_t

        for i in range(variableNumber_reps):
            variable1_resp = buf >> uint8_t
            isOkay = buf >> uint8_t
            if isOkay != RTYPE_OK:
                varType = buf >> uint8_t
                assert varType == TYPE_STRING, f"Expected varType to be TYPE_STRING, but got {varType}"
                description = buf >> str_t
                if isOkay == RTYPE_NOTIMPLEMENTED:
                    raise RuntimeError(f'TraCI server reported subscribing to variable 0x{variable1_resp:02x} not implemented ("{description}"). Might need newer version.')
                raise RuntimeError(f'TraCI server reported error subscribing to variable 0x{variable1_resp:02x} ("{description}").') 
            
            if variable1_resp == VAR_DEPARTED_VEHICLES_IDS:
                varType = buf >> uint8_t
                assert varType == TYPE_STRINGLIST, f"Expected varType to be TYPE_STRINGLIST, but got 0x{varType:02x}"
                count = buf >> uint32_t
                logWrapper.debug(f"TraCI reports {count} departed vehicles")

                for j in range (count):
                    id_string = buf >> str_t # not being added to any list just like veins added in processVehicleSubscription#TODO: you can see the list of ids

                self._activeVehicleCount += count
                self._drivingVehicleCount += count

            elif variable1_resp == VAR_ARRIVED_VEHICLES_IDS:
                varType = buf >> uint8_t
                assert varType == TYPE_STRINGLIST, f"Expected varType to be TYPE_STRINGLIST, but got 0x{varType:02x}"
                count = buf >> uint32_t
                logWrapper.debug(f"TraCI reports {count} arrived vehicles")
                for j in range(count):
                    id_string = buf >> str_t
                    if id_string in self._subscribedVehicles:
                        self._subscribedVehicles.remove(id_string)
                        self._hosts.pop(id_string) # removing from the hosts dictionary it contains all the manges vehicle instalces and are send to MW
                        self._arrivedVehicles.add(id_string)  # Keeping record of arrived vehicles
                        # no unsubscription via TraCI possible/necessary as of SUMO 1.0.0 (the vehicle has arrived)

                    #TODO: At this point, veins calls the deleteManagedMoudle to delete the object from the simulation
                    #TODO: based on condition is also turns the value of autoSHutdownTriggered value to true which is not applicable here 
                    
                self._activeVehicleCount -= count
                self._drivingVehicleCount -= count
            
            elif variable1_resp == VAR_TELEPORT_STARTING_VEHICLES_IDS:
                varType = buf >> uint8_t
                assert varType == TYPE_STRINGLIST, f"Expected varType to be TYPE_STRINGLIST, but got 0x{varType:02x}"
                count = buf >> uint32_t
                logWrapper.debug(f"TraCI reports {count}  vehicles starting to teleport")
                for j in range(count):
                    id_string = buf >> str_t
                    # FIXME: At this point veins deletes the module from the siulation by calling deleteManagedModule(not applicable here) but here it does not remove the ids form the subscriqbedVehicles list. Don't know why?

                self._activeVehicleCount -= count
                self._drivingVehicleCount -= count 
            
            elif variable1_resp == VAR_TELEPORT_ENDING_VEHICLES_IDS:
                varType = buf >> uint8_t
                assert varType == TYPE_STRINGLIST, f"Expected varType to be TYPE_STRINGLIST, but got 0x{varType:02x}"
                count = buf >> uint32_t
                logWrapper.debug(f"TraCI reports {count} vehicles ending teleport")
                for j in range(count):
                    id_string = buf >> str_t
                    # comment from veins: "adding modules is handled on the fly when entering/leaving the ROI" May be this is the reason that it was not removed from the subscribedVehicles list in the previous case
                
                self._activeVehicleCount += count
                self._drivingVehicleCount += count    

            elif variable1_resp == VAR_PARKING_STARTING_VEHICLES_IDS:
                varType = buf >> uint8_t
                assert varType == TYPE_STRINGLIST, f"Expected varType to be TYPE_STRINGLIST, but got 0x{varType:02x}"
                count = buf >> uint32_t
                logWrapper.debug(f"TraCI reports {count} vehicles starting to park")
                for j in range(count):
                    id_string = buf >> str_t
                    # TODO: veins changes the parking state to true in the mobility module of the vehicle, but here it is not applicable. Need to pass this info to veins later

                self._parkingVehicleCount += count
                self._drivingVehicleCount -= count

            elif variable1_resp == VAR_PARKING_ENDING_VEHICLES_IDS:
                varType = buf >> uint8_t
                assert varType == TYPE_STRINGLIST, f"Expected varType to be TYPE_STRINGLIST, but got 0x{varType:02x}"
                count = buf >> uint32_t
                logWrapper.debug(f"TraCI reports {count} vehicles ending parking")
                for j in range(count):
                    id_string = buf >> str_t
                    # TODO: veins changes the parking state to false in the mobility module of the vehicle, but here it is not applicable. Need to pass this info to veins later

                self._parkingVehicleCount -= count
                self._drivingVehicleCount += count

            elif variable1_resp == version_config.get_time_step_cmd():
                varType = buf >> uint8_t
                assert varType == version_config.get_time_type(), f"Expected varType to be Time_type= {version_config.get_time_type()}, but got 0x{varType:02x}"
                server_time_step = buf >> simtime_t
                self._local_clock_sumo = server_time_step
                logWrapper.debug(f"TraCI reports current simulation time step as: {server_time_step} s")

                #FIXME: veins compares omnet time with sumo's time IMPORTNT: WE SHOULD DO THE SAME WITH MIDDLEWARE TIME
                '''# "simtime_t omnetTimestep = simTime(); ASSERT(omnetTimestep == serverTimestep)";'''

            elif variable1_resp == VAR_COLLIDING_VEHICLES_IDS:
                varType = buf >> uint8_t
                assert varType == TYPE_STRINGLIST, f"Expected varType to be TYPE_STRINGLIST, but got 0x{varType:02x}"
                count = buf >> uint32_t
                logWrapper.debug(f"TraCI reports {count} colliding vehicles")
                for j in range(count):
                    id_string = buf >> str_t
                    # FIXME: veins finds the mobility module of the vehicle and sets the collision flag to true, but here it is not applicable. PASS this info to VEins later
            else:
                raise RuntimeError(f"Received unhandled variable: 0x{variable1_resp:02x}. Veins: \"Received unhandled sim subscription result\"")

            
                

                    


                



        
        

    def process_traffic_light_subscription(self, objectId:str, buf:TraCIBuffer):
        # Implementation for processing traffic light subscription
        pass

