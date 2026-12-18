# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Universite Bourgogne Europe (UBOU) - 6G-TWIN project
#
# Scenario manager for the UAV position planner functional model (FM).
# Drop-in file for CoSiFra's src/ directory, next to airmobisimScenarioManager.py.
# See integration/README.md in the FM package for the other changes needed.

import grpc
import sys

from google.protobuf.empty_pb2 import Empty

import src.logWrapper as logWrapper
from .baseScenarioManager import BaseScenarioManager


class UavPositionPlannerScenarioManager(BaseScenarioManager):
    """Drives the UAV position planner FM (functional_models/uav-position-planner).

    The FM consumes CAR positions (and optionally SATELLITE and UAV positions)
    in the StepRequest and produces the UAV positions via GetManagedHosts.
    It implements neither QueryRequest nor SetAttribute, so it must not be
    declared with the "network" or "application" type in sim_config.json
    (the middleware only calls query_request() on those).
    """

    def __init__(self, stub, federate_config):
        super().__init__(stub, federate_config)
        logWrapper.debug("UavPositionPlannerScenarioManager created", True)

    def execute_one_time_step(self, step_request):
        try:
            self._stub.ExecuteOneTimeStep(step_request)
            logWrapper.debug(
                f"UAV position planner step executed at simTime={step_request.simTime}"
            )
        except grpc.RpcError as e:
            logWrapper.error(f"Error: {e}, Details: {e.details()}", True)
            sys.exit("Error in executing one step in the UAV position planner")

    def get_managed_hosts(self):
        try:
            response = self._stub.GetManagedHosts(Empty())
            logWrapper.debug(f"UAV position planner hosts = {len(response.vehicles)}")
            return response.vehicles
        except grpc.RpcError as e:
            logWrapper.error(f"Error: {e}, Details: {e.details()}", True)
            sys.exit("Error getting managed UAVs from the UAV position planner")

    def query_request(self):
        return None

    def execute_requests(self, request):
        return None

    def finish(self):
        try:
            self._stub.Finish(Empty())
            logWrapper.info("UAV position planner simulation ended successfully")
        except grpc.RpcError as e:
            logWrapper.error(f"Error terminating the UAV position planner: {e}, details: {e.details()}", True)
            sys.exit("Error in ending the UAV position planner simulation")
