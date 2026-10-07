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

import json
import sys

import grpc
from concurrent.futures import ThreadPoolExecutor
import threading
from ..simulation import Simulation as Sim
from ..apps import Application, Operator
from .pb import coSim_pb2 as pb, coSim_pb2_grpc as api
# from src.logWrapper import logWrapper 
from .. import logWrapper as logWrapper
from google.protobuf import empty_pb2 
from google.protobuf import struct_pb2
from pathlib import Path
from io import BytesIO
import zipfile

_FACTORIES = {"application": Application, "operator": Operator}
_MESSAGE_TYPE_MAP = {
    "V2V": pb.MessageType.V2V,
    "V2I": pb.MessageType.V2I,
    "V2N": pb.MessageType.V2N,
    "V2S": pb.MessageType.V2S,
    "S2S": pb.MessageType.S2S,
}
_server_instance = None

class CoSimServicer(api.CoSimServicer):
    def __init__(self, sim: Sim):
        self.sim = sim
        self._init_done = False
        self._pending = []  # apps queued before Initialize()

    def Start(self, request, context):
        logWrapper.info("Co-Simulation Server started.", True)
        self.sim.add_application(Operator("operator", "OPERATOR"))
        logWrapper.info(f"Added Operator application to simulation. app list is = {self.sim.get_app_count()}", True)
        if request.configFile:
            logWrapper.info("Received configuration file from client. Starting simulation with provided configuration.", True)
            # Here you would parse the configuration and set up the simulation accordingly.
            # For simplicity, we are just logging the received configuration.
            # logWrapper.debug(f"Received configuration file content: {request.configFile}", True)
            

            save_dir = Path(__file__).resolve().parent

            with zipfile.ZipFile(BytesIO(request.configFile), 'r') as zf:
                zf.extractall(save_dir)
                logWrapper.info(f"Extracted configuration files to {save_dir}", True)
            
        
        else:
            logWrapper.info("No configuration file received from client. Starting simulation with default configuration.", True)
            sys.exit("No configuration file received from client. Please provide a configuration file to start the simulation.")
        
        config_file_path = save_dir / "application_config.json"
        with config_file_path.open('r', encoding='utf-8') as f:
            config = json.load(f)
        
        max_time = config.get("simulation_max_time")
        step_length = config.get("simulation_step_length")

        self.sim._reset_simulation_parameters(step_length, max_time)
        
        return empty_pb2.Empty()

    def ExecuteOneTimeStep(self, request, context):
        incoming_ids = set()

        for vehicle in request.vehicles:
            incoming_ids.add(vehicle.objectId)
            # logWrapper.info(f"Received vehicle with objectId: {vehicle.objectId}", True)
            entity_type = vehicle.entity_type
            try:
                entity_type_name = pb.EntityType.Name(entity_type)
            except ValueError:
                entity_type_name = f"UNKNOWN({entity_type})"
            # if entity_type_name == "SATELLITE":
            #     logWrapper.info(f"Received a satellite with objectId: {vehicle.objectId}", True)
            #     continue
            inserted = self.sim.add_application(Application(addr=vehicle.objectId, entity_type=entity_type_name))
            # logWrapper.info(
            #     f"Vehicle with objectId: {vehicle.objectId} has type: {entity_type_name}",
            #     True,
            # )
            # if inserted:
            #     logWrapper.info(f"Inserted vehicle with objectId: {vehicle.objectId} into simulation.", True)
            # else:
            #     logWrapper.info(f"Vehicle with objectId: {vehicle.objectId} already exists in simulation.", True)

        # logWrapper.info(f"After inserting vehicles , total app count: {self.sim.get_app_count()}", True)
        
        
        # remove apps who already are out of the simulation 
        apps = set(self.sim.state().get("apps", []))
        for addr in apps:
            if addr == "operator":   #FIXME: assuming the simulaiton ocnsider one operator this  coming from omnet network
                continue
            if addr not in incoming_ids:
                self.sim.remove_application(addr)
                # logWrapper.info(f"Removed vehicle with objectId: {addr} from simulation.", True)         
    
        # t = self.sim.run_until(self.sim.t + 5)
        t = self.sim.process_next_step()

        logWrapper.info(f"ExecuteOneTimeStep is called After running for ticks = {t} and simulation time = {self.sim.get_sim_time()} , total app count: {self.sim.get_app_count()}", True)

        return pb.StepReply(status="All good")
            
    def QueryRequest(self, request, context):
        requests = self.sim.extract_pending_requests()
        request_list = pb.Requests()

        # Build one request per message_type so middleware can route each batch correctly.
        grouped_messages = {}

        for evt in requests:
            temp_msg = pb.Message()
            msg = evt.data
            temp_msg.senderId = msg.src
            temp_msg.receiverId = msg.dst
            temp_msg.sequenceNumber = evt.seq
            temp_msg.payloadSize = msg.payload_size

            msg_type_enum = _MESSAGE_TYPE_MAP.get(msg.message_type)
            if msg_type_enum is None:
                logWrapper.error(
                    f"Unknown message type: {msg.message_type} for message with sequence number {evt.seq}. Must contain a message type for routing",
                    True,
                )
                sys.exit(
                    f"Unknown message type: {msg.message_type} for message with sequence number {evt.seq}. Must contain a message type for routing"
                )

            temp_msg.message_type = msg_type_enum
            grouped_messages.setdefault(msg_type_enum, pb.Messages()).messages.append(temp_msg)

        for msg_type_enum, messages in grouped_messages.items():
            request = request_list.requests.add()
            request.attribute = pb.Request.Attribute.MESSAGE
            request.type = pb.Request.RequestType.TX_MESSAGE
            request.category = pb.Request.Category.NETWORK
            request.message_type = msg_type_enum
            request.value.messages.CopyFrom(messages)
        
        return request_list
    
    def Finish(self, request, context):
        global _server_instance
        self.sim.finish()
        logWrapper.info(" Finishing application_sim", True)
        if _server_instance:
            logWrapper.info(" Stopping gRPC server for application_sim from Finish()", True)
            threading.Thread(target= lambda: _server_instance.stop(grace=0), daemon=True).start()

        return empty_pb2.Empty()
    
    def SetAttribute(self, request, context):
        if request.attribute == pb.Request.Attribute.MESSAGE:
            if request.type == pb.Request.RequestType.RX_MESSAGE:
                for msg in request.value.messages.messages:
                    seqNum = msg.sequenceNumber
                    receiver = msg.receiverId
                    self.sim.process_received_messages(seqNum, receiver)
                    logWrapper.info(f"Processed RX_MESSAGE for receiver: {receiver} with sequenceNumber: {seqNum}", True)


            elif request.type == pb.Request.RequestType.DX_MESSAGE:
                for msg in request.value.messages.messages:
                    seqNum = msg.sequenceNumber
                    self.sim.process_dropped_messages(seqNum)
                    logWrapper.info(f"Processed DX_MESSAGE with sequenceNumber: {seqNum}", True)

            else:
                raise NotImplementedError("This method is not implemented for message type other than RX_MESSAGE and DX_MESSAGE")

        else:
            raise NotImplementedError("This method is not implemented for attribute other than MESSAGE")

        return empty_pb2.Empty()


    

    def Step(self, request, context):
        n = request.ticks or 1
        t = self.sim.run_until(self.sim.t + n)
        return pb.StepReply(tick=t)

    def Send(self, request, context):
        self.sim.send(request.src or "rpc", request.dst, request.kind,
                      dict(request.payload), delay_ticks=request.delay or 1)
        return pb.Ack(ok=True, msg="queued")

    def State(self, request, context):
        s = self.sim.state()
        return pb.StateReply(tick=s["tick"], max_tick=s["max_tick"], done=s["done"], apps=s["apps"])

    # def Finish(self, request, context):
    #     self.sim.finish()
    #     return empty_pb2.Empty()

def serve(sim: Sim, host: str = "0.0.0.0", port: int = 50055):
    global _server_instance
    server = grpc.server(ThreadPoolExecutor(max_workers=8))
    api.add_CoSimServicer_to_server(CoSimServicer(sim), server)
    server.add_insecure_port(f"{host}:{port}")
    server.start()
    _server_instance = server
    print(f"[gRPC] listening on {host}:{port}")
    logWrapper.info(f"[gRPC] listening on {host}:{port}")
    server.wait_for_termination()
