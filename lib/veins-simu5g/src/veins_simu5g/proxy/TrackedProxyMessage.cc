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

#include "TrackedProxyMessage.h"
#include "GlobalMessageTracker.h"      // your global module with notifyMessageDeath(...)
#include "omnetpp.h"

using namespace omnetpp;
namespace veins_simu5g::proxy {
// static variable definition
std::unordered_map<std::uint64_t, int> TrackedProxyMessage::liveCount;

Register_Class(TrackedProxyMessage);

void TrackedProxyMessage::registerRoot(std::uint64_t seq)
{
    liveCount[seq]++;    // first/root instance for this sequenceNumber
}

TrackedProxyMessage::TrackedProxyMessage()
    : ProxyMessage()
{
    // sequenceNumber will be set later by your app
    // we do NOT increment here, because we don't know the correct seq yet
}

TrackedProxyMessage::TrackedProxyMessage(const TrackedProxyMessage& other)
    : ProxyMessage(other)   // copies position, speed, sequenceNumber, etc.
{
    // this is called when INET dup()s the chunk
    auto seq = this->getMessageSequenceNumber();
    liveCount[seq]++;       // another instance of this logical message
}

TrackedProxyMessage::~TrackedProxyMessage()
{
    auto seq = this->getMessageSequenceNumber();
    auto it  = liveCount.find(seq);
    if (it != liveCount.end()) {
        int &cnt = it->second;
        cnt--;
        if (cnt == 0) {
            // this was the last instance for this sequenceNumber
            if (auto tracker = veins_simu5g::proxy::GlobalMessageTracker::getInstance()) {
                tracker->notifyMessageDeath(seq);
            }
            liveCount.erase(it);
        }
    }
}
} // namespace veins_simu5g::proxy