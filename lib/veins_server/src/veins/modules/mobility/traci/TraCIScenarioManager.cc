//
// Copyright (C) 2006-2017 Christoph Sommer <sommer@ccs-labs.org>
//
// Documentation for these modules is at http://veins.car2x.org/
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

#include <fstream>
#include <iostream>
#include <vector>
#include <algorithm>
#include <stdexcept>
#include <iterator>
#include <cstdlib>

#include "veins/modules/mobility/traci/TraCIScenarioManager.h"
#include "veins/base/connectionManager/ChannelAccess.h"
#include "veins/modules/mobility/traci/TraCICommandInterface.h"
#include "veins/modules/mobility/traci/TraCIConstants.h"
#include "veins/modules/mobility/traci/TraCIMobility.h"
#include "veins/modules/obstacle/ObstacleControl.h"
#include "veins/modules/world/traci/trafficLight/TraCITrafficLightInterface.h"

using namespace veins::TraCIConstants;

using veins::AnnotationManagerAccess;
using veins::TraCIBuffer;
using veins::TraCICoord;
using veins::TraCIScenarioManager;
using veins::TraCITrafficLightInterface;
std::atomic<uint64_t> TraCIScenarioManager::globalRequestCounter{0};

Define_Module(veins::TraCIScenarioManager);

const simsignal_t TraCIScenarioManager::traciInitializedSignal = registerSignal("org_car2x_veins_modules_mobility_traciInitialized");
const simsignal_t TraCIScenarioManager::traciModulePreInitSignal = registerSignal("org_car2x_veins_modules_mobility_traciModulePreInit");
const simsignal_t TraCIScenarioManager::traciModuleAddedSignal = registerSignal("org_car2x_veins_modules_mobility_traciModuleAdded");
const simsignal_t TraCIScenarioManager::traciModuleRemovedSignal = registerSignal("org_car2x_veins_modules_mobility_traciModuleRemoved");
const simsignal_t TraCIScenarioManager::traciModuleUpdatedSignal = registerSignal("org_car2x_veins_modules_mobility_traciModuleUpdated");
const simsignal_t TraCIScenarioManager::traciTrafficLightPreInitSignal = registerSignal("org_car2x_veins_modules_mobility_traciTrafficLightPreInit");
const simsignal_t TraCIScenarioManager::traciTrafficLightAddedSignal = registerSignal("org_car2x_veins_modules_mobility_traciTrafficLightAdded");
const simsignal_t TraCIScenarioManager::traciTrafficLightRemovedSignal = registerSignal("org_car2x_veins_modules_mobility_traciTrafficLightRemoved");
const simsignal_t TraCIScenarioManager::traciTrafficLightUpdatedSignal = registerSignal("org_car2x_veins_modules_mobility_traciTrafficLightUpdated");
const simsignal_t TraCIScenarioManager::traciTimestepBeginSignal = registerSignal("org_car2x_veins_modules_mobility_traciTimestepBegin");
const simsignal_t TraCIScenarioManager::traciTimestepEndSignal = registerSignal("org_car2x_veins_modules_mobility_traciTimestepEnd");
const simsignal_t TraCIScenarioManager::traciResponseSignal = registerSignal("org_car2x_veins_modules_mobility_traciAsyncResponse");

TraCIScenarioManager::TraCIScenarioManager()
    : connection(nullptr)
    , commandIfc(nullptr)
    , connectAndStartTrigger(nullptr)
    , executeOneTimestepTrigger(nullptr)
    , afterExecuteOneTimeStepTrigger(nullptr)
    , world(nullptr)
    
{
    connection.reset(TraCIConnection::connect(this));
    commandIfc.reset(new TraCICommandInterface(this, *connection, ignoreGuiCommands));
}

TraCIScenarioManager::~TraCIScenarioManager()
{
   std::cout << "TraCIScenarioManager destructor called" << std::endl;
    
    if (connectAndStartTrigger) {
        std::cout << "Deleting executeOneTimestepTrigger" << std::endl;
        cancelAndDelete(connectAndStartTrigger);
        connectAndStartTrigger = nullptr;
    }
    if (executeOneTimestepTrigger) {
         std::cout << "Deleting afterExecuteOneTimeStepTrigger" << std::endl;
        cancelAndDelete(executeOneTimestepTrigger);
        executeOneTimestepTrigger = nullptr;
    }
    if (afterExecuteOneTimeStepTrigger) {
        std::cout << "Deleting afterExecuteOneTimeStepTrigger" << std::endl;
        cancelAndDelete(afterExecuteOneTimeStepTrigger);
        afterExecuteOneTimeStepTrigger = nullptr;
    }
    if (triggerNetworkBoundaryAndPolygon) {
        std::cout << "Deleting triggerNetworkBoundaryAndPolygon" << std::endl;

        cancelAndDelete(triggerNetworkBoundaryAndPolygon);
        triggerNetworkBoundaryAndPolygon = nullptr;
    }

    // std::cout << "Resetting connection and commandIfc" << std::endl;
    // commandIfc.reset();  // This might be causing the issue
    // connection.reset();  // This might be causing the issue
    
    // std::cout << "TraCIScenarioManager destructor finished" << std::endl;
}

