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
import os
import signal, ctypes, ctypes.util, subprocess
import sys
from time import sleep, time
import time as time_module
import argparse
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
from federates.sumo import logWrapper as logWrapper
from typing import Optional
import grpc
from protoc_generated import coSim_pb2 as coSim_pb2
from protoc_generated import coSim_pb2_grpc as coSim_pb2_grpc
from protoc_generated import airmobisim_pb2 as airmobisim_pb2
from protoc_generated import airmobisim_pb2_grpc as airmobisim_pb2_grpc
from google.protobuf import struct_pb2
from google.protobuf.empty_pb2 import Empty  
from pathlib import Path
from io import BytesIO
import zipfile


_libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
PR_SET_PDEATHSIG = 1

child_pid = None
server = None
_shutdown_requested = False

def cleanup():
    """
    Cleanup function to terminate the subprocess and close the server.
    """
    global child_pid, server
    if child_pid is not None:
        try:
            os.killpg(os.getpgid(child_pid), signal.SIGTERM)
            for _ in range(5):
                pid, status = os.waitpid(child_pid, os.WNOHANG)
                if pid != 0:
                    break
                time_module.sleep(1)
            
            else: 
                logWrapper.warning(f"Child process {child_pid} did not terminate gracefully, sending SIGKILL.", True)
                os.killpg(os.getpgid(child_pid), signal.SIGKILL)
                os.waitpid(child_pid, 0)
            logWrapper.info(f"Subprocess with PID {pid} terminated.", True)
        except Exception as e:
            logWrapper.warning(f"Error during cleanup: {e}", True)



