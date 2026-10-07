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

from src.rpc.pb import coSim_pb2 as pb, coSim_pb2_grpc as api
import grpc

def main():
    target = "localhost:50055"
    channel = grpc.insecure_channel(target)

    app_stub = api.CoSimStub(channel)
    response = app_stub.Start(pb.Config(path="random string path"))

    step_request = pb.StepRequest()
    vehicle1 = pb.Vehicle(objectId="flow0.0")
    vehicle = pb.Vehicle(objectId="flow0.1")
    step_request.vehicles.extend([vehicle1, vehicle])


    response = app_stub.ExecuteOneTimeStep(step_request)
    
    step_request = pb.StepRequest()
    vehicle1 = pb.Vehicle(objectId="flow0.0")
    step_request.vehicles.extend([vehicle1])
    response = app_stub.ExecuteOneTimeStep(step_request)

    





if __name__ == "__main__":
    main()