namespace {

std::vector<std::string> getMapping(std::string el)
{

    // search for string protection characters '
    char protection = '\'';
    size_t first = el.find(protection);
    size_t second;
    size_t eq;
    std::string type, value;
    std::vector<std::string> mapping;

    if (first == std::string::npos) {
        // there's no string protection, simply split by '='
        cStringTokenizer stk(el.c_str(), "=");
        mapping = stk.asVector();
    }
    else {
        // if there's string protection, we need to find a matching delimiter
        second = el.find(protection, first + 1);
        // ensure that a matching delimiter exists, and that it is at the end
        if (second == std::string::npos || second != el.size() - 1) throw cRuntimeError("invalid syntax for mapping \"%s\"", el.c_str());

        // take the value of the mapping as the text within the quotes
        value = el.substr(first + 1, second - first - 1);

        if (first == 0) {
            // if the string starts with a quote, there's only the value
            mapping.push_back(value);
        }
        else {
            // search for the equal sign
            eq = el.find('=');
            // this must be the character before the quote
            if (eq == std::string::npos || eq != first - 1) {
                throw cRuntimeError("invalid syntax for mapping \"%s\"", el.c_str());
            }
            else {
                type = el.substr(0, eq);
            }
            mapping.push_back(type);
            mapping.push_back(value);
        }
    }
    return mapping;
}

} // namespace

TraCIScenarioManager::TypeMapping TraCIScenarioManager::parseMappings(std::string parameter, std::string parameterName, bool allowEmpty)
{

    /**
     * possible syntaxes
     *
     * "a"          : assign module type "a" to all nodes (for backward compatibility)
     * "a=b"        : assign module type "b" to vehicle type "a". the presence of any other vehicle type in the simulation will cause the simulation to stop
     * "a=b c=d"    : assign module type "b" to vehicle type "a" and "d" to "c". the presence of any other vehicle type in the simulation will cause the simulation to stop
     * "a=b c=d *=e": everything which is not of vehicle type "a" or "b", assign module type "e"
     * "a=b c=0"    : for vehicle type "c" no module should be instantiated
     * "a=b c=d *=0": everything which is not of vehicle type a or c should not be instantiated
     *
     * For display strings key-value pairs needs to be protected with single quotes, as they use an = sign as the type mappings. For example
     * *.manager.moduleDisplayString = "'i=block/process'"
     * *.manager.moduleDisplayString = "a='i=block/process' b='i=misc/sun'"
     *
     * moduleDisplayString can also be left empty:
     * *.manager.moduleDisplayString = ""
     */

    unsigned int i;
    TypeMapping map;

    // tokenizer to split into mappings ("a=b c=d", -> ["a=b", "c=d"])
    cStringTokenizer typesTz(parameter.c_str(), " ");
    // get all mappings
    std::vector<std::string> typeMappings = typesTz.asVector();
    // and check that there exists at least one
    if (typeMappings.size() == 0) {
        if (!allowEmpty)
            throw cRuntimeError("parameter \"%s\" is empty", parameterName.c_str());
        else
            return map;
    }

    // loop through all mappings
    for (i = 0; i < typeMappings.size(); i++) {

        // tokenizer to find the mapping from vehicle type to module type
        std::string typeMapping = typeMappings[i];

        std::vector<std::string> mapping = getMapping(typeMapping);

        if (mapping.size() == 1) {
            // we are where there is no actual assignment
            // "a": this is good
            // "a b=c": this is not
            if (typeMappings.size() != 1)
                // stop simulation with an error
                throw cRuntimeError("parameter \"%s\" includes multiple mappings, but \"%s\" is not mapped to any vehicle type", parameterName.c_str(), mapping[0].c_str());
            else
                // all vehicle types should be instantiated with this module type
                map["*"] = mapping[0];
        }
        else {

            // check that mapping is valid (a=b and not like a=b=c)
            if (mapping.size() != 2) throw cRuntimeError("invalid syntax for mapping \"%s\" for parameter \"%s\"", typeMapping.c_str(), parameterName.c_str());
            // check that the mapping does not already exist
            if (map.find(mapping[0]) != map.end()) throw cRuntimeError("duplicated mapping for vehicle type \"%s\" for parameter \"%s\"", mapping[0].c_str(), parameterName.c_str());

            // finally save the mapping
            map[mapping[0]] = mapping[1];
        }
    }

    return map;
}

