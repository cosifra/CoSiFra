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

#ifndef GRPC_SERVICE_IMPL_H
#define GRPC_SERVICE_IMPL_H

#pragma once
#include <grpcpp/grpcpp.h>
#include <google/protobuf/empty.pb.h>
#include "../../../veins_server/veinsserver.grpc.pb.h"
// #include "../../../veins_server/GrpcControlledScheduler.h"
#include "StepSyncData.h"
#include "veins/modules/mobility/traci/TraCIScenarioManager.h"
#include "TraCIResponse.h"

// Forward declaration instead of include
namespace veins_server {
    class GrpcControlledScheduler;
}

#include <vector>

using namespace veins_server;
class GrpcServiceImpl final : public veinsserver::VeinsServer::Service {
private:
    veins_server::GrpcControlledScheduler* scheduler;
    StepSyncData* stepSyncData;
    // std::vector<VehicleData> vehiclesData;
    bool* isWaitingForNextStep = nullptr;
    std::mutex mtx;
    std::condition_variable* cvGrpc = nullptr;
    veins::TraCIScenarioManager* manager;
    bool isInitialExecuteOneStep;
public:
    GrpcServiceImpl(veins_server::GrpcControlledScheduler* scheduler);
    
    
    void emitAsyncResponse(TraCIResponse* response);

    // Override the RPC: when proceed is true, signal the scheduler.
    ::grpc::Status StepSimulation(::grpc::ServerContext* context,
        const veinsserver::StepRequest* request,
        veinsserver::StepReply* reply) override;

    ::grpc::Status SetPolygon(::grpc::ServerContext* context, const veinsserver::PolygonList* request, google::protobuf::Empty* reply) override;

    ::grpc::Status SetPlayGroundBoundary(::grpc::ServerContext* context, const veinsserver::PGBoundary* request, google::protobuf::Empty* reply) override;

    ::grpc::Status SetLaneShape(::grpc::ServerContext* context, const veinsserver::LaneList* request, google::protobuf::Empty* reply) override;

    ::grpc::Status Finish(::grpc::ServerContext* context, const google::protobuf::Empty* request, google::protobuf::Empty* reply) override;

    ::grpc::Status TxMessages(::grpc::ServerContext* context, const veinsserver::Request* request, google::protobuf::Empty* reply) override;
    
    ::grpc::Status QueryRequest(::grpc::ServerContext* context, const google::protobuf::Empty* request, veinsserver::Requests* reply) override;
    // ::grpc::Status GetMana
    ::grpc::Status GetManagedHosts(::grpc::ServerContext* context, const google::protobuf::Empty* request, veinsserver::VehicleList* reply) override;

};

#endif // GRPC_SERVICE_IMPL_H