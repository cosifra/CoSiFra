//
// Copyright (C) 2026 Touhid Hossain Pritom <pritom.touhid@gmail.com>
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
// this class is adapted from inet UdpSink, with modifications to fit the proxy satellite application use case.

#include "ProxySatApplication.h"

#include "inet/common/ModuleAccess.h"
#include "inet/common/TimeTag_m.h"
#include "inet/common/packet/Packet.h"
#include "inet/networklayer/common/L3AddressResolver.h"
#include "inet/transportlayer/contract/udp/UdpControlInfo_m.h"
#include "inet/networklayer/contract/IInterfaceTable.h"

#include "TrackedProxyMessage.h"

using namespace omnetpp;

Define_Module(space_veins::proxy::ProxySatApplication);

namespace space_veins::proxy {

ProxySatApplication::~ProxySatApplication()
{
    cancelAndDelete(selfMsg);
}

void ProxySatApplication::initialize(int stage)
{
    inet::ApplicationBase::initialize(stage);

    if (stage == inet::INITSTAGE_LOCAL) {
        numReceived = 0;
        WATCH(numReceived);

        localPort = par("localPort");
        startTime = par("startTime");
        stopTime = par("stopTime");

        if (stopTime >= SIMTIME_ZERO && stopTime < startTime)
            throw cRuntimeError("Invalid startTime/stopTime parameters");

        selfMsg = new cMessage("ProxySatAppTimer");

        receivedSeqVector.setName("receivedSequenceNumbers");
        endToEndDelayVector.setName("endToEndDelay");
    }
}

void ProxySatApplication::finish()
{
    inet::ApplicationBase::finish();
    recordScalar("packets received", numReceived);
    EV_INFO << getFullPath() << ": received " << numReceived << " packets\n";
}

void ProxySatApplication::setSocketOptions()
{
    // Broadcast support
    bool receiveBroadcast = par("receiveBroadcast");
    if (receiveBroadcast)
        socket.setBroadcast(true);

    // Join local multicast groups (from interface table)
    inet::MulticastGroupList mgl = getModuleFromPar<inet::IInterfaceTable>(par("interfaceTableModule"), this)->collectMulticastGroups();
    socket.joinLocalMulticastGroups(mgl);

    // Join specific multicast group for receiving
    const char *groupAddr = par("multicastGroup");
    multicastGroup = inet::L3AddressResolver().resolve(groupAddr);
    if (!multicastGroup.isUnspecified()) {
        if (!multicastGroup.isMulticast())
            throw cRuntimeError("Wrong multicastGroup setting: not a multicast address: %s", groupAddr);
        socket.joinMulticastGroup(multicastGroup);
    }

    socket.setCallback(this);
}

void ProxySatApplication::handleMessageWhenUp(omnetpp::cMessage *msg)
{
    if (msg->isSelfMessage()) {
        ASSERT(msg == selfMsg);
        switch (selfMsg->getKind()) {
            case START:
                processStart();
                break;

            case STOP:
                processStop();
                break;

            default:
                throw cRuntimeError("Invalid kind %d in self message", (int)selfMsg->getKind());
        }
    }
    else if (msg->arrivedOn("socketIn")) {
        socket.processMessage(msg);
    }
    else {
        throw cRuntimeError("Unknown incoming gate: '%s'", msg->getArrivalGate()->getFullName());
    }
}

void ProxySatApplication::socketDataArrived(inet::UdpSocket *socket, inet::Packet *packet)
{
    processPacket(packet);
}

void ProxySatApplication::socketErrorArrived(inet::UdpSocket *socket, inet::Indication *indication)
{
    EV_WARN << "Ignoring UDP error report " << indication->getName() << endl;
    delete indication;
}

void ProxySatApplication::socketClosed(inet::UdpSocket *socket)
{
    if (operationalState == State::STOPPING_OPERATION)
        startActiveOperationExtraTimeOrFinish(par("stopOperationExtraTime"));
}

void ProxySatApplication::refreshDisplay() const
{
    inet::ApplicationBase::refreshDisplay();

    char buf[50];
    sprintf(buf, "rcvd: %d pks", numReceived);
    getDisplayString().setTagArg("t", 0, buf);
}

void ProxySatApplication::processStart()
{
    socket.setOutputGate(gate("socketOut"));
    socket.bind(localPort);
    setSocketOptions();

    if (stopTime >= SIMTIME_ZERO) {
        selfMsg->setKind(STOP);
        scheduleAt(stopTime, selfMsg);
    }
}

void ProxySatApplication::processStop()
{
    if (!multicastGroup.isUnspecified())
        socket.leaveMulticastGroup(multicastGroup);
    socket.close();
}

void ProxySatApplication::processPacket(inet::Packet *pk)
{
    EV_INFO << "[ProxySatApp] Received packet: " << inet::UdpSocket::getReceivedPacketInfo(pk) << endl;
    std::string fullName = getParentModule()->getFullName();
    // Try to extract the TrackedProxyMessage
    auto proxyMsg = pk->peekAtFront<TrackedProxyMessage>();
    if (proxyMsg) {
        std::uint64_t seqNum = proxyMsg->getMessageSequenceNumber();
        EV_INFO << "[ProxySatApp] TrackedProxyMessage received with seq=" << seqNum << endl;
        std::cout << "[ProxySatApp] TrackedProxyMessage received by SAT APP " << fullName << " received with seq=" << seqNum << std::endl;
        
        //send received ack back to the message tracker
        sendMessageReceivedAck(seqNum);
        std::cout<< "[ProxySatApp] Sent message received ack for seq=" << seqNum << " from SAT APP " << fullName << std::endl;
        // Record sequence number
        receivedSeqVector.record(seqNum);

        // Calculate and record end-to-end delay if CreationTimeTag is present
        auto creationTimeTag = pk->findTag<inet::CreationTimeTag>();
        if (creationTimeTag) {
            simtime_t delay = simTime() - creationTimeTag->getCreationTime();
            endToEndDelayVector.record(delay);
            EV_INFO << "[ProxySatApp] End-to-end delay: " << delay << "s" << endl;
        }
    }

    emit(inet::packetReceivedSignal, pk);
    delete pk;
    numReceived++;
}

void ProxySatApplication::handleStartOperation(inet::LifecycleOperation *operation)
{
    simtime_t start = std::max(startTime, simTime());
    if ((stopTime < SIMTIME_ZERO) || (start < stopTime) || (start == stopTime && startTime == stopTime)) {
        selfMsg->setKind(START);
        scheduleAt(start, selfMsg);
    }
}

void ProxySatApplication::handleStopOperation(inet::LifecycleOperation *operation)
{
    cancelEvent(selfMsg);
    if (!multicastGroup.isUnspecified())
        socket.leaveMulticastGroup(multicastGroup);
    socket.close();
    delayActiveOperationFinish(par("stopOperationTimeout"));
}

void ProxySatApplication::handleCrashOperation(inet::LifecycleOperation *operation)
{
    cancelEvent(selfMsg);
    if (operation->getRootModule() != getContainingNode(this)) {
        if (!multicastGroup.isUnspecified())
            socket.leaveMulticastGroup(multicastGroup);
        socket.destroy();
    }
}

void ProxySatApplication::sendMessageReceivedAck(std::uint64_t sequenceNumber) {
	// EV_INFO_C("[teleop proxy]") << "Sending message received ack for sequence number " << sequenceNumber << "\n";
	auto messageTracker = GlobalMessageTracker::getInstance();
	if(messageTracker){
        std::string receiverName = getParentModule()->getFullName();
		messageTracker->recordReception(sequenceNumber, receiverName);
	}

}

} // namespace space_veins::proxy