void TraCIScenarioManager::parseModuleTypes()
{

    TypeMapping::iterator i;
    std::vector<std::string> typeKeys, nameKeys, displayStringKeys;

    std::string moduleTypes = par("moduleType").stdstringValue();
    std::string moduleNames = par("moduleName").stdstringValue();
    std::string moduleDisplayStrings = par("moduleDisplayString").stdstringValue();

    moduleType = parseMappings(moduleTypes, "moduleType", false);
    moduleName = parseMappings(moduleNames, "moduleName", false);
    moduleDisplayString = parseMappings(moduleDisplayStrings, "moduleDisplayString", true);

    // perform consistency check. for each vehicle type in moduleType there must be a vehicle type
    // in moduleName (and in moduleDisplayString if moduleDisplayString is not empty)

    // get all the keys
    for (i = moduleType.begin(); i != moduleType.end(); i++) typeKeys.push_back(i->first);
    for (i = moduleName.begin(); i != moduleName.end(); i++) nameKeys.push_back(i->first);
    for (i = moduleDisplayString.begin(); i != moduleDisplayString.end(); i++) displayStringKeys.push_back(i->first);

    // sort them (needed for intersection)
    std::sort(typeKeys.begin(), typeKeys.end());
    std::sort(nameKeys.begin(), nameKeys.end());
    std::sort(displayStringKeys.begin(), displayStringKeys.end());

    std::vector<std::string> intersection;

    // perform set intersection
    std::set_intersection(typeKeys.begin(), typeKeys.end(), nameKeys.begin(), nameKeys.end(), std::back_inserter(intersection));
    if (intersection.size() != typeKeys.size() || intersection.size() != nameKeys.size()) throw cRuntimeError("keys of mappings of moduleType and moduleName are not the same");

    if (displayStringKeys.size() == 0) return;

    intersection.clear();
    std::set_intersection(typeKeys.begin(), typeKeys.end(), displayStringKeys.begin(), displayStringKeys.end(), std::back_inserter(intersection));
    if (intersection.size() != displayStringKeys.size()) throw cRuntimeError("keys of mappings of moduleType and moduleDisplayString are not the same");
}

void TraCIScenarioManager::generateInitialScenarioAttributeRequest(){

    auto* commandInterface = getCommandInterface();
    if (commandInterface == nullptr) {
        throw cRuntimeError("TraCIScenarioManager::generateInitialScenarioAttributeRequest: commandInterface is null");
    }
    std::string requestId;
    
    commandInterface->requestGetNetworkBoundaries(generateRequestId());
    //only requesting for network boundaries here for running efficiency
    // commandInterface->requestGetAllLaneShape(generateRequestId());

    // requestId = generateRequestId();
    // commandInterface->requestGetAllPolygonShapeAndType(requestId);
    // pendingRequests[requestId] = [this](veins_server::TraCIResponse* response) {

    //     this->polygons = response->getPolygonData();
    //     // init_traci();
    // };

}


