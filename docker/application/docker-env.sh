#!/usr/bin/env sh

export CO_SIM_FRAMEWORK_DIR="${CO_SIM_FRAMEWORK_DIR:-/workspace/co_sim_framework}"
export PYTHONPATH="${PYTHONPATH:-/workspace/co_sim_framework/lib/application_sim}"
export POETRY_VIRTUALENVS_IN_PROJECT="${POETRY_VIRTUALENVS_IN_PROJECT:-false}"
export POETRY_VIRTUALENVS_PATH="${POETRY_VIRTUALENVS_PATH:-/opt/poetry-venvs}"
