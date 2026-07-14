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

#include <unordered_set>
#include <unordered_map>
#include "GrpcServiceImpl.h"
#include "VehiclesData.h"
#include "PolygonData.h"
#include "LaneData.h"
#include "Request.h"
#include "Message.h"
#include "veins/visualizer/roads/RoadsCanvasVisualizer.h"
#include "veins/modules/mobility/traci/TraCIColor.h"
#include "../../../veins_server/GrpcControlledScheduler.h"

GrpcServiceImpl::GrpcServiceImpl(GrpcControlledScheduler* scheduler) : scheduler(scheduler) {
        stepSyncData = new StepSyncData();
        scheduler->setSyncData(stepSyncData);

        isWaitingForNextStep = new bool(false);
        cvGrpc = new std::condition_variable();
        scheduler->setGrpcCondition(cvGrpc, isWaitingForNextStep);
        manager = veins::FindModule<veins::TraCIScenarioManager*>::findGlobalModule(); 
        isInitialExecuteOneStep = true;

        
    }

::grpc::Status GrpcServiceImpl::StepSimulation(::grpc::ServerContext* context,
    const veinsserver::StepRequest* request,
    veinsserver::StepReply* reply) {
        if (isInitialExecuteOneStep) {
            std::cout << "Initial StepSimulation call received. Setting up simulation step size." << std::endl;
            scheduler->signalPolygonReceived();
            isInitialExecuteOneStep = false;
            return ::grpc::Status::OK;
        }
    // std::cout << "StepSimulation----------" << std::endl;
    if (request->proceed()){
        {
            std::lock_guard<std::mutex> lk(stepSyncData->doneMtx);
            stepSyncData->stepDoneFlag = false;
        }
        // list of host vehicles 
        std::vector<VehicleData> vehicles;
        // const coSim::VehicleList& vehList = request->vehicles();
        int numVehicles = request->vehicles_size();
        for (int i = 0; i < numVehicles; i++) {
            const veinsserver::Vehicle& veh = request->vehicles(i);
            VehicleData tempVeh;
            tempVeh.objectId = veh.objectid();
            if (veh.entity_type() == veinsserver::EntityType::UAV){
                tempVeh.type = "uav";
                tempVeh.px = veh.px();
                tempVeh.py = veh.py();
                tempVeh.pz = veh.pz();
                tempVeh.speed = veh.speed();
                tempVeh.angle = veh.angle();
            }
            else{
                tempVeh.px = veh.px();
                tempVeh.py = veh.py();
                tempVeh.edge = veh.edge(); 
                tempVeh.speed = veh.speed();
                tempVeh.angle = veh.angle();
                tempVeh.signal = veh.signal();
                tempVeh.length = veh.length();
                tempVeh.height = veh.height();
                tempVeh.width = veh.width();
            }
            // tempVeh.le
            vehicles.push_back(tempVeh);
        }

        scheduler->processVehicles(vehicles);
        scheduler->signalProceed();
        //Wait until the scheduler says the step is done
        {
            std::unique_lock<std::mutex> lk(stepSyncData->doneMtx);
            stepSyncData->doneCv.wait(lk, [this]{
                return stepSyncData->stepDoneFlag;
            });
        }
        reply->set_status("Stepped the simulation by one step");
    }
    else{
        reply->set_status("No proceed signal received");
    }

    //FIXME: must remove this part 
    // while(!*isWaitingForNextStep){
    //     std::this_thread::sleep_for(std::chrono::milliseconds(10));
    // }

    return ::grpc::Status::OK;
}

::grpc::Status GrpcServiceImpl::SetPlayGroundBoundary(::grpc::ServerContext* context, const veinsserver::PGBoundary* request, google::protobuf::Empty* reply){
    veins_server::Coord2D topLeft;
    veins_server::Coord2D bottomRight;
    topLeft.x = request->first().x();
    topLeft.y = request->first().y();

    bottomRight.x = request->second().x();
    bottomRight.y = request->second().y();

    // std::cout << "SetPlayGroundBoundary---------- called."<<"topleft.x = "<< topLeft.x<< " topleft.y = "<< topLeft.y << " "<< bottomRight.x << std::endl;
    std::cout<< "Network boundary info received from mw"<< std::endl;
    manager->handleNetworkBoundaryResponse(topLeft, bottomRight);
    // scheduler->processNetworkBoundary(topLeft, bottomRight);
    std::cout<< "Network boundary info is saved inside the manager"<< std::endl;


    return ::grpc::Status::OK;
}