void TraCIScenarioManager::initialize(int stage)
{
    cSimpleModule::initialize(stage);
    if (stage != 1) {
        return;
    }
    auto onAsyncResponse = [this](veins::SignalPayload<cObject*> payload){
        veins_server::TraCIResponse* response = dynamic_cast<veins_server::TraCIResponse*>(payload.p);
        if (response){
            handleAsyncQueryResponse(response);
        }
        else{
            throw cRuntimeError("TraCIScenarioManager::initialize: received invalid TraCIResponse");
            exit(1);
        }
        
    };
    signalManager.subscribeCallback(this, TraCIScenarioManager::traciResponseSignal, onAsyncResponse);
    
    // connection.reset(TraCIConnection::connect(this));
    // commandIfc.reset(new TraCICommandInterface(this, *connection, ignoreGuiCommands));
    generateInitialScenarioAttributeRequest();
    triggerNetworkBoundaryAndPolygon = new cMessage("triggerNetworkBoundaryAndPolygon");
    triggerNetworkBoundaryAndPolygon->setSchedulingPriority(-1);
    scheduleAt(SimTime::ZERO, triggerNetworkBoundaryAndPolygon);

    trafficLightModuleType = par("trafficLightModuleType").stdstringValue();
    trafficLightModuleName = par("trafficLightModuleName").stdstringValue();
    trafficLightModuleDisplayString = par("trafficLightModuleDisplayString").stdstringValue();
    trafficLightModuleIds.clear();
    std::istringstream filterstream(par("trafficLightFilter").stdstringValue());
    std::copy(std::istream_iterator<std::string>(filterstream), std::istream_iterator<std::string>(), std::back_inserter(trafficLightModuleIds));

    connectAt = par("connectAt");
    firstStepAt = par("firstStepAt");
    updateInterval = par("updateInterval");
    if (firstStepAt == -1) firstStepAt = connectAt + updateInterval;
    parseModuleTypes();
    penetrationRate = par("penetrationRate").doubleValue();
    ignoreGuiCommands = par("ignoreGuiCommands");
    order = par("order");
    ignoreUnknownSubscriptionResults = par("ignoreUnknownSubscriptionResults");
    // host = par("host").stdstringValue();
    // port = getPortNumber();
    // if (port == -1) {
    //     throw cRuntimeError("TraCI Port autoconfiguration failed, set 'port' != -1 in omnetpp.ini or provide VEINS_TRACI_PORT environment variable.");
    // }
    autoShutdown = par("autoShutdown");

    annotations = AnnotationManagerAccess().getIfExists();

    roi.clear();
    roi.addRoads(par("roiRoads"));
    roi.addRectangles(par("roiRects"));

    areaSum = 0;
    nextNodeVectorIndex = 0;
    hosts.clear();
    subscribedVehicles.clear();
    trafficLights.clear();
    activeVehicleCount = 0;
    parkingVehicleCount = 0;
    drivingVehicleCount = 0;
    autoShutdownTriggered = false;

    world = FindModule<BaseWorldUtility*>::findGlobalModule();

    vehicleObstacleControl = FindModule<VehicleObstacleControl*>::findGlobalModule();

    ASSERT(firstStepAt > connectAt);
    connectAndStartTrigger = new cMessage("connect");
    scheduleAt(connectAt, connectAndStartTrigger);
    executeOneTimestepTrigger = new cMessage("step");
    scheduleAt(firstStepAt, executeOneTimestepTrigger);
    // std::cout << "From TraCIScenarioManager initialized connect and step event is scheduled" << std::endl;

    

    EV_DEBUG << "initialized TraCIScenarioManager" << endl;
    std::cout<< "initialized TraCIScenarioManager" << stage << std::endl;
}

void TraCIScenarioManager::init_traci()
{
    auto* commandInterface = getCommandInterface();
    {
        // auto apiVersion = commandInterface->getVersion();
        // EV_DEBUG << "TraCI server \"" << apiVersion.second << "\" reports API version " << apiVersion.first << endl;
        // commandInterface->setApiVersion(apiVersion.first);
        // if (order != -1) {
        //     commandInterface->setOrder(order);
        // }
        
    }

 

    {
        // query and set road network boundaries
        auto networkBoundaries = commandInterface->initNetworkBoundaries(topLeftNetBoundary.x, topLeftNetBoundary.y, bottomRightNetBoundary.x, bottomRightNetBoundary.y ,par("margin"));
        if (world != nullptr && ((connection->traci2omnet(networkBoundaries.second).x > world->getPgs()->x) || (connection->traci2omnet(networkBoundaries.first).y > world->getPgs()->y))) {
            EV_WARN << "WARNING: Playground size (" << world->getPgs()->x << ", " << world->getPgs()->y << ") might be too small for vehicle at network bounds (" << connection->traci2omnet(networkBoundaries.second).x << ", " << connection->traci2omnet(networkBoundaries.first).y << ")" << endl;
        }
    }


    std::vector<ObstacleControl*> obstaclesModules = FindModule<ObstacleControl*>::findSubModules(getSimulation()->getSystemModule());

    for (ObstacleControl* obstacles : obstaclesModules) {
        if (obstacles) {
            {
                for (auto& polygon : polygons){
                    if(!obstacles->isTypeSupported(polygon.typeId)) continue;
                    std::list<Coord> coords;
                    for(auto& traciCoord : polygon.coords){
                        coords.push_back(connection->traci2omnet(TraCICoord(traciCoord.x, traciCoord.y)));
                    }
                    std::vector<Coord> shape;
                    std::copy(coords.begin(), coords.end(), std::back_inserter(shape));
                    for (auto p : shape) {
                        if ((p.x < 0) || (p.y < 0) || (p.x > world->getPgs()->x) || (p.y > world->getPgs()->y)) {
                            EV_WARN << "WARNING: Playground (" << world->getPgs()->x << ", " << world->getPgs()->y << ") will not fit radio obstacle at (" << p.x << ", " << p.y << ")" << endl;
                        }
                    }
                    obstacles->addFromTypeAndShape(polygon.id, polygon.typeId, shape);
                
                }
                
            }
        }
    }

    traciInitialized = true;
    emit(traciInitializedSignal, true);

    // draw and calculate area of rois
    for (std::list<std::pair<TraCICoord, TraCICoord>>::const_iterator r = roi.getRectangles().begin(), end = roi.getRectangles().end(); r != end; ++r) {
        TraCICoord first = r->first;
        TraCICoord second = r->second;

        std::list<Coord> pol;

        Coord a = connection->traci2omnet(first);
        Coord b = connection->traci2omnet(TraCICoord(first.x, second.y));
        Coord c = connection->traci2omnet(second);
        Coord d = connection->traci2omnet(TraCICoord(second.x, first.y));

        pol.push_back(a);
        pol.push_back(b);
        pol.push_back(c);
        pol.push_back(d);

        // draw polygon for region of interest
        if (annotations) {
            annotations->drawPolygon(pol, "black");
        }

        // calculate region area
        double ab = a.distance(b);
        double ad = a.distance(d);
        double area = ab * ad;
        areaSum += area;
    }
}

