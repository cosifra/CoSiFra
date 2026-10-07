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

#include "GrpcControlledSchedulerSimu5g.h"
#include <omnetpp.h>
#include <omnetpp/csimulation.h>
#include <omnetpp/cmodule.h>
#include "ProxyCarApplication.h"


using namespace omnetpp;

namespace veins_simu5g::proxy{
Register_Class(GrpcSchedulerSimu5g);

void veins_simu5g::proxy::GrpcSchedulerSimu5g::sendApplicationMessages(omnetpp::simtime_t baseTime){
    
    // std::uint64_t seqNumber = sequenceNum;
    
    std::cout << "Sending application messages..." << std::endl;
    // EV_INFO << "Sending application messages..." << std::endl;
    cModule* scenario = getSimulation()->getSystemModule();
    
    // for (int i = 0;; ++i) {
    //     cModule* car = scenario->getSubmodule("car", i);
    //     if (!car) break;
    //     for (int a = 0;; ++a) {
    //         cModule* app = car->getSubmodule("app", a);
    //         if (!app) break;

    //         if (auto* proxy = dynamic_cast<veins_simu5g::proxy::ProxyCarApplication*>(app)) {
    //             omnetpp::cContextSwitcher ctx(proxy);
    //             proxy->forceSendUpdate(seqNumber, payloadBytes);   // or proxy->forceBeacon();
                
    //         }
    //     }
        
    // }

    std::vector<Message> pendingMessagesList = GrpcControlledScheduler::getPendingMessages();
    // GrpcControlledScheduler::clearPendingMessages();
    std::cout<< "received pending messages in Simu5g scheduler: size =  "<<pendingMessagesList.size() << std::endl;
    veins::TraCIScenarioManager *manager = veins::FindModule<veins::TraCIScenarioManager*>::findGlobalModule();
    
    for(const auto& msg : pendingMessagesList){
        std::cout<< "message sent from "<< msg.senderId << " to "<< msg.receiverId << " Seq#: " << msg.sequenceNumber << " Payload Size: " << msg.payloadSize << std::endl;
        if (msg.senderId == "operator"){
            cRuntimeError("Message senderId cannot be 'operator'. Handel operator sending message in application simulator");
        }
        cModule* senderModule = manager->getManagedModule( msg.senderId);
        if (!senderModule){
            std::cerr << "Sender module not found for sender ID: " << msg.senderId << std::endl;
            exit(1);
        }
        // std::cout
        cModule* app =  senderModule->getSubmodule("app", 0);
        if(!app){
            std::cerr << "Application module not found for sender ID: " << msg.senderId << std::endl;
            exit(1);
        }
        if (auto* proxy = dynamic_cast<veins_simu5g::proxy::ProxyCarApplication*>(app)) {
            omnetpp::cContextSwitcher ctx(proxy);
            proxy->forceSendUpdate(msg.sequenceNumber, msg.payloadSize, baseTime);   // or proxy->forceBeacon();
            
            
        }

    }




    // Log all receivers from MessageTracker // just for testing
    // auto mt = MessageTracker::getInstance();
    // auto allReceivers = mt->getAllAndClearReceivers();
    // for (const auto& [seqNum, receiverSet] : allReceivers) {
    // EV_INFO << "Sequence " << seqNum << " receivedBy: ";
    // std::cout << "Sequence " << seqNum << " receivedBy: ";
    // for (const auto& receiverId : receiverSet) {
    //     EV_INFO << receiverId << " ";
    //     std::cout << receiverId << " ";
    // }
    // EV_INFO << "\n";


    // log for message deatgs 
    // auto deletedSeqNums = mt->getAndClearDeletedMessageSequenceNumbers();
    // for (const auto& seqNum : deletedSeqNums) {
    //     EV_INFO << "Message with sequence number " << seqNum << " has been fully deleted. \n";
    // }
}



std::unordered_map<std::uint64_t, std::unordered_set<std::string>> GrpcSchedulerSimu5g::getAllAndClearReceivers(){
    auto mt = veins_simu5g::proxy::GlobalMessageTracker::getInstance();
    if (!mt) {
        throw cRuntimeError("GlobalMessageTracker instance is null no module to track messages lifecycle");
        // exit(1);
    }
    std::unordered_map<std::uint64_t, std::unordered_set<std::string>> allReceivers = mt->getAllAndClearReceivers();
    for (const auto& [seqNum, receiverSet] : allReceivers) {
    // EV_INFO << "Sequence " << seqNum << " receivedBy: ";
    std::cout << "Sequence " << seqNum << " receivedBy: ";
    for (const auto& receiverId : receiverSet) {
        // EV_INFO << receiverId << " ";
        std::cout << receiverId << " ";
    }
    // EV_INFO << "\n";
    }

    return allReceivers;

}
    //fetching and clearing deleted message sequence numbers from MessageTracker
std::vector<std::uint64_t> GrpcSchedulerSimu5g::getAndClearDeletedMessageSequenceNumbers(){
    
    auto mt = veins_simu5g::proxy::GlobalMessageTracker::getInstance();
    if (!mt) {
        throw cRuntimeError("GlobalMessageTracker instance is null");
    }
    std::vector<std::uint64_t> deletedSeqNums = mt->getAndClearDeletedMessageSequenceNumbers();
    for (const auto& seqNum : deletedSeqNums) {
        // EV_INFO << "Message with sequence number " << seqNum << " has been fully deleted. \n";
        std::cout << "Message with sequence number " << seqNum << " has been fully deleted. \n";
    }
    return deletedSeqNums;
}

} // namespace veins_simu5g::proxy