class CoSim(coSim_pb2_grpc.CoSimServicer):
    def __init__(self):
        self._airmobisim_launchd_port = None
        self._pid = None
        # self.start_simulator()
        self._stub_airmobisim : Optional[airmobisim_pb2_grpc.AirmobiSimStub] = None
        self._airmobisim_channel: Optional[grpc.Channel] = None
        self._airmobisim_home: Optional[str] = None
        
      

    

    def Start(self, request, context):

        
        airmobisim_home = os.path.join(os.environ.get('CO_SIM_FRAMEWORK_DIR'), "lib", "AirMobiSim" )
        self._airmobisim_home = airmobisim_home

        # ----- receive config file
        if request.configFile:
            logWrapper.info("Received configuration file from client. Starting simulation with provided configuration.", True)
            # Here you would parse the configuration and set up the simulation accordingly.
            # For simplicity, we are just logging the received configuration.
            # logWrapper.debug(f"Received configuration file content: {request.configFile}", True)
            

            save_dir = os.path.join(airmobisim_home, "examples", "simpleSimulation")

            with zipfile.ZipFile(BytesIO(request.configFile), 'r') as zf:
                zf.extractall(save_dir)
                logWrapper.info(f"Extracted configuration files to {save_dir}", True)
            
        
        else:
            logWrapper.info("No configuration file received from client. Starting simulation with default configuration.", True)
            sys.exit("No configuration file received from client. Please provide a configuration file to start the simulation.")
        
        # ----------------------
        
        if not airmobisim_home:
            print("Error: AIRMOBISIMHOME environment variable is not set.")
            logWrapper.error("Error: AIRMOBISIMHOME environment variable is not set.")
            sys.exit(1)
        
        def find_temp_file(dirpath):
            cur_pid = os.getpid()
            # pattern = os.path.join(dirpath, f"{cur_pid}.tmp")
            # pattern = os.path.join(dirpath, f"*.tmp")
            pattern = os.path.join(dirpath, "*.tmp")
           
            matches = glob.glob(pattern)

            logWrapper.debug(f"Searching for temporary file in {dirpath} with pattern {pattern}. Found: {matches}", True)

            if not matches:
                return "/nonexistent_directory/invalid_file.tmp"
            if len(matches) > 1:
                logWrapper.warning(f"More than one *.tmp file found in {dirpath}: {matches}", True)
                sys.exit(1)

            return matches[0]
        

        pid = os.fork()
        logWrapper.debug(f"PID: {pid}", True)
        if pid == 0:                           # ------------ CHILD -----------
            """Ignore Ctrl-C and tie the child’s life-cycle to its parent."""                              
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            if _libc.prctl(PR_SET_PDEATHSIG, signal.SIGTERM) != 0:
                raise OSError("prctl failed")
            # Replace the child with your server script.
            runnumber = 0                              #TODO: compute dynamically
            
            airmobisim_dir = airmobisim_home
            child_env = os.environ.copy()
            child_env.pop("VIRTUAL_ENV", None)
            child_env.pop("PYTHONPATH", None)
            os.chdir(airmobisim_dir)
            
            #FIXME: only for logging time : comment uncomment to enable/disable
            #-------- time calculation --------------
            
            # time_output_file = os.path.join(airmobisim_dir, "time_only_airmobisim_time.txt")
            # time_bin = "/usr/bin/gnutime"
            # args = [
            #     time_bin,
            #     "-f", "real %E\nuser %U\nsys %S",
            #     "-o", time_output_file,
            #     "poetry",
            #     "--directory", airmobisim_dir,
            #     "run", "python",
            #     "airmobisim.py",
            #     "--omnetpp",
            #     "--r", str(runnumber),
            # ]
            # os.execvpe(time_bin, args, child_env)
            # logWrapper.debug(f"Starting Airmobisim with command: {args}", True)
            # os._exit(1) 
            
            # -------- end time calculation --------------
            
            #-------- normal execution --------------
            args = [
                "poetry",
                "--directory", airmobisim_dir,
                "run", "python",
                "airmobisim.py",
                "--omnetpp",
                "--r", str(runnumber),
            ]
            logWrapper.debug(f"Starting Airmobisim with command: {args}", True)
            os.execvpe("poetry", args, child_env)
            os._exit(1)                                # reached only if exec fails

        else:                                          # ------------ PARENT -----------
            global child_pid
            self._pid = pid 
            child_pid = pid
            tmp_path = find_temp_file(airmobisim_home)

            max_wait_time = 20
            deadline = time_module.time() + max_wait_time
            logWrapper.debug(f"Waiting for Airmobisim to start. Max wait time: {max_wait_time} seconds.")

            while not os.path.exists(tmp_path):
                if time_module.time() > deadline:
                    logWrapper.error(f"Timeout for Airmobisim port file : {tmp_path}", True)
                    raise TimeoutError(f"Timeout for Airmobisim port file : {tmp_path}")
                time_module.sleep(0.1)
                tmp_path = find_temp_file(airmobisim_home)

            with open(tmp_path, 'r') as f:
                port_str = f.read().strip()
            os.remove(tmp_path)
            try:
                port = int(port_str)
            except ValueError:
                logWrapper.error(f"Invalid port number in file: {tmp_path}", True)
                raise RuntimeError(f"Invalid port number in file: {tmp_path}")
            logWrapper.debug(f"Airmobisim is running on port: {port}")

            target = f"localhost:{port}"
            channel = grpc.insecure_channel(target)
            try:
                grpc.channel_ready_future(channel).result(timeout=10)
            except grpc.FutureTimeoutError:
                raise RuntimeError(f"Could not connect to Airmobisim on port {port}")
            
            self._airmobisim_channel = channel
            self._stub_airmobisim = airmobisim_pb2_grpc.AirMobiSimStub(channel)
            self._stub_airmobisim.Start(Empty())

                
            return struct_pb2.Value()
    
    
    def ExecuteOneTimeStep(self, request, context):
        logWrapper.debug(f" ExecuteOneTimeStep method called.")
        
        try:
            managed_hosts = self._stub_airmobisim.ExecuteOneTimeStep(Empty())
            logWrapper.debug(f"Successfully executed ExecuteOneTimeStep in Airmobisim.")
            vehicle_list = coSim_pb2.VehicleList()
            for host in managed_hosts.responses:
                tempVehicle = coSim_pb2.Vehicle()
                tempVehicle.objectId = str(host.id)
                tempVehicle.px = host.x
                tempVehicle.py = host.y
                tempVehicle.pz = host.z
                tempVehicle.speed = host.speed
                tempVehicle.angle = host.angle
                
                vehicle_list.vehicles.append(tempVehicle)
            

            
        except Exception as e:
            print(f"Error in airmobisim ExecuteOneTimeStep while send simstep command: {e}")

        return struct_pb2.Value()

       
    
    
    
    def DeleteHost(self, request, context):
        

        # return Empty()
        raise NotImplementedError("DeleteHost method is not implemented yet.")
    
    def InsertHost(self, request, context):
        raise NotImplementedError("InsertHost method is not implemented yet.")
    
    def SetAttributeValue(self, request: coSim_pb2.Request, context: grpc.ServicerContext):
        raise NotImplementedError("SetAttributeValue method is not implemented yet.")
    
   
    
    def Finish(self, request, context):
        
        # 1) AirMobiSim to shut down via gRPC (if available)
        try:
            if self._stub_airmobisim is not None:
                _ = self._stub_airmobisim.Finish(Empty(), timeout=5)
        except Exception as e:
            logWrapper.warning(f"Error calling AirmobiSim Finish RPC: {e}", True)

        # 2) Wait for child exit with timeout; force terminate if needed.
        if self._pid is not None:
            pid = self._pid
            try:
                deadline = time_module.time() + 10
                exited = False
                while time_module.time() < deadline:
                    waited_pid, status = os.waitpid(pid, os.WNOHANG)
                    if waited_pid != 0:
                        logWrapper.info(f"AirMobiSim process {waited_pid} exited with status {status}.", True)
                        exited = True
                        break
                    time_module.sleep(0.2)

                if not exited:
                    pgid = os.getpgid(pid)
                    logWrapper.warning(
                        f"AirMobiSim process {pid} did not exit after Finish RPC; sending SIGTERM to pgid {pgid}.",
                        True,
                    )
                    os.killpg(pgid, signal.SIGTERM)
                    for _ in range(20):
                        waited_pid, status = os.waitpid(pid, os.WNOHANG)
                        if waited_pid != 0:
                            logWrapper.info(f"AirMobiSim process {waited_pid} exited with status {status} after SIGTERM.", True)
                            exited = True
                            break
                        time_module.sleep(0.2)

                if not exited:
                    pgid = os.getpgid(pid)
                    logWrapper.warning(
                        f"AirMobiSim process {pid} still alive; sending SIGKILL to pgid {pgid}.",
                        True,
                    )
                    os.killpg(pgid, signal.SIGKILL)
                    waited_pid, status = os.waitpid(pid, 0)
                    logWrapper.info(f"AirMobiSim process {waited_pid} exited with status {status} after SIGKILL.", True)
            except ChildProcessError:
                logWrapper.warning("AirMobiSim process already exited.", True)
            except Exception as e:
                logWrapper.error(f"Error waiting for AirMobiSim process: {e}", True)
                raise RuntimeError(f"Error waiting for AirMobiSim process: {e}")
            finally:
                global child_pid
                self._pid = None
                child_pid = None
        else:
            logWrapper.warning("AirMobiSim process is not running. No child process to wait for", True)

        if self._airmobisim_channel is not None:
            self._airmobisim_channel.close()
            self._airmobisim_channel = None

        global _shutdown_requested
        _shutdown_requested = True
        return struct_pb2.Value()
    

    
    def GetManagedHosts(self, request, context):
        try:
            response = self._stub_airmobisim.GetManagedHosts(Empty())
            logWrapper.debug(f"Successfully executed GetManagedHosts in Airmobisim.")
            vehicle_list = coSim_pb2.VehicleList()
            for host in response.uavs:
                tempVehicle = coSim_pb2.Vehicle()
                tempVehicle.objectId = str(host.id)
                tempVehicle.px = host.x
                tempVehicle.py = host.y
                tempVehicle.pz = host.z
                tempVehicle.speed = host.speed
                tempVehicle.angle = host.angle
                tempVehicle.entity_type = coSim_pb2.EntityType.UAV
                
                vehicle_list.vehicles.append(tempVehicle)
            

            
        except Exception as e:
            print(f"Error in airmobisim ExecuteOneTimeStep while GetManagedHost command: {e}")

        return vehicle_list
    
    
   

    
    

    
    
    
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







def serve(port: str):
    global server, _shutdown_requested
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    coSim_pb2_grpc.add_CoSimServicer_to_server(CoSim(), server)
    server.add_insecure_port("[::]:" + port)
    server.start()
    logWrapper.debug("Airmobisim protocol translator server started, listening on " + port, True)
    while not _shutdown_requested:
        time_module.sleep(0.5)
    server.stop(0)



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Importing sumo commands')
    parser.add_argument("-p", "--port", dest="port", type=str, default="50053", action="store", help="listen for connections on PORT ", metavar="PORT")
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
    
    try:   
        serve(launchd_port)
    except Exception as e:
        # print("airmobisim_protocol_translator server could not start: ", e)
        logWrapper.critical(f"airmobisim_protocol_translator server could not start: {e}", True)
        sys.exit(1)
    finally:
        cleanup()
        logWrapper.info("Airmobisim protocol translator server stopped and exiting", True)





       
