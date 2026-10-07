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

import sys
import grpc
import src.logWrapper as logWrapper
import cosim_middleware.protoc_generated.coSim_pb2 as coSim_pb2
import cosim_middleware.protoc_generated.coSim_pb2_grpc as coSim_pb2_grpc
from abc import ABC, abstractmethod
from google.protobuf.empty_pb2 import Empty
from pathlib import Path
from io import BytesIO
import zipfile

class BaseScenarioManager(ABC):
    def __init__(self, stub, federate_config):
        self._stub = stub
        self._federate_config = federate_config
        print("BaseScenarioManager initialized with stub:", stub)

    @abstractmethod
    def execute_one_time_step(self, time):
        # logWrapper.debug("execute_one_time_step in BaseScenarioManager is called. Override this function in your scenario manager.", True)
        pass
    
    def start(self, configuration_dir_name=None):
        try:
            if configuration_dir_name is None:
                response = self._stub.Start(Empty())
            else:
                project_root = Path(__file__).parent.parent
                config_path = project_root / "example" / "simpleCoSimulation" / configuration_dir_name
                zip_buffer = BytesIO()
                with zipfile.ZipFile(zip_buffer, mode='w', compression=zipfile.ZIP_DEFLATED) as zf:
                    for file_path in config_path.rglob('*'):
                        if file_path.is_file():
                            zf.write(file_path, arcname=file_path.relative_to(config_path))

                config_byte = zip_buffer.getvalue()
                response = self._stub.Start(coSim_pb2.Config(configFile=config_byte))
            print("Middleware client called base start rpc service")
        
        except grpc.RpcError as e:
            print("Error: ", e)
            print("Details: ", e.details)
            sys.exit(f"Error in starting from {self.__class__.__module__}.{self.__class__.__name__}")

    @abstractmethod
    def query_request(self):
        pass

    @abstractmethod
    def execute_requests(self, request):
        pass
    @abstractmethod
    def get_managed_hosts(self):
        pass
    @abstractmethod
    def finish(self):
        pass