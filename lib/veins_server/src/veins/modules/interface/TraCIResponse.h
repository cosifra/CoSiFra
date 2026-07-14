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

// Create a new file: TraCIResponse.h
#pragma once
#include <string>
#include <vector>
#include <variant>
#include "LaneData.h"
#include "PolygonData.h"
#include "VehiclesData.h"
#include <omnetpp.h>

using namespace omnetpp;
namespace veins_server {

enum class ResponseType {
    LANE_DATA,
    POLYGON_DATA,
    NETWORK_BOUNDARY,
    VEHICLE_DATA,
    ROAD_DATA
};

class TraCIResponse : public cObject {
private:
    std::string requestId;
    ResponseType responseType;
    double timestamp;
    
    // Use variant to store different data types
    std::variant<
        std::vector<LaneData>,
        std::vector<PolygonData>,
        std::vector<VehicleData>,
        std::pair<veins_server::Coord2D, veins_server::Coord2D> // For network boundary
    > responseData;
    
public:
    // Constructor
    TraCIResponse(const std::string& reqId, ResponseType type) 
        : requestId(reqId), responseType(type), timestamp(0.0) {}
    
    // Getters
    std::string getRequestId() const { return requestId; }
    ResponseType getResponseType() const { return responseType; }
    double getTimestamp() const { return timestamp; }
    
    // Setters
    void setTimestamp(double ts) { timestamp = ts; }
    
    // Type-specific setters
    void setLaneData(const std::vector<LaneData>& lanes) {
        responseData = lanes;
    }
    
    void setPolygonData(const std::vector<PolygonData>& polygons) {
        responseData = polygons;
    }
    
    void setNetworkBoundary(const veins_server::Coord2D& topLeft, const veins_server::Coord2D& bottomRight) {
        responseData = std::make_pair(topLeft, bottomRight);
    }
    
    // Type-specific getters
    std::vector<LaneData> getLaneData() const {
        return std::get<std::vector<LaneData>>(responseData);
    }
    
    std::vector<PolygonData> getPolygonData() const {
        return std::get<std::vector<PolygonData>>(responseData);
    }
    
    std::pair<veins_server::Coord2D, veins_server::Coord2D> getNetworkBoundary() const {
        return std::get<std::pair<veins_server::Coord2D, veins_server::Coord2D>>(responseData);
    }
};

} // namespace veins_server