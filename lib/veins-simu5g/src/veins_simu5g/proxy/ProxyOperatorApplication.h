//
// Copyright (C) 2026 Touhid Hossain Pritom <pritom.touhid@gmail.com>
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

#pragma once

#include <unordered_set>

#include <inet/applications/base/ApplicationBase.h>
#include <inet/transportlayer/contract/udp/UdpSocket.h>
#include <veins/modules/utility/TimerManager.h>
#include <veins_inet/veins_inet.h>
#include "GlobalMessageTracker.h"
// #include "TrackedPacket.h"


namespace veins_simu5g::proxy {

// Based on `VeinsInetApplicationBase`, but does not require an associated TraCI vehicle.
class ProxyOperatorApplication : public inet::ApplicationBase, inet::UdpSocket::ICallback {
protected:
	// From `inet::ApplicationBase`.
	void handleStartOperation(inet::LifecycleOperation*) override;
	void handleStopOperation(inet::LifecycleOperation*) override;
	void handleCrashOperation(inet::LifecycleOperation*) override;
	void handleMessageWhenUp(cMessage*) override;

	// From `inet::UdpSocket::ICallback`.
	void socketDataArrived(inet::UdpSocket*, inet::Packet*) override;
	void socketErrorArrived(inet::UdpSocket*, inet::Indication*) override;
	void socketClosed(inet::UdpSocket*) override {}
	void sendMessageReceivedAck(std::uint64_t sequenceNumber);

	void issueOrders();

	double newSpeedProb;
	veins::TimerManager timers {this};
	std::unordered_set<uint32_t> cars;
	inet::UdpSocket socket;
	int port;
};

} // namespace veins_simu5g::teleop
