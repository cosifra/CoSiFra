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

class Position:
    def __init__(self, x=0.0, y=0.0):
        self.x = x
        self.y = y

class Vehicle:
    def __init__ (self, id: str, px:float, py:float, edge: str, speed: float, angle_traci: float, signal: int, length: float, height: float, width: float):
        self.id = id
        self.position = Position(px,py)
        self.edge = edge
        self.speed = speed
        self.angle_traci = angle_traci
        self.signal = signal
        self.length = length
        self.height = height
        self.width = width
    
    def get_id(self) -> str:
        return self.id
    def set_position(self, x: float, y: float):
        self.position = Position(x,y)
    def get_position(self) -> Position:
        return self.position
    def get_postion_x(self) -> float:
        return self.position.x
    def get_postion_y(self) -> float:
        return self.position.y
    def get_edge(self) -> str:
        return self.edge
    def set_edge(self, edge: str):
        self.edge = edge
    def get_speed(self) -> float:
        return self.speed
    def set_speed(self, speed: float):
        self.speed = speed
    def get_angle_traci(self) -> float:
        return self.angle_traci
    def set_angle_traci(self, angle_traci: float):
        self.angle_traci = angle_traci
    def get_signal(self) -> int:
        return self.signal
    def set_signal(self, signal: int):
        self.signal = signal
    def get_length(self) -> float:
        return self.length
    def set_length(self, length: float):
        self.length = length
    def get_height(self) -> float:
        return self.height
    def set_height(self, height: float):
        self.height = height
    def get_width(self) -> float:
        return self.width
    def set_width(self, width: float):
        self.width = width
    
