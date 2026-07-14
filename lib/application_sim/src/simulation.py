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
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple, Union
import importlib
import heapq, itertools, threading
from typing import Optional
import math

from . import logWrapper as logWrapper

from .message import Message
from .app import App

@dataclass(order=True)
class _Evt:
    t: int
    seq: int
    etype: str     # "deliver" | "timer"
    data: Any
    

class Simulation:
    
    def __init__(self, step_len: float, sim_time_limit: int):
        self.step_len = step_len
        self.t = 0
        self.max_t = int(round(sim_time_limit / step_len)) if step_len > 0 else sim_time_limit
        self.done = False
        self.pending_requests_evt_list: List[_Evt] = []
        self.pending_messages_evt_by_seq: Dict[int, _Evt] = {}

        self._fes: List[_Evt] = []
        self._seq = itertools.count()
        self._apps: Dict[str, App] = {}
        self._lock = threading.RLock()

    def _reset_simulation_parameters(self, step_len: float, sim_time_limit: int) -> None:
        self.step_len = step_len
        self.t = 0
        self.max_t = int(round(sim_time_limit / step_len)) if step_len > 0 else sim_time_limit

    # ---------- lifecycle ----------
    def initialize_applications(self, apps: List[App]) -> None:
        with self._lock:
            self._apps.clear()
            for a in apps:
                if a.addr in self._apps:
                    raise ValueError(f"duplicate addr: {a.addr}")
                a.sim = self
                self._apps[a.addr] = a
            for a in self._apps.values():
                a.on_initialize()

    def add_application(self, app_or_type: Union[App, str], addr: Optional[str] = None) -> bool:
        """
        Add an application to the simulation. eg sim.add_application(Application(..,..)) or sim.add_application("Application", "objectId", entity_type)

        """
        with self._lock:
            #check presence
            if isinstance(app_or_type, str) and app_or_type in self._apps:
                return False
            # existing instance -- keep original behavior
            if isinstance(app_or_type, App):
                app = app_or_type
                if app.addr in self._apps:
                    # raise ValueError(f"duplicate addr: {app.addr}")
                    return False

            else:
                # expect a type name string and an addr to create the instance
                if not isinstance(app_or_type, str):
                    raise TypeError("app_or_type must be an App instance or a type name string")
                if addr is None:
                    raise ValueError("addr must be provided when adding an app by type name")

                type_name = app_or_type
                mod_name = type_name.lower()
                try:
                    # import the module from the local apps package
                    module = importlib.import_module(f"{__package__}.apps.{mod_name}")
                except Exception as e:
                    raise ImportError(f"cannot import app module '{mod_name}' from apps package: {e}")
                try:
                    app_cls = getattr(module, type_name)
                except AttributeError:
                    raise ImportError(f"module '{mod_name}' does not export class '{type_name}'")
                app = app_cls(addr)

            
            app.sim = self
            self._apps[app.addr] = app
            app.on_initialize()
            return True

    def remove_application(self, addr: str, purge_events: bool = True) -> bool:
        with self._lock:
            # remove app and get instance so we can detach sim reference
            app = self._apps.pop(addr, None)
            if app is None:
                return False

            if purge_events:
                
                self._fes = [e for e in self._fes if not (
                    ((e.etype == "deliver") and isinstance(e.data, Message) and getattr(e.data, 'dst', None) == addr) or
                    (e.etype == "timer"   and isinstance(e.data, tuple)   and e.data[0] == addr)
                )]
                heapq.heapify(self._fes)

            # detach sim reference to avoid accidental access
            try:
                app.sim = None
            except Exception:
                pass

            return True

    def finish(self) -> None:
        with self._lock:
            self.done = True
            # drop future events to free memory
            self._fes.clear()

        print(f"[Simulation] finished at tick {self.t}")

    def process_next_step(self) -> int:
        """Advance one tick: deliver due events, then let apps step()."""
        with self._lock:
            if self.done or self.t >= self.max_t:
                return self.t
            # while True:
            #     # deliver events due at current tick
            while self._fes and self._fes[0].t == self.t:
                evt = heapq.heappop(self._fes)
                # _, _, etype, data = heapq.heappop(self._fes)
                etype = evt.etype
                data = evt.data
            
                
                if etype == "timer":
                    addr, tag = data
                    app = self._apps.get(addr)
                    if app:
                        app.on_timer(tag)

                else:
                    raise ValueError(f"Unsupported event type: {etype}")


            # apps compute next intents for future ticks
            for a in self._apps.values():
                a.step()
                
                # if not (self._fes and self._fes[0].t == self.t):
                #     break


            

            self.t += 1
            # auto-finish if we just hit the cap
            if self.t >= self.max_t:
                # self.done = True
                self.finish()
            # logWrapper.info(f" inside process next step Simulation advanced to tick {self.t} app count {len(self._apps)}", True)
            return self.t

    def run_until(self, target_tick: int) -> int:
        with self._lock:
            target = min(target_tick, self.max_t)
        while True:
            with self._lock:
                if self.done or self.t >= target:
                    return self.t
            self.process_next_step()

    # add to the pending lists until received confirmation from the network simulator through the middleware
    def send(self, src: str, dst: str, kind: str,
             payload=None, message_type: str = 1, payload_size: int = 80) -> None:
        if not kind== "BROADCAST" and not kind == "UNICAST":
            raise ValueError(f"Unsupported kind: {kind}")
        payload = payload or {}
        with self._lock:
    
            evt = _Evt(0, next(self._seq), "deliver",
                                       Message(name = "lowerMessage",src = src, dst = dst, kind = kind, payload = payload, payload_size=payload_size, message_type=message_type))
            self.pending_messages_evt_by_seq[evt.seq] = evt
            self.pending_requests_evt_list.append(evt)
            
    def schedule_at(self, addr: str, name: Optional[str], delay_time: float) -> None:
        with self._lock:
            # due = self.t + max(0, int(delay_time // self.step_len))
            delay_ticks = int(math.ceil(max(0.0, delay_time) / self.step_len))
            delay_ticks = max(1, delay_ticks)
            due = self.t + delay_ticks
            if due > self.max_t or self.done:
                return
            # Here we can define what scheduling means; for now, we just push a timer event
            heapq.heappush(self._fes, _Evt(due, next(self._seq), "timer", Message(name=name, src=addr, dst=addr, kind="SELF", payload={})))


    def set_timer(self, addr: str, tag: str, delay_ticks: int) -> None:
        with self._lock:
            due = self.t + max(0, delay_ticks)
            if due > self.max_t or self.done:
                return
            heapq.heappush(self._fes, _Evt(due, next(self._seq), "timer", (addr, tag)))

    # ---------- utils ----------
    def state(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "tick": self.t,
                "max_tick": self.max_t,
                "done": self.done,
                "apps": list(self._apps.keys()),
            }

    

    def get_sim_step_coult(self) -> int:
        return self.t
    
    def get_sim_time(self) -> float:
        time = self.t * self.step_len
        return time
    
    def get_max_sim_time(self) -> float:
        max_time = self.max_t * self.step_len
        return max_time
    def get_app_count(self) -> int:
        with self._lock:
            return len(self._apps)
        
    def extract_pending_requests(self) -> List[_Evt]:
        with self._lock:
            pending_requests = self.pending_requests_evt_list
            self.pending_requests_evt_list = []
            return pending_requests
        
    def process_received_messages(self, sequence_number: int, receiver_id: str):

        """
        Once messages are received from the middleware, this function will handle them
        
        """
        # logWrapper.info(f"Processing received message with sequence number {sequence_number} for receiver {receiver_id}. And the length of pending list = {len(self.pending_messages_evt_by_seq)}", True)
        with self._lock:
            evt = self.pending_messages_evt_by_seq.get(sequence_number)
            if evt is None:
                return

            msg: Message = evt.data
            receiver_app = self._apps.get(receiver_id)

            if receiver_app:
                try:
                    receiver_app.on_message(msg)
                except TypeError:
                    logWrapper.error(f"Message delivery failed due to incompatible Message fields for app {receiver_id}.", True)
                    raise ValueError(f"Message delivery failed due to incompatible Message fields for app {receiver_id}.")
            else:
                logWrapper.error(f"Receiver app {receiver_id} not found in simulation.", True)
                    

    def process_dropped_messages(self, sequence_number: int ):
        """
        Once messages are dropped from the middleware, this function will handle them
        
        """
        with self._lock:
            self.pending_messages_evt_by_seq.pop(sequence_number, None)
