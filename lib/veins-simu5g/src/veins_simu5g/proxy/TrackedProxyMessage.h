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
#include "ProxyMessage_m.h"
#include<unordered_map>
namespace veins_simu5g::proxy {
class TrackedProxyMessage : public ProxyMessage {
  public:
    static std::unordered_map<std::uint64_t, int> liveCount;

    // constructor for a new message
    TrackedProxyMessage();

    // copy constructor while copying (dup(), radio, etc.)
    TrackedProxyMessage(const TrackedProxyMessage& other);

    virtual ~TrackedProxyMessage() override;

    //hint inet to use our dup() method
    virtual TrackedProxyMessage* dup() const override {
        return new TrackedProxyMessage(*this);
    }
    static void registerRoot(std::uint64_t seq);
};
} // namespace veins_simu5g::proxy
