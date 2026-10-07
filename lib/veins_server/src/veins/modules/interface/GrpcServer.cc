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

#include "GrpcServer.h"
#include <iostream>
// #include <cstdio>
// #include <cstdlib>
#include <fstream>

GrpcServer::GrpcServer(const std::string& addr, GrpcControlledScheduler* scheduler) : address(addr), serviceImpl(scheduler) {

}

void GrpcServer::start(){
    if(running.load()) return;
    // running = true;
    running.store(true);

    grpc::ServerBuilder builder;
    int select_port = 0;
    std::string address = "0.0.0.0:0"; 
    builder.AddListeningPort(address, grpc::InsecureServerCredentials(), &select_port);
    builder.RegisterService(&serviceImpl);
    server = builder.BuildAndStart();
    // int port = server-> GetListeningPort();
    std::cout << "Server started on port: " << select_port << std::endl;
    std::cout << "Server listening on-------- " << address << std::endl;
    pid_t ppid = getppid();
    std::string tempFileName = std::to_string(ppid) + ".tmp2";
    std::ofstream file(tempFileName, std::ios::app);
    if(!file.is_open()){
        std::cerr << "Error opening temp file = "<< tempFileName << std::endl;
        EV << "Error opening temp file = "<< tempFileName << std::endl;
        throw cRuntimeError("Error opening temp file");  
    }
    file << select_port;
    file.flush();
    file.close();

    std::string finalFileName = std::to_string(ppid) + ".tmp";
    if(rename(tempFileName.c_str(), finalFileName.c_str()) != 0){
        std::cerr << "Error renaming temp file = "<< tempFileName << std::endl;
        EV << "Error renaming temp file = "<< tempFileName << std::endl;
        throw cRuntimeError("Error renaming temp file");  
    }
    std::cout << "Server port written to file: " << finalFileName << std::endl;
    EV << "Server port written to file: " << finalFileName << std::endl;

    serverThread = std::make_unique<std::thread>([this](){
        server->Wait();
    });
}

void GrpcServer::stop(){
    bool expected = true;
    if(!running.compare_exchange_strong(expected, false)) return;
    // running = false;
    if (server){
        auto deadline = std::chrono::system_clock::now() + std::chrono::seconds(2);
        server->Shutdown(deadline);
    }
    // server->Shutdown();

    if (serverThread && serverThread->joinable()){
        serverThread->join();
    }
    serverThread.reset();
    server.reset();
    
    std::cout << "Server stopped" << std::endl;
}