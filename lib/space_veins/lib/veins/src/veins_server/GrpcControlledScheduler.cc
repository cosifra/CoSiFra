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

#include "GrpcControlledScheduler.h"
#include "../veins/modules/mobility/traci/TraCIScenarioManager.h"
#include "../veins_libairmobisim/mobility/DroCIManager.h"
#include "../veins/visualizer/roads/RoadsCanvasVisualizer.h"
//#include "../../../veins-simu5g/src/veins_simu5g/proxy/ProxyCarApplication.h"


namespace veins_server {
//checking executeOneStep event
static bool isStepEvent(omnetpp::cEvent *event) {
        return (std::string(event->getName()) == "step");
}
static bool isTriggerNetworkBoundaryAndPolygonEvent(omnetpp::cEvent *event) {
    return (std::string(event->getName()) == "triggerNetworkBoundaryAndPolygon");
}
Register_Class(GrpcControlledScheduler);

GrpcControlledScheduler::GrpcControlledScheduler() {
    std::cout << "GrpcControlledScheduler constructed\n";
    // ...existing code...
}

omnetpp::cEvent* GrpcControlledScheduler::takeNextEvent() {
    // std::cout << "takeNextEvent----------" << std::endl;
    omnetpp::cEvent* event = omnetpp::cSequentialScheduler::takeNextEvent();
    std::cout << "NextEvent name is ->> "<< event-> getName() <<   " event time = "<< event->getArrivalTime()  << std::endl;
    if (isStepEvent(event) || isTriggerNetworkBoundaryAndPolygonEvent(event)){
        std::unique_lock<std::mutex> lock(mtx);

        if(isTriggerNetworkBoundaryAndPolygonEvent(event)){
            // return event;
            std::cout << "stopping at NextEvent ----------   triggerNetworkBoundaryAndPolygon event at time = "<< event->getArrivalTime()  << std::endl;
            if (isWaitingForNextStep) {
            *isWaitingForNextStep = true;
            }
            cv.wait(lock, [this] { return receivedPolygonFlag; });
            if (isWaitingForNextStep) *isWaitingForNextStep = false;
            // receivedPolygonFlag = false;

            // if(lanes.empty() || polygons.empty()|| topLeftNetBoundary.x == 0 || topLeftNetBoundary.y == 0 || bottomRightNetBoundary.x == 0 || bottomRightNetBoundary.y == 0 || lanes.empty()){
            //     std::cerr << "Either Network boundary, polygon data or lanes data not set." << std::endl;
            //     throw cRuntimeError("Network boundary, polygon or lane data are not set. Set the network boundary and polygon data before passing lane information.");
            // }

            // omnetpp::cMessage *msg = dynamic_cast<omnetpp::cMessage *>(event);
            // omnetpp::cModule* sender = msg->getSenderModule();

            // if (sender) {
            //     veins::TraCIScenarioManager *manager =dynamic_cast<veins::TraCIScenarioManager *>(sender);
            //     manager->updateNetBoundaryAndPolygon(topLeftNetBoundary, bottomRightNetBoundary, polygons);
            //     veins::RoadsCanvasVisualizer *visualizer = veins::FindModule<veins::RoadsCanvasVisualizer*>::findGlobalModule();
            //     visualizer->processLaneData(lanes);
                
            // } else {
            //     std::cerr << "Sender module not available." << std::endl;
            //     exit(1);
            // }
            
            processAsyncResponses();

            return event;


        }
        else{
        std::cout << "NextEvent is ----------   Step event########## at time = "<< event->getArrivalTime()  << std::endl;
        }
        if (isWaitingForNextStep) {
            *isWaitingForNextStep = true;
        }
        if (cvGrpc) cvGrpc->notify_one();
        // std::unique_lock<std::mutex> lock(mtx);
        cv.wait(lock, [this] { return proceedFlag; });
        if(simStopFlag){
            std::cout << "Simulation stopped by the scheduler" << std::endl;
            std::cout<< "Shutting down gRPC server..." << std::endl;
            grpcServer->stop(); //shutting down grpc server if running
            
            std::cout << "About to throw cTerminationException(E_ENDEDOK)" << std::endl;
            throw omnetpp::cTerminationException(omnetpp::E_ENDEDOK);
        }
        if (isWaitingForNextStep) *isWaitingForNextStep = false;
        proceedFlag = false;

        

        //testing 
        // omnetpp::cMessage *msg = check_and_cast<omnetpp::cMessage *>(event);
        omnetpp::cMessage *msg = dynamic_cast<omnetpp::cMessage *>(event);
        omnetpp::cModule* sender = msg->getSenderModule();
        if (sender) {
            // Print the module's name
            // std::cout << "Module name: " << sender->getName() << std::endl;
            // Or print the full hierarchical path
            // std::cout << "Full module path: " << sender->getFullPath() << std::endl;
            // std::cout << "Module type: " << sender->getComponentType()->getName() << std::endl;
            veins::TraCIScenarioManager *manager =dynamic_cast<veins::TraCIScenarioManager *>(sender);
            // manager->updateHost(getHostList());
            std::cout << "passing car host list of size = "<< getCarHostList().size() << std::endl;
            std::cout << "passing uav host list of size = "<< getUavHostList().size() << std::endl;
            manager->updateHost(getCarHostList());
            std::cout << "From GrpcControlledScheduler updateHost  is called called for car" << std::endl;
            // airmobisim::DroCIManager* dManager = airmobisim::DroCIManagerAccess().get();
            // dManager->updateHost(getUavHostList());
            manager->updateOtherHost(getUavHostList()); //making traciscenario manager to handle the uav as well
            notifyStepDone();
        } else {
            std::cerr << "Sender module not available." << std::endl;
            exit(1);
        }
        //sending messages received from the application simulator
        sendApplicationMessages(event->getArrivalTime());
    
    }
    // return omnetpp::cSequentialScheduler::takeNextEvent();
    // std::this_thread::sleep_for(std::chrono::seconds(1));

    processAsyncResponses();
    
    return event;
}

void GrpcControlledScheduler::sendApplicationMessages(omnetpp::simtime_t baseTime) {
    (void)baseTime;
    // Implementation for sending unicast messages
    // This is a placeholder function and should be implemented as per requirements
    
    
    // std::cout << "Sending unicast messages..." << std::endl;
    // cModule* root = omnetpp::getSimulation()->getSystemModule();
    // for(cModuleIterator it(root); !it.end(); it++){
    //     if (auto* carApp = dynamic_cast<veins_simu5g::proxy::ProxyCarApplication*>(*it)) {
    //         cMethodCallContextSwitcher ctx(carApp); // set module context
    //         carApp->sendUpdate();                // safe direct call
    //     }
    // }
    throw cRuntimeError("sendApplicationMessages not implemented yet the subclass should implement this");
}

//fetching and clearing message recipients from MessageTracker
std::unordered_map<std::uint64_t, std::unordered_set<std::string>> GrpcControlledScheduler::getAllAndClearReceivers(){
    throw cRuntimeError("getAllAndClearReceivers not implemented yet the subclass should implement this");
}
    //fetching and clearing deleted message sequence numbers from MessageTracker
std::vector<std::uint64_t> GrpcControlledScheduler::getAndClearDeletedMessageSequenceNumbers(){
    throw cRuntimeError("getAndClearDeletedMessageSequenceNumbers not implemented yet the subclass should implement this");
}

void GrpcControlledScheduler::signalProceed() {
    // std::cout << "signalProceed----------" << std::endl;
    std::lock_guard<std::mutex> lock(mtx);
    proceedFlag = true;
    cv.notify_one();
}


void GrpcControlledScheduler::processVehicles(const std::vector<VehicleData>& vehicles){
    hostList.clear(); // Clear the previous data
    hostList = vehicles;
    // std::cout<< "vehicles data reached the schedular: size =  "<<hostList.size() << std::endl;
    // for (const auto& veh : hostList){
    //     std::cout << "Vehicle " << veh.objectId << ": (" << veh.px << ", " << veh.py 
    //             << "), edge: " << veh.edge << ", speed: " << veh.speed << "\n";
    // }
}

void GrpcControlledScheduler::processTxMessages(const std::vector<veins_server::Message>& messages){
    // this->pendingMessages.clear();
    clearPendingMessages();
    this->pendingMessages = messages;
    // std::cout << "GrpcControlledScheduler::processTxMessages called with " << pendingMessages.size() << " messages." << std::endl;
    
    // for (const auto& msg : pendingMessages){
    //     std::cout << "Processing message from " << msg.senderId << " to " << msg.receiverId 
    //               << " Seq#: " << msg.sequenceNumber << " Payload Size: " << msg.payloadSize << std::endl;
    // }
    
}

std::vector<veins_server::Message> GrpcControlledScheduler::getPendingMessages(){
    return pendingMessages;
}

void GrpcControlledScheduler::clearPendingMessages(){
    this->pendingMessages.clear();
}




void GrpcControlledScheduler::notifyStepDone(){
    if (!syncData) return; // guard, just in case

    {
        std::lock_guard<std::mutex> guard(syncData->doneMtx);
        syncData->stepDoneFlag = true;
    }
    syncData->doneCv.notify_one();
}

void GrpcControlledScheduler::processNetworkBoundary(const veins_server::Coord2D& topLeft, const veins_server::Coord2D& bottomRight){
    topLeftNetBoundary = topLeft;
    bottomRightNetBoundary = bottomRight;
    std::cout << "Network boundary set: (" << topLeftNetBoundary.x << ", " << topLeftNetBoundary.y << ") to (" << bottomRightNetBoundary.x << ", " << bottomRightNetBoundary.y << ")" << std::endl;
}

void GrpcControlledScheduler::processPolygons(const std::vector<veins_server::PolygonData>& polygons){
    this->polygons.clear();
    this->polygons = polygons;

    if (!topLeftNetBoundary.x && !topLeftNetBoundary.y && !bottomRightNetBoundary.x && !bottomRightNetBoundary.y) {
        std::cerr << "Network boundary not set. Cannot process polygons." << std::endl;
        throw cRuntimeError("Network boundary not set. Set the network boudary value before passing polygon information.");
    }

    signalPolygonReceived();

}

void GrpcControlledScheduler::signalPolygonReceived() {
    // std::cout << "signalProceed----------" << std::endl;
    std::lock_guard<std::mutex> lock(mtx);
    receivedPolygonFlag = true;
    cv.notify_one();
}

void GrpcControlledScheduler::processLanes(const std::vector<LaneData>& lanes){
    this->lanes.clear();
    this->lanes = lanes;
}


void GrpcControlledScheduler::processTraCIRequest(const veins_server::TraCIRequest& request){
    traCIRequests.push(request);    
    
}

// const std::queue<veins_server::TraCIRequest>& GrpcControlledScheduler::getAllRequests(){
//     return traCIRequests;
// }
void GrpcControlledScheduler::clearRequests(){
    std::queue<veins_server::TraCIRequest> emptyQueue;
    std::swap(traCIRequests, emptyQueue);
    
}



const std::vector<VehicleData> GrpcControlledScheduler::getCarHostList() const{
    // cHostList = getHostList();
    std::vector<VehicleData> carHostList;
    for (const auto& host : getHostList()){
        if(host.type != "uav" ){
            carHostList.push_back(host);
        }
    }

    return carHostList;
}

const std::vector<VehicleData> GrpcControlledScheduler::getUavHostList() const{
    // cHostList = getHostList();
    std::vector<VehicleData> uavHostList;
    for (const auto& host : getHostList()){
        if(host.type == "uav" ){
            uavHostList.push_back(host);
        }
    }
    return uavHostList;
}

const std::vector<VehicleData> GrpcControlledScheduler::getManagedSatelliteList() const{

    std::cerr << "This funciton should be  overrided by subclass forom space_veins"<< std::endl;
    exit(  1);
}



void GrpcControlledScheduler::queueAsyncResponse(veins_server::TraCIResponse* response){ 
    std::lock_guard<std::mutex> lock(asyncResponseMutex);
    asyncResponses.push(response);
    // signalPolygonReceived();
}

void GrpcControlledScheduler::processAsyncResponses(){
    //process all the responses in the queue received so far
    veins::TraCIScenarioManager *manager = veins::FindModule<veins::TraCIScenarioManager*>::findGlobalModule();
    std::lock_guard<std::mutex> lock(asyncResponseMutex);
    while(!asyncResponses.empty()){
        veins_server::TraCIResponse* response = asyncResponses.front();
        asyncResponses.pop();
        manager->emit(veins::TraCIScenarioManager::traciResponseSignal, response);
        delete response;
    }
}



} // namespace veins_server