::grpc::Status GrpcServiceImpl::SetPolygon(::grpc::ServerContext* context, const veinsserver::PolygonList* request, google::protobuf::Empty* reply){
    // std::cout << "SetPolygon---------- is called getting polygon info now" << std::endl;
    std::vector<PolygonData> polygons;
    int numPolygons = request->polygons_size();
    std::cout << "SetPolygon---------- called. numPolygons = " << numPolygons << std::endl;
    std::cout << "DEBUG: About to enter polygon processing loop" << std::endl;
    for (int i = 0; i < numPolygons; i++) {
         std::cout << "DEBUG: Processing polygon " << i << std::endl;
        const veinsserver::Polygon& poly = request->polygons(i);
         std::cout << "DEBUG: Got polygon reference" << std::endl;
        PolygonData tempPoly;
        tempPoly.id = poly.id();
        tempPoly.typeId = poly.typeid_();
        std::cout << "DEBUG: Set polygon id and typeId " << tempPoly.typeId <<std::endl;
        for (int j = 0; j < poly.coords_size(); j++) {
            const veinsserver::Coord2D& coord = poly.coords(j);
            Coord2D tempCoord;
            tempCoord.x = coord.x();
            tempCoord.y = coord.y();
            tempPoly.coords.push_back(tempCoord);
            // std::cout << "grpc server received poly Coord: " << tempCoord.x << " " << tempCoord.y << std::endl;
        }
        std::cout << "DEBUG: Finished processing coordinates for polygon " << i << std::endl;
        
        polygons.push_back(tempPoly);
        std::cout << "DEBUG: Added polygon " << i << " to vector" << std::endl;
        
    }
    std::cout << "DEBUG: Finished polygon processing loop" << std::endl;
    std::cout<< "still in polygon before entering any if else block. red id = "<< request->requestid().length()<< std::endl;

    //verify that request id is present 
    if (request->requestid().length() > 0){
        // std::cout<<"inside of if request length is bigger than 0"<< std::endl;
        // std::cout<< "still in polygon before saving inside manager and inside if block but nothing to do here "<< std::endl;

        TraCIResponse* response = new TraCIResponse(request->requestid(), ResponseType::POLYGON_DATA);
        response->setTimestamp(request->timestamp());
        response->setPolygonData(polygons);
        emitAsyncResponse(response);
        // exit(1);
    } 
    // else{
    //     throw cRuntimeError("SetPolygon request missing request ID");
    //     exit(1);
    // }
    // scheduler->processPolygons(polygons);
    std::cout<< "still in polyygon before saving inside manager"<< std::endl;
    // manager->handlePolygonResponse(polygons);
    // scheduler->queueAsyncResponse();
    // scheduler->signalPolygonReceived();
    std::cout<< "still in polygon but now after saving inside manager"<< std::endl;
    return ::grpc::Status::OK;
}

::grpc::Status GrpcServiceImpl::SetLaneShape(::grpc::ServerContext* context, const veinsserver::LaneList* request, google::protobuf::Empty* reply){
    std::vector<LaneData> lanes;
    int numLanes = request->lanes_size();
    std::cout << "SetLaneShape---------- called. numLanes = " << numLanes << std::endl;
    for (int i=0; i < numLanes;i++ ){
        const veinsserver::Lane& lane = request->lanes(i);
        LaneData tempLane;
        tempLane.id = lane.id();
        for (int j = 0; j < lane.coords_size(); j++) {
            const veinsserver::Coord2D& coord = lane.coords(j);
            Coord2D tempCoord;
            tempCoord.x = coord.x();
            tempCoord.y = coord.y();
            tempLane.coords.push_back(tempCoord);
        }
        lanes.push_back(tempLane);
    }
    veins::RoadsCanvasVisualizer *visualizer = veins::FindModule<veins::RoadsCanvasVisualizer*>::findGlobalModule();
    visualizer->processLaneData(lanes);
    std::cout << "SetLaneShape saved inside visualizer " << std::endl;

    //scheduler->processLanes(lanes);

    // for (auto lane : lanes){
    //     std::cout << "Lane id: " << lane.id << std::endl;
    //     for (auto coord : lane.coords){
    //         std::cout << "Coord: " << coord.x << " " << coord.y << std::endl;
    //     }
    // }

    return ::grpc::Status::OK;
}


