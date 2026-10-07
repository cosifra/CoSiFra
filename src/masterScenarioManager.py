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

import os
# import pathlib
from pathlib import Path
import signal
import subprocess
from time import sleep
import grpc
import json
import re
import sys
import time

from .simulationparameter import Simulationparameter
from .repeatedtimer import Repeatedtimer
import src.logWrapper as logWrapper
import cosim_middleware.protoc_generated.coSim_pb2 as coSim_pb2
import cosim_middleware.protoc_generated.coSim_pb2_grpc as coSim_pb2_grpc
from .sumoScenarioManager import SumoScenarioManager
from .airmobisimScenarioManager import AirmobisimScenarioManager
from .omnetppScenarioManager import OmnetppScenarioManager
from .spaceveinsScenarioManager import SpaceveinsScenarioManager
from .applicationScenarioManager import ApplicationScenarioManager
from .federateConfigManager import FederateConfigManager, ConfigUpdateSettings

ROOT_DIR = Path(__file__).parent.parent.resolve()


class MasterScenarioManager:

    _currentTime = 0
    _isRunnig = False
    _sumo_flag = False
    _airmobisim_flag = False
    _veinsserver_flag = False
    _spaceveins_flag = False
    _application_flag = False
    
    _managed_network_federate = [] #None  #FIXME: make it automatic should not be manual
    _managed_application_federate = None
    _managed_all_federates = [] # for general use if needed

    _channels = []
    _federate_routing_map = {}  # Maps (category, attribute) -> list of (manager, config) tuples; disct of list of dicts
    _step_stage1_producers = []
    _step_stage2_hybrid_federates = []
    _step_stage3_consumers = []

    def __init__(self, config, directory, stepLength, simTimeLimit, run_number, veinsserver_flag=False, sumo_flag=False, airmobisim_flag=False, spaceveins_flag=False, application_flag=False):
        logWrapper.debug("Initializing...", True)
        self._config = config
        self._managed_network_federate = []
        self._managed_application_federate = None
        self._managed_all_federates = []
        self._channels = []
        self._federate_routing_map = {}
        self._step_stage1_producers = []
        self._step_stage2_hybrid_federates = []
        self._step_stage3_consumers = []
        Simulationparameter.stepLength = stepLength
        Simulationparameter.directory = directory
        Simulationparameter.simStartTime = Simulationparameter.current_milli_time()
        Simulationparameter.simTimeLimit = simTimeLimit
        Simulationparameter.runnumber = run_number
        self._simulationSteps = simTimeLimit / Simulationparameter.stepLength
        
        self._server_processes = [] # to keep track of server processes

        self._sumo_flag = sumo_flag
        self._airmobisim_flag = airmobisim_flag
        self._veinsserver_flag = veinsserver_flag
        self._spaceveins_flag = spaceveins_flag
        self._application_flag = application_flag      #Application sim alwaays True unless decided otherwise
      
        
       

    def startSimulation(self):
        if self._isRunnig == True or Simulationparameter.currentSimStep != -1:
            logWrapper.critical("Simulation is already running")
            sys.exit()

        self._isRunnig = True
        self._manage_configuration_files()
        self.launchFederates() # start federates as subprocesses
        self.initializeFederates() # create stub and group federates based on their types
        self.queryRequests() #  initial query requests before starting simulation loop 
        self.run_simulation_loop() # main simulation loop


    @staticmethod
    def report_simulation_progress():
        """Log the current simulation time, elapsed wall time, and percent complete."""
        sim_time = Simulationparameter.currentSimStep * Simulationparameter.stepLength
        wall_elapsed = (Simulationparameter.current_milli_time() - Simulationparameter.simStartTime) / 1000.0
        percent_done = (100.0 * sim_time) / Simulationparameter.simTimeLimit if Simulationparameter.simTimeLimit else 0.0
        msg = f"=== PROGRESS === SimTime: {sim_time:.2f} | Elapsed: {wall_elapsed:.2f}s | {percent_done:.2f}% complete ==="
        logWrapper.debug(msg, True)


    def run_simulation_loop(self):
        """Main simulation loop with periodic progress reporting."""
        progress_timer = Repeatedtimer(1, self.report_simulation_progress)
        try:
            while Simulationparameter.currentSimStep < self._simulationSteps:
                self.processNextStep()
        finally:
            progress_timer.stop()
        self.finishSimulation()

    def _manage_configuration_files(self):
        "Manages config parameters of all files"

        settings = ConfigUpdateSettings(scenario_directory=Path(Simulationparameter.directory), step_length=Simulationparameter.stepLength, sim_time_limit=Simulationparameter.simTimeLimit)

        config_manager = FederateConfigManager()

        config_manager.update_all(federates=self._config["federates"], settings=settings)



    def initializeFederates(self):
        
        for federate_cfg in self._config["federates"]:
            name = federate_cfg.get("name", "unknown")
            
            if not federate_cfg.get("active", False):
                logWrapper.debug(f"Skipping INACTIVE federate '{name}' - will not participate in simulation or routing", True)
                continue  # Skip inactive federates

            types = [t.lower() for t in federate_cfg.get("types", [])]
            name_lower = name.lower()  # For manager selection
            port = federate_cfg.get("port")
            if not port:
                logWrapper.error(f"Port number for {name} is not specified in config file.", True)
                sys.exit(f"Error: Port number for {name} is not specified in config file.")

            host = federate_cfg.get("host", "localhost")
            address = f"{host}:{port}"
            channel = grpc.insecure_channel(address)
            self._channels.append(channel)
            stub = coSim_pb2_grpc.CoSimStub(channel)
            


            # Instantiate the correct scenario manager
            if name_lower == "sumo":
                manager = SumoScenarioManager(stub, federate_cfg)
            elif name_lower == "airmobisim":
                manager = AirmobisimScenarioManager(stub, federate_cfg)
            elif name_lower == "veins_server":
                manager = OmnetppScenarioManager(stub, federate_cfg)
            elif name_lower == "space_veins":
                manager = SpaceveinsScenarioManager(stub, federate_cfg)
            elif name_lower == "application":
                manager = ApplicationScenarioManager(stub, federate_cfg)
            else:
                logWrapper.error(f"Unknown federate name '{name}'", True)
                sys.exit(f"Unknown federate name '{name}'")

            # Register the manager in all relevant lists based on its types
            for ftype in types:
                if ftype == "network":
                    self._managed_network_federate.append(manager)
                elif ftype == "application":
                    self._managed_application_federate = manager
                # Add more roles as needed

            self._managed_all_federates.append(manager)

            produced_vehicle_types = federate_cfg.get("vehicle_types", [])
            needed_vehicle_types = federate_cfg.get("needs_vehicle_types", [])
            has_outputs = len(produced_vehicle_types) > 0
            has_inputs = len(needed_vehicle_types) > 0
            is_application = "application" in types

            # Application federate is handled as a dedicated final phase.
            if is_application:
                manager.start(federate_cfg.get("configuration_file_dir", None))
                if configured_stage := federate_cfg.get("execution_stage", None):
                    logWrapper.debug(
                        f"Ignoring execution_stage={configured_stage} for application federate '{name}'. "
                        "Application always runs in dedicated final phase.",
                        True,
                    )
                continue

            
            # Infer stage from producer/consumer capabilities.
            if has_outputs and not has_inputs:
                self._step_stage1_producers.append(manager)
            elif has_outputs and has_inputs:
                self._step_stage2_hybrid_federates.append(manager)
            elif has_inputs and not has_outputs:
                self._step_stage3_consumers.append(manager)
            
            
            logWrapper.debug(f"Initialized {name} federate with types {types}", True)
            manager.start(federate_cfg.get("configuration_file_dir", None))
            logWrapper.debug(f"Started {name} federate", True)

        if not self._step_stage1_producers:
            logWrapper.error("No stage-1 producer federates found (federates with vehicle_types and no needs_vehicle_types).", True)
            sys.exit("No stage-1 producer federates found. Please configure at least one base producer federate.")

        logWrapper.debug(
            f"Step staging summary: stage1={len(self._step_stage1_producers)}, "
            f"stage2={len(self._step_stage2_hybrid_federates)}, stage3={len(self._step_stage3_consumers)}",
            True,
        )
        
        # Build routing table
        self._build_routing_table()

        # sleep(10)  # Wait for all simulators to start properly

    
    def _build_routing_table(self):
        """This function helps to route the requests to a specific federate based on the category, attribute, entity_type, and message_type of the request."""
        self._federate_routing_map = {}
        
        logWrapper.debug(f"Building routing table from {len(self._managed_all_federates)} active federates", True)
        
        for manager in self._managed_all_federates:
            # federate_config = getattr(manager, 'federate_config', None)
            federate_config = manager._federate_config  # basse class stores this
            if not federate_config:
                continue
            
            supported_requests = federate_config.get("supported_requests", {})
            federate_name = federate_config.get("name", "unknown")
            vehicle_types = set(federate_config.get("vehicle_types", []))
            message_types = set(federate_config.get("communication_types", []))
            
            logWrapper.debug(f"Adding ACTIVE federate '{federate_name}' to routing table", True)
            
            # For each supported category
            for category_str, attributes in supported_requests.items():
                # Convert category string to enum (e.g., "MAP" -> coSim_pb2.Request.Category.MAP)
                try:
                    category_enum = coSim_pb2.Request.Category.Value(category_str)
                except ValueError:
                    logWrapper.error(f"Unknown category '{category_str}' in {federate_name} config. Please check the configuration and ensure it is consistent with the coSim.proto file.", True)
                    sys.exit(f"Unknown category '{category_str}' in {federate_name} config. Please check the configuration and ensure it is consistent with the coSim.proto file.")
                
                # For each supported attribute under this category
                for attribute_str in attributes:
                    try:
                        attribute_enum = coSim_pb2.Request.Attribute.Value(attribute_str)
                    except ValueError:
                        logWrapper.error(f"Unknown attribute '{attribute_str}' in {federate_name} config. Please check the configuration and ensure it is consistent with the coSim.proto file.", True)
                        sys.exit(f"Unknown attribute '{attribute_str}' in {federate_name} config. Please check the configuration and ensure it is consistent with the coSim.proto file.")
                    
                    # Create routing key
                    route_key = (category_enum, attribute_enum)
                    
                    # Initialize list if not exists
                    if route_key not in self._federate_routing_map:
                        self._federate_routing_map[route_key] = []
                    
                    # Store federate manager with supporting entity/message types
                    self._federate_routing_map[route_key].append({
                        'manager': manager,
                        'name': federate_name,
                        'vehicle_types': vehicle_types,
                        'message_types': message_types
                    })
        
        # Log routing table for debugging
        logWrapper.debug(f"Built routing table with {len(self._federate_routing_map)} routes from ACTIVE federates:", True)
        for route_key, federates in self._federate_routing_map.items():
            category_name = coSim_pb2.Request.Category.Name(route_key[0])
            attribute_name = coSim_pb2.Request.Attribute.Name(route_key[1])
            federate_names = [f['name'] for f in federates]
            logWrapper.debug(f"  {category_name}:{attribute_name} -> {federate_names}", True)

    
    def _route_request(self, request):
        """
        Route a request to the appropriate federate based on category, attribute. Conflict fixers: 
        entity_type, and message_type.
        """
        route_key = (request.category, request.attribute)
        
        # Get all federates that support this category + attribute combination
        candidates = self._federate_routing_map.get(route_key, [])
        
        if not candidates:
            category_name = coSim_pb2.Request.Category.Name(request.category)
            attribute_name = coSim_pb2.Request.Attribute.Name(request.attribute)
            
            logWrapper.error(f"No federate supports Category={category_name}, Attribute={attribute_name}. Please check sim_config.json 'supported_requests' section.", True)
            sys.exit(f"No federate supports this request type. Please check sim_config.json 'supported_requests' section.") 
        
        # If only one candidate, return it
        if len(candidates) == 1:
            return candidates[0]['manager']
        
        # Multiple candidates - need to break tie using entity_type or message_type
        
        # For MESSAGE attribute, use message_type to filter
        if request.attribute == coSim_pb2.Request.Attribute.MESSAGE:
            # MESSAGE requests MUST have message_type properly set
            # Valid values: V2V=0, V2I=1, V2N=2, V2S=3, S2S=4
            
            try:
                message_type_name = coSim_pb2.MessageType.Name(request.message_type)
            except ValueError:
                logWrapper.error(
                    f"MESSAGE request has invalid message_type value: {request.message_type}. "
                    f"Valid values are: V2V=0, V2I=1, V2N=2, V2S=3, S2S=4. see coSim.proto for details. ",
                    f"Request ID: {request.requestId}", 
                    True
                )
                sys.exit(f"MESSAGE request has invalid message_type value: {request.message_type}. Valid values are: V2V=0, V2I=1, V2N=2, V2S=3, S2S=4. See coSim.proto for details. Request ID: {request.requestId}")
                
            
            matching = [
                c for c in candidates 
                if not c['message_types'] or message_type_name in c['message_types']
            ]
            
            if not matching:
                federate_names = [c['name'] for c in candidates]
                logWrapper.error(
                    f"No federate among {federate_names} supports message_type={message_type_name}. "
                    f"Check 'communication_types' in sim_config.json."
                )
                sys.exit(f"No federate supports this request type. Please check sim_config.json 'communication_types' for MESSAGE requests.")
            
            if len(matching) == 1:
                return matching[0]['manager']
            
            # Still multiple matches - return error 
            logWrapper.error(
                f"Multiple federates support MESSAGE with type {message_type_name}: "
                f"{[m['name'] for m in matching]}.", 
                True
            )
            
            sys.exit("Multiple federates support this request type. Please check sim_config.json to ensure only one federate supports each category+attribute+entity_type/message_type combination to avoid ambiguity.")
        
        # For other attributes, use entity_type to filter
        else:
            # Non-MESSAGE requests should have entity_type properly set
            # Valid values: CAR=0, UAV=1, SATELLITE=2, OPERATOR=3
            if request.entity_type == 0 and not hasattr(request, '_entity_type_explicitly_set'):
                # Not all requests need entity_type, but if multiple candidates exist, it's required
                if len(candidates) > 1:
                    logWrapper.error(
                        f"{coSim_pb2.Request.Attribute.Name(request.attribute)} request has multiple "
                        f"federate candidates {[c['name'] for c in candidates]} but missing 'entity_type' field. "
                        f"Please set entity_type to disambiguate. "
                        f"Valid entity_type values are: CAR=0, UAV=1, SATELLITE=2, OPERATOR=3. "
                        f"Request ID: {request.requestId}", True
                    )
                    sys.exit(f"{coSim_pb2.Request.Attribute.Name(request.attribute)} request has multiple federate candidates but missing 'entity_type' field. Please set entity_type to disambiguate. Valid entity_type values are: CAR=0, UAV=1, SATELLITE=2, OPERATOR=3. Request ID: {request.requestId}")
            
            try:
                entity_type_name = coSim_pb2.EntityType.Name(request.entity_type)
            except ValueError:
                logWrapper.error(
                    f"Request has invalid entity_type value: {request.entity_type}. "
                    f"Valid values are: CAR=0, UAV=1, SATELLITE=2, OPERATOR=3. "
                    f"Request ID: {request.requestId}",
                    True
                )
                sys.exit(f"Request has invalid entity_type value: {request.entity_type}. Valid values are: CAR=0, UAV=1, SATELLITE=2, OPERATOR=3. Request ID: {request.requestId}")
            
            matching = [
                c for c in candidates 
                if not c['vehicle_types'] or entity_type_name in c['vehicle_types']
            ]
            
            if not matching:
                federate_names = [c['name'] for c in candidates]
                logWrapper.error(
                    f"No federate among {federate_names} supports entity_type={entity_type_name}. "
                    f"Check 'vehicle_types' in sim_config.json."
                )
                sys.exit(f"No federate supports this request type. Please check sim_config.json 'vehicle_types' for this request.")
            
            if len(matching) == 1:
                return matching[0]['manager']
            
            # Still multiple matches - return the first one
            logWrapper.error(
                f"Multiple federates support {entity_type_name} requests: "
                f"{[m['name'] for m in matching]}. Using {matching[0]['name']}.", 
                True
            )
            sys.exit("Multiple federates support this request type. Please check sim_config.json to ensure only one federate supports each category+attribute+entity_type combination to avoid ambiguity.")


    
    def queryRequests(self):
        """
        Query all federates for requests and route them automatically based on 
        category, attribute, entity_type, and message_type using the routing table.
        """
        # current_sim_time = max(0.0, Simulationparameter.currentSimStep * Simulationparameter.stepLength)
        # query_start = time.time()
                
        # Process requests from network federates
        for network_federate in self._managed_network_federate:
            try:
                federate_name = network_federate._federate_config.get('name', 'unknown')
                # logWrapper.debug(f"[QueryRequests] Querying network federate '{federate_name}' at SimTime={current_sim_time:.2f}s", True)
                response = network_federate.query_request()
            except Exception as e:
                logWrapper.error(
                    f"Error querying network federate for requests: {e}. "
                    f"Skipping requests from this federate for this step.",
                    True
                )
                exit(1)
            
            for request in response.requests:
                category_name = coSim_pb2.Request.Category.Name(request.category)
                attribute_name = coSim_pb2.Request.Attribute.Name(request.attribute)
                logWrapper.debug(
                    f"Processing request: Category={category_name}, Attribute={attribute_name}", 
                    True
                )
                
                try:
                    # Route request automatically
                    target_federate = self._route_request(request)
                    
                    # Execute request on target federate
                    response_back = target_federate.execute_requests(request)
                    
                    # If there's a response, send it back to the requesting federate
                    if response_back is not None:
                        network_federate.set_attribute(response_back)
                        
                except ValueError as e:
                    logWrapper.error(f"Routing error: {e}", True)
                    sys.exit(f"Routing error: {e}")
                except Exception as e:
                    logWrapper.error(f"Error processing request: {e}", True)
                    sys.exit(f"Error processing request: {e}")
            
            if len(response.requests) == 0:
                logWrapper.debug(f"No requests from network federate {network_federate._federate_config.get('name', 'unknown')}", True)
        
        # Process requests from application federate
        if self._managed_application_federate is not None:
            try:
                app_federate_name = self._managed_application_federate._federate_config.get('name', 'unknown')
                # logWrapper.debug(f"[QueryRequests] Querying application federate '{app_federate_name}' at SimTime={current_sim_time:.2f}s", True)
                request_list = self._managed_application_federate.query_request()
            except Exception as e:
                logWrapper.error(
                    f"Error querying application federate for requests: {e}. "
                    f"This often happens if protobuf fields are not properly initialized. "
                    f"Skipping application requests for this step.",
                    True
                )
                sys.exit(1)  # Exit simulation

            for request in request_list.requests:
                category_name = coSim_pb2.Request.Category.Name(request.category)
                attribute_name = coSim_pb2.Request.Attribute.Name(request.attribute)
                message_type_name = coSim_pb2.MessageType.Name(request.message_type) if request.attribute == coSim_pb2.Request.Attribute.MESSAGE else "N/A"

                logWrapper.debug(
                    f"Processing application request: Category={category_name}, Attribute={attribute_name}, Message Type={message_type_name}", 
                    True
                )
                
                try:
                    # Route request automatically
                    target_federate = self._route_request(request)
                    
                    # Execute request on target federate
                    response_back = target_federate.execute_requests(request)
                    
                    # Application requests should not expect responses back
                    if response_back is not None:
                        logWrapper.warning(
                            f"Application request handling received unexpected response", 
                            True
                        )
                        
                except ValueError as e:
                    logWrapper.error(f"Routing error for application request: {e}", True)
                    sys.exit(f"Routing error: {e}")
                except Exception as e:
                    logWrapper.error(f"Error processing application request: {e}", True)
                    sys.exit(f"Error processing application request: {e}")
        
        # only for logging
        # query_elapsed = time.time() - query_start
        # logWrapper.debug(f"[QueryRequests] Completed at SimTime={current_sim_time:.2f}s (took {query_elapsed:.3f}s)", True)

    def _collect_hosts_by_entity_type(self, producer_federates):
        """Collect hosts from producer federates using config-declared produced entity type."""
        hosts_by_entity_type = {}

        for producer_federate in producer_federates:
            federate_config = producer_federate._federate_config
            federate_name = federate_config.get("name", "unknown")
            configured_vehicle_types = federate_config.get("vehicle_types", [])
            managed_hosts = producer_federate.get_managed_hosts()

            if len(configured_vehicle_types) != 1:
                raise NotImplementedError(
                    f"Producer federate '{federate_name}' must declare exactly one produced type in "
                    f"'vehicle_types'. Got: {configured_vehicle_types}. "
                    "Multi-entity producer output is not implemented yet."
                )

            produced_type = configured_vehicle_types[0]
            if produced_type not in hosts_by_entity_type:
                hosts_by_entity_type[produced_type] = []
            hosts_by_entity_type[produced_type].extend(managed_hosts)

            logWrapper.debug(
                f"Collected {len(managed_hosts)} hosts from '{federate_name}' as type {produced_type}",
                True
            )

        return hosts_by_entity_type

    def _merge_hosts_by_entity_type(self, destination, source):
        for entity_type, hosts in source.items():
            if entity_type not in destination:
                destination[entity_type] = []
            destination[entity_type].extend(hosts)

    def _build_step_request_for_federate(self, federate, hosts_by_entity_type):
        """Build a StepRequest using the federate's configured needs_vehicle_types."""
        federate_config = federate._federate_config
        federate_name = federate_config.get("name", "unknown")
        required_vehicle_types = list(dict.fromkeys(federate_config.get("needs_vehicle_types", [])))

        if not required_vehicle_types:
            logWrapper.error(
                f"Federate '{federate_name}' has empty 'needs_vehicle_types' in config. "
                "Cannot determine which mobility hosts to send. Please specify at least one type.",
                True
            )
            sys.exit(f"Configuration error: 'needs_vehicle_types' is empty for federate '{federate_name}'.")

        step_request = coSim_pb2.StepRequest()
        step_request.proceed = True

        selected_hosts = []
        for vehicle_type in required_vehicle_types:
            selected_hosts.extend(hosts_by_entity_type.get(vehicle_type, []))

        step_request.vehicles.extend(selected_hosts)
        logWrapper.debug(
            f"Sending {len(selected_hosts)} hosts to '{federate_name}' for vehicle types {required_vehicle_types}",
            True
        )
        return step_request


    def processNextStep(self):
        Simulationparameter.incrementCurrentSimStep()
        # progress simulators by dependency stages
        if Simulationparameter.currentSimStep == 0:
            demo_request = coSim_pb2.StepRequest()
            demo_request.proceed = True
            init_federates = self._step_stage2_hybrid_federates + self._step_stage3_consumers
            for federate in init_federates:
                federate.execute_one_time_step(demo_request)
                logWrapper.debug("Initial step executed successfully.")
            return

        # Stage 1: execute base producers (e.g., SUMO, AirMobiSim)
        for federate in self._step_stage1_producers:
            federate.execute_one_time_step(Simulationparameter.stepLength*(Simulationparameter.currentSimStep))

        hosts_by_entity_type = self._collect_hosts_by_entity_type(self._step_stage1_producers)

        # Stage 2: execute hybrid producer-consumers (e.g., space_veins) becaseu of dual role
        for hybrid_federate in self._step_stage2_hybrid_federates:
            step_request = self._build_step_request_for_federate(hybrid_federate, hosts_by_entity_type)
            hybrid_federate.execute_one_time_step(step_request)
            hybrid_hosts = self._collect_hosts_by_entity_type([hybrid_federate])
            self._merge_hosts_by_entity_type(hosts_by_entity_type, hybrid_hosts)

        # Stage 3: execute consumers only (network/application)
        for consumer_federate in self._step_stage3_consumers:
            step_request = self._build_step_request_for_federate(consumer_federate, hosts_by_entity_type)
            consumer_federate.execute_one_time_step(step_request)

        # Final stage: execute application federate after all other consumers.
        if self._managed_application_federate is not None:
            application_step_request = self._build_step_request_for_federate(
                self._managed_application_federate, hosts_by_entity_type
            )
            self._managed_application_federate.execute_one_time_step(application_step_request)

        self.queryRequests()
        logWrapper.debug(f"After processing step again asking for query requests...")
        

        


        

    def finishSimulation(self):
        logWrapper.debug("exiting -- at t=" +str(Simulationparameter.currentSimStep * Simulationparameter.stepLength), True)
        for federate in self._managed_all_federates:
            federate.finish()

        # waiting for servers to shutdown properly
        logWrapper.debug("Waiting for servers to shutdown...", True)
        sleep(2)

        for channel in self._channels:
            channel.close()

        # Stop server processes
        self.stop_simulator_servers()
  
    
    
    def create_channel(address, retries=10, delay=1):
        for attempt in range(retries):
            try:
                channel = grpc.insecure_channel(address)
                grpc.channel_ready_future(channel).result(timeout=10)
                return channel
            except grpc.FutureTimeoutError:
                print(f"Attempt {attempt + 1} to connect to {address} failed. Retrying in {delay} seconds...")
                sleep(delay)
        raise RuntimeError(f"Failed to connect to {address} after {retries} attempts")
    
    def launchFederates(self):
        """start all federate protocol translators as subprocesses"""
        servers = []
        
        if self._sumo_flag:
            sumo_federate = next((f for f in self._config["federates"] if f["name"].lower() == "sumo"), None)
            run_args = sumo_federate.get("run_args", []) if sumo_federate else []
            port = sumo_federate.get("port")
            if not port:
                logWrapper.error("Port number for SUMO is not specified in config file. Please specify it under the SUMO federate configuration.", True)
                sys.exit("Error: Port number for SUMO is not specified in config file. Please specify it under the SUMO federate configuration.")
            if sumo_federate.get("managed_externally", False):
                logWrapper.debug("SUMO is marked as managed_externally - skipping subprocess launch. Expecting it to be already running on port " + str(port), True)
            else:
                if run_args:
                    run_args.insert(0, '-c')  # Insert '-c' at the beginning of the args list
                else:
                    logWrapper.error("No run_args specified for SUMO in config, using default args specified by the sumo_protocol_translator.py", True)
                    raise ValueError("No run_args specified for SUMO in config, using default args specified by the sumo_protocol_translator.py. Please specify run_args for SUMO in the config file.")
                servers.append({
                    'name': 'SUMO',
                    'script_path': 'sumo_protocol_translator.py',
                    # 'args': ['-c', 'sumoD'],
                    'args': run_args,
                    'port': port,
                    'cwd': str(ROOT_DIR / 'federates' / 'sumo')
                })
            
        if self._airmobisim_flag:
            airmobisim_federate = next((f for f in self._config["federates"] if f["name"].lower() == "airmobisim"), None)
            port = airmobisim_federate.get("port")
            if not port:
                logWrapper.error("Port number for AirMobiSim is not specified in config file. Please specify it under the AirMobiSim federate configuration.", True)
                sys.exit("Error: Port number for AirMobiSim is not specified in config file. Please specify it under the AirMobiSim federate configuration.")

            if airmobisim_federate.get("managed_externally", False):
                logWrapper.debug("AirMobiSim is marked as managed_externally – skipping subprocess launch. Expecting it to be already running on port " + str(port), True)
            else:
                servers.append({
                    'name': 'AirMobiSim',
                    'script_path': 'airmobisim_protocol_translator.py',
                    'args': [],
                    'port': port,
                    'cwd': str(ROOT_DIR / 'federates' / 'airmobisim')
                })
            
        if self._veinsserver_flag:
            omnetpp_federate = next((f for f in self._config["federates"] if f["name"].lower() == "veins_server"), None)
            if omnetpp_federate and omnetpp_federate.get("managed_externally", False):
                port = omnetpp_federate.get("port")
                logWrapper.debug("veins_server is marked as managed_externally – skipping subprocess launch. Expecting it to be already running on port " + str(port), True)
            else:
                run_args = omnetpp_federate.get("run_args", []) if omnetpp_federate else []
                if run_args:
                    run_args.insert(0, '-c')  # Insert '-c' at the beginning of the args list
                else:
                    logWrapper.debug("No run_args specified for OMNeT++ in config, using default args specified by the omnet_protocol_translator.py", True)
                port = omnetpp_federate.get("port")
                if not port:
                    logWrapper.error("Port number for OMNeT++ is not specified in config file. Please specify it under the OMNeT++ federate configuration.", True)
                    sys.exit("Error: Port number for OMNeT++ is not specified in config file. Please specify it under the OMNeT++ federate configuration.")
                    
                servers.append({
                    'name': 'OMNeT++',
                    'script_path': 'omnet_protocol_translator.py',
                    # 'args': ['-c', 'gui'],
                    'args': run_args,
                    'port': port,
                    'cwd': str(ROOT_DIR / 'federates' / 'omnet')
                })

        if self._application_flag:
            application_federate = next((f for f in self._config["federates"] if f["name"].lower() == "application"), None)
            port = application_federate.get("port")
            if not port:
                logWrapper.error("Port number for ApplicationSim is not specified in config file. Please specify it under the ApplicationSim federate configuration.", True)
                sys.exit("Error: Port number for ApplicationSim is not specified in config file. Please specify it under the ApplicationSim federate configuration.")
            
            if application_federate and application_federate.get("managed_externally", False):
                logWrapper.debug("ApplicationSim is marked as managed_externally – skipping subprocess launch. Expecting it to be already running on port " + str(port), True)
            
            else:
                servers.append({
                    'name': 'ApplicationSim',
                    'script_path': 'application_protocol_translator.py',
                    'args': [],
                    'port': port,
                    'cwd': str(ROOT_DIR / 'lib' / 'application_sim')
                })
        
        #comment this for loop to detach automatic start fo servers
        for server in servers:
            self._start_server_process(server)
            
        # Wait for all servers to be ready
        logWrapper.debug("Waiting for all servers to start...", True)
        # time.sleep(5)  # Initial wait
        
        # Verify connections
        for server in servers:
            self._wait_for_server_ready(server['port'])

    def _start_server_process(self, server_info):
        """Start a single server process"""
        try:
            logWrapper.debug(f"Starting {server_info['name']} server...", True)
            
            # Use poetry if the script needs it, otherwise use python directly
            cmd = ['poetry', 'run', 'python', server_info['script_path']]


            #FIXME: pass perf support when applicable
            env = os.environ.copy() 
            if 'PYTHONPERFSUPPORT' in os.environ:
                env['PYTHONPERFSUPPORT'] = os.environ['PYTHONPERFSUPPORT']
        
            
            if 'args' in server_info and server_info['args']:
                cmd.extend(server_info['args'])
            logWrapper.debug(f" Starting subprocess with Command: {' '.join(cmd)}", True)
            
            # special handling for omnet gui 
            # if server_info['name'] == 'OMNeT++' and 'gui' in str(server_info.get('args', [])):
            if server_info['name'] == 'OMNeT++' :
                # env = os.environ.copy()
                env['DISPLAY'] = os.environ.get('DISPLAY', ':0')

                process = subprocess.Popen(
                    cmd,
                    cwd=server_info['cwd'],
                    stdout=None,
                    stderr=None,
                    preexec_fn=None,  # no use while display 
                    env=env
                )
            elif server_info['name'] == 'SUMO':
                # env = os.environ.copy()
                env['DISPLAY'] = os.environ.get('DISPLAY', ':0')
                process = subprocess.Popen(
                    cmd,
                    cwd=server_info['cwd'],
                    stdout=None,
                    stderr=None,
                    preexec_fn=None,  # Create new process group
                    env=env
                )
            
            elif server_info['name'] == 'ApplicationSim':
                app_cmd = ['poetry', 'run', 'python', server_info['script_path']]
                if 'args' in server_info and server_info['args']:
                    app_cmd.extend(server_info['args'])
                # logfile_path = os.path.join(server_info['cwd'], 'ApplicationSim.log')
                # `logfile = open(logfile_path, 'a')
                process = subprocess.Popen(
                    app_cmd,
                    cwd=server_info['cwd'],
                    stdout=None,
                    stderr=None,
                    preexec_fn=os.setsid
                )
                # logWrapper.debug(f"ApplicationSim logging to {logfile_path}", True)

            else:

                process = subprocess.Popen(
                    cmd,
                    cwd=server_info['cwd'],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    preexec_fn=os.setsid  # Create new process group
                )
            
            # Store process info for later management like stopping and cleaning
            self._server_processes.append({
                'process': process,
                'name': server_info['name'],
                'port': server_info['port']
            })
            
            logWrapper.debug(f"{server_info['name']} server started with PID {process.pid}", True)
            
        except Exception as e:
            logWrapper.error(f"Failed to start {server_info['name']} server: {e}", True)
            raise

    def _wait_for_server_ready(self, port, max_retries=30, delay=1):
        """Wait for a server to be ready to accept connections"""
        for attempt in range(max_retries):
            try:
                channel = grpc.insecure_channel(f"localhost:{port}")
                grpc.channel_ready_future(channel).result(timeout=2)
                channel.close()
                logWrapper.debug(f"Server on port {port} is ready", True)
                return True
            except grpc.FutureTimeoutError:
                logWrapper.debug(f"Attempt {attempt + 1} to connect to port {port} failed. Retrying...", True)
                time.sleep(delay)
        
        raise RuntimeError(f"Server on port {port} failed to start after {max_retries} attempts")
    
    
    def stop_simulator_servers(self):
        """Stop all simulator server processes"""
        for server_info in self._server_processes:
            try:
                process = server_info['process']
                name = server_info['name']
                
                if process.poll() is None:  # Process is still running
                    logWrapper.debug(f"Stopping {name} server (PID: {process.pid})", True)
                    
                    # Try graceful shutdown first
                    os.killpg(os.getpgid(process.pid), signal.SIGTERM)
                    
                    # Wait for graceful shutdown
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        # Force kill if graceful shutdown fails
                        logWrapper.debug(f"Force killing {name} server", True)
                        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
                        process.wait()
                        
                    logWrapper.debug(f"{name} server stopped", True)
                    
            except Exception as e:
                logWrapper.error(f"Error stopping {server_info['name']} server: {e}", True)
        
        self._server_processes.clear()
        
