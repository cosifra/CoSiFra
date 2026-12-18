# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
"""Acceptance test for the DRL route service.

Asks a running gRPC server for ten origin-destination pairs and checks that the
answer is byte-identical to the routes recorded in `expected_routes.json`, which
were taken from the evaluation rollouts the published KPIs were measured on.

This is a stronger check than "the server responds". Three settings feed the
observation the policy sees - the objective weights, the episode horizon and the
71-vs-79 feature layout - and getting any of them wrong still returns a
plausible-looking route to a plausible-looking destination. Only a comparison
against known-good routes catches that.

    python selftest.py --host localhost --port 50051
"""

import argparse
import json
import os
import sys

import grpc

import coSim_pb2
import coSim_pb2_grpc

HERE = os.path.dirname(os.path.abspath(__file__))


def route_request(start_edge: str, dest_edge: str, vehicle_id: str) -> coSim_pb2.Request:
    request = coSim_pb2.Request()
    request.attribute = coSim_pb2.Request.ROUTE
    request.type = coSim_pb2.Request.GET
    request.category = coSim_pb2.Request.VEHICLE
    request.id = vehicle_id
    request.value.stringArray.values.extend([start_edge, dest_edge])
    return request


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=50051)
    parser.add_argument("--expected", default=os.path.join(HERE, "expected_routes.json"))
    parser.add_argument("--timeout", type=float, default=300.0,
                        help="Seconds to wait for the first reply; the server "
                             "loads Ray and the policy on the first request.")
    args = parser.parse_args()

    with open(args.expected, encoding="utf-8") as fh:
        fixture = json.load(fh)

    target = f"{args.host}:{args.port}"
    print(f"Checking {len(fixture['cases'])} reference routes against {target}")
    print(f"Expected checkpoint: {fixture['checkpoint']}")
    print(f"Expected coverage map: {fixture['coverage_map']}\n")

    failures = []
    with grpc.insecure_channel(target) as channel:
        stub = coSim_pb2_grpc.CoSimStub(channel)
        for case in fixture["cases"]:
            label = f"od {case['od_index']:>4}"
            try:
                reply = stub.GetAttribute(
                    route_request(case["start_edge"], case["dest_edge"],
                                  f"SELFTEST_{case['od_index']}"),
                    timeout=args.timeout,
                )
            except grpc.RpcError as err:
                failures.append(label)
                print(f"{label}  RPC ERROR  {err.code().name}: {err.details()}")
                continue

            got = list(reply.value.stringArray.values)
            if got == case["route"]:
                print(f"{label}  ok       {len(got):>3} edges")
            else:
                failures.append(label)
                print(f"{label}  MISMATCH expected {len(case['route'])} edges, "
                      f"got {len(got)}")
                for i, (a, b) in enumerate(zip(case["route"], got)):
                    if a != b:
                        print(f"          first difference at index {i}: "
                              f"expected {a!r}, got {b!r}")
                        break

    passed = len(fixture["cases"]) - len(failures)
    print(f"\n{passed}/{len(fixture['cases'])} routes reproduced exactly")
    if failures:
        print("FAILED: " + ", ".join(failures))
        print("\nUsual causes, in order of likelihood:\n"
              "  - a different checkpoint or coverage map than the fixture names\n"
              "  - --max-steps other than {}\n"
              "  - objective weights not picked up from run_meta.json\n"
              "  - the 71/79 observation layout (see --obs-dim)".format(
                  fixture.get("max_steps", 300)))
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
