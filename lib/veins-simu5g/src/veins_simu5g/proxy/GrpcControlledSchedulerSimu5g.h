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

// src/veins_simu5g/scheduler/Simu5gGrpcScheduler.h
#pragma once
#include <omnetpp.h>
#include <veins_server/GrpcControlledScheduler.h>
#include "GlobalMessageTracker.h"

namespace veins_simu5g::proxy {
class GrpcSchedulerSimu5g : public veins_server::GrpcControlledScheduler {
  public:
//     GrpcSchedulerSimu5g() = default;
//     ~GrpcSchedulerSimu5g() override = default;
    // Add Simu5G hooks only if you need them; otherwise inherit as-is.
    // omnetpp::cEvent* takeNextEvent() override {
    //     // ...optional Simu5G-specific hooks...
    //     return veins_server::GrpcControlledScheduler::takeNextEvent();
    // }
    //fetching and clearing message recipients from MessageTracker
    std::unordered_map<std::uint64_t, std::unordered_set<std::string>> getAllAndClearReceivers() override;
    //fetching and clearing deleted message sequence numbers from MessageTracker
    std::vector<std::uint64_t> getAndClearDeletedMessageSequenceNumbers() override;

    protected:
        void sendApplicationMessages(omnetpp::simtime_t baseTime) override;
};
} // namespace veins_simu5g