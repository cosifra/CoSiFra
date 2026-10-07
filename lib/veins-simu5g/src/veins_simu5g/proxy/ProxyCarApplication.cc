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

#include "ProxyCarApplication.h"
#include <inet/common/Units.h>
#include <inet/common/TimeTag.h>
#include <inet/networklayer/common/L3AddressResolver.h>
#include <veins/base/modules/BaseMobility.h>
#include "veins_inet/VeinsInetSampleMessage_m.h"
#include "inet/networklayer/common/L3AddressTag_m.h"
#include "Order_m.h"
// #include "ProxyMessage_m.h"
#include "TrackedProxyMessage.h"
#include <omnetpp.h> 


Define_Module(veins_simu5g::proxy::ProxyCarApplication);


namespace veins_simu5g::proxy {


bool ProxyCarApplication::startApplication() {
    // operator socket: DO NOT reuse port 9001
    int const opPort = par("port");                        // dest port at operator
    opSocket.setOutputGate(gate("socketOut"));
    // opSocket.bind(inet::L3Address(), 0);                   // ephemeral local port
    opSocket.bind(opPort);
    opSocket.connect(inet::L3AddressResolver().resolve(par("operatorHost")), opPort);
    opSocket.setCallback(this);

    // D2D: use base-class socket (already bound to 9001 and joined to 224.0.0.1)
    // send periodic beacons multicast
    // timerManager.create(veins::TimerSpecification([this](){ this->sendBeacon(); })
    //                     .interval(SimTime(1, SIMTIME_S)).openEnd());

    // operator status updates
    // timerManager.create(veins::TimerSpecification([this](){ this->sendUpdate(); })
    //                     .interval(par("updateInterval")).openEnd());
    demoVector.setName("demoVector");
    myVector.setName("myVector");

    auto mobilitySubmod = getParentModule()->getSubmodule("mobility");
    mobility = dynamic_cast<veins::VeinsInetMobility*>(mobilitySubmod);
    if (!mobility) {
        throw cRuntimeError("ProxyCarApplication: parent module has no VeinsInetMobility");    
    }
    getVehicleObjectId();

    return true;
}
void ProxyCarApplication::sendBeacon() {
    int me = getParentModule()->getIndex();
    auto payload = inet::makeShared<VeinsInetSampleMessage>();
    payload->setChunkLength(inet::B(16));
    auto pkt = createPacket(("beacon:s=" + std::to_string(me)).c_str());
    pkt->insertAtBack(payload);
    sendPacket(std::move(pkt));                              // via base-class multicast socket
}

void ProxyCarApplication::socketDataArrived(inet::UdpSocket* socket, inet::Packet* pkt) {
    emit(inet::packetReceivedSignal, pkt);

    if (socket == &opSocket) {
        auto const& order = *pkt->peekAtFront<Order>();
        if (order.getType() == OrderType::newSpeed) {
            auto v = static_cast<const NewSpeedOrder&>(order).getNewSpeed();
            EV_INFO<<("[teleop]") << "Received order: New speed = " << v << "\n";
        } else {
            EV_ERROR_C("[teleop]") << "Unknown order type " << order.getType() << "\n";
        }
        delete pkt;
        return;
    }

    // D2D path: no L3 tags, filter self by name
    int me = getParentModule()->getIndex();
    std::string name = pkt->getName();                      // "beacon:s=7"
    auto p = name.find("s=");
    if (p != std::string::npos) {
        std::string sender = name.substr(p+2);
        if (sender == std::to_string(me)) { delete pkt; return; } // drop self
        EV_INFO << "RX beacon at  car[" << me << "] from car[" << sender << "]\n";
    }
    delete pkt;
}

void ProxyCarApplication::handleMessageWhenUp(cMessage* msg) {
    if (timerManager.handleMessage(msg)) return;
    if (msg->isSelfMessage())
        throw cRuntimeError("No self messages expected");

    // bool handled = false;

    // Dispatch to operator socket if it owns this message
    if (opSocket.belongsToSocket(msg)) {
        opSocket.processMessage(msg);
        // handled = true;
        return;
    }
    // // Dispatch to base-class D2D socket as well
    // if (socket.belongsToSocket(msg)) {                  // 'socket' is the base member
    //     socket.processMessage(msg);
    //     handled = true;
    // }
    // if (!handled) {
    //     EV_WARN << "UDP message not for any of my sockets, dropping\n";
    //     delete msg;
    // }
    VeinsInetApplicationBase::handleMessageWhenUp(msg);
}

// void Car::sendUpdate() {
// 	EV_INFO_C("[teleop]") << "Send status update.\n";

// 	auto msg {inet::makeShared<StatusUpdate>()};
// 	msg->setPosition(mobility->getCurrentPosition());
// 	// msg->setSpeed(mobility->getVehicleCommandInterface()->getSpeed());
// 	// msg->setSpeed(mobility->getSpeed());
// 	msg->setSpeed(5.0);
// 	msg->addTag<inet::CreationTimeTag>()->setCreationTime(simTime());

// 	auto pkt {new inet::Packet{"status update"}};
// 	pkt->insertAtBack(msg);
// 	emit(inet::packetSentSignal, pkt);
// 	opSocket.send(pkt);
// }

void ProxyCarApplication::sendUpdate(std::uint64_t sequenceNum, std::uint32_t payloadBytes) {
    EV_INFO<<"[proxy app to the operator message sending] Send status update from proxy app.\n";
    getParentModule()->getDisplayString().setTagArg("i",1,"cyan");  // turns icon cyan

    // auto secNum = sequenceNumber++;

    auto msg = inet::makeShared<TrackedProxyMessage>();
    msg->setPosition(mobility->getCurrentPosition());
    msg->setSpeed(5.0);
    msg->setMessageSequenceNumber(sequenceNum);
    msg->addTag<inet::CreationTimeTag>()->setCreationTime(simTime());
    // auto pkt = new inet::Packet("status update");
    // auto pkt = createPacket("status update");
    //use tracked packet for co-simulation
    msg->setChunkLength(inet::B(payloadBytes));
    TrackedProxyMessage::registerRoot(sequenceNum); // register the root of this tracked packet
    // auto pkt = createTrackedPacket("status update");
    auto pkt = createPacket("status update");
    pkt->insertAtBack(msg);
    // emit(inet::packetSentSignal, pkt);
    // pkt->setSequenceNumber(sequenceNum);
    emit(inet::packetSentSignal, pkt.get());
    // opSocket.send(pkt);
    opSocket.send(pkt.release());
    demoCounter++;
    demoVector.record(demoCounter);
    myCounter++;
    myVector.record(myCounter);
}

void ProxyCarApplication::forceSendUpdate(std::uint64_t sequenceNum, std::uint32_t payloadBytes, omnetpp::simtime_t baseTime){
    // omnetpp::
    Enter_Method_Silent();   // make *this* module the current context
    if (lastForcedUpdate == baseTime) return;
    lastForcedUpdate = baseTime;
    // sendUpdate();                     // timeer send 
    simtime_t delay = SimTime(uniform(1,3), SIMTIME_MS); // random delay between 1 and 3 ms
    timerManager.create(veins::TimerSpecification([this, sequenceNum, payloadBytes]{ sendUpdate(sequenceNum, payloadBytes); })
                    .oneshotAt(baseTime + delay));
    std::string name = getParentModule()->getFullName();
    std::cout<< "forced message sending with random delay of "<< delay <<" ms" << " simtime = "<< simTime() << " sender: " << name << std::endl;
}

void ProxyCarApplication::finish() {
    VeinsInetApplicationBase::finish();
    recordScalar("demoCounter", demoCounter);
}

// std::unique_ptr<TrackedPacket> ProxyCarApplication::createTrackedPacket(const std::string& name){
//     return std::make_unique<TrackedPacket>(name.c_str());
// }

std::string ProxyCarApplication::getVehicleObjectId() const
{
    // // Get the mobility module from parent (the car node)
    // auto mobility = getParentModule()->getSubmodule("mobility");
    // if (!mobility) {
    //     EV_ERROR << "ProxyCarApplication: Cannot find mobility module\n";
    //     return "unknown";
    // }
    
    // Cast to VeinsInetMobility to access getExternalId()
    // auto veinsInetMobility = dynamic_cast<veins::VeinsInetMobility*>(mobility);
    // if (!veinsInetMobility) {
    //     EV_ERROR << "ProxyCarApplication: Mobility is not VeinsInetMobility\n";
    //     return "unknown";
    // }
    EV_INFO << "ProxyCarApplication: VehicleObject ID is " << mobility->getExternalId() << "\n";
    
    return mobility->getExternalId();  // Returns SUMO vehicle ID like "car0", "car1"
}


} // namespace veins_simu5g::proxy
