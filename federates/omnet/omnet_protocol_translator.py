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

from concurrent import futures
import glob
from io import BytesIO
import os
import signal, ctypes, ctypes.util, subprocess
import sys
from time import sleep, time
import time as time_module
import argparse
import zipfile
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
from federates.sumo import logWrapper as logWrapper
from typing import Optional
import grpc
from protoc_generated import coSim_pb2 as coSim_pb2
from protoc_generated import coSim_pb2_grpc as coSim_pb2_grpc
from protoc_generated import veinsserver_pb2 as veinsserver_pb2
from protoc_generated import veinsserver_pb2_grpc as veinsserver_pb2_grpc
from google.protobuf import struct_pb2
from google.protobuf.empty_pb2 import Empty     

_libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
PR_SET_PDEATHSIG = 1

class CoSim(coSim_pb2_grpc.CoSimServicer):
    def __init__(self, command:str):
        self._command = command
        self._airmobisim_launchd_port = None
        self._pid = None
        # self.start_simulator()
        self._stub_veins_server : Optional[veinsserver_pb2_grpc.VeinsServerStub] = None     
        

    def Start(self, request, context):

        # airmobisim_home = os.environ.get('AIRMOBISIMHOME')
        veins_server_home = os.path.join(os.environ.get('CO_SIM_FRAMEWORK_DIR'), "lib", "veins_server", "examples", "veins")
        if not veins_server_home:
            logWrapper.error("Error: CO_SIM_FRAMEWORK_DIR environment variable is not set.", True)
            sys.exit(1)

        # ----- receive config file
        if request.configFile:
            logWrapper.info("Received configuration file from client. Starting simulation with provided configuration.", True)
            # Here you would parse the configuration and set up the simulation accordingly.
            # For simplicity, we are just logging the received configuration.
            # logWrapper.debug(f"Received configuration file content: {request.configFile}", True)
            

            save_dir = os.path.join(os.environ.get('CO_SIM_FRAMEWORK_DIR'), "lib", "veins-simu5g", "examples", "co_simulation")

            with zipfile.ZipFile(BytesIO(request.configFile), 'r') as zf:
                zf.extractall(save_dir)
                logWrapper.info(f"Extracted configuration files to {save_dir}", True)
            
        
        else:
            logWrapper.info("No configuration file received from client. Starting simulation with default configuration.", True)
            sys.exit("No configuration file received from client. Please provide a configuration file to start the simulation.")
        
        # ----------------------
        
        def find_temp_file(dirpath):
            
            cur_pid = os.getpid()
            # pattern = os.path.join(dirpath, f"{cur_pid}.tmp")
            pattern = os.path.join(dirpath, "*.tmp")
            matches = glob.glob(pattern)

            if not matches:
                return "/nonexistent_directory/invalid_file.tmp"
                # return None
            if len(matches) > 1:
                logWrapper.warning(f"More than one *.tmp file found in {dirpath}: {matches}", True)
                sys.exit(1)

            return matches[0]
        

        pid = os.fork()
        print(f"PID: {pid}")
        logWrapper.debug(f"PID: {pid}")
        if pid == 0:                           # ------------ CHILD -----------
            """Ignore Ctrl-C and tie the child’s life-cycle to its parent."""                              
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            if _libc.prctl(PR_SET_PDEATHSIG, signal.SIGTERM) != 0:
                raise OSError("prctl failed")
            # Replace the child with your server script.
            runnumber = 0                              #TODO: compute dynamically
            # veins_server_home = os.path.join(os.environ["CO_SIM_FRAMEWORK_DIR"], "lib", "veins_server", "examples", "veins")
            veins_server_home = os.path.join(os.environ["CO_SIM_FRAMEWORK_DIR"], "lib", "veins-simu5g", "examples", "co_simulation")
            child_env = os.environ.copy()
            # child_env.pop("VIRTUAL_ENV", None)
            # child_env.pop("PYTHONPATH", None)
            os.chdir(veins_server_home)
            args = []
            
            # Add valgrind if enabled via environment variable
            valgrind_enabled = os.environ.get('USE_VALGRIND', '0') == '1'
            if valgrind_enabled:
                args = [
                    "valgrind",
                    "--tool=memcheck",
                    "--leak-check=full",
                    "--show-leak-kinds=all",
                    "--track-origins=yes",
                    "--verbose",
                    f"--log-file={os.path.join(veins_server_home, 'valgrind_%p.log')}",
                ]
            
            if self._command == "Cmdenv":
                args.extend([
                    "./run", 
                    "-u", "Cmdenv",
                    # "-c", "WithBeaconing",
                    "-r", str(runnumber),
                ])
            elif self._command == "Qtenv":
                args.extend([
                    "./run",
                    "-u", "Qtenv",
                    "-r", str(runnumber),
                ])
            else:
                raise ValueError(f"Unsupported OMNeT++ user interface: {self._command}")
            logWrapper.debug(f"Starting OMNeT++ with command: {args}", True)
            os.execvpe(args[0], args, child_env)

            
            
            # os.execl("/bin/sh", "sh", "-c", cmd)       # never returns if exec succeeds
            os._exit(1)                                # reached only if exec fails

        else:                                          # ------------ PARENT -----------
            self._pid = pid 
            # veins_server_home = os.path.join(os.environ["CO_SIM_FRAMEWORK_DIR"], "lib", "veins-simu5g", "scenarios", "co_simulation")
            tmp_file_path = os.path.join(os.environ["CO_SIM_FRAMEWORK_DIR"], "lib", "veins-simu5g")
            tmp_path = find_temp_file(tmp_file_path)

            # Use longer timeout if running with valgrind (much slower startup)
            valgrind_enabled = os.environ.get('USE_VALGRIND', '0') == '1'
            max_wait_time = 180 if valgrind_enabled else 20
            deadline = time_module.time() + max_wait_time
            if valgrind_enabled:
                logWrapper.debug(f"Valgrind enabled: using extended timeout of {max_wait_time} seconds for OMNeT++ startup", True)
            logWrapper.debug(f"Waiting for omnet to start. Max wait time: {max_wait_time} seconds.")

            while not os.path.exists(tmp_path):
                if time_module.time() > deadline:
                    print(f"Error: Timeout for omnet port file : {tmp_path}")
                    logWrapper.error(f"Timeout for omnet port file : {tmp_path}")
                    raise TimeoutError(f"Timeout for omnet port file : {tmp_path}")
                time_module.sleep(0.1)
                tmp_path = find_temp_file(tmp_file_path)

            with open(tmp_path, 'r') as f:
                port_str = f.read().strip()
            os.remove(tmp_path)
            try:
                port = int(port_str)
            except ValueError:
                print(f"Error: Invalid port number in file: {tmp_path}")
                logWrapper.error(f"Invalid port number in file: {tmp_path}")
                raise RuntimeError(f"Invalid port number in file: {tmp_path}")
            logWrapper.debug(f"omnet is running on port: {port}")

            target = f"localhost:{port}"
            channel = grpc.insecure_channel(target)
            try:
                grpc.channel_ready_future(channel).result(timeout=10)
            except grpc.FutureTimeoutError:
                raise RuntimeError(f"Could not connect to omnet on port {port}")
            
            self._stub_veins_server = veinsserver_pb2_grpc.VeinsServerStub(channel)

                
            return struct_pb2.Value()
    
    
    def ExecuteOneTimeStep(self, request, context):
        logWrapper.debug(f" ExecuteOneTimeStep method called.")
        step_request_byte = request.SerializeToString()
        forward_step_request = veinsserver_pb2.StepRequest()
        forward_step_request.ParseFromString(step_request_byte)
        try:
            response = self._stub_veins_server.StepSimulation(forward_step_request)
            response_byte = response.SerializeToString()
            forward_response = coSim_pb2.StepReply()
            forward_response.ParseFromString(response_byte)
        except grpc.RpcError as e:
            logWrapper.error(f"Error in ExecuteOneTimeStep: {e.code()} - {e.details()}")
            sys.exit(1)

        
        # return struct_pb2.Value()
        return forward_response

       
    def QueryRequest(self, request, context):
        logWrapper.debug(f"QueryRequest method called.")
        # query_request_byte = request.SerializeToString()
        # forward_query_request = veinsserver_pb2.QueryRequest()
        # forward_query_request.ParseFromString(query_request_byte)
        try:
            response = self._stub_veins_server.QueryRequest(Empty())
            response_byte = response.SerializeToString()
            forward_response = coSim_pb2.Requests()
            forward_response.ParseFromString(response_byte)
            
            # logWrapper.debug(f"QueryRequest received {len(forward_response.requestId)} requests.", True)
        except grpc.RpcError as e:
            logWrapper.error(f"Error in QueryRequest: {e.code()} - {e.details()}")
            raise grpc.RpcError(e.code(), e.details()) 
        return forward_response
    
    def DeleteHost(self, request, context):
        

        # return Empty()
        raise NotImplementedError("DeleteHost method is not implemented yet.")
    
    def InsertHost(self, request, context):
        raise NotImplementedError("InsertHost method is not implemented yet.")
    
    def SetAttribute(self, request: coSim_pb2.Request, context: grpc.ServicerContext):
        if request.attribute == coSim_pb2.Request.Attribute.MESSAGE:
            try:
                request_byte = request.SerializeToString()
                forward_request = veinsserver_pb2.Request()
                forward_request.ParseFromString(request_byte)
                response = self._stub_veins_server.TxMessages(forward_request)
                return Empty()
            except grpc.RpcError as e:
                logWrapper.error(f"Error in TxMessages from omnet to veins server: {e}, details: {e.details()}", True)
                sys.exit("Error in TxMessages from omnet to veins server")
            

        if request.category == coSim_pb2.Request.Category.POLYGON :
            if request.attribute == coSim_pb2.Request.Attribute.SHAPE:
                if request.forAll == True:
                    try:
                        forward_request = veinsserver_pb2.PolygonList()
                        forward_request.ParseFromString(request.value.polygonList.SerializeToString())
                        forward_request.requestId = request.requestId
                        forward_request.timestamp = request.timestamp
                        response = self._stub_veins_server.SetPolygon(forward_request)
                        return Empty()
                    except grpc.RpcError as e:
                        logWrapper.error(f"Error in getting polygon shape from sumo: {e}, details: {e.details}", True)
                        sys.exit("Error in getting polygon shape from sumo")
                
                else:
                    raise NotImplementedError("SetAttribute for polygon shape not implemented for specific host")
            else:
                raise NotImplementedError(f"SetAttribute method not implemented for attribute: {request.attribute} in category: {request.category}")
        elif request.category == coSim_pb2.Request.Category.LANE:
            if request.attribute == coSim_pb2.Request.Attribute.SHAPE:
                if request.forAll == True:
                    try:
                        forward_request = veinsserver_pb2.LaneList()
                        forward_request.ParseFromString(request.value.laneList.SerializeToString())
                        response = self._stub_veins_server.SetLaneShape(forward_request)
                        return Empty()
                    except grpc.RpcError as e:
                        logWrapper.error(f"Error in getting lane shape from sumo: {e}, details: {e.details}", True)
                        sys.exit("Error in getting lane shape from sumo")
                else:
                    raise NotImplementedError("SetAttribute for lane shape not implemented for specific host")
        elif request.category == coSim_pb2.Request.Category.MAP:
            if request.attribute == coSim_pb2.Request.Attribute.BOUNDARIES:
                try:
                    print("om proto forwarding network request to veins server")
                    forward_request = veinsserver_pb2.PGBoundary()
                    # forward_request.ParseFromString(request.value.SerializeToString())
                    # forward_request.first.x = 644465.09
                    # forward_request.first.y = 5491786.25
                    # forward_request.second.x = 647071
                    # forward_request.second.y = 5491795
                    forward_request.ParseFromString(request.value.pgBoundary.SerializeToString())
                    
                    response = self._stub_veins_server.SetPlayGroundBoundary(forward_request)

                    return Empty()

                except grpc.RpcError as e:
                    logWrapper.error(f"Error in getting playground boundary from sumo: {e}, details: {e.details}", True)
                    sys.exit("Error in getting playground boundary from sumo")
            else:
                raise NotImplementedError(f"SetAttribute method not implemented for attribute: {request.attribute} in category: {request.category}")

        else:
            raise NotImplementedError(f"SetAttribute method not implemented for category: {request.category}")
    
    def TxMessages(self, request: coSim_pb2.Requests, context: grpc.ServicerContext):
        logWrapper.debug(f"TxMessages method called.")
        try:
            request_byte = request.SerializeToString()
            forward_request = veinsserver_pb2.Requests()
            forward_request.ParseFromString(request_byte)
            response = self._stub_veins_server.TxMessages(forward_request)
            
        except grpc.RpcError as e:
            logWrapper.error(f"Error in TxMessages: {e.code()} - {e.details()}")
            sys.exit(1)

        return Empty()

    def SetPlayGroundBoundary(self, request, context):
        logWrapper.debug(f"SetPlayGroundBoundary method called.")
        try:
            request_byte = request.SerializeToString()
            forward_request = veinsserver_pb2.PGBoundary()
            forward_request.ParseFromString(request_byte)
            response = self._stub_veins_server.SetPlayGroundBoundary(forward_request)
            
        except grpc.RpcError as e:
            logWrapper.error(f"Error in SetPlayGroundBoundary: {e.code()} - {e.details()}")
            sys.exit(1)

        return struct_pb2.Value()

    def SetPolygon(self, request, context):
        logWrapper.debug(f"SetPolygon method called.")
        try:
            request_byte = request.SerializeToString()
            forward_request = veinsserver_pb2.PolygonList()
            forward_request.ParseFromString(request_byte)
            response = self._stub_veins_server.SetPolygon(forward_request)
            
        except grpc.RpcError as e:
            logWrapper.error(f"Error in SetPolygon: {e.code()} - {e.details()}")
            raise grpc.RpcError(e.code(), e.details())

        return struct_pb2.Value()

    def SetLaneShape(self, request, context):
        logWrapper.debug(f"SetLaneShape method called.")
        try:
            request_byte = request.SerializeToString()
            forward_request = veinsserver_pb2.LaneList()
            forward_request.ParseFromString(request_byte)
            response = self._stub_veins_server.SetLaneShape(forward_request)
            
        except grpc.RpcError as e:
            logWrapper.error(f"Error in SetLaneShape: {e.code()} - {e.details()}")
            raise grpc.RpcError(e.code(), e.details()) 
        return struct_pb2.Value()
    
    # def Finish(self, request, context):
    #     logWrapper.debug(f"Finish method called.") 
    #     try:
    #         response =  self._stub_veins_server.Finish(Empty())
            
            
    #     except grpc.RpcError as e:
    #         logWrapper.error(f"Error in Finish: {e.code()} - {e.details()}", True)
    #         sys.exit(1)
        
    #     if getattr(self, "_pid", None):
    #         try:
    #             logWrapper.debug(f"Terminating spawned OMNeT child PID={self._pid}", True)
    #             os.kill(self._pid, signal.SIGTERM)
    #         except ProcessLookupError:
    #             logWrapper.debug(f"OMNeT child PID {self._pid} not found (already exited)", True)
    #         except Exception as e:
    #             logWrapper.error(f"Error sending SIGTERM to OMNeT child: {e}", True)

    #         # wait a short while for the child to exit
    #         timeout = 5.0
    #         poll_interval = 0.1
    #         waited = 0.0
    #         try:
    #             while waited < timeout:
    #                 # os.waitpid returns (0,0) if still running with WNOHANG
    #                 pid, status = os.waitpid(self._pid, os.WNOHANG)
    #                 if pid == 0:
    #                     time_module.sleep(poll_interval)
    #                     waited += poll_interval
    #                     continue
    #                 else:
    #                     logWrapper.debug(f"OMNeT child PID {self._pid} exited with status {status}", True)
    #                     break
    #             else:
    #                 # still alive -> escalate
    #                 logWrapper.debug(f"OMNeT child PID {self._pid} did not exit; sending SIGKILL", True)
    #                 try:
    #                     os.kill(self._pid, signal.SIGKILL)
    #                 except ProcessLookupError:
    #                     pass
    #                 except Exception as e:
    #                     logWrapper.error(f"Error sending SIGKILL to OMNeT child: {e}", True)
    #                 try:
    #                     os.waitpid(self._pid, 0)
    #                 except Exception:
    #                     pass
    #         finally:
    #             self._pid = None

    #     return Empty()
    def Finish(self, request, context):
        logWrapper.debug("Finish method called.", True)

        # 1) Ask Veins/OMNeT++ to end the simulation cleanly
        try:
            _ = self._stub_veins_server.Finish(Empty())
        except grpc.RpcError as e:
            logWrapper.error(f"Error in Finish: {e.code()} - {e.details()}", True)
            sys.exit(1)

        pid = getattr(self, "_pid", None)
        if pid is not None:
            timeout = 5.0          # seconds to wait for clean exit
            poll_interval = 0.1
            waited = 0.0
            logWrapper.debug(f"Waiting for OMNeT child PID={pid} to exit cleanly", True)

            try:
                # 2) First: give OMNeT++ a chance to shut down by itself
                while waited < timeout:
                    rpid, status = os.waitpid(pid, os.WNOHANG)
                    if rpid == 0:
                        time_module.sleep(poll_interval)
                        waited += poll_interval
                        continue
                    else:
                        logWrapper.debug(f"OMNeT child PID {pid} exited with status {status}", True)
                        break
                else:
                    # 3) Still alive -> send SIGTERM (graceful kill)
                    logWrapper.debug(f"OMNeT child PID {pid} did not exit; sending SIGTERM", True)
                    try:
                        # If you spawned with start_new_session=True, prefer:
                        # os.killpg(os.getpgid(pid), signal.SIGTERM)
                        os.kill(pid, signal.SIGTERM)
                    except ProcessLookupError:
                        logWrapper.debug(f"OMNeT child PID {pid} not found (already exited)", True)
                    except Exception as e:
                        logWrapper.error(f"Error sending SIGTERM to OMNeT child: {e}", True)

                    # 4) Wait a bit more; if still alive -> SIGKILL
                    extra_timeout = 3.0
                    waited_extra = 0.0
                    while waited_extra < extra_timeout:
                        rpid, status = os.waitpid(pid, os.WNOHANG)
                        if rpid == 0:
                            time_module.sleep(poll_interval)
                            waited_extra += poll_interval
                            continue
                        else:
                            logWrapper.debug(
                                f"OMNeT child PID {pid} exited after SIGTERM with status {status}", True
                            )
                            break
                    else:
                        logWrapper.debug(f"OMNeT child PID {pid} still alive; sending SIGKILL", True)
                        try:
                            # os.killpg(os.getpgid(pid), signal.SIGKILL)
                            os.kill(pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        except Exception as e:
                            logWrapper.error(f"Error sending SIGKILL to OMNeT child: {e}", True)
                        try:
                            os.waitpid(pid, 0)
                        except Exception:
                            pass
            finally:
                self._pid = None

        return Empty()

        
        
    

    
    def GetManagedHosts(self, request, context):
        
        raise NotImplementedError("GetManagedHosts method is not implemented yet.")
    
    
   

    
    

    
    
    
    def read_output(self,pipe):
        
        try:
            for line in iter(pipe.readline, ''):
                print(line, end='')
            
        except Exception as e:
            print(f"Error reading output: {e}")
        finally:
            pipe.close()


    
    def close_sumo(self):
        raise NotImplementedError("close_sumo method is not implemented yet.")







def serve(port: str, command: str): 
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    coSim_pb2_grpc.add_CoSimServicer_to_server(CoSim(command), server)
    server.add_insecure_port("[::]:" + port)
    server.start()
    print("omnet protocol transslator strServer started, listening on " + port)
    logWrapper.debug("omnet protocol transslator Server started, listening on " + port)
    logWrapper.debug("bal")
    server.wait_for_termination()



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Importing sumo commands')
    parser.add_argument("-p", "--port", dest="port", type=str, default="50052", action="store", help="listen for connections on PORT ", metavar="PORT")
    parser.add_argument(
        '-c',
        choices=("Cmdenv", "Qtenv"),
        default="Cmdenv",
        help='OMNeT++ user interface (default: Qtenv)',
    )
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
    
    
    launchd_port = args.port
    command = args.c
    
    try:   
        serve(launchd_port, command)
    except Exception as e:
        print("omnet_protocol_translator server could not start: ", e)
        logWrapper.critical("omnet_protocol_translator server could not start: ", e)
        sys.exit(1)




       
