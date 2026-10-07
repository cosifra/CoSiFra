# Co-Simulation Framework (CoSiFra) – Installation Guide

This document provides step-by-step instructions to install and configure the **CO-SIM Framework** on **Ubuntu 22.04** (native or WSL2 on Windows 11).  
It has been revised for clarity, consistency, and Markdown compliance.

---

## 1. Download the Source Code

Download the source code archive (`cosifra-1.0.tar.bz2`) from Google Drive:

https://drive.google.com/drive/folders/1KnDMetQeBm9_CDurEgEUacrinSnisP5y

Then create a working directory, move the archive into it, and extract it:

```bash
cd ~
mkdir CoSiFra
mv ~/Downloads/cosifra-1.0.tar.bz2 ~/CoSiFra/
cd ~/CoSiFra

tar -xjf cosifra-1.0.tar.bz2
```

---

## 2. Prerequisites

### 2.1 Git

```bash
sudo apt update

sudo apt install -y git
```

---

### 2.2 Pyenv & Python 3.12.2

First install dependencies:
```bash
sudo apt update

sudo apt install -y \
  build-essential curl git \
  libssl-dev zlib1g-dev libbz2-dev \
  libreadline-dev libsqlite3-dev \
  libncursesw5-dev xz-utils tk-dev \
  libxml2-dev libxmlsec1-dev libffi-dev liblzma-dev
```

Then install pyenv:
```bash
curl https://pyenv.run | bash
```

Add `pyenv` to your shell. Considering you are using bash:
```bash
nano ~/.bashrc
```

Add these lines at the end:
```bash
export PYENV_ROOT="$HOME/.pyenv"
export PATH="$PYENV_ROOT/bin:$PATH"

eval "$(pyenv init -)"
```

Save, then reload:
```bash
source ~/.bashrc
```

Check it works:
```bash
pyenv --version
```

Expected output:
```text
pyenv 2.6.28
```

Install Python 3.12.2
```bash
pyenv install 3.12.2
```

☕ This may take a few minutes.

Check installed versions:
```bash
pyenv versions
```

Expected output:
```text
* system (set by /home/sixgtwin/.pyenv/version)
  3.12.2
```

Use that Python version — only for this project. Go into your project folder:
```bash
cd ~/CoSiFra/cosifra-1.0
```

Then:
```bash
pyenv local 3.12.2
```

This creates a `.python-version` file in the project root. Whenever you enter that folder, pyenv automatically switches to Python 3.12.2.

Check:
```bash
pyenv versions
```

Expected output:
```text
  system
* 3.12.2 (set by /home/sixgtwin/CoSiFra/cosifra-1.0/.python-version)
```

Check whether `python` points to Python 3.12.2:
```bash
python --version
```

You should see:
```
Python 3.12.2
```

Finally, create a virtual environment:
```bash
python -m venv .venv
source .venv/bin/activate
```

---

### 2.3 Poetry 1.8.4

First, check whether poetry is already installed:
```bash
poetry --version
```

This project requires **Poetry 1.8.4**.

If Poetry is not installed, or if a different version is installed, install Poetry 1.8.4 with:
```bash
sudo apt install -y curl python3-venv
curl -sSL https://install.python-poetry.org | python3 - --version 1.8.4
```

Add Poetry to your PATH. Check if this is already in your shell config:
```bash
$ echo $PATH | tr ':' '\n' | grep local
```

If you don’t see ~/.local/bin, add it. To do this, for bash:
```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc
```

Verify installation:
```bash
$ poetry --version
```

Expected output:
```
Poetry (version 1.8.4)
```

Now, you should check which python version is used by poetry:
```bash
poetry env info
```

If the output is similar to the following, i.e., the python version used is not 3.12.2:
```
Virtualenv
Python:         3.10.12
Implementation: CPython
Path:           NA
Executable:     NA

Base
Platform:   linux
OS:         posix
Python:     3.10.12
Path:       /usr
Executable: /usr/bin/python3.10
```

you should force poetry to use the proper python version:
```bash
poetry env use $(pyenv which python)
```

Check:
```bash
poetry env info
```

Expected output:
```
Virtualenv
Python:         3.12.2
Implementation: CPython
Path:           /home/sixgtwin/.cache/pypoetry/virtualenvs/co-sim-framework-QNnnUZdM-py3.12
Executable:     /home/sixgtwin/.cache/pypoetry/virtualenvs/co-sim-framework-QNnnUZdM-py3.12/bin/python
Valid:          True

Base
Platform:   linux
OS:         posix
Python:     3.12.2
Path:       /home/sixgtwin/.pyenv/versions/3.12.2
Executable: /home/sixgtwin/.pyenv/versions/3.12.2/bin/python3.12
```