void TraCIScenarioManager::preNetworkFinish()
{
    while (hosts.begin() != hosts.end()) {
        deleteManagedModule(hosts.begin()->first);
    }
}

void TraCIScenarioManager::finish()
{
    recordScalar("roiArea", areaSum);
}

void TraCIScenarioManager::handleMessage(cMessage* msg)
{
    if (msg->isSelfMessage()) {
        handleSelfMsg(msg);
        return;
    }
    throw cRuntimeError("TraCIScenarioManager doesn't handle messages from other modules");
}

void TraCIScenarioManager::handleSelfMsg(cMessage* msg)
{
    if(msg == triggerNetworkBoundaryAndPolygon){
        std::cout << "From TraCIScenarioManager handleSelfMsg triggerNetworkBoundaryAndPolygon" << std::endl;
        init_traci();
        return;
    }
    if (msg == connectAndStartTrigger) {
        // return;
        // connection.reset(TraCIConnection::connect(this));
        // commandIfc.reset(new TraCICommandInterface(this, *connection, ignoreGuiCommands));
        // generateInitialScenarioAttributeRequest();
        // init_traci();
        return;
    }
    if (msg == executeOneTimestepTrigger) {
        executeOneTimestep();
        return;
    }
 
    throw cRuntimeError("TraCIScenarioManager received unknown self-message");
}

void TraCIScenarioManager::preInitializeModule(cModule* mod, const std::string& nodeId, const Coord& position, const std::string& road_id, double speed, Heading heading, VehicleSignalSet signals)
{
    // pre-initialize TraCIMobility
    auto mobilityModules = getSubmodulesOfType<TraCIMobility>(mod);
    for (auto mm : mobilityModules) {
        mm->preInitialize(nodeId, position, road_id, speed, heading);
    }
}

void TraCIScenarioManager::updateModulePosition(cModule* mod, const Coord& p, const std::string& edge, double speed, Heading heading, VehicleSignalSet signals)
{
    // update position in TraCIMobility
    auto mobilityModules = getSubmodulesOfType<TraCIMobility>(mod);
    for (auto mm : mobilityModules) {
        mm->nextPosition(p, edge, speed, heading, signals);
    }
}

// name: host;Car;i=vehicle.gif
void TraCIScenarioManager::addModule(std::string nodeId, std::string type, std::string name, std::string displayString, const Coord& position, std::string road_id, double speed, Heading heading, VehicleSignalSet signals, double length, double height, double width)
{

    if (hosts.find(nodeId) != hosts.end()) throw cRuntimeError("tried adding duplicate module");

    double option1 = hosts.size() / (hosts.size() + unEquippedHosts.size() + 1.0);
    double option2 = (hosts.size() + 1) / (hosts.size() + unEquippedHosts.size() + 1.0);

    if (fabs(option1 - penetrationRate) < fabs(option2 - penetrationRate)) {
        unEquippedHosts.insert(nodeId);
        return;
    }

    int32_t nodeVectorIndex = nextNodeVectorIndex++;

    cModule* parentmod = getParentModule();
    if (!parentmod) throw cRuntimeError("Parent Module not found");

    cModuleType* nodeType = cModuleType::get(type.c_str());
    if (!nodeType) throw cRuntimeError("Module Type \"%s\" not found", type.c_str());

#if OMNETPP_BUILDNUM >= 1525
    parentmod->setSubmoduleVectorSize(name.c_str(), nodeVectorIndex + 1);
    cModule* mod = nodeType->create(name.c_str(), parentmod, nodeVectorIndex);
#else
    // TODO: this trashes the vectsize member of the cModule, although nobody seems to use it
    cModule* mod = nodeType->create(name.c_str(), parentmod, nodeVectorIndex, nodeVectorIndex);
#endif
    mod->finalizeParameters();
    if (displayString.length() > 0) {
        mod->getDisplayString().parse(displayString.c_str());
    }
    mod->buildInside();
    mod->scheduleStart(simTime() + updateInterval);

    preInitializeModule(mod, nodeId, position, road_id, speed, heading, signals);

    emit(traciModulePreInitSignal, mod);

    mod->callInitialize();
    hosts[nodeId] = mod;

    // post-initialize TraCIMobility
    auto mobilityModules = getSubmodulesOfType<TraCIMobility>(mod);
    for (auto mm : mobilityModules) {
        mm->changePosition();
    }

    if (vehicleObstacleControl) {
        std::vector<AntennaPosition> initialAntennaPositions;
        for (auto& caModule : getSubmodulesOfType<ChannelAccess>(mod, true)) {
            initialAntennaPositions.push_back(caModule->getAntennaPosition());
        }
        ASSERT(mobilityModules.size() == 1);
        auto mm = mobilityModules[0];
        double offset = mm->getHostPositionOffset();
        const MobileHostObstacle* vo = vehicleObstacleControl->add(MobileHostObstacle(initialAntennaPositions, mm, length, offset, width, height));
        vehicleObstacles[mm] = vo;
    }

    emit(traciModuleAddedSignal, mod);
}

