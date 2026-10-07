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

#include "GlobalMessageTracker.h"


namespace veins_simu5g::proxy{
Define_Module(GlobalMessageTracker);

GlobalMessageTracker *GlobalMessageTracker::instance = nullptr;

GlobalMessageTracker::~GlobalMessageTracker()
{
    if (instance == this)
        instance = nullptr;
}

void GlobalMessageTracker::initialize()
{
    instance = this;       // remember instance globally
    WATCH(numDeadMessages);
    numDeadMessagesVector.setName("numDeadMessages");
    // WATCH(deletedMessageSequenceNumbers);
    // WATCH(receiverByMessageSequenceNumber);
}

void GlobalMessageTracker::finish()
{
    std::lock_guard<std::mutex> lock(mtx);
    recordScalar("numDeadMessages", numDeadMessages);
    // recordScalar("deletedMessageSequenceNumbers:count", static_cast<long>(deletedMessageSequenceNumbers.size()));
    // recordScalar("receiverByMessageSequenceNumber:count", static_cast<long>(receiverByMessageSequenceNumber.size()));
    numDeadMessagesVector.record(numDeadMessages);
}

GlobalMessageTracker *GlobalMessageTracker::getInstance()
{
    return instance;
}

void GlobalMessageTracker::notifyMessageDeath(std::uint64_t sequenceNumber)
{   
    std::lock_guard<std::mutex> lock(mtx); // thread safety
    numDeadMessages++;
    numDeadMessagesVector.record(numDeadMessages);

    //record sequence number 
    deletedMessageSequenceNumbers.push_back(sequenceNumber);

    // limit size of history
    if (deletedMessageSequenceNumbers.size() > MAX_HISTORY_SIZE) {
        std::cerr << "MessageTracker: deletedMessageSequenceNumbers exceeded max size, handle this issue \n";
        throw cRuntimeError("MessageTracker: deletedMessageSequenceNumbers exceeded max size");
    }

    if (getEnvir()->isGUI()) {
        char text[128];
        sprintf(text, "sequenceNumber %llu vanished (total dead: %ld)",
                (unsigned long long)sequenceNumber, numDeadMessages);
        bubble(text);   // show a GUI bubble
    }
    // EV_INFO << "MessageTracker: Logical sequenceNumber=" << sequenceNumber
    //         << " fully dead. Total dead messages: " << numDeadMessages<< " sequenceNumber = " << sequenceNumber<< " simulation time = " << simTime() << "\n";
    std::cout << "MessageTracker: Logical sequenceNumber=" << sequenceNumber
        << " fully dead. Total dead messages: " << numDeadMessages<< " sequenceNumber = " << sequenceNumber<< " simulation time = " << simTime() << "\n";

    // EV<< "MessageTracker: Logical msgId=" << msgId
    //         << " fully dead. Total dead messages: " << numDeadMessages<< " sequenceNumber = " << sequenceNumber<< " simulation time = " << simTime() << "\n";
}

void GlobalMessageTracker::handleMessage(cMessage *msg)
{

    delete msg;   // tracker does not receive events
}

std::vector<std::uint64_t> GlobalMessageTracker::getDeletedMessageSequenceNumbers() const {
    std::lock_guard<std::mutex> lock(mtx); // thread safety
    return std::vector<std::uint64_t>(deletedMessageSequenceNumbers.begin(), deletedMessageSequenceNumbers.end());
}
std::vector<std::uint64_t> GlobalMessageTracker::getAndClearDeletedMessageSequenceNumbers() {
    std::lock_guard<std::mutex> lock(mtx); // thread safety
    std::vector<std::uint64_t> seqNums;
    seqNums.swap(deletedMessageSequenceNumbers);  // atomic swap, safer than copy+clear
    return seqNums;
}

// receiver tracking methods
void GlobalMessageTracker::recordReception(std::uint64_t sequenceNumber, const std::string& receiverId)
{
    std::lock_guard<std::mutex> lock(mtx); // thread safety
    receiverByMessageSequenceNumber[sequenceNumber].insert(receiverId);
    std::cout << "MessageTracker: Recorded reception of seq=" << sequenceNumber 
            << " by receiver=" << receiverId << "\n";
}

std::vector<std::string> GlobalMessageTracker::getReceivers(std::uint64_t sequenceNumber) const
{
    std::lock_guard<std::mutex> lock(mtx); // thread safety
    std::vector<std::string> out;
    auto it = receiverByMessageSequenceNumber.find(sequenceNumber);
    if (it != receiverByMessageSequenceNumber.end()) {
        out.insert(out.end(), it->second.begin(), it->second.end());
    }
    return out;
}

// std::vector<std::string> MessageTracker::getAndClearReceivers(std::uint64_t sequenceNumber)
// {
//     std::vector<std::string> out;
//     auto it = receiversBySeq.find(sequenceNumber);
//     if (it != receiversBySeq.end()) {
//         out.insert(out.end(), it->second.begin(), it->second.end());
//         receiversBySeq.erase(it);
//         EV_INFO << "MessageTracker: Cleared receivers for seq=" << sequenceNumber << "\n";
//     }
//     return out;
// }

std::unordered_map<std::uint64_t, std::unordered_set<std::string>> GlobalMessageTracker::getAllAndClearReceivers()
{
    std::lock_guard<std::mutex> lock(mtx); // thread safety
    std::unordered_map<std::uint64_t, std::unordered_set<std::string>> result;
    result.swap(receiverByMessageSequenceNumber);  // atomic swap, safer
    
    // EV_INFO << "MessageTracker: Cleared all receivers. Total sequence numbers: " 
            // << result.size() << "\n";

    std::cout << "MessageTracker: Cleared all receivers. Total sequence numbers: " 
            << result.size() << "\n";
    
    return result;
}


} // namespace veins_simu5g::proxy