---

## 3. Configure the Environment Variable

Add the following line to your shell configuration file (e.g., `~/.bashrc` for Bash or `~/.zshrc` for Zsh):

```bash
export CO_SIM_FRAMEWORK_DIR="$HOME/CoSiFra/cosifra-1.0"
```

Then reload your shell configuration:

For **Bash**:
```bash
source ~/.bashrc
```

For **Zsh**:
```bash
source ~/.zshrc
```

You can verify that the variable is correctly set with:

```bash
echo $CO_SIM_FRAMEWORK_DIR
```

---

## 4. Install Python Dependencies

```bash
cd $CO_SIM_FRAMEWORK_DIR
poetry config --local keyring.enabled false
poetry install -vvv
```

---

## 5. Generate gRPC Python Code From .proto Files

```bash
cd $CO_SIM_FRAMEWORK_DIR
chmod +x generate_clientServer_from_protos.sh
./generate_clientServer_from_protos.sh
```

---

## 6. Build Container Images

```bash
cd $CO_SIM_FRAMEWORK_DIR/docker
podman-compose -f docker/docker-compose.yml build --no-cache
```

Alternatively, you can also use docker:
```bash
cd $CO_SIM_FRAMEWORK_DIR/docker
docker-compose -f docker/docker-compose.yml build --no-cache
```

If you use Docker, you need to update the `docker-compose` file:
```yaml
space_veins:
  build:
    context: ..
    dockerfile: docker/space_veins/Dockerfile
    network: host
    args:
```

`args:` is empty, so Docker Compose complains. Open the file:
```bash
nano docker/docker-compose.yml
```

and remove it:
```yaml
space_veins:
  build:
    context: ..
    dockerfile: docker/space_veins/Dockerfile
    network: host
```

After that, try again:
```bash
docker compose -f docker/docker-compose.yml build --no-cache
```

---

#### ⚠️ Corporate Network / SSL Certificate Issue

If you are running this project on a corporate laptop, you may encounter SSL errors during the build process (e.g., when using `curl`, `pip`, or `apt inside Docker`).

This typically happens because many companies use HTTPS inspection (e.g., via Netskope, Zscaler, etc.).
These tools intercept HTTPS traffic and replace server certificates with a company-issued certificate.

Since Docker containers do not trust this certificate by default, HTTPS requests may fail.

#### ✅ Solution: Add the corporate root certificate

You need to export your company’s root CA certificate and make it available inside the container.

**1. Export the certificate (Windows)**

Open the certificate manager by pressing **Win + R** and type:
```powershell
certlm.msc
```

(Computer-wide cert store — this is the one used by corporate proxies.)

**2. Locate the corporate root CA**

Go to:
```pgsql
Trusted Root Certification Authorities
  └── Certificates
```

Look for names like:
- `Zscaler Root CA`
- `Corporate Root CA`
- `Blue Coat`
- `Palo Alto`
- `Fortinet`
- `<CompanyName> Root CA`

Example:

![Corporate Root Certificate](certlm.png)

**3. Export the certificate**

Right-click the certificate **→ All Tasks → Export…**

Export Wizard:
- No, do not export the private key
- Base-64 encoded X.509 (.CER) ← important
- Save as:
```powershell
netskope-ca.cer
```

In my case, I exported the certificate as `netskope-ca.cer`.

**4. Inspect the certificate**

Move the downloaded certificate in the $HOME of the WSL machine.

Now, open a terminal window and run the following:
```bash
cd $HOME
file netskope-ca.cer
```

The expected output should be:
```text
netskope-ca.cer: PEM certificate
```

Then:
```bash
head -n 5 netskope-ca.cer
```

If the output of `head` shows `-----BEGIN CERTIFICATE-----` → everything is fine.

If both outputs are as expected, you can just rename the certificate and move it in the CoSimFra directory:
```bash
cp netskope-ca.cer $CO_SIM_FRAMEWORK_DIR/docker/netskope-ca.crt
openssl x509 -in netskope-ca.crt -noout -subject -issuer
```

**5. Install the valid `.crt` on WSL**

```bash
sudo cp netskope-ca.crt /usr/local/share/ca-certificates/list-ca.crt
sudo update-ca-certificates
```

At this point, we need to update the Dockerfiles to trust the corporate certificate.

1️⃣ AirMobiSim:
```bash
nano $CO_SIM_FRAMEWORK_DIR/docker/airmobisim/Dockerfile
```

Add these lines:
```dockerfile
# ── Certificate --------------------------------------------------------------
# Add corporate CA and refresh trust store
COPY docker/netskope-ca.crt /usr/local/share/ca-certificates/netskope-ca.crt
RUN update-ca-certificates && curl -I https://github.com

ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
ENV REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt
```