cModule* TraCIScenarioManager::getManagedModule(std::string nodeId)
{
    if (hosts.find(nodeId) == hosts.end()) return nullptr;
    return hosts[nodeId];
}

bool TraCIScenarioManager::isModuleUnequipped(std::string nodeId)
{
    if (unEquippedHosts.find(nodeId) == unEquippedHosts.end()) return false;
    return true;
}

void TraCIScenarioManager::deleteManagedModule(std::string nodeId)
{
    cModule* mod = getManagedModule(nodeId);
    if (!mod) throw cRuntimeError("no vehicle with Id \"%s\" found", nodeId.c_str());

    emit(traciModuleRemovedSignal, mod);

    auto cas = getSubmodulesOfType<ChannelAccess>(mod, true);
    for (auto ca : cas) {
        cModule* nic = ca->getParentModule();
        auto connectionManager = ChannelAccess::getConnectionManager(nic);
        connectionManager->unregisterNic(nic);
    }
    if (vehicleObstacleControl) {
        for (cModule::SubmoduleIterator iter(mod); !iter.end(); iter++) {
            cModule* submod = *iter;
            TraCIMobility* mm = dynamic_cast<TraCIMobility*>(submod);
            if (!mm) continue;
            auto vo = vehicleObstacles.find(mm);
            ASSERT(vo != vehicleObstacles.end());
            vehicleObstacleControl->erase(vo->second);
        }
    }

    hosts.erase(nodeId);
    mod->callFinish();
    mod->deleteModule();
}

void TraCIScenarioManager::executeOneTimestep()
{

    EV_DEBUG << "Triggering TraCI server simulation advance to t=" << simTime() << endl;

    simtime_t targetTime = simTime();

    emit(traciTimestepBeginSignal, targetTime);

    if (isConnected()) {
        // TraCIBuffer buf = connection->query(CMD_SIMSTEP2, TraCIBuffer() << targetTime);

        // uint32_t count;
        // buf >> count;
        // EV_DEBUG << "Getting " << count << " subscription results" << endl;
        // for (uint32_t i = 0; i < count; ++i) {
        //     processSubcriptionResult(buf);
        // }
        updateOtherHostPosition();
        updateHostPosition();
        
    }

    emit(traciTimestepEndSignal, targetTime);

    if (!autoShutdownTriggered) scheduleAt(simTime() + updateInterval, executeOneTimestepTrigger);
}


int TraCIScenarioManager::getPortNumber() const
{
    int port = par("port");
    if (port != -1) {
        return port;
    }

    // search for externally configured traci port
    const char* env_port = std::getenv("VEINS_TRACI_PORT");
    if (env_port != nullptr) {
        port = std::atoi(env_port);
    }

    return port;
}

void TraCIScenarioManager::lifecycleEvent(SimulationLifecycleEventType eventType, cObject* details)
{
    if (eventType == LF_PRE_NETWORK_FINISH) {
        preNetworkFinish();
    }
}

void TraCIScenarioManager::listenerRemoved()
{
    delete this;
}


void TraCIScenarioManager::updateHost(const std::vector<VehicleData> hostList){
    // std::vector<VehicleData> currentHostList = hostList;
    currentHostList.clear();
    currentHostList = hostList;

}
void TraCIScenarioManager::updateOtherHost(const std::vector<VehicleData> hostList){
    // std::vector<VehicleData> currentHostList = hostList;
    currentOtherHostList.clear();
    currentOtherHostList = hostList;

}

