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

// This class is adapted from inet UdpBasicApp, with modifications to fit the proxy car application use case.

#include "ProxyCarApplication.h"

#include "inet/common/ModuleAccess.h"
#include "inet/common/TimeTag_m.h"
#include "inet/common/lifecycle/ModuleOperations.h"
#include "inet/common/packet/Packet.h"
#include "inet/networklayer/common/L3AddressResolver.h"
#include "inet/transportlayer/contract/udp/UdpControlInfo_m.h"
#include "inet/networklayer/contract/IInterfaceTable.h"

#include "TrackedProxyMessage.h"

Define_Module(space_veins::proxy::ProxyCarApplication);

namespace space_veins::proxy {

ProxyCarApplication::~ProxyCarApplication()
{
    cancelAndDelete(sendDelayedMsg);
}

void ProxyCarApplication::initialize(int stage)
{
    inet::ApplicationBase::initialize(stage);

    if (stage == inet::INITSTAGE_LOCAL) {
        numSent = 0;
        numReceived = 0;
        WATCH(numSent);
        WATCH(numReceived);

        localPort = par("localPort");
        destPort = par("destPort");
        packetName = par("packetName");

        sendDelayedMsg = new cMessage("sendDelayedMsg");

        demoVector.setName("demoVector");
        myVector.setName("myVector");
        receivedSeqVector.setName("receivedSequenceNumbers");
        endToEndDelayVector.setName("endToEndDelay");
    }
}

void ProxyCarApplication::finish()
{
    recordScalar("packets sent", numSent);
    recordScalar("packets received", numReceived);
    recordScalar("demoCounter", demoCounter);
    inet::ApplicationBase::finish();
}

void ProxyCarApplication::setSocketOptions()
{
    int timeToLive = par("timeToLive");
    if (timeToLive != -1)
        socket.setTimeToLive(timeToLive);

    int dscp = par("dscp");
    if (dscp != -1)
        socket.setDscp(dscp);

    int tos = par("tos");
    if (tos != -1)
        socket.setTos(tos);

    // Multicast interface
    const char *multicastInterface = par("multicastInterface");
    if (multicastInterface[0]) {
        inet::IInterfaceTable *ift = getModuleFromPar<inet::IInterfaceTable>(par("interfaceTableModule"), this);
        inet::InterfaceEntry *ie = ift->findInterfaceByName(multicastInterface);
        if (!ie)
            throw cRuntimeError("Wrong multicastInterface setting: no interface named \"%s\"", multicastInterface);
        socket.setMulticastOutputInterface(ie->getInterfaceId());
    }

    // Broadcast support
    bool receiveBroadcast = par("receiveBroadcast");
    if (receiveBroadcast)
        socket.setBroadcast(true);

    // Join local multicast groups
    bool joinLocalMulticastGroups = par("joinLocalMulticastGroups");
    if (joinLocalMulticastGroups) {
        inet::MulticastGroupList mgl = getModuleFromPar<inet::IInterfaceTable>(par("interfaceTableModule"), this)->collectMulticastGroups();
        socket.joinLocalMulticastGroups(mgl);
    }

    socket.setCallback(this);
}

inet::L3Address ProxyCarApplication::chooseDestAddr()
{
    int k = intrand(destAddresses.size());
    if (destAddresses[k].isUnspecified() || destAddresses[k].isLinkLocal()) {
        inet::L3AddressResolver().tryResolve(destAddressStr[k].c_str(), destAddresses[k]);
    }
    return destAddresses[k];
}

void ProxyCarApplication::sendUpdate(std::uint64_t sequenceNum, std::uint32_t payloadBytes)
{
    std::string fullName = getParentModule()->getFullName();
    std::cout<< "from: " << fullName << " ProxyCarApplication::sendUpdate called with seqNum = " << sequenceNum << " and payloadBytes = " << payloadBytes << std::endl;
    EV_INFO << "[proxy app] Send status update, seq=" << sequenceNum << "\n";
    getParentModule()->getDisplayString().setTagArg("i", 1, "cyan");

    auto msg = inet::makeShared<TrackedProxyMessage>();
    // msg->setPosition(mobility->getCurrentPosition());
    // msg->setSpeed(5.0);
    msg->setMessageSequenceNumber(sequenceNum);
    msg->setChunkLength(inet::B(payloadBytes));
    msg->addTag<inet::CreationTimeTag>()->setCreationTime(simTime());

    TrackedProxyMessage::registerRoot(sequenceNum);

    std::ostringstream str;
    str << packetName << "-" << numSent;
    auto pkt = new inet::Packet(str.str().c_str());
    pkt->insertAtBack(msg);

    inet::L3Address destAddr = chooseDestAddr();
    emit(inet::packetSentSignal, pkt);
    socket.sendTo(pkt, destAddr, destPort);

    numSent++;
    //recording demo stats
    demoCounter++;
    demoVector.record(demoCounter);
    myCounter++;
    myVector.record(myCounter);
}

void ProxyCarApplication::forceSendUpdate(std::uint64_t sequenceNum, std::uint32_t payloadBytes, omnetpp::simtime_t baseTime)
{
    Enter_Method_Silent();
    if (lastForcedUpdate == baseTime) return;
    lastForcedUpdate = baseTime;

    // Store pending message parameters
    pendingSeqNum = sequenceNum;
    pendingPayloadBytes = payloadBytes;

    // Schedule after the step event currently held by the scheduler.
    simtime_t delay = SimTime(uniform(1, 3), SIMTIME_MS);
    scheduleAt(baseTime + delay, sendDelayedMsg);
}

void ProxyCarApplication::handleMessageWhenUp(omnetpp::cMessage *msg)
{
    if (msg->isSelfMessage()) {
        if (msg == sendDelayedMsg) {
            // Send the pending message
            sendUpdate(pendingSeqNum, pendingPayloadBytes);
        }
        else {
            throw cRuntimeError("Unknown self message");
        }
    }
    else {
        socket.processMessage(msg);
    }
}

void ProxyCarApplication::socketDataArrived(inet::UdpSocket *socket, inet::Packet *packet)
{
    processPacket(packet);
}

void ProxyCarApplication::socketErrorArrived(inet::UdpSocket *socket, inet::Indication *indication)
{
    EV_WARN << "Ignoring UDP error report " << indication->getName() << endl;
    delete indication;
}

void ProxyCarApplication::socketClosed(inet::UdpSocket *socket)
{
    if (operationalState == State::STOPPING_OPERATION)
        startActiveOperationExtraTimeOrFinish(par("stopOperationExtraTime"));
}

void ProxyCarApplication::refreshDisplay() const
{
    inet::ApplicationBase::refreshDisplay();

    char buf[100];
    sprintf(buf, "rcvd: %d pks\nsent: %d pks", numReceived, numSent);
    getDisplayString().setTagArg("t", 0, buf);
}

void ProxyCarApplication::processPacket(inet::Packet *pk)
{
    EV_INFO << "[ProxyCarApp] Received packet: " << inet::UdpSocket::getReceivedPacketInfo(pk) << endl;

    // Try to extract the TrackedProxyMessage
    auto proxyMsg = pk->peekAtFront<TrackedProxyMessage>();
    if (proxyMsg) {
        std::uint64_t seqNum = proxyMsg->getMessageSequenceNumber();
        EV_INFO << "[ProxyCarApp] TrackedProxyMessage received with seq=" << seqNum << endl;

        // Record sequence number
        receivedSeqVector.record(seqNum);

        // Calculate and record end-to-end delay if CreationTimeTag is present
        auto creationTimeTag = pk->findTag<inet::CreationTimeTag>();
        if (creationTimeTag) {
            simtime_t delay = simTime() - creationTimeTag->getCreationTime();
            endToEndDelayVector.record(delay);
            EV_INFO << "[ProxyCarApp] End-to-end delay: " << delay << "s" << endl;
        }
    }

    emit(inet::packetReceivedSignal, pk);
    delete pk;
    numReceived++;
}

void ProxyCarApplication::handleStartOperation(inet::LifecycleOperation *operation)
{
    // Setup socket
    socket.setOutputGate(gate("socketOut"));
    const char *localAddress = par("localAddress");
    socket.bind(*localAddress ? inet::L3AddressResolver().resolve(localAddress) : inet::L3Address(), localPort);
    setSocketOptions();

    // Resolve destination addresses
    const char *destAddrs = par("destAddresses");
    cStringTokenizer tokenizer(destAddrs);
    const char *token;

    while ((token = tokenizer.nextToken()) != nullptr) {
        destAddressStr.push_back(token);
        inet::L3Address result;
        inet::L3AddressResolver().tryResolve(token, result);
        if (result.isUnspecified())
            EV_ERROR << "cannot resolve destination address: " << token << endl;
        destAddresses.push_back(result);
    }

    // Setup mobility reference
    auto mobilitySubmod = getParentModule()->getSubmodule("mobility");
    mobility = dynamic_cast<veins::VeinsInetMobility*>(mobilitySubmod);
    if (!mobility) {
        throw cRuntimeError("ProxyCarApplication: parent module has no VeinsInetMobility");
    }

    EV_INFO << "ProxyCarApplication started, VehicleObject ID: " << getVehicleObjectId() << "\n";
}

void ProxyCarApplication::handleStopOperation(inet::LifecycleOperation *operation)
{
    cancelEvent(sendDelayedMsg);
    socket.close();
    delayActiveOperationFinish(par("stopOperationTimeout"));
}

void ProxyCarApplication::handleCrashOperation(inet::LifecycleOperation *operation)
{
    cancelEvent(sendDelayedMsg);
    socket.destroy();
}

std::string ProxyCarApplication::getVehicleObjectId() const
{
    if (!mobility) return "unknown";
    return mobility->getExternalId();
}

} // namespace space_veins::proxy