before:
```dockerfile
# ── Poetry -------------------------------------------------------------------
ENV POETRY_VERSION=1.8.4 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_IN_PROJECT=false \
    POETRY_VIRTUALENVS_PATH=/opt/poetry-venvs \
    POETRY_KEYRING_ENABLED=false
```

**Note:** `curl -I https://github.com` is a test to check if the certificate works correctly.

2️⃣ SUMO:
```bash
nano $CO_SIM_FRAMEWORK_DIR/docker/sumo/Dockerfile
```

Add these lines:
```dockerfile
# Certificate — Add corporate CA and refresh trust store
COPY docker/netskope-ca.crt /usr/local/share/ca-certificates/netskope-ca.crt
RUN update-ca-certificates && curl -I https://github.com

ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
ENV REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt
```

before:
```dockerfile
# Create gnutime alias for the time command (needed by sumo-launchd)
RUN ln -sf /usr/bin/time /usr/local/bin/gnutime
```

3️⃣ veins_server:
```bash
nano $CO_SIM_FRAMEWORK_DIR/docker/veins_server/Dockerfile
```

Add these lines:
```dockerfile
# Certificate — Add corporate CA and refresh trust store
COPY docker/netskope-ca.crt /usr/local/share/ca-certificates/netskope-ca.crt
RUN update-ca-certificates && curl -I https://github.com

ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
ENV REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt
```

before:
```dockerfile
# gnutime alias — 
RUN ln -sf /usr/bin/time /usr/local/bin/gnutime
```

4️⃣ space_veins
```bash
nano $CO_SIM_FRAMEWORK_DIR/docker/space_veins/Dockerfile
```

Add these lines:
```dockerfile
# Certificate — Add corporate CA and refresh trust store
COPY docker/netskope-ca.crt /usr/local/share/ca-certificates/netskope-ca.crt
RUN update-ca-certificates && curl -I https://github.com

ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
ENV REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt
```

before:
```dockerfile
WORKDIR /workspace/co_sim_framework
# COPY . .
# WORKDIR /workspace/co_sim_framework/docker/space_veins
WORKDIR /opt
ARG OPP_VERSION=5.7
COPY docker/space_veins/install-omnetpp.sh /opt
RUN ./install-omnetpp.sh && rm ./install-omnetpp.sh
```

At this point you should be able to run docker-compose without any errors:
```bash
docker compose -f docker/docker-compose.yml build --no-cache
```

---

## 7. Start the Containers
From the project root directory:
```bash
cd $CO_SIM_FRAMEWORK_DIR
```

Start the containers using either Podman or Docker:

Podman:
```bash
podman-compose -f docker/docker-compose.yml up
```

Docker:
```bash
docker compose -f docker/docker-compose.yml up
```

⏳ The first will take some time (tens of minutes), as all components need to be built and compiled.

Once the process is finished, check that all containers are up in a separate terminal:
```bash
podman ps
```

or:
```bash
docker ps
```

Expected output:
```
CONTAINER ID   IMAGE                                                                                  COMMAND                  CREATED        STATUS        PORTS                        NAMES
c3616232c062   docker-veins_server                                                                    "/usr/local/bin/entr…"   2 hours ago    Up 2 hours    127.0.0.1:50052->50052/tcp   veins_translator
594f7a446605   docker-airmobisim                                                                      "/usr/local/bin/entr…"   2 hours ago    Up 2 hours    127.0.0.1:50053->50053/tcp   airmobisim_translator
9dd42094d9f1   docker-space_veins                                                                     "/usr/local/bin/entr…"   2 hours ago    Up 2 hours    127.0.0.1:50056->50056/tcp   space_veins_translator
7086cddde1b1   docker-sumo                                                                            "/usr/local/bin/entr…"   2 hours ago    Up 2 hours    127.0.0.1:50051->50051/tcp   sumo_translator
```

---

## 8. Start the Co-Simulation Framework

Once all containers are running, use the same terminal window to start the simulation:

```bash
cd $CO_SIM_FRAMEWORK_DIR
poetry run ./run_middleware.py
```

---

## 9. Stop and Remove Containers

After the simulation is complete, stop and remove all running containers.

If you are using **Podman**:

```bash
podman-compose -f docker/docker-compose.yml down
```

If you are using **Docker**:

```bash
docker compose -f docker/docker-compose.yml down
```

### Re-run the simulation

To start a new simulation, launch the containers again and restart the middleware:

```bash
cd $CO_SIM_FRAMEWORK_DIR
docker compose -f docker/docker-compose.yml up
poetry run ./run_middleware.py
```

---
