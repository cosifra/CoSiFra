from dataclasses import dataclass
import json
from pathlib import Path
import os
import re

import src.logWrapper as logWrapper


@dataclass(frozen=True)
class ConfigUpdateSettings:
    scenario_directory: Path
    step_length: float
    sim_time_limit: float


class FederateConfigManager:

    def update_all(self, federates, settings):
        for federate_config in federates:
            name = federate_config.get("name", "unknown").lower()
            relative_directory = federate_config.get(
                "configuration_file_dir"
            )

            if not relative_directory:
                continue

            config_directory = (
                settings.scenario_directory / relative_directory
            )

            if name == "airmobisim":
                self._update_airmobisim_config(
                    config_directory,
                    settings.step_length,
                    settings.sim_time_limit,
                )
            elif name in {"veins_server", "space_veins"}:
                self._update_omnetpp_config(
                    config_directory,
                    settings.step_length,
                    settings.sim_time_limit,
                )
            elif name == "application":
                self._update_application_config(
                    config_directory,
                    settings.step_length,
                    settings.sim_time_limit,
                )

    @staticmethod
    def _update_airmobisim_config(config_dir, step_length, sim_time_limit):
        config_path = os.path.join(config_dir, "simulation.config")
        if not os.path.isfile(config_path):
            logWrapper.error(f"AirMobiSim config file not found: {config_path}", True)
            return

        with open(config_path, "r", encoding="utf-8") as file:
            lines = file.readlines()

        updated_lines = []
        found_step_length = False
        # Time limits are owned by the individual simulator configuration.
        # found_sim_time_limit = False
        in_simulation_block = False

        for line in lines:
            stripped = line.strip()
            if stripped == "simulation:":
                in_simulation_block = True
                updated_lines.append(line)
                continue
            if in_simulation_block and stripped and not line.startswith((" ", "\t")):
                in_simulation_block = False

            if in_simulation_block and re.match(r"^stepLength\s*:", stripped):
                indent = line[:len(line) - len(line.lstrip())]
                updated_lines.append(f"{indent}stepLength: {step_length}\n")
                found_step_length = True
            # elif in_simulation_block and re.match(r"^simTimeLimit\s*:", stripped):
            #     indent = line[:len(line) - len(line.lstrip())]
            #     updated_lines.append(f"{indent}simTimeLimit: {sim_time_limit}\n")
            #     found_sim_time_limit = True
            else:
                updated_lines.append(line)

        # if not found_step_length or not found_sim_time_limit:
        if not found_step_length:
            logWrapper.error(f"AirMobiSim simulation parameters not found in: {config_path}", True)
            return

        with open(config_path, "w", encoding="utf-8") as file:
            file.writelines(updated_lines)

        logWrapper.debug(f"Updated AirMobiSim config file: {config_path}", True)

    @staticmethod
    def _update_application_config(config_dir, step_length, sim_time_limit):
        config_path = os.path.join(config_dir, "application_config.json")
        if not os.path.isfile(config_path):
            logWrapper.error(f"Application config file not found: {config_path}", True)
            return

        with open(config_path, "r", encoding="utf-8") as file:
            config = json.load(file)

        config["simulation_step_length"] = step_length
        # config["simulation_max_time"] = sim_time_limit

        with open(config_path, "w", encoding="utf-8") as file:
            json.dump(config, file, indent=4)
            file.write("\n")

        logWrapper.debug(f"Updated application config file: {config_path}", True)

    @staticmethod
    def _update_omnetpp_config(config_dir, step_length, sim_time_limit):
        config_path = os.path.join(config_dir, "omnetpp.ini")
        if not os.path.isfile(config_path):
            logWrapper.error(f"OMNeT++ config file not found: {config_path}", True)
            return

        with open(config_path, "r", encoding="utf-8") as file:
            lines = file.readlines()

        replacements = {
            # "sim-time-limit": f"sim-time-limit = {sim_time_limit}s\n",
            "updateInterval": f"*.manager.updateInterval = {step_length}s\n",
            "trafficManager.updateInterval": f"*.trafficManager.updateInterval = {step_length}s\n",
        }
        found = {key: False for key in replacements}
        updated_lines = []

        for line in lines:
            stripped = line.strip()
            # Existing sim-time-limit lines are intentionally preserved unchanged.
            # if re.match(r"^#?\s*sim-time-limit\s*=", stripped):
            #     updated_lines.append(replacements["sim-time-limit"])
            #     found["sim-time-limit"] = True
            if re.match(r"^#?\s*\*\.manager\.updateInterval\s*=", stripped):
                updated_lines.append(replacements["updateInterval"])
                found["updateInterval"] = True
            elif re.match(r"^#?\s*\*\.trafficManager\.updateInterval\s*=", stripped):
                updated_lines.append(replacements["trafficManager.updateInterval"])
                found["trafficManager.updateInterval"] = True
            else:
                updated_lines.append(line)

        # if not found["sim-time-limit"]:
        #     updated_lines.append(f"\n{replacements['sim-time-limit']}")
            

        if not found["updateInterval"] and not found["trafficManager.updateInterval"]:
            updated_lines.append(replacements["updateInterval"])

        with open(config_path, "w", encoding="utf-8") as file:
            file.writelines(updated_lines)

        logWrapper.debug(f"Updated OMNeT++ config file: {config_path}", True)
