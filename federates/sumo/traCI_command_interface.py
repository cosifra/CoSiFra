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

"""
Vehciles control commands for SUMO
"""
import sys
import logWrapper as logWrapper
from typing import Optional, Tuple
# from traCI_connection import query_traCI
from traCI_connection import TraCIConnection
from TraCIBufferWithWrapper import TraCIBuffer, uint8_t, uint32_t, str_t, double_t
from constants import *
from shapely.geometry import Point


class TraCICommandInterface:
    def __init__(self, connection: TraCIConnection):
        self._connection = connection
        self._version_config : Optional['TraCICommandInterface.VersionConfig'] = None
        

    def get_api_version(self):
        obuf:TraCIBuffer
        obuf, result_code = self._connection.query_traCI(CMD_GETVERSION, TraCIBuffer())
        
        if result_code != RTYPE_OK:
            print(f"Warning: Non-OK response received for getVersion command. Received result code = : {result_code}")
            logWrapper.critical(f"Warning: Non-OK response received for getVersion command. Received result code = : {result_code}")
            sys.exit()

        cmd_length = obuf >> uint8_t
        command_resp = obuf >> uint8_t
        if command_resp != CMD_GETVERSION:
            logWrapper.critical(f"Received getVersion response: {command_resp}")
            sys.exit()

        api_version = obuf >> uint32_t
        server_version = obuf >> str_t

        # print(f" reports API version=  {api_version} TraCI server = {server_version} vlaue of eof() = {obuf.eof()}" )
        logWrapper.info(f" get_version() is called, reports API version=  {api_version} TraCI server = {server_version}" )

        return api_version    #FIXME: veins returs both the api and server version, but we are returning only api version

    def get_version_config(self):
        return self._version_config
    
    def get_network_boundaries(self)-> Tuple[Point, Point]:
        obuf:TraCIBuffer
        obuf, result_code = self._connection.query_traCI(CMD_GET_SIM_VARIABLE, TraCIBuffer()<<uint8_t(VAR_NET_BOUNDING_BOX)<<str_t("sim0"))
        if result_code != RTYPE_OK:
            logWrapper.error(f"Error in getting network boundaries")
            sys.exit()
        
        cmdLength_resp = obuf >> uint8_t
        commandId_reps = obuf >> uint8_t
        if commandId_reps != RESPONSE_GET_SIM_VARIABLE:
            logWrapper.error(f"Expected response command id = {RESPONSE_GET_SIM_VARIABLE}, but received = {commandId_reps}")
            sys.exit()
        
        varId_resp = obuf >> uint8_t
        if varId_resp != VAR_NET_BOUNDING_BOX:
            logWrapper.error(f"Expected variable id = {VAR_NET_BOUNDING_BOX}, but received = {varId_resp}")
            sys.exit()
        simId = obuf >> str_t
        typeId_resp = obuf >> uint8_t
        if typeId_resp != self.get_version_config().get_net_boundary_type():
            logWrapper.error(f"Expected type id = {self.get_version_config().get_net_boundary_type()}, but received = {typeId_resp}")
            sys.exit()
        
        if self.get_version_config().get_net_boundary_type() == TYPE_POLYGON:
            # Polygons can have an arbitrary number of tuples, so check that it is actually 2
            npoints = obuf >> uint8_t
            if npoints != 2:
                logWrapper.error(f"Expected 2 points for net boundary polygon, but received {npoints}")
                sys.exit()

        x1 = obuf >> double_t
        y1 = obuf >> double_t
        x2 = obuf >> double_t
        y2 = obuf >> double_t
        assert obuf.eof(), "Response buffer has data remaining in get_network_boundaries"
        logWrapper.debug(f"Network boundaries are: ({x1}, {y1}) and ({x2}, {y2})")
        
        return Point(x1, y1), Point(x2, y2)
        
    def add_polygon(self, polyId, polyType, color_red, color_green, color_blue, color_alpha, filled, layer, points):
        p = TraCIBuffer()
        p << uint8_t(ADD) << str_t(polyId) << uint8_t(TYPE_COMPOUND) << uint32_t(5)
        p << uint8_t(TYPE_STRING) << str_t(polyType) \
            << uint8_t(TYPE_COLOR) << uint8_t(color_red) << uint8_t(color_green) \
            << uint8_t(color_blue) << uint8_t(color_alpha) 
        p << uint8_t(TYPE_UBYTE) << uint8_t(filled) 
        p << uint8_t(TYPE_INTEGER) << uint32_t(layer)  
        p << uint8_t(TYPE_POLYGON) 
        p.write_byte_or_full(len(points))  # Write the number of points as uint8_t or uint32_t based on the version
        # uint32_t(len(points))
        for point in points:
            p << double_t(point.x) << double_t(point.y)
        
        obuf, result_code = self._connection.query_traCI(CMD_SET_POLYGON_VARIABLE, p)
        if result_code != RTYPE_OK:
            logWrapper.error(f"Error in adding polygon with id {polyId}", True)
            sys.exit()
        

    def vehicle(self, node_id):
        return self.Vehicle(self, node_id)

    def road(self, road_id):
        return self.Road(self, road_id)

    def lane(self, lane_id):
        return self.Lane(self, lane_id)

    def trafficlight(self, traffic_light_id):
        return self.Trafficlight(self, traffic_light_id)

    def lane_area_detector(self, lane_area_detector_id):
        return self.LaneAreaDetector(self, lane_area_detector_id)

    def polygon(self, poly_id):
        return self.Polygon(self, poly_id)
    
    def get_polygon_ids(self)-> list[str]:
        return self.generic_get_string_list(CMD_GET_POLYGON_VARIABLE, "", ID_LIST, RESPONSE_GET_POLYGON_VARIABLE)
        

    def poi(self, poi_id):
        return self.Poi(self, poi_id)

    def junction(self, junction_id):
        return self.Junction(self, junction_id)

    def route(self, route_id):
        return self.Route(self, route_id)

    def vehicle_type(self, type_id):
        return self.VehicleType(self, type_id)

    def gui_view(self, view_id):
        return self.GuiView(self, view_id)
    
    class VersionConfig:
        def __init__(self, version, time_type, net_boundary_type, time_step_cmd):
            self.version = version
            self.time_type = time_type
            self.net_boundary_type = net_boundary_type
            self.time_step_cmd = time_step_cmd

        def get_api_version(self):
            return self.version
        def get_time_type(self):
            return self.time_type
        def get_net_boundary_type(self):
            return self.net_boundary_type
        def get_time_step_cmd(self):
            return self.time_step_cmd
        
    def set_api_version(self, api_version):
        # Define the version configurations
        logWrapper.debug(f"Set_API_version() is called api version = {api_version}")
        version_configs = {
            21: self.VersionConfig(21, TYPE_DOUBLE, TYPE_POLYGON, VAR_TIME),  # since SUMO 1.19.0
            20: self.VersionConfig(20, TYPE_DOUBLE, TYPE_POLYGON, VAR_TIME),  # since SUMO 1.2.0
            19: self.VersionConfig(19, TYPE_DOUBLE, TYPE_POLYGON, VAR_TIME),  # since SUMO 1.1.0
            18: self.VersionConfig(18, TYPE_DOUBLE, TYPE_POLYGON, VAR_TIME),  # since SUMO 1.0.0
            17: self.VersionConfig(17, TYPE_INTEGER, TYPE_BOUNDINGBOX, VAR_TIME_STEP),  # since SUMO 0.32.0
            16: self.VersionConfig(16, TYPE_INTEGER, TYPE_BOUNDINGBOX, VAR_TIME_STEP),  # since SUMO 0.31.0
            15: self.VersionConfig(15, TYPE_INTEGER, TYPE_BOUNDINGBOX, VAR_TIME_STEP),  # since SUMO 0.30.0
        }
        if api_version not in version_configs:
            logWrapper.error(f"Version {api_version} not supported only sumo versions 15, 16, 17, 18, 19, 20, 21 are supported")
            sys.exit()
        # return version_configs.get(api_version, None)
        self._version_config = version_configs.get(api_version, None)
        logWrapper.debug(f"Set API version is called api version = {api_version} time type = {self._version_config.get_time_type()} net boundary type = {self._version_config.get_net_boundary_type()} time step command = {self._version_config.get_time_step_cmd()}")
    
    def get_version_config(self):
        return self._version_config
    
    # Getting lane ids for drawing lanes
    def get_lane_ids(self) -> list[str]:
        return self.generic_get_string_list(CMD_GET_LANE_VARIABLE, "", ID_LIST, RESPONSE_GET_LANE_VARIABLE)
    
    def generic_get_string_list(self, commandId: uint8_t, objectId: str, variableId: uint8_t, responseId: uint8_t) -> list[str]:
        resultTypeId = TYPE_STRINGLIST
        res: list[str] = []
        buf = TraCIBuffer() << uint8_t(variableId) << str_t(objectId)
        obuf, result_code = self._connection.query_traCI(commandId, buf)
        if result_code != RTYPE_OK:
            logWrapper.error(f"Error in generic_get_string_list while processing command = 0x{commandId:02x} for object = {objectId}")
            print(f"Error in generic_get_string_list while processing command = 0x{commandId:02x} for object = {objectId}")
            sys.exit()
        
        cmd_length = obuf >> uint8_t
        if cmd_length == 0:
            cmd_lengthx = obuf >> uint32_t
        
        commandId_r = obuf >> uint8_t
        assert commandId_r == responseId, f"Expected responseId = 0x{responseId:02x}, but received responseId = 0x{commandId_r:02x}"
        var_id = obuf >> uint8_t
        assert var_id == variableId, f"Expected variableId = 0x{variableId:02x}, but received variableId = 0x{var_id:02x}"
        objectId_r = obuf >> str_t
        assert objectId_r == objectId, f"Expected objectId = {objectId}, but received objectId = {objectId_r}"
        resType_r = obuf >> uint8_t
        assert resType_r == resultTypeId, f"Expected resultTypeId = 0x{resultTypeId:02x}, but received resultTypeId = 0x{resType_r:02x}"
        count = obuf >> uint32_t
        for _ in range(count):
            res.append(obuf >> str_t)
        
        assert obuf.eof(), "Response buffer has data remaining in generic_get_string_list"
        return res
    
    def generic_get_string(self, commandId: uint8_t, objectId: str, variableId: uint8_t, responseId: uint8_t)-> str:
        resultTypeId = TYPE_STRING
        res: str
        buf, result_code = self._connection.query_traCI(commandId, TraCIBuffer() << uint8_t(variableId) << str_t(objectId) )

        if result_code != RTYPE_OK:
            logWrapper.error(f"Error in generic_get_string while processing command = 0x{commandId:02x}, received result_code  = 0x{result_code:02x}")
            print(f"Error in generic_get_string while processing command = 0x{commandId:02x}, received result_code = 0x{result_code}")
            sys.exit()
        
        cmdLength = buf >> uint8_t
        if cmdLength == 0:
            cmdLengthx = buf >> uint32_t
        commandId_r = buf >> uint8_t
        assert commandId_r == responseId, f"Expected responseId = 0x{responseId:02x}, but received responseId = 0x{commandId_r:02x}"
        varId = buf >> uint8_t
        assert varId == variableId, f"Expected variableId = 0x{variableId:02x}, but received variableId = 0x{varId:02x}"
        objectId_r = buf >> str_t
        assert objectId_r == objectId, f"Expected objectId = {objectId}, but received objectId = {objectId_r}"
        resTypr_r = buf >> uint8_t
        assert resTypr_r == resultTypeId, f"Expected resultTypeId = 0x{resultTypeId:02x}, but received resultTypeId = 0x{resTypr_r:02x}"
        res = buf >> str_t
        assert buf.eof(), "Response buffer has data remaining in generic_get_string"
        
        return res
    

    def generic_get_coord_list(self, commandId: uint8_t, objectId: str_t, variableId: uint8_t, responseId: uint8_t)-> list[Point]:
        resultTypeId = TYPE_POLYGON
        res: list[Point] = []

        buf, result_code = self._connection.query_traCI(commandId, TraCIBuffer() << uint8_t(variableId) << str_t(objectId))

        if result_code != RTYPE_OK:
            logWrapper.error(f"Error in generic_get_coord_list while processing command = 0x{commandId:02x}, received result_code = 0x{result_code:02x}")
            print(f"Error in generic_get_coord_list while processing command = 0x{commandId:02x}, received result_code = 0x{result_code}")
            sys.exit()
        
        cmdLength = buf >> uint8_t
        if cmdLength == 0:
            cmdLengthx = buf >> uint32_t
        
        commandId_r = buf >> uint8_t
        assert commandId_r == responseId, f"Expected responseId = 0x{responseId:02x}, but received responseId = 0x{commandId_r:02x}"
        varId = buf >> uint8_t
        assert varId == variableId, f"Expected variableId = 0x{variableId:02x}, but received variableId = 0x{varId:02x}"
        objectId_r = buf >> str_t
        assert objectId_r == objectId, f"Expected objectId = {objectId}, but received objectId = {objectId_r}"
        resType_r = buf >> uint8_t
        assert resType_r == resultTypeId, f"Expected resultTypeId = 0x{resultTypeId:02x}, but received resultTypeId = 0x{resType_r:02x}"

        count = buf.read_byte_or_full()
        for _ in range(count):
            x = buf >> double_t
            y = buf >> double_t
            res.append(Point(x, y))

        assert buf.eof(), "Response buffer has data remaining in generic_get_coord_list"
        return res




        

    class Vehicle:
        def __init__(self, traci_cmd_intf, node_id):
            self._traci_cmd_intf = traci_cmd_intf
            self._nodeId = node_id
            self._connection = traci_cmd_intf._connection

        def set_speed_mode(self, bitset: int) -> None:
            variableId = VAR_SPEEDSETMODE
            variableType = TYPE_INTEGER
            buf = TraCIBuffer()
            buf << uint8_t(variableId) << str_t(self._nodeId) << uint8_t(variableType) << uint32_t(bitset)
            obuf, result_code = self._connection.query_traCI(CMD_SET_VEHICLE_VARIABLE, buf)
            if result_code != RTYPE_OK:
                logWrapper.error(f"Error in setting speed mode for vehicle {self._nodeId}")
                sys.exit()
            assert obuf.eof(), "Response buffer has data remaining"

        def set_speed(self, speed: float) -> None:
            variableID = VAR_SPEED
            variableType = TYPE_DOUBLE
            buf = TraCIBuffer()
            buf << uint8_t(variableID) << str_t(self._nodeId) <<uint8_t(variableType) << double_t(speed)
            obuf, result_code = self._connection.query_traCI(CMD_SET_VEHICLE_VARIABLE, buf)
            if result_code != RTYPE_OK:
                logWrapper.error(f"Error in setting speed for vehicle {self._nodeId}")
                sys.exit()
            logWrapper.debug(f"Set speed of vehicle {self._nodeId} to {speed} m/s ^^^^^^^^^^^^^^")
            assert obuf.eof(), "Response buffer has data remaining"

        def get_color(self):
            pass

        def set_max_speed(self, speed) -> None:
            variableID = VAR_MAXSPEED
            variableType = TYPE_DOUBLE
            buf = TraCIBuffer()
            buf << uint8_t(variableID) << str_t(self._nodeId) <<uint8_t(variableType) << double_t(speed)
            obuf, result_code = self._connection.query_traCI(CMD_SET_VEHICLE_VARIABLE, buf)
            if result_code != RTYPE_OK:
                logWrapper.error(f"Error in setting max speed for vehicle {self._nodeId}")
                sys.exit()
            logWrapper.debug(f"Set max speed of vehicle {self._nodeId} to {speed} m/s ^^^^^^^^^^^^^^")
            assert obuf.eof(), "Response buffer has data remaining"
            

        def slow_down(self, speed: float, time: float)  -> None:
            variableId = CMD_SLOWDOWN
            variableType = TYPE_COMPOUND
            count = 2
            # TODO: implement this after replacing sumo_get_version to its right place
            pass

        def new_route(self, road_id: str) -> None:
            variableId = LANE_EDGE_ID
            variableType = TYPE_STRING
            buf = TraCIBuffer()
            buf << uint8_t(variableId) << str_t(self._nodeId) << uint8_t(variableType) << str_t(road_id)
            obuf, result_code = self._connection.query_traCI(CMD_SET_VEHICLE_VARIABLE, buf) 
            if result_code != RTYPE_OK:
                logWrapper.error(f"Error in setting new route for vehicle {self._nodeId}")
                sys.exit()
            assert obuf.eof(), "Response buffer has data remaining"
            

        def set_parking(self):
            pass

        def get_road_id(self):
            pass

        def get_lane_id(self):
            #getting  lane id

            pass

        def get_max_speed(self):
            pass

        def get_lane_position(self):
            pass

        def get_planned_road_ids(self):
            pass

        def get_route_id(self):
            pass

        def change_route(self, road_id: str, travel_time: float) -> None:
            if travel_time >= 0:
                variable_id : uint8_t = VAR_EDGE_TRAVELTIME
                variable_type : uint8_t = TYPE_COMPOUND
                count : uint32_t = 2
                edge_id_type : uint8_t = TYPE_STRING
                edge_id : str_t = road_id
                new_time_type : uint8_t = TYPE_DOUBLE
                new_time : double_t = travel_time
                
                obuf, result_code = self._connection.query_traCI(CMD_SET_VEHICLE_VARIABLE, TraCIBuffer() << uint8_t(variable_id) << str_t(self._nodeId) << uint8_t(variable_type) << uint32_t(count) << uint8_t(edge_id_type) << str_t(edge_id) << uint8_t(new_time_type) << double_t(new_time)) 
                if result_code != RTYPE_OK:
                    logWrapper.error(f"Error in changing route for vehicle {self._nodeId}")
                    sys.exit("Error in changing route for vehicle {self._nodeId}")
                assert obuf.eof(), "Response buffer has data remaining"
            
            else:
                variable_id : uint8_t = VAR_EDGE_TRAVELTIME
                variable_type : uint8_t = TYPE_COMPOUND
                count : uint32_t = 1
                edge_id_type : uint8_t = TYPE_STRING
                edge_id : str_t = road_id
                
                obuf, result_code = self._connection.query_traCI(CMD_SET_VEHICLE_VARIABLE, TraCIBuffer() << uint8_t(variable_id) << str_t(self._nodeId) << uint8_t(variable_type) << uint32_t(count) << uint8_t(edge_id_type) << str_t(edge_id)) 
                if result_code != RTYPE_OK:
                    logWrapper.error(f"Error in changing route for vehicle {self._nodeId}")
                    sys.exit("Error in changing route for vehicle {self._nodeId}")
                assert obuf.eof(), "Response buffer has data remaining"


            variable_id : uint8_t = CMD_REROUTE_TRAVELTIME
            variable_type : uint8_t = TYPE_COMPOUND
            count : uint32_t = 0
            obuf, result_code = self._connection.query_traCI(CMD_SET_VEHICLE_VARIABLE, TraCIBuffer() << uint8_t(variable_id) << str_t(self._nodeId) << uint8_t(variable_type) << uint32_t(count))
            if result_code != RTYPE_OK:
                logWrapper.error(f"Error in changing route: rerouting for vehicle {self._nodeId}")
                sys.exit("Error in changing route: rerouting for vehicle {self._nodeId}")
            assert obuf.eof(), "Response buffer has data remaining"
            logWrapper.debug(f"Changed route for vehicle {self._nodeId} to {road_id} with travel time {travel_time} seconds")



        def stop_at(self, road_id, pos, lane_id, radius, wait_time):
            pass

        def get_lane_index(self):
            pass

        def get_type_id(self):
            pass

        def change_vehicle_route(self, roads):
            pass

        def get_length(self):
            pass

        def get_width(self):
            pass

        def get_height(self):
            pass

        def get_accel(self):
            pass

        def get_deccel(self):
            pass

        def get_speed(self):
            pass

        def get_angle(self):
            pass

        def get_acceleration(self):
            pass

        def get_distance_travelled(self):
            pass

        def set_parameter(self, parameter, value):
            pass

        def get_parameter(self, parameter):
            pass

        def get_vtype(self):
            pass

        def get_co2_emissions(self):
            pass

        def get_co_emissions(self):
            pass

        def get_hc_emissions(self):
            pass

        def get_pmx_emissions(self):
            pass

        def get_nox_emissions(self):
            pass

        def get_fuel_consumption(self):
            pass

        def get_noise_emission(self):
            pass

        def get_electricity_consumption(self):
            pass

        def get_waiting_time(self):
            pass

        def get_accumulated_waiting_time(self):
            pass

        def get_stop_state(self):
            pass

        def is_stop_reached(self):
            pass

        def change_target(self, new_target):
            pass

        def get_leader(self, distance):
            pass

        def get_next_tls(self):
            pass

        def get_slope(self):
            pass

    class Road:
        def __init__(self, traci, road_id):
            self.traci = traci
            self.road_id = road_id

        def get_name(self):
            pass

        def get_current_travel_time(self):
            pass

        def get_mean_speed(self):
            pass

    class Lane:
        def __init__(self, traci: 'TraCICommandInterface', lane_id):
            self._traci = traci
            self._lane_id = lane_id

        def get_links(self):
            pass

        # TODO: Next implement this
        def get_shape(self):
            return self._traci.generic_get_coord_list(CMD_GET_LANE_VARIABLE, self._lane_id, VAR_SHAPE, RESPONSE_GET_LANE_VARIABLE)

        def get_road_id(self):
            pass

        def get_length(self):
            pass

        def get_max_speed(self):
            pass

        def get_mean_speed(self):
            pass

        def get_width(self):
            pass

        def set_disallowed(self, disallowed_classes):
            pass

        def get_allowed(self):
            pass

        def get_disallowed(self):
            pass

        def get_change_permissions(self, direction):
            pass

    class Trafficlight:
        def __init__(self, traci, traffic_light_id):
            self.traci = traci
            self.traffic_light_id = traffic_light_id

        def get_current_state(self):
            pass

        def get_default_current_phase_duration(self):
            pass

        def get_controlled_lanes(self):
            pass

        def get_controlled_links(self):
            pass

        def get_current_phase_index(self):
            pass

        def get_current_program_id(self):
            pass

        def get_program_definition(self):
            pass

        def get_assumed_next_switch_time(self):
            pass

        def set_program(self, program):
            pass

        def set_phase_index(self, index):
            pass

        def set_state(self, state):
            pass

        def set_phase_duration(self, duration):
            pass

        def set_program_definition(self, program, program_nr):
            pass

    class LaneAreaDetector:
        def __init__(self, traci, lane_area_detector_id):
            self.traci = traci
            self.lane_area_detector_id = lane_area_detector_id

        def get_last_step_vehicle_number(self):
            pass

    class Polygon:
        def __init__(self, traci: 'TraCICommandInterface', poly_id):
            self._traci = traci
            self.poly_id = poly_id

        def get_type_id(self)-> str:
            return self._traci.generic_get_string(CMD_GET_POLYGON_VARIABLE, self.poly_id, VAR_TYPE, RESPONSE_GET_POLYGON_VARIABLE)

        def get_shape(self)-> list[Point]:
            return self._traci.generic_get_coord_list(CMD_GET_POLYGON_VARIABLE, self.poly_id, VAR_SHAPE, RESPONSE_GET_POLYGON_VARIABLE)

        def get_color(self):
            pass

        def get_filled(self):
            pass

        def get_line_width(self):
            pass

        def set_shape(self, points):
            pass

        def remove(self, layer):
            pass

    class Poi:
        def __init__(self, traci, poi_id):
            self.traci = traci
            self.poi_id = poi_id

        def get_position(self):
            pass

        def remove(self, layer):
            pass

    class Junction:
        def __init__(self, traci, junction_id):
            self.traci = traci
            self.junction_id = junction_id

        def get_position(self):
            pass

        def get_shape(self):
            pass

    class Route:
        def __init__(self, traci, route_id):
            self.traci = traci
            self.route_id = route_id

        def get_road_ids(self):
            pass

    class VehicleType:
        def __init__(self, traci, type_id):
            self.traci = traci
            self.type_id = type_id

        def get_max_speed(self):
            pass

        def get_vehicle_class(self):
            pass

        def get_shape_class(self):
            pass

        def set_max_speed(self, max_speed):
            pass

    class GuiView:
        def __init__(self, traci, view_id):
            self.traci = traci
            self.view_id = view_id

        def get_scheme(self):
            pass

        def set_scheme(self, name):
            pass

        def get_zoom(self):
            pass

        def set_zoom(self, zoom):
            pass

        def set_boundary(self, p1, p2):
            pass

        def take_screenshot(self, filename="", width=-1, height=-1):
            pass

        def track_vehicle(self, vehicle_id):
            pass