void TraCIScenarioManager::updateOtherHostPosition(){
    for (VehicleData aHost : currentOtherHostList){
        cModule* mod = getManagedModule(aHost.objectId);
        if (!mod){
            auto speed = 0;
            auto length = 2;  //default values not passed from airmobisim simulator
            auto height = 2;
            auto width = 2;
            std::string id = aHost.objectId;
            Coord p = Coord(aHost.px, aHost.py, aHost.pz);
            double angle = aHost.angle;
            Heading heading = Heading(angle);
            //copied from the car part
            std::string vType = "vtype0";  //FIXME: hardcoded for now
            std::string mType, mName, mDisplayString;
            TypeMapping::iterator iType, iName, iDisplayString;
    
            TypeMapping::iterator i;
            iType = moduleType.find(vType);
            if (iType == moduleType.end()) {
                iType = moduleType.find("*");
                if (iType == moduleType.end()) throw cRuntimeError("cannot find a module type for vehicle type \"%s\"", vType.c_str());
            }
            mType = iType->second;
            // search for module name
            iName = moduleName.find(vType);
            if (iName == moduleName.end()) {
                iName = moduleName.find(std::string("*"));
                if (iName == moduleName.end()) throw cRuntimeError("cannot find a module name for vehicle type \"%s\"", vType.c_str());
            }
            mName = iName->second;
            if (moduleDisplayString.size() != 0) {
                iDisplayString = moduleDisplayString.find(vType);
                if (iDisplayString == moduleDisplayString.end()) {
                    iDisplayString = moduleDisplayString.find("*");
                    if (iDisplayString == moduleDisplayString.end()) throw cRuntimeError("cannot find a module display string for vehicle type \"%s\"", vType.c_str());
                }
                mDisplayString = iDisplayString->second;
            }
            else {
                mDisplayString = "";
            }
            if (mType != "0") {
                std::string edge = "NA";
                VehicleSignalSet  signals(0);
                addModule(aHost.objectId, mType, mName, mDisplayString, p, aHost.edge, speed, heading, signals, length, height, width);
                EV_DEBUG << "Added other vehicle #" << aHost.objectId << endl;
            }


        }
        else {
            // module existed - update position
            Coord p = Coord(aHost.px, aHost.py, aHost.pz);
            double angle = aHost.angle;
            Heading heading = Heading(angle);
            VehicleSignalSet signals(0);
            updateModulePosition(mod, p, aHost.edge, 0, heading, signals);
            emit(traciModuleUpdatedSignal, mod);
        }
    }
    currentOtherHostList.clear();
}
void TraCIScenarioManager::updateHostPosition(){
    // if(currentHostList.size() == 0){
    //     throw cRuntimeError("No host data received");
    // }
    // std::cout<<"updatehost is called with size = "<< currentHostList.size()<<std::endl;
    //Delete host module that are not in the simulation anymore
    for(auto it = subscribedVehicles.begin(); it != subscribedVehicles.end(); ){
        const auto& sHost = *it;
        // if the subscribed vehicle is not in the current host list, delete it
        auto current_it = std::find_if(currentHostList.begin(), currentHostList.end(), [&sHost](const VehicleData& v) { return v.objectId == sHost; });
        if (current_it == currentHostList.end()) {
            deleteManagedModule(sHost);
            EV_DEBUG << "Vehicle #" << sHost << " left region of interest" << endl;
            it = subscribedVehicles.erase(it);
            continue;
        }
        ++it;
    }
    for(VehicleData aHost: currentHostList){
        Coord p = connection->traci2omnet(TraCICoord(aHost.px, aHost.py));
        if ((p.x < 0) || (p.y < 0)) throw cRuntimeError("received bad node position (%.2f, %.2f), translated to (%.2f, %.2f)", aHost.px, aHost.py, p.x, p.y);

        Heading heading = connection->traci2omnetHeading(aHost.angle);

        cModule* mod = getManagedModule(aHost.objectId);

        std::string objectId = aHost.objectId;
        // if(subscribedVehicles.find(objectId)!= subscribedVehicles.end() && currentHostList.find)
        // is it in the ROI?
        bool inRoi = !roi.hasConstraints() ? true : (roi.onAnyRectangle(TraCICoord(aHost.px, aHost.py)) || roi.partOfRoads(aHost.edge));
        if (!inRoi) {
            if (mod) {
                deleteManagedModule(objectId);
                EV_DEBUG << "Vehicle #" << objectId << " left region of interest" << endl;
            }
            else if (unEquippedHosts.find(objectId) != unEquippedHosts.end()) {
                unEquippedHosts.erase(objectId);
                EV_DEBUG << "Vehicle (unequipped) # " << objectId << " left region of interest" << endl;
            }
            return;
        }

        if (isModuleUnequipped(objectId)) {
            return;
        }


        if (!mod) {
            subscribedVehicles.insert(aHost.objectId);
            // no such module - need to create
            // std::string vType = commandIfc->vehicle(aHost.objectId).getTypeId();
            std::string vType = "vtype0";  //FIXME: hardcoded for now
            std::string mType, mName, mDisplayString;
            TypeMapping::iterator iType, iName, iDisplayString;
    
            TypeMapping::iterator i;
            iType = moduleType.find(vType);
            if (iType == moduleType.end()) {
                iType = moduleType.find("*");
                if (iType == moduleType.end()) throw cRuntimeError("cannot find a module type for vehicle type \"%s\"", vType.c_str());
            }
            mType = iType->second;
            // search for module name
            iName = moduleName.find(vType);
            if (iName == moduleName.end()) {
                iName = moduleName.find(std::string("*"));
                if (iName == moduleName.end()) throw cRuntimeError("cannot find a module name for vehicle type \"%s\"", vType.c_str());
            }
            mName = iName->second;
            if (moduleDisplayString.size() != 0) {
                iDisplayString = moduleDisplayString.find(vType);
                if (iDisplayString == moduleDisplayString.end()) {
                    iDisplayString = moduleDisplayString.find("*");
                    if (iDisplayString == moduleDisplayString.end()) throw cRuntimeError("cannot find a module display string for vehicle type \"%s\"", vType.c_str());
                }
                mDisplayString = iDisplayString->second;
            }
            else {
                mDisplayString = "";
            }
    
            if (mType != "0") {
                addModule(aHost.objectId, mType, mName, mDisplayString, p, aHost.edge, aHost.speed, heading, VehicleSignalSet(aHost.signal), aHost.length, aHost.height, aHost.width);
                EV_DEBUG << "Added vehicle #" << aHost.objectId << endl;
            }
        }
        else {

            // module existed - update position
            EV_DEBUG << "module " << aHost.objectId << " moving to " << p.x << "," << p.y << endl;
            updateModulePosition(mod, p, aHost.edge, aHost.speed, heading, VehicleSignalSet(aHost.signal));
            emit(traciModuleUpdatedSignal, mod);
        }

    }

    currentHostList.clear();
}

