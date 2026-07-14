//
// Copyright (C) 2026 Paul Hempel <paul.hempel@mailbox.org>
//
// Documentation for these modules is at https://www.cms-labs.org/research/software/cosifra/
//
// SPDX-License-Identifier: GPL-2.0-or-later
//
// This program is free software; you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation; either version 2 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program; if not, write to the Free Software
// Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
//

import inet.common.INETDefs;
import inet.common.packet.chunk.Chunk;


namespace veins_simu5g::proxy;

enum OrderType {
	newSpeed = 0;
}

class Order extends inet::FieldsChunk {
	OrderType type;
}

class NewSpeedOrder extends Order {
	chunkLength = inet::B(16); // 2 * sizeof(double)
	type        = OrderType::newSpeed;

	double newSpeed;
}