//End the simulaiton
::grpc::Status GrpcServiceImpl::Finish(::grpc::ServerContext* context, const google::protobuf::Empty* request, google::protobuf::Empty* reply){

    scheduler->stopSimulation();
    scheduler->signalProceed();
    return ::grpc::Status::OK;
}

::grpc::Status GrpcServiceImpl::TxMessages(::grpc::ServerContext* context, const veinsserver::Request* request, google::protobuf::Empty* reply){
    
    while(!*isWaitingForNextStep){
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    std::vector<veins_server::Message> pendingMessages;

    // for (const auto& req : request->requests()){
        // get list of messages
        const auto& value = request->value();
        const auto& messages = value.messages(); // message list in valueType
        for (const auto& msg : messages.messages()){
            // std::cout << "GrpcServiceImpl::TxMessages received message: " << std::endl;
            // std::cout << "Source ID: " << msg.senderid() << std::endl;
            // std::cout << "Destination ID: " << msg.receiverid() << std::endl;
            // std::cout << "sequenceNumber  " << msg.sequencenumber() << std::endl;
            // std::cout << "Payload_size: " << msg.payloadsize() << std::endl;
            Message tempMsg;
            tempMsg.senderId = msg.senderid();
            tempMsg.receiverId = msg.receiverid();
            tempMsg.sequenceNumber = msg.sequencenumber();
            tempMsg.payloadSize = msg.payloadsize();
            // store message time ?
            pendingMessages.push_back(tempMsg);

        }
    // }
   
    scheduler->processTxMessages(pendingMessages);
    

    return ::grpc::Status::OK;
}

::grpc::Status GrpcServiceImpl::QueryRequest(::grpc::ServerContext* context, const google::protobuf::Empty* request, veinsserver::Requests* reply){
    // veins::TraCIScenarioManager* manager = veins::FindModule<veins::TraCIScenarioManager*>::findGlobalModule();
    // std::vector<veins_server::TraCIRequest> emptyReq;
    // manager->handleQueryResponse(emptyReq);
    while(!*isWaitingForNextStep){
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    std::queue<veins_server::TraCIRequest> requests = scheduler->getAllRequests();
    std::cout << "QueryRequest---------- called. request size = "<< requests.size() << std::endl;
    
    while (!requests.empty()){
        veins_server::TraCIRequest req = requests.front();
        veinsserver::Request* tempReq = reply->add_requests();

        tempReq->set_requestid(req.requestId);
        tempReq->set_timestamp(req.timestamp);

        std::cerr << "GrpcServiceImpl::QueryRequest processing requestId: " << req.requestId << std::endl;
        std::cerr << "GrpcServiceImpl::QueryRequest processing timestamp: " << tempReq->requestid() << std::endl;

        //Request attribute
        {
            if(req.attribute == veins_server::Attribute::SPEED){
            tempReq->set_attribute(veinsserver::Request_Attribute_SPEED);
            }
            else if(req.attribute == veins_server::Attribute::ROUTE){
                tempReq->set_attribute(veinsserver::Request_Attribute_ROUTE);
            }
            else if(req.attribute == veins_server::Attribute::SHAPE){
                tempReq->set_attribute(veinsserver::Request_Attribute_SHAPE);
            }
            else if(req.attribute == veins_server::Attribute::BOUNDARIES){
                tempReq->set_attribute(veinsserver::Request_Attribute_BOUNDARIES);
            }
            else{
                throw cRuntimeError("Unknown request attribute");
            }
        }
        
        
        //Type of request GET , SET, CHANGE
        {
            if(req.type == veins_server::RequestType::GET){
                tempReq->set_type(veinsserver::Request_RequestType_GET);
            }
            else if(req.type == veins_server::RequestType::SET){
                tempReq->set_type(veinsserver::Request_RequestType_SET);
            }
            else if(req.type == veins_server::RequestType::CHANGE){
                tempReq->set_type(veinsserver::Request_RequestType_CHANGE);
            }
            else{
                throw cRuntimeError("Unknown request type");
            }
        }

        //Request category
        {
            if(req.category == veins_server::Category::VEHICLE){
            tempReq->set_category(veinsserver::Request_Category_VEHICLE);
            }
            else if(req.category == veins_server::Category::LANE){
                tempReq->set_category(veinsserver::Request_Category_LANE);
            }
            else if(req.category == veins_server::Category::ROAD){
                tempReq->set_category(veinsserver::Request_Category_ROAD);
            }
            else if(req.category == veins_server::Category::POLYGON){
                tempReq->set_category(veinsserver::Request_Category_POLYGON);
            }
            else if(req.category == veins_server::Category::MAP){
                tempReq->set_category(veinsserver::Request_Category_MAP);
            }
            else{
                throw cRuntimeError("Unknown request category");
            }

        }
        
        if(!req.forAll){
            tempReq->set_id(req.nodeId);
        }
        else{
            tempReq->set_forall(true);
        }
        
        //setting value
        //TODO: fix all if else block in a efficient way
        if (req.type == veins_server::RequestType::SET && req.category == veins_server::Category::POLYGON && req.attribute == veins_server::Attribute::SHAPE){
            veinsserver::ValueType* value = tempReq->mutable_value();
            // value->set_polygondescription(re)
            veinsserver::PolygonDescription* polyDesc = value->mutable_polygondescription();
            polyDesc->set_id(req.polygon.polyId);
            polyDesc->set_polytype(req.polygon.polyType);
            polyDesc->set_filled(req.polygon.filled);
            polyDesc->set_layer(req.polygon.layer);
            polyDesc->set_color_red(req.polygon.color.red);
            polyDesc->set_color_green(req.polygon.color.green);
            polyDesc->set_color_blue(req.polygon.color.blue);
            polyDesc->set_color_alpha(req.polygon.color.alpha);
            for (const auto& point : req.polygon.points) {
                veinsserver::Coord2D* coord = polyDesc->add_coords();
                coord->set_x(point.x);
                coord->set_y(point.y);
            }
            
        }
        else if (req.type == veins_server::RequestType::SET){
            veinsserver::ValueType* value = tempReq->mutable_value();
            value->set_doublevalue(std::get<double>(req.value));
        }
        else if(req.type == veins_server::RequestType::CHANGE){
            veinsserver::ValueType* value = tempReq->mutable_value();
            value->set_doublevalue(std::get<double>(req.value));
            tempReq->set_subattributeid(req.subAttributeId);
        }
       

        requests.pop();
    }

    scheduler->clearRequests();

    //MESSAGE AND REQUEST PROCESSING LOGIC

    std::unordered_map<std::uint64_t, std::unordered_set<std::string>> allReceiversMap = scheduler->getAllAndClearReceivers();
    std::vector<std::uint64_t> allDeletedSeqNums = scheduler->getAndClearDeletedMessageSequenceNumbers();

    if (allReceiversMap.size() > 0){
        veinsserver::Request* tempReq = reply->add_requests();
        tempReq->set_attribute(veinsserver::Request_Attribute_MESSAGE);
        tempReq->set_type(veinsserver::Request_RequestType_RX_MESSAGE);
        tempReq->set_category(veinsserver::Request_Category_APPLICATION);
        veinsserver::ValueType* value = tempReq->mutable_value();
        veinsserver::Messages* messages = value->mutable_messages();

        for (const auto& [seqNum, receiverSet] : allReceiversMap){
            for (const auto& receiverId : receiverSet){
                veinsserver::Message* tempMsg = messages->add_messages();
                // tempMsg->set_senderid(""); //unknown sender should be known by the application
                tempMsg->set_receiverid(receiverId);
                tempMsg->set_sequencenumber(seqNum); 
                // tempMsg->set_payloadsize(0); //unknown should be known by the application
            }
            // veinsserver::Message* tempMsg = messages->add_messages();

        }
    }

    if(allDeletedSeqNums.size()>0){
        veinsserver::Request* tempReq = reply->add_requests();
        tempReq->set_attribute(veinsserver::Request_Attribute_MESSAGE);
        tempReq->set_type(veinsserver::Request_RequestType_DX_MESSAGE);
        tempReq->set_category(veinsserver::Request_Category_APPLICATION);
        veinsserver::ValueType* value = tempReq->mutable_value();
        veinsserver::Messages* messages = value->mutable_messages();

        for (const auto& seqNum : allDeletedSeqNums){
            veinsserver::Message* tempMsg = messages->add_messages();
            // tempMsg->set_senderid(""); //unknown sender should be known by the application
            // tempMsg->set_receiverid(""); //unknown receiver should be known by the application
            tempMsg->set_sequencenumber(seqNum); // application only needs seqNum to delete message
            // tempMsg->set_payloadsize(0); //unknown should be known by the application
        }


    }



    return ::grpc::Status::OK;


}

void GrpcServiceImpl::emitAsyncResponse(TraCIResponse* response){
    // veins::TraCIScenarioManager* manager = veins::FindModule<veins::TraCIScenarioManager*>::findGlobalModule();
    // if(manager){
    //     manager->emit(veins::TraCIScenarioManager::traciResponseSignal, static_cast<cObject*>(response));
    //     std::cout << "Emitted async response for requestId: " << response->getRequestId() << std::endl;
    // }
    // else{
    //     std::cout << "No TraCIScenarioManager found to emit async response." << std::endl;
    //     throw cRuntimeError("No TraCIScenarioManager found to emit async response.");
    // }
    // delete response;
    // std::cout << "Received polygon request response forwarding to the scheduler for emitting this information" << std::endl;
    scheduler->queueAsyncResponse(response);
}

::grpc::Status GrpcServiceImpl::GetManagedHosts(::grpc::ServerContext* context, const google::protobuf::Empty* request, veinsserver::VehicleList* reply){
    std::cerr << "GetManagedHosts---------- called. on veins server" << std::endl;
    std::vector<VehicleData> satelliteList = scheduler->getManagedSatelliteList();
    std::cerr << "GetManagedHosts---------- got satellite list from scheduler, size = "<< satelliteList.size() << std::endl;
    
    //get vehicle list from satelllite iserter
    


    for (const auto& sat : satelliteList){ 

        veinsserver::Vehicle* veh = reply->add_vehicles();
        veh->set_objectid(sat.objectId);
        // Assuming satelliteModule has methods to get these attributes, otherwise this part needs to be adjusted
        // veh->set_px(satelliteModule->getX());
        // veh->set_py(satelliteModule->getY());
        // veh->set_pz(satelliteModule->getZ());
        // veh->set_speed(satelliteModule->getSpeed());
        // veh->set_angle(satelliteModule->getAngle());
        veh->set_entity_type(veinsserver::EntityType::SATELLITE);
    }


    // for (const auto& host : carHostList){
    //     veinsserver::Vehicle* veh = reply->add_vehicles();
    //     veh->set_objectid(host.objectId);
    //     veh->set_px(host.px);
    //     veh->set_py(host.py);
    //     veh->set_edge(host.edge);
    //     veh->set_speed(host.speed);
    //     veh->set_angle(host.angle);
    //     veh->set_signal(host.signal);
    //     veh->set_length(host.length);
    //     veh->set_width(host.width);
    //     veh->set_height(host.height);
    //     veh->set_type(veinsserver::EntityType::VEHICLE);
    // }

    

    return ::grpc::Status::OK;
}