void TraCIScenarioManager::handleNetworkBoundaryResponse(veins_server::Coord2D& topLeftNetBoundary, veins_server::Coord2D& bottomRightNetBoundary){
    
    this->topLeftNetBoundary = topLeftNetBoundary;
    this->bottomRightNetBoundary = bottomRightNetBoundary;
    
}

void TraCIScenarioManager::handlePolygonResponse(std::vector<veins_server::PolygonData>& polygons){
    std::cout<< "Polygon info reached  mw"<< std::endl;
    this->polygons = polygons;
    init_traci();

}

void TraCIScenarioManager::updateNetBoundaryAndPolygon(veins_server::Coord2D& topLeftNetBoundary, veins_server::Coord2D& bottomRightNetBoundary, std::vector<veins_server::PolygonData>& polygons){
    this->topLeftNetBoundary = topLeftNetBoundary;
    this->bottomRightNetBoundary = bottomRightNetBoundary;
    this->polygons = polygons; 
    std::cout<<"updateNetBoundaryAndPolygon is called from traci"<<"test poly " << polygons[0].id << " shape" << polygons[0].coords[0].x <<" "<< polygons[0].coords[0].y<<std::endl;
}

// /** Handles the response of the requests made earlier to other simulators */
// void TraCIScenarioManager::handleQueryResponse(std::vector<veins_server::TraCIRequest>& responseList){
//     std::cout<< "TraCIScenarioManager::handleQueryResponse is called with size " << std::endl;
//     // throw cRuntimeError("handleQueryResponse is not implemented yet");
// }

// cModule* TraCIScenarioManager::getManagedTrafficLight(std::string nodeId)
// {
//     if (trafficLights.find(nodeId) == trafficLights.end()) return nullptr;
//     return trafficLights[nodeId];
// }

std::string TraCIScenarioManager::generateRequestId(){
    uint64_t id = ++globalRequestCounter;
    return "TraCIScenarioManager_" + std::to_string(id);
}


void TraCIScenarioManager::handleAsyncQueryResponse(veins_server::TraCIResponse* response){
    std::string requestId = response->getRequestId();
    //extra check remote it #FIXME:
    if (requestId.length() == 0){
        
        throw cRuntimeError("TraCIScenarioManager::handleAsyncQueryResponse: received empty requestId");
    }
    ASSERT(!requestId.empty());
    // Find the corresponding callback
    auto it = pendingRequests.find(requestId);
    if (it != pendingRequests.end()) {
        // Execute the callback with the unified response
        it->second(response);
        pendingRequests.erase(it);
    }

}