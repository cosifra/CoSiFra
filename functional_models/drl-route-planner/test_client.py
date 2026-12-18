# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
import argparse

import grpc

import coSim_pb2
import coSim_pb2_grpc

"""
test_client.py

This script is a minimal command-line gRPC client used to test the DRL route
service. It builds a ROUTE/GET request with a start edge and destination edge,
sends it to the CoSim gRPC server, and prints the returned path.
"""


def build_request(vehicle_id: str, start_edge: str, dest_edge: str) -> coSim_pb2.Request:
    """Create the protobuf request used by the DRL service to compute a route."""
    request = coSim_pb2.Request()
    # Request the ROUTE attribute with a GET operation.
    request.attribute = coSim_pb2.Request.ROUTE
    request.type = coSim_pb2.Request.GET
    # Use the vehicle id as request identifier for traceability.
    request.id = vehicle_id
    # The DRL service expects [start_edge, dest_edge] in stringArray.values.
    request.value.stringArray.values.extend([start_edge, dest_edge])
    return request


def run_test(host: str, port: int, start_edge: str, dest_edge: str, vehicle_id: str):
    """Open a gRPC channel, send one route request, and print the response."""
    target = f"{host}:{port}"
    print(f"Attempting to connect to the gRPC Server on {target}...")

    # Use an insecure channel for local/integration testing.
    with grpc.insecure_channel(target) as channel:
        # CoSimStub exposes RPC methods defined in coSim.proto.
        stub = coSim_pb2_grpc.CoSimStub(channel)

        request = build_request(vehicle_id, start_edge, dest_edge)
        print(f"Sending ROUTE request. Start: '{start_edge}', Dest: '{dest_edge}'")

        try:
            # Perform the unary RPC call to retrieve the computed route.
            response = stub.GetAttribute(request)
            # Convert protobuf repeated field to a standard Python list for display.
            received_path = list(response.value.stringArray.values)

            print("=" * 54)
            print("RESPONSE RECEIVED FROM THE DRL SERVICE")
            print(f"Path length: {len(received_path)}")
            print(f"Complete path: {received_path}")
            print("=" * 54)
        except grpc.RpcError as err:
            # Catch and print RPC-level errors (connection failures, server errors, etc.).
            print(f"gRPC communication error: {err.details()}")


def main():
    """Parse CLI arguments and execute one end-to-end route test."""
    parser = argparse.ArgumentParser(description="Simple gRPC client test for ROUTE requests")
    # Server endpoint configuration.
    parser.add_argument("--host", type=str, default="localhost")
    parser.add_argument("--port", type=int, default=50051)
    # Route query inputs.
    parser.add_argument("--start-edge", type=str, default="361567664")
    parser.add_argument("--dest-edge", type=str, default="291922340#2")
    # Logical identifier used in the outbound request.
    parser.add_argument("--vehicle-id", type=str, default="VEHICLE_TEST_01")
    args = parser.parse_args()

    run_test(
        host=args.host,
        port=args.port,
        start_edge=args.start_edge,
        dest_edge=args.dest_edge,
        vehicle_id=args.vehicle_id,
    )


if __name__ == "__main__":
    # Run as a standalone script.
    main()
