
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

#include "GrpcInterface.h"
#include "../../../veins_server/GrpcControlledScheduler.h"

// namespace veins{
// using namespace veins_server;
using namespace veins;

Define_Module(veins::GrpcInterface);

void GrpcInterface::initialize() {
    std::string serverAddress = par("serverAddress").stringValue();
    std::cout << "GrpcInterface::initialize" << std::endl;
    auto *scheduler =dynamic_cast<veins_server::GrpcControlledScheduler*>(omnetpp::cSimulation::getActiveSimulation()->getScheduler());
    if (!scheduler) {
        throw omnetpp::cRuntimeError("GrpcInterface::initialize: scheduler is not of type GrpcControlledScheduler");
    }
    // server = new GrpcServer("0.0.0.0:50052", scheduler);
    server = new GrpcServer(serverAddress, scheduler);
    scheduler->setGrpcServer(server);  
    server->start();
}

GrpcInterface::~GrpcInterface() {
    // std::cout << "GrpcInterface::~GrpcInterface" << std::endl;
    if (server) {
        server->stop();
        delete server;
        server = nullptr;
    }
}

void GrpcInterface::finish() {
    // std::cout << "GrpcInterface::finish" << std::endl;
    // if (server) {
    //     server->stop();
    //     delete server;
    //     server = nullptr;
    // }
    std::cout << "GrpcInterface::finish called" << std::endl;
}
