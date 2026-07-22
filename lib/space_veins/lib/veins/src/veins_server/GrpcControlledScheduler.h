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
#include <omnetpp.h>
#include <omnetpp/cscheduler.h>
#include <omnetpp/cmessage.h>
#include <omnetpp/csimplemodule.h>
#include "../veins/modules/interface/VehiclesData.h"
#include "../veins/modules/interface/StepSyncData.h"
#include "../veins/modules/interface/PolygonData.h"
#include "../veins/modules/interface/LaneData.h"
#include "../veins/base/utils/FindModule.h"
#include "../veins/modules/interface/Request.h"
#include "../veins/modules/interface/Message.h"
#include <queue>
#include "../veins/modules/interface/TraCIResponse.h"
#include <mutex>
#include <condition_variable>
#include "../veins/modules/interface/GrpcServer.h"
#include <unordered_map>
#include <unordered_set>


namespace veins_server{
    // using namespace omnetpp;
class GrpcControlledScheduler : public omnetpp::cSequentialScheduler{
private:
    GrpcServer* grpcServer = nullptr;
    veins_server::Coord2D topLeftNetBoundary;
    veins_server::Coord2D bottomRightNetBoundary;
    std::vector<veins_server::PolygonData> polygons;
    std::vector<LaneData> lanes;
    StepSyncData* syncData = nullptr;
    std:: mutex mtx;
    std::condition_variable cv;
    std::condition_variable* cvGrpc = nullptr; //pointer to proceed flag condition for grpc thread
    bool* isWaitingForNextStep = nullptr;  // pointer to waiting flag 

    bool proceedFlag = false;
    bool simStopFlag = false;
    bool receivedPolygonFlag = false;
    std::vector<VehicleData> hostList;
    std::queue<veins_server::TraCIRequest> traCIRequests;
    std::queue<veins_server::TraCIResponse*> asyncResponses;
    std::mutex asyncResponseMutex;

    void processAsyncResponses();

protected:
    virtual void sendApplicationMessages(omnetpp::simtime_t baseTime);
    // std::uint64_t currentSequenceNum = 0;
    std::vector<veins_server::Message> pendingMessages;
    std::vector<veins_server::Message> getPendingMessages();
    void clearPendingMessages();
    
public:
     GrpcControlledScheduler(); 
    void setGrpcServer(GrpcServer* server) { grpcServer = server; }
    omnetpp::cEvent* takeNextEvent() override;
    void signalProceed();
    void signalPolygonReceived();
    void processVehicles(const std::vector<VehicleData>& vehicles);
    void processNetworkBoundary(const veins_server::Coord2D& topLeft, const veins_server::Coord2D& bottomRight);
    void processPolygons(const std::vector<veins_server::PolygonData>& polygons);
    void processLanes(const std::vector<LaneData>& lanes);
    void processTxMessages(const std::vector<veins_server::Message>& messages);
    const std::vector<VehicleData>& getHostList() const { return hostList; }
    const std::vector<VehicleData> getCarHostList() const;
    const std::vector<VehicleData> getUavHostList() const;
    virtual const std::vector<VehicleData> getManagedSatelliteList() const;

    void setSyncData(StepSyncData* syncData) { this->syncData = syncData; }
    void setGrpcCondition(std::condition_variable* cvGrpc, bool* isWaitingForNextStep) {
        this->cvGrpc = cvGrpc;
        this->isWaitingForNextStep = isWaitingForNextStep;
    }
    void stopSimulation() { simStopFlag = true; }
    
    // Called internally (or from a module) once the event is fully processed
    void notifyStepDone();

    void processTraCIRequest(const veins_server::TraCIRequest& request);
    
    const std::queue<veins_server::TraCIRequest>& getAllRequests(){
        return traCIRequests;
    }
    void clearRequests();

    void queueAsyncResponse(veins_server::TraCIResponse* response);
    // void queueAsyncResponse();
    
    //fetching and clearing message recipients from MessageTracker
    virtual std::unordered_map<std::uint64_t, std::unordered_set<std::string>> getAllAndClearReceivers();
    //fetching and clearing deleted message sequence numbers from MessageTracker
    virtual std::vector<std::uint64_t> getAndClearDeletedMessageSequenceNumbers();




    




};

} // namespace veins_server
