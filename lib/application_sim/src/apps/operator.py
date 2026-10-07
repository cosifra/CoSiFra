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

class Operator(App):
    def __init__(self, addr: str, entity_type: str = "OPERATOR"):
        super().__init__(addr, entity_type)
    def on_message(self, msg: Message) -> None:
        # print(f"opeprator received payload of size {msg.payload_size} from src {msg.src}")
        logWrapper.info(f"Operator received message from {msg.src} with payload size {msg.payload_size} and simtime = {self.sim.get_sim_time()}", True)
        
        if msg.kind == "UNICAST":
            # pos = int(msg.payload["pos"])
            # car = msg.payload["from"]
            # if pos < 3:
            #     self.send(car, "CMD/DELTA", {"d": 1})
            # print(f"opeprator received payload of size {msg.payload_size} from src {msg.src}")
            logWrapper.info(f"Operator received message from {msg.src} with payload size {msg.payload_size} and simtime = {self.sim.get_sim_time()}", True)
