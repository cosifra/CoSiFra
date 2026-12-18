# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
import argparse
import json
import os
import time
from concurrent import futures

import grpc

import coSim_pb2_grpc

# NOTE: grpc_service (and through it env.obs_builder) is imported inside serve(),
# after ROUTE_OBS_LEGACY71 has been set. The observation layout is decided at
# import time, so the variable has to be in place before the first import.


DEFAULT_CHECKPOINT = os.path.join("checkpoints", "policy_shape_both")
DEFAULT_COVERAGE_MAP = os.path.join("coverage_cache", "giuseppe17_train25.npz")


def resolve_checkpoint_path(checkpoint_arg: str) -> str:
    """Resolve a checkpoint path, accepting a short alias for the shipped policy."""
    aliases = {
        # The policy validated in Simu5G against the SUMO shortest path
        # (20 M steps, synthetic+harsh map pool, shaping 0.3, reward-scale 100).
        "default": DEFAULT_CHECKPOINT,
        "policy_shape_both": DEFAULT_CHECKPOINT,
    }
    checkpoint_value = aliases.get(checkpoint_arg, checkpoint_arg)
    if not os.path.isabs(checkpoint_value):
        checkpoint_value = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                        checkpoint_value)
    return os.path.abspath(checkpoint_value)


def apply_obs_layout(checkpoint_path: str, override: str) -> int:
    """Select the observation layout the checkpoint was trained with.

    `auto` reads obs_config.json from the checkpoint folder and falls back to 71,
    the layout of the policy shipped in this repository.
    """
    if override == "auto":
        cfg_path = os.path.join(checkpoint_path, "obs_config.json")
        obs_dim = 71
        if os.path.exists(cfg_path):
            try:
                with open(cfg_path, encoding="utf-8") as fh:
                    obs_dim = int(json.load(fh).get("obs_dim", 71))
            except Exception as err:
                print(f"WARNING: could not read {cfg_path} ({err}); assuming 71.")
    else:
        obs_dim = int(override)

    os.environ["ROUTE_OBS_LEGACY71"] = "1" if obs_dim == 71 else "0"
    return obs_dim


def bind_server(server: grpc.Server, port: int, bind_host: str) -> str:
    """
    Bind with fallback support when IPv6 is not available on the host.
    Returns the address that was successfully bound.
    """
    if bind_host == "auto":
        candidates = [f"[::]:{port}", f"0.0.0.0:{port}", f"127.0.0.1:{port}"]
    else:
        candidates = [f"{bind_host}:{port}"]

    last_error = None
    for address in candidates:
        try:
            bound_port = server.add_insecure_port(address)
            if bound_port:
                return address
        except RuntimeError as err:
            last_error = err
            continue

    if last_error:
        raise last_error
    raise RuntimeError(f"Unable to bind gRPC server on any candidate address: {candidates}")


def serve():
    parser = argparse.ArgumentParser(
        description="Start the gRPC Server interfacing with the DRL Agent."
    )
    parser.add_argument(
        "--checkpoint",
        type=str,
        default="default",
        help=(
            "Relative/absolute path of the policy checkpoint folder, or the "
            "alias 'default' for the policy shipped in checkpoints/."
        ),
    )
    parser.add_argument(
        "--coverage-map",
        default=DEFAULT_COVERAGE_MAP,
        help=(
            "Cached coverage map (.npz) the policy should serve. This is what "
            "makes returned routes respect coverage/QoS; bake a new one with "
            "tools/build_coverage_cache.py after a new Simu5G run."
        ),
    )
    parser.add_argument(
        "--obs-dim",
        choices=("auto", "71", "79"),
        default="auto",
        help=(
            "Observation layout expected by the checkpoint. 'auto' reads "
            "obs_config.json from the checkpoint folder (default: 71)."
        ),
    )
    parser.add_argument("--port", type=int, default=50051, help="Allocated TCP port for gRPC")
    parser.add_argument(
        "--bind",
        type=str,
        default="auto",
        help="Bind host/address. Use 'auto' for IPv6->IPv4 fallback, or set e.g. 0.0.0.0 / 127.0.0.1",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=300,
        help=(
            "Episode horizon and per-request step budget. 300 reproduces the "
            "evaluation runs the published KPIs were measured on; it also feeds "
            "an observation feature, so changing it changes the routes."
        ),
    )
    parser.add_argument(
        "--max-revisit-ratio",
        type=float,
        default=0.35,
        help="Anti-loop threshold for revisits ratio. Set < 0 to disable.",
    )
    parser.add_argument(
        "--max-detour-ratio",
        type=float,
        default=3.0,
        help="Anti-loop threshold for detour ratio vs shortest-path distance. Set < 0 to disable.",
    )
    args = parser.parse_args()

    checkpoint_path = resolve_checkpoint_path(args.checkpoint)
    obs_dim = apply_obs_layout(checkpoint_path, args.obs_dim)

    # Deferred on purpose: see the note next to the imports.
    from grpc_service import CoSimService
    if not os.path.exists(checkpoint_path):
        print(
            f"WARNING: The specified checkpoint folder '{checkpoint_path}' does not physically exist on disk."
        )
        print("If DRL calls fail, this is the root cause.")
    elif not os.path.exists(os.path.join(checkpoint_path, "policy_state.pkl")):
        print(
            f"WARNING: '{checkpoint_path}' exists but does not contain policy_state.pkl. "
            "Use a policy checkpoint exported with export_checkpoint."
        )

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    coSim_pb2_grpc.add_CoSimServicer_to_server(
        CoSimService(
            checkpoint_path=checkpoint_path,
            max_steps=args.max_steps,
            max_revisit_ratio=args.max_revisit_ratio,
            max_detour_ratio=args.max_detour_ratio,
            coverage_map=args.coverage_map,
        ),
        server,
    )

    bind_port = bind_server(server, args.port, args.bind)
    server.start()

    print(f"Smart gRPC Server active and listening on: {bind_port}")
    print(f"DRL checkpoint input: {args.checkpoint}")
    print(f"Resolved checkpoint path: {checkpoint_path}")
    print(f"Coverage map: {args.coverage_map}")
    print(f"Observation layout: {obs_dim} features")
    print(
        "Inference controls: "
        f"max_steps={args.max_steps}, "
        f"max_revisit_ratio={args.max_revisit_ratio}, "
        f"max_detour_ratio={args.max_detour_ratio}"
    )
    print("Press Ctrl+C to stop listening.")

    try:
        while True:
            time.sleep(86400)
    except KeyboardInterrupt:
        print("\nHalting the gRPC server...")
        server.stop(0)


if __name__ == "__main__":
    serve()
