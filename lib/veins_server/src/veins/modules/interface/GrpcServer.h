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

#ifndef GRPC_SERVER_H
#define GRPC_SERVER_H
#pragma once
#include <grpcpp/grpcpp.h>
#include <memory>
#include <thread>
#include "GrpcServiceImpl.h"
#include<atomic>

class GrpcServer {
private:
    std::string address;
    std::unique_ptr<grpc::Server> server;
    std::unique_ptr<std::thread> serverThread;
    // bool running = false;
    std::atomic<bool> running{false};
    GrpcServiceImpl serviceImpl;
public:
    GrpcServer(const std::string& addr, GrpcControlledScheduler* scheduler);
    // ~GrpcServer();
    void start();
    void stop();
};

#endif // GRPC_SERVER_H  ← This was missing!