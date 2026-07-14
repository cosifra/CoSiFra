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

from ..app import App
from ..message import Message
from .. import logWrapper

class Application(App):
    def __init__(self, addr: str, entity_type: str):
        super().__init__(addr, entity_type)
        self.pos = 0

    def on_message(self, msg: Message) -> None:
        
        
        # print(f" EU application  {self.entity_type} with address {self.addr} received payload of size {msg.payload_size} from src {msg.src}")
        logWrapper.info(f"{self.entity_type} with address {self.addr} received message from {msg.src} with payload size {msg.payload_size} and simtime = {self.sim.get_sim_time()}", True)

    def step(self) -> None:
        # report telemetry every tick (arrives next tick by default)
        if self.entity_type == "CAR":
            self.sendUnicastV2V(dst="operator", payload={"from": self.addr, "pos": self.pos},  payload_size=50)
            logWrapper.info(f"{self.entity_type} with address {self.addr} is scheduling a message at time = {self.sim.get_sim_time()}", True)

            self.sendBroadcastV2S(dst="*", payload={"from": self.addr, "pos": self.pos},  payload_size=50)
            logWrapper.info(f"{self.entity_type} with address {self.addr} is scheduling a message at time = {self.sim.get_sim_time()}", True)

    
