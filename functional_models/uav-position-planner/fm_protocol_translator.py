#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Universite Bourgogne Europe (UBOU) - 6G-TWIN project

"""Protocol translator (gRPC server) for the UAV-placement functional model.

Implements the CoSim service of coSim.proto for the FM, like the SUMO and
AirMobiSim protocol translators do for their simulators:

  Start              instantiate the FM (optionally from a zipped YAML config)
  ExecuteOneTimeStep consume StepRequest.vehicles, move the UAVs for the time
                     elapsed since the previous step
  GetManagedHosts    the UAVs, as a VehicleList (entity_type UAV)
  Finish             end the simulation; Start may be called again afterwards

QueryRequest, SetAttribute and GetAttribute are not implemented (UNIMPLEMENTED).

Run:
    python fm_protocol_translator.py [--port 50054] [--config fm_config.yaml]
"""

import argparse
import logging
import math
import os
import signal
import sys
import threading
from concurrent import futures
from typing import Dict, List

import grpc
from google.protobuf.empty_pb2 import Empty

from protoc_generated import coSim_pb2
from protoc_generated import coSim_pb2_grpc

from fm_config import (
    DEFAULT_CONFIG_PATH,
    ConfigError,
    FMConfig,
    build_config,
    load_default_raw,
    raw_from_zip,
)
from functional_model import UavPlacementFM
from heuristic import SatelliteState, Vec3, VehicleState

log = logging.getLogger("fm.translator")

DEFAULT_PORT = "50054"
MAX_MESSAGE_BYTES = 64 * 1024 * 1024


class CoSim(coSim_pb2_grpc.CoSimServicer):
    def __init__(self, default_config_path=DEFAULT_CONFIG_PATH):
        self._default_raw = load_default_raw(default_config_path)
        build_config(self._default_raw)  # fail at start-up, not on the first Start
        self._lock = threading.Lock()
        self._fm: UavPlacementFM | None = None

    # ------------------------------------------------------------------ Start
    def Start(self, request, context):
        # Build the new FM first so a bad config leaves a running simulation intact.
        try:
            override = None
            if request.configFile:
                log.info("Start: received configuration file (%d bytes)", len(request.configFile))
                override = raw_from_zip(request.configFile)
            else:
                log.info("Start: no configuration file received, using defaults")
            cfg: FMConfig = build_config(self._default_raw, override)
        except ConfigError as e:
            log.error("Start rejected: %s", e)
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, f"invalid configuration: {e}")

        with self._lock:
            if self._fm is not None:
                log.warning("Start called while a simulation is running; restarting it")
            self._fm = UavPlacementFM(cfg)
        log.info("FM started: R_vu=%s theta_elev=%s uavs=%s", cfg.r_vu, cfg.theta_elev, [u.id for u in cfg.uavs])
        return Empty()

    # ----------------------------------------------------- ExecuteOneTimeStep
    def ExecuteOneTimeStep(self, request, context):
        cars: List[VehicleState] = []
        satellites: List[SatelliteState] = []
        reported_uavs: Dict[str, Vec3] = {}

        for v in request.vehicles:
            if not all(math.isfinite(c) for c in (v.px, v.py, v.pz)):
                context.abort(
                    grpc.StatusCode.INVALID_ARGUMENT,
                    f"vehicle {v.objectId!r} has a non-finite position ({v.px}, {v.py}, {v.pz})",
                )
            pos = Vec3(v.px, v.py, v.pz)
            if v.entity_type == coSim_pb2.EntityType.CAR:
                cars.append(VehicleState(v.objectId, pos))
            elif v.entity_type == coSim_pb2.EntityType.SATELLITE:
                satellites.append(SatelliteState(v.objectId, pos))
            elif v.entity_type == coSim_pb2.EntityType.UAV:
                reported_uavs[v.objectId] = pos
            # OPERATOR and anything else: not relevant to UAV placement

        with self._lock:
            if self._fm is None:
                context.abort(grpc.StatusCode.FAILED_PRECONDITION, "simulation not started: call Start first")
            try:
                self._fm.step(request.simTime, cars, satellites, reported_uavs)
            except ValueError as e:  # non-finite or backwards sim time
                context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(e))
        return coSim_pb2.StepReply(status="OK")

    # -------------------------------------------------------- GetManagedHosts
    def GetManagedHosts(self, request, context):
        with self._lock:
            if self._fm is None:
                context.abort(grpc.StatusCode.FAILED_PRECONDITION, "simulation not started: call Start first")
            uavs = self._fm.uavs()

        response = coSim_pb2.VehicleList()
        for u in uavs:
            response.vehicles.append(
                coSim_pb2.Vehicle(
                    objectId=u.id,
                    px=u.pos.x,
                    py=u.pos.y,
                    pz=u.pos.z,
                    speed=u.speed,
                    entity_type=coSim_pb2.EntityType.UAV,
                )
            )
        return response

    # ----------------------------------------------------------------- Finish
    def Finish(self, request, context):
        with self._lock:
            if self._fm is None:
                log.warning("Finish called but no simulation is running")
            else:
                log.info("Finish: simulation ended after %d steps at t=%.3f", self._fm.steps_executed, self._fm.sim_time)
            self._fm = None
        return Empty()


def serve(port: str, config_path) -> None:
    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=10),
        options=[
            ("grpc.max_receive_message_length", MAX_MESSAGE_BYTES),
            ("grpc.max_send_message_length", MAX_MESSAGE_BYTES),
        ],
    )
    coSim_pb2_grpc.add_CoSimServicer_to_server(CoSim(config_path), server)
    bound = server.add_insecure_port("[::]:" + port)
    if bound == 0:
        raise RuntimeError(f"could not bind gRPC port {port}")
    server.start()
    log.info("FM protocol translator listening on port %d", bound)

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    stop.wait()
    log.info("Shutting down")
    server.stop(grace=5).wait()


def main() -> None:
    parser = argparse.ArgumentParser(description="gRPC protocol translator for the UAV-placement functional model")
    parser.add_argument("-p", "--port", default=os.environ.get("COSIM_FM_PORT", DEFAULT_PORT), help="port to listen on")
    parser.add_argument(
        "--config", default=os.environ.get("COSIM_FM_CONFIG", str(DEFAULT_CONFIG_PATH)),
        help="default FM configuration (used when Start carries no config file)",
    )
    parser.add_argument("--log-level", default=os.environ.get("COSIM_FM_LOG_LEVEL", "INFO"))
    args = parser.parse_args()

    logging.basicConfig(
        level=args.log_level.upper(), stream=sys.stdout,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    serve(args.port, args.config)


if __name__ == "__main__":
    main()
