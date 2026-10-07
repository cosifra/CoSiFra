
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

#include "ProxyOperatorApplication.h"

#include <inet/common/TimeTag.h>
#include <inet/networklayer/common/L3AddressResolver.h>
#include <inet/networklayer/common/L3AddressTag_m.h>
#include <inet/networklayer/common/NetworkInterface.h>
#include <veins/base/modules/BaseMobility.h>

#include "Order_m.h"
// #include "ProxyMessage_m.h"
#include "TrackedProxyMessage.h"


Define_Module(veins_simu5g::proxy::ProxyOperatorApplication);


namespace veins_simu5g::proxy {

void ProxyOperatorApplication::handleStartOperation(inet::LifecycleOperation*) {
	// Read configuration.
	newSpeedProb = par("newSpeedProb");
	port         = par("port");

	// Configure socket.
	socket.setOutputGate(gate("socketOut"));
	socket.bind({}, port);
	socket.setCallback(this);

	timers.create(veins::TimerSpecification{[this]() {
		issueOrders();
	}}
		.interval(par("orderInterval"))
		.openEnd()
	);
}

void ProxyOperatorApplication::handleStopOperation(inet::LifecycleOperation*) {
	socket.close();
	cars.clear();
}

void ProxyOperatorApplication::handleCrashOperation(inet::LifecycleOperation*) {
	socket.destroy();
}

void ProxyOperatorApplication::handleMessageWhenUp(cMessage* msg) {
	if (msg->isSelfMessage()) {
		if (not timers.handleMessage(msg)) {
			EV_WARN_C("[teleop proxy]") << "Unexpected self message: " << msg << "\n";
		}
		return;
	}
	socket.processMessage(msg);
}

void ProxyOperatorApplication::socketDataArrived(inet::UdpSocket*, inet::Packet* pkt) {
	emit(inet::packetReceivedSignal, pkt);

	auto const& msg {*pkt->peekAtFront<TrackedProxyMessage>()};
	auto const& ip  {pkt->getTag<inet::L3AddressInd>()->getSrcAddress().toIpv4()};

	if (cars.insert(ip.getInt()).second) {
		EV_INFO_C("[teleop proxy]") << "Registered new car " << ip << "\n";
	}


	// auto tp = dynamic_cast<TrackedPacket*>(pkt);
	// if (tp) {
	// 	sendMessageReceivedAck(tp->getSequenceNumber());
	// 	EV_INFO_C("[teleop proxy]") << "Received StatusUpdate from " << ip
	// 	                           << ", seq=" << tp->getSequenceNumber() << ")\n";
	// }
	// else {
	// 	EV_ERROR << "Packet is NOT a TrackedPacket! Type: " << pkt->getClassName() << "\n";
	// 	EV_ERROR << "Cannot extract sequence number from plain inet::Packet\n";
    // }
	sendMessageReceivedAck(msg.getMessageSequenceNumber());
	EV_INFO_C("[teleop proxy]") << "Received TrackedProxyMessage from " << ip
								<< ", seq=" << msg.getMessageSequenceNumber() << ")\n";

	delete pkt;
}

void ProxyOperatorApplication::sendMessageReceivedAck(std::uint64_t sequenceNumber) {
	EV_INFO_C("[teleop proxy]") << "Sending message received ack for sequence number " << sequenceNumber << "\n";
	auto messageTracker = GlobalMessageTracker::getInstance();
	if(messageTracker){
		messageTracker->recordReception(sequenceNumber, std::string("operator"));
	}

}

void ProxyOperatorApplication::socketErrorArrived(inet::UdpSocket*, inet::Indication* indication) {
	EV_ERROR_C("[teleop proxy]") << *indication << "\n";
	delete indication;
}

void ProxyOperatorApplication::issueOrders() {
	for (auto const& car : cars) {
		if (uniform(0, 1) < newSpeedProb) {
			inet::Ipv4Address const ip       {car};
			double const            newSpeed {par("newSpeed")};
			EV_INFO_C("[teleop proxy	]") << "Issue order to " << ip << ": New speed = " << newSpeed << "\n";

			auto msg {inet::makeShared<NewSpeedOrder>()};
			msg->setNewSpeed(newSpeed);
			msg->addTag<inet::CreationTimeTag>()->setCreationTime(simTime());

			auto* const pkt {new inet::Packet()};
			pkt->insertAtBack(msg);
			emit(inet::packetSentSignal, pkt);
			socket.sendTo(pkt, ip, port);
		}
	}
}

} // namespace veins_simu5g::proxy