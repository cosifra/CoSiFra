# CoSiFra

CoSiFra is an open-source co-simulation framework for mobile network simulation.
The framework can integrate a wide array of existing simulators for 5G/6G network simulation, road traffic, unmanned aerial vehicles, and satellites.
Both homogeneous (same simulator) and heterogeneous (different simulators or different types of simulators) co-simulations are supported.
Its architecture is designed to be modular and extensible, allowing researchers to easily add new simulators and features: simulations are executed as a set of containers which use gRPC for communication and synchronization.

![](doc/logo-cosifra-white-256.png)

CoSiFra serves as the cornerstone of use case evaluations in the [6G-TWIN](https://6g-twin.eu/) project, enabling comprehensive and realistic simulations of future 6G networks and their applications.

For more information, visit:
https://www.cms-labs.org/research/software/cosifra/


## 6G-TWIN – UAV Position Planning

This branch provides the UAV Position Planning Functional Model (FM), developed by Université Bourgogne Europe (UBOU) within the 6G-TWIN project.

The FM computes UAV positions based on vehicle locations and connectivity constraints to support network-assisted teleoperation.
It is exposed as a gRPC federate implementing the CoSiFra interface.

The source code, configuration files, standalone execution instructions, acceptance tests and CoSiFra integration guidelines are available in the following directory:

[UAV Position Planning FM – Source Code and Documentation](functional_models/uav-position-planner/)


## License

This distribution includes both CoSiFra and a set of simulators that are ready to interact with the framework.

CoSiFra is composed of many parts.
See the version control log for a full list of contributors and modifications.
Each part is protected by its own, individual copyright(s), but can be redistributed and/or modified under an open source license.
License terms are available at the top of each file.
Parts that do not explicitly include license text shall be assumed to be governed by the "GNU General Public License" as published by the Free Software Foundation -- either
version 2 of the License, or (at your option) any later version (SPDX-License-Identifier: GPL-2.0-or-later).
Parts that are not source code and do not include license text shall be assumed to allow the Creative Commons "Attribution-ShareAlike 4.0 International License" as an additional option (SPDX-License-Identifier: GPL-2.0-or-later OR CC-BY-SA-4.0).
Full license texts are available with the source distribution.

Simulators (available in `lib/`), together with associated modifications, are covered by separate licenses.
Refer to their respective root directories for more information.


## Source code overview

- `src/` - co-simulation framework middleware library (for `run_middleware.py`)
- `doc/` - documentation and related resources
  - `doc/licenses/` - full license texts
- `example/simpleCoSimulation/` - demo simulation setup
- `lib/` - simulators, together with associated modifications
  - `lib/application_sim` - a Python-based application-layer simulator (part of CoSiFra)
  - `lib/AirMobiSim` - a Python-based UAV simulator
  - `lib/space_veins` - a C++-based cooperative road traffic simulator with support for satellite communication
  - `lib/veins-simu5g` - a C++-based cooperative road traffic simulator with support for cellular communication
  - `lib/veins_server` - basis for cooperative road traffic simulators
  - `lib/Simu5G` - basis for cellular network simulators
  - `lib/inet` - basis for network protocol simulators
- `docker/` - container configuration files for simulators
- `protos/` - protocol definitions (source for compiled gRPC code)
- `federates/` - protocol translators between simulators and the co-simulation framework (also: destination for compiled gRPC code for simulators)
- `cosim_middleware/` - tools (also: destination for compiled gRPC code for middleware)


## Quick start

### Required tools

- git
- Python 3.12.2
- poetry (version 1.8.4 or 2.1.3)
- podman
- podman-compose
- aardvark-dns

To better manage Python versions, you may consider using pyenv.
Use it to install Python 3.12.2, then set Python 3.12.2 as global or local to the project root.


### Environment variable (add to ~/.bashrc or ~/.zshrc)

```
export CO_SIM_FRAMEWORK_DIR="actual/path/to/the/project/directory"
```


### Step 1: Install Python dependencies

```
cd $CO_SIM_FRAMEWORK_DIR
poetry config --local keyring.enabled false
poetry install -vvv
```


### Step 2: Generate gRPC Python code from .proto files

```
cd $CO_SIM_FRAMEWORK_DIR
chmod +x generate_clientServer_from_protos.sh
./generate_clientServer_from_protos.sh
```


### Step 3: Build Podman container images

```
cd $CO_SIM_FRAMEWORK_DIR
podman-compose -f $(pwd)/docker/docker-compose.yml build --no-cache
```

This will take some time to compile many libraries.


### Step 4: Start containers and run CoSiFra

This step start all containers and run CoSiFra middleware.

```
cd $CO_SIM_FRAMEWORK_DIR
COSIFRA_WAIT_TIMEOUT=10800 podman-compose -f $(pwd)/docker/docker-compose.yml up
```

This will take some time to compile all source code on the first run.
Once the containers are up cosifra will try to connect to the ports of other containers and it uses a default timeout of 180 seconds to wait for the other containers to be ready.
Since the first run will take longer than 180 seconds, you can set the environment variable `COSIFRA_WAIT_TIMEOUT` to a higher value (e.g., 10800 seconds = 3 hours) to avoid timeout errors. 
For subsequent runs, you can ignore this environment variable and by default it will use 180 seconds of timeout set in the compose file.
For subsequent runs, you may use the following command to start containers and run CoSiFra middleware:

```
cd $CO_SIM_FRAMEWORK_DIR
podman-compose -f $(pwd)/docker/docker-compose.yml up
```


### Step 5: Stop and remove containers

After the simulation run is complete, use this command to terminate all the running containers.

```
podman-compose -f $(pwd)/docker/docker-compose.yml up
```

To re-run the simulation, repeat Step 4 and Step 5.
