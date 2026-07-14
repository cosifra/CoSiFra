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

from dataclasses import dataclass
from typing import Any, Dict, List, Union

@dataclass
class Message:
    name: str
    src: str
    dst: str   # "car1" or ["car1","car2"] or "car:*"
    kind: str
    payload: Dict[str, Any]
    payload_size: int = 0  # in bytes
    message_type: str = "" # V2V, V2I, V2S see config file
