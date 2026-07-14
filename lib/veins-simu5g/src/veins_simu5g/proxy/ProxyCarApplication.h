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
// #include "TrackedPacket.h"
#include <veins_inet/veins_inet.h>
#include <veins_inet/VeinsInetApplicationBase.h>
#include "veins_inet/VeinsInetMobility.h"



namespace veins_simu5g::proxy {


class ProxyCarApplication : public veins::VeinsInetApplicationBase {
  private:
  simtime_t lastForcedUpdate = SIMTIME_ZERO;
  protected:
    inet::UdpSocket opSocket;              // operator socket (add this)
    bool startApplication() override;
    void socketDataArrived(inet::UdpSocket* socket, inet::Packet*) override;
    void handleMessageWhenUp(cMessage* msg) override; 
    // void sendUpdate();
    void sendBeacon();                      // helper for D2D
    virtual void finish() override;
    

    //for tracking packet life cycle
    // std::unique_ptr<TrackedPacket> createTrackedPacket(const std::string& name);

    int demoCounter = 0; // just for demo purposes
    int myCounter = 99990; // just for demo purposes
    omnetpp::cOutVector demoVector;
    omnetpp::cOutVector myVector;
    // std::uint64_t sequenceNumber = 0;
    veins::VeinsInetMobility* mobility;

  public:
    void sendUpdate(std::uint64_t sequenceNum, std::uint32_t payloadBytes);
    void forceSendUpdate(std::uint64_t sequenceNum, std::uint32_t payloadBytes);   // callable from scheduler
    std::string getVehicleObjectId() const; //return vehicle's ID like flow0.0, flow0.1..

};
} // namespace veins_simu5g::proxy