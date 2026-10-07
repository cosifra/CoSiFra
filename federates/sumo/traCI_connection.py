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
contins functions to connects to traCI server
"""

from TraCIBufferWithWrapper import *
import logWrapper as logWrapper

import socket

class TraCIConnection:
    class Result:
        def __init__(self, success=False, not_impl=False, message=""):
            self.success = success
            self.not_impl = not_impl
            self.message = message

    def __init__(self, sumo_launchd_port:int):
        """
        Initialize TraCIConnection with the provided owner and socket pointer.
        """
        # self.owner = owner
        self._client_socket = None
        # self._launchD_port = 9999 # FIXME: Default port for sumo-launchd
        self._launchD_port = sumo_launchd_port
        # self.coordinate_transformation = None  # To be assigned as needed

    # @staticmethod
    def connect(self):
        """
        Establish a connection to the TraCI server at the specified host and port.
        """
        try:
            self._client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._client_socket.connect(("127.0.0.1", self._launchD_port))  # Replace with appropriate address and port
            # return client_socket
        except Exception as e:
            print(f"Error while creating sumo-launchd client: {e}")
            logWrapper.error(f"Error while creating sumo-launchd client: {e}")
            sys.exit()
        
        pass

    def set_netbounds(self, netbounds1, netbounds2, margin):
        """
        Set the network boundaries with an optional margin for coordinate transformations.
        """
        pass

    

    # Sends and receives a TraCI command and returns the response buffer and result_code
    def query_traCI(self, commandId: int, buf:TraCIBuffer) -> bytes:
        """
        Sends a query and returns the response bytes.
        """
        # Build and send the command
        message = self.make_traCI_command(commandId, buf)
        self.send_message(message)

        # Receive the response
        response_bytes = self.receive_message()

        # Parse the response
        obuf = TraCIBuffer(response_bytes)
        cmd_length = obuf >> uint8_t       # Read command length (1 byte)
        command_resp_id = obuf >> uint8_t    # Read the response command ID
        assert command_resp_id == commandId, f"Expected cmd=0x{commandId:02x}, got 0x{command_resp_id:02x}"

        result_code = obuf >> uint8_t     # Read the result code
        description = obuf >> str_t       # Read the result description string

        # Return the raw response buffer and result code
        return obuf, result_code

  
    def send_message(self, buf:bytes):
    
        buf_bytes = buf
        
        # Calculate the total message length
        msgLength = len(buf_bytes) + 4  # Total length includes itself

        msgLengthBytes = (TraCIBuffer() << uint32_t(msgLength)).get_bytes()
        
        
        try:
            # Send the length first
            bytes_sent = self._client_socket.sendall(msgLengthBytes)
            # Send the actual message
            bytes_sent = self._client_socket.sendall(buf_bytes)
            # print(f"Sent message content (hex): {message.hex()}")

        except Exception as e:
            print(f"Error in sendMesage function: {e}")

  
    # Receives a message from the server
    def receive_message(self) -> bytes:
        """
        Receives a message from the server.
        """
        # Read the total message length (4 bytes)
        length_data = self._recv_all(4)
        length_buf = TraCIBuffer(length_data)
        msg_length = length_buf >> uint32_t

        # Read the rest of the message
        to_read = msg_length - 4
        message_body = self._recv_all(to_read)
        return message_body

    # Helper function to read exactly n bytes from the socket
    def _recv_all(self, n: int) -> bytes:
        """
        Read exactly n bytes from the socket.
        """
        data = bytearray()
        while len(data) < n:
            chunk = self._client_socket.recv(n - len(data))
            if not chunk:
                raise RuntimeError("Connection closed unexpectedly")
            data.extend(chunk)
        return bytes(data)

    def traci2omnet_heading(self, heading):
        """
        Convert TraCI heading to OMNeT++ heading (in radians).
        """
        pass

    def omnet2traci_heading(self, heading):
        """
        Convert OMNeT++ heading (in radians) to TraCI heading.
        """
        pass

    def traci2omnet(self, coord):
        """
        Convert TraCI coordinates to OMNeT++ coordinates.
        """
        pass

    def omnet2traci(self, coord):
        """
        Convert OMNeT++ coordinates to TraCI coordinates.
        """
        pass

    def __del__(self):
        """
        Destructor to clean up the connection and release resources.
        """
        pass

    # Finalize the payload for sending to the server
    def make_traCI_command(self, commandId, buf:TraCIBuffer):
        """
        Construct a TraCI command with the given command ID and buffer. like veins
        """
        if len(buf.get_bytes()) + 2 > 0xFF:
            length = 1 + 4 + 1 + len(buf.get_bytes())
            return (TraCIBuffer() << uint8_t(0) << uint32_t(length) << uint8_t(commandId)).get_bytes() + buf.get_bytes()
            # return struct.pack("!BI", 0, length) + struct.pack("!B", commandId) + buf
        
        length = 1 + 1 + len(buf.get_bytes())
        return (TraCIBuffer()<<uint8_t(length) << uint8_t(commandId)).get_bytes() + buf.get_bytes()
    
    def close_socket(self):
        self._client_socket.close()
        logWrapper.info("Connection to SUMO closed successfully.")
    
        



