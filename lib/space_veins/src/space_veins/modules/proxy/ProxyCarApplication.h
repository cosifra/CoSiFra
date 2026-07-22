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

#include <vector>
#include <string>

#include "inet/common/INETDefs.h"
#include "inet/applications/base/ApplicationBase.h"
#include "inet/transportlayer/contract/udp/UdpSocket.h"
#include "inet/networklayer/common/L3Address.h"
#include "veins_inet/VeinsInetMobility.h"

namespace space_veins::proxy {

/**
 * UDP-based proxy car application (inspired by UdpBasicApp).
 * Sends status updates to operator when sendUpdate() is called.
 */
class ProxyCarApplication : public inet::ApplicationBase, public inet::UdpSocket::ICallback {
  protected:
    // parameters (similar to UdpBasicApp)
    std::vector<inet::L3Address> destAddresses;
    std::vector<std::string> destAddressStr;
    int localPort = -1;
    int destPort = -1;
    const char *packetName = nullptr;

    // state
    inet::UdpSocket socket;
    simtime_t lastForcedUpdate = SIMTIME_ZERO;
    omnetpp::cMessage *sendDelayedMsg = nullptr;
    std::uint64_t pendingSeqNum = 0;
    std::uint32_t pendingPayloadBytes = 0;

    // statistics
    int numSent = 0;
    int numReceived = 0;
    omnetpp::cOutVector receivedSeqVector;
    omnetpp::cOutVector endToEndDelayVector;

    // demo/tracking
    int demoCounter = 0;
    int myCounter = 99990;
    omnetpp::cOutVector demoVector;
    omnetpp::cOutVector myVector;

    // mobility
    veins::VeinsInetMobility* mobility = nullptr;

  protected:
    // initialization stages
    virtual int numInitStages() const override { return inet::NUM_INIT_STAGES; }
    virtual void initialize(int stage) override;
    virtual void handleMessageWhenUp(omnetpp::cMessage *msg) override;
    virtual void finish() override;
    virtual void refreshDisplay() const override;

    // socket setup
    virtual void setSocketOptions();
    virtual inet::L3Address chooseDestAddr();
    virtual void processPacket(inet::Packet *pk);

    // lifecycle operations
    virtual void handleStartOperation(inet::LifecycleOperation *operation) override;
    virtual void handleStopOperation(inet::LifecycleOperation *operation) override;
    virtual void handleCrashOperation(inet::LifecycleOperation *operation) override;

    // UdpSocket::ICallback interface
    virtual void socketDataArrived(inet::UdpSocket *socket, inet::Packet *packet) override;
    virtual void socketErrorArrived(inet::UdpSocket *socket, inet::Indication *indication) override;
    virtual void socketClosed(inet::UdpSocket *socket) override;

  public:
    ProxyCarApplication() {}
    virtual ~ProxyCarApplication();

    // public API to send messages (called externally, not via self-message)
    void sendUpdate(std::uint64_t sequenceNum, std::uint32_t payloadBytes);
    void forceSendUpdate(std::uint64_t sequenceNum, std::uint32_t payloadBytes, omnetpp::simtime_t baseTime);
    std::string getVehicleObjectId() const;
};

} // namespace space_veins::proxy
