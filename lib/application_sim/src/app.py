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

from __future__ import annotations
from typing import Optional
from .message import Message
from . import logWrapper

class App:
    def __init__(self, addr: str, entity_type: str):
        self.addr = addr
        self.entity_type = entity_type
        self.sim: Optional["Simulation"] = None  # set by Sim.initialize_applications()/add_application()

    # hooks the kernel calls
    def on_initialize(self) -> None: pass
    def on_message(self, msg: Message) -> None: pass
    def on_timer(self, tag: str) -> None: pass
    def step(self) -> None: pass

    # helpers to talk to the kernel
    def send(self, dst, kind, payload=None, delay_time: int = 1, payload_size: int = 80) -> None:
        assert self.sim, "App not bound to a Sim"
        dst = "*"
        kind = "BROADCAST"
        self.sim.send(self.addr, dst, kind, payload or {}, delay_time, payload_size=payload_size)
    def sendUnicastV2V(self, dst: str, payload: Optional[dict] = None, payload_size: int = 80) -> None:
        assert self.sim, "App not bound to a Sim"
        kind = "UNICAST"
        self.sim.send(self.addr, dst, kind, payload or {}, message_type="V2V", payload_size=payload_size)

    def sendBroadcastV2S(self, dst: str, payload: Optional[dict] = None,  payload_size: int = 80) -> None:
        assert self.sim, "App not bound to a Sim"
        kind = "BROADCAST"
        self.sim.send(self.addr, dst, kind, payload or {}, message_type="V2S", payload_size=payload_size)


    def schedule_at(self, name: str= None, delay_time : float =1, )-> None:
        assert self.sim, "App not bound to a Sim"
        self.sim.schedule_at(self.addr, name, delay_time)

    def timer_in(self, delay_time: int, tag: str) -> None:
        assert self.sim, "App not bound to a Sim"
        self.sim.set_timer(self.addr, tag, delay_time)