# Example usage
# traci = TraCICommandInterface(connection="some_connection", ignore_gui_commands=True)
# vehicle = traci.vehicle("vehicle_1")
# vehicle.set_speed_mode(0b1010)
# vehicle.set_speed(10.0)
# color = vehicle.get_color()








""" ------------------------------------------------->>>>>>>>>>>>>>>>>>>>>>>>>
class VehicleToCmd:
    def __init__(self, nodeId: str, client_socket):
        
        # Initialize the Vehicle with a TraCI command interface and a node ID.
       
           
        self._nodeId = nodeId
        self._client_socket = client_socket

  

    def setSpeedMode(self, bitset: int) -> None:
        variableId = VAR_SPEEDSETMODE
        variableType = TYPE_INTEGER
        buf = TraCIBuffer()
        buf << uint8_t(variableId) << str_t(self._nodeId) << uint8_t(variableType) << uint32_t(bitset)
        obuf, result_code = query_traCI(CMD_SET_VEHICLE_VARIABLE, buf, self._client_socket)
        if result_code != RTYPE_OK:
            logWrapper.error(f"Error in setting speed mode for vehicle {self._nodeId}")
            sys.exit()
        assert obuf.eof(), "Response buffer has data remaining"
    def setSpeed(self, speed: float) -> None:
        variableID = VAR_SPEED
        variableType = TYPE_DOUBLE
        buf = TraCIBuffer()
        buf << uint8_t(variableID) << str_t(self._nodeId) <<uint8_t(variableType) << double_t(speed)
        obuf, result_code = query_traCI(CMD_SET_VEHICLE_VARIABLE, buf, self._client_socket)
        if result_code != RTYPE_OK:
            logWrapper.error(f"Error in setting speed for vehicle {self._nodeId}")
            sys.exit()
        logWrapper.debug(f"Set speed of vehicle {self._nodeId} to {speed} m/s ^^^^^^^^^^^^^^")
        assert obuf.eof(), "Response buffer has data remaining"

    def setMaxSpeed(self, speed: float) -> None:
        variableID = VAR_MAXSPEED
        variableType = TYPE_DOUBLE
        buf = TraCIBuffer()
        buf << uint8_t(variableID) << str_t(self._nodeId) <<uint8_t(variableType) << double_t(speed)
        obuf, result_code = query_traCI(CMD_SET_VEHICLE_VARIABLE, buf, self._client_socket)
        if result_code != RTYPE_OK:
            logWrapper.error(f"Error in setting max speed for vehicle {self._nodeId}")
            sys.exit()
        logWrapper.debug(f"Set max speed of vehicle {self._nodeId} to {speed} m/s ^^^^^^^^^^^^^^")
        assert obuf.eof(), "Response buffer has data remaining"

    def getColor(self):
        pass

    def setColor(self, color) -> None:
        pass

    def slowDown(self, speed: float, time) -> None:
        pass

    def newRoute(self, roadId: str) -> None:
        pass

    def setParking(self) -> None:
        pass

    def getRoadId(self) -> str:
        pass

    def getLaneId(self) -> str:
        pass

    def getMaxSpeed(self) -> float:
        pass

    def getLanePosition(self) -> float:
        pass

    def getPlannedRoadIds(self) -> list:
        pass

    def getRouteId(self) -> str:
        pass

    def changeRoute(self, roadId: str, travelTime) -> None:
        pass

    def stopAt(self, roadId: str, pos: float, laneid: int, radius: float, waittime) -> None:
        pass

    def getLaneIndex(self) -> int:
        pass

    def getTypeId(self) -> str:
        pass

    def changeVehicleRoute(self, roads: list) -> bool:
        pass

    def getLength(self) -> float:
        pass

    def getWidth(self) -> float:
        pass

    def getHeight(self) -> float:
        pass

    def getAccel(self) -> float:
        pass

    def getDeccel(self) -> float:
        pass

    def getSpeed(self) -> float:
        pass

    def getAngle(self) -> float:
        pass

    def getAcceleration(self) -> float:
        pass

    def getDistanceTravelled(self) -> float:
        pass

    # For setParameter, we create separate methods for different types.
    def setParameter_int(self, parameter: str, value: int) -> None:
        pass

    def setParameter_double(self, parameter: str, value: float) -> None:
        pass

    def setParameter_str(self, parameter: str, value: str) -> None:
        pass

    # Similarly, for getParameter, we create separate methods.
    def getParameter_int(self, parameter: str):
        pass

    def getParameter_double(self, parameter: str):
        pass

    def getParameter_str(self, parameter: str):
        pass

    def getVType(self) -> str:
        pass

    def getCO2Emissions(self) -> float:
       
        pass

    def getCOEmissions(self) -> float:
      
        pass

    def getHCEmissions(self) -> float:
     
        pass

    def getPMxEmissions(self) -> float:
       
        pass

    def getNOxEmissions(self) -> float:
       
        pass

    def getFuelConsumption(self) -> float:
      
        pass

    def getNoiseEmission(self) -> float:
       
        pass

    def getElectricityConsumption(self) -> float:
       
        pass

    def getWaitingTime(self) -> float:
       
        pass

    def getAccumulatedWaitingTime(self) -> float:
       
        pass

    def getStopState(self) -> int:
        
        pass

    def isStopReached(self) -> bool:
        pass

    def changeTarget(self, newTarget: str) -> None:
        pass

    def getLeader(self, distance: float):
       
        pass

    def getNextTls(self):
        
        pass

    def getSlope(self) -> float:
        pass

"""