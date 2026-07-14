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

#pragma once

#include "omnetpp.h"
#include <cstdint>
#include <deque>
#include <vector>
#include <unordered_map>
#include <unordered_set>
#include <mutex>


using namespace omnetpp;
namespace veins_simu5g::proxy{
class GlobalMessageTracker : public cSimpleModule
{
  private:
    static GlobalMessageTracker *instance;
    long numDeadMessages = 0;   // total fully-dead logical messages
    cOutVector numDeadMessagesVector;

    //store sequence numbers of deleted messages 
    std::vector<std::uint64_t> deletedMessageSequenceNumbers;
    static const size_t MAX_HISTORY_SIZE = 10000000; //large number to avoid issues

    //map: to collect received objectId with message sequence number
    std::unordered_map<std::uint64_t, std::unordered_set<std::string>> receiverByMessageSequenceNumber;
    mutable std::mutex mtx;

  protected:
    virtual void initialize() override;
    virtual void finish() override;
    virtual void handleMessage(cMessage *msg) override;

  public:
    virtual ~GlobalMessageTracker();

    static GlobalMessageTracker *getInstance();

    // Called when a logical message fully dies (liveCount reaches 0)
    void notifyMessageDeath(std::uint64_t sequenceNumber);
    //Ger copy of deleted message sequence numbers
    std::vector<std::uint64_t> getDeletedMessageSequenceNumbers() const;
    std::vector<std::uint64_t> getAndClearDeletedMessageSequenceNumbers();

    // receiver tracking methods
    void recordReception(std::uint64_t sequenceNumber, const std::string& receiverId);
    std::vector<std::string> getReceivers(std::uint64_t sequenceNumber) const;
    // std::vector<std::string> getAndClearReceivers(std::uint64_t sequenceNumber);
    std::unordered_map<std::uint64_t, std::unordered_set<std::string>> getAllAndClearReceivers();
};
} // namespace veins_simu5g::proxy
