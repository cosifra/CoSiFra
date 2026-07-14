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

#include <string>
#include <variant>
#include <vector>
#include "veins/modules/mobility/traci/TraCIColor.h"

namespace veins_server {
struct Coord2D {
    double x;
    double y;

    Coord2D(double x = 0, double y = 0) : x(x), y(y) {}
};
struct Polygon{
    std::string polyId;
    std::string polyType; 
    veins::TraCIColor color;
    bool filled;
    int32_t layer;
    std::list<veins_server::Coord2D> points;
    Polygon() : polyId(), polyType(), color(0,0,0,0), filled(false), layer(0), points() {}
    Polygon(std::string polyId, std::string polyType, const veins::TraCIColor& color, bool filled, int32_t layer, const std::list<veins_server::Coord2D> points)
        : polyId(polyId), polyType(polyType), color(color), filled(filled), layer(layer), points(points) {
            
        }
};
enum class Attribute{
    SPEED,
    ROUTE,
    SHAPE,
    BOUNDARIES,
};
enum class RequestType {
    GET,
    SET,
    CHANGE
};

enum class Category {
    VEHICLE,
    LANE,
    ROAD,
    POLYGON,
    MAP,
    // Add other categories as needed
};

using ValueType = std::variant<int, double, std::string, std::vector<int>, std::vector<double>, std::vector<std::string>>;

struct TraCIRequest {
    std::string requestId; // unique identifier for the request
    double timestamp; // Time when the request was created
    Attribute attribute;
    bool forAll = false; // true for all vehicles, false for a specific vehicle
    RequestType type;
    Category category;
    std::string nodeId; // Optional, for commands that target a specific object2
    ValueType value;    // The value to set (empty for get requests)
    std::string subAttributeId;  // e.g. for route change the route id 
    //  double subAttributeValue; //time for change route
    veins_server::Polygon polygon; // For polygon related requests



};

} // namespace veins_server