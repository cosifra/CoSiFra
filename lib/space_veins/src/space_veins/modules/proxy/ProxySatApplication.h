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

#include "inet/common/INETDefs.h"
#include "inet/applications/base/ApplicationBase.h"
#include "inet/transportlayer/contract/udp/UdpSocket.h"
#include "inet/networklayer/common/L3Address.h"
#include "GlobalMessageTracker.h"
namespace space_veins::proxy {

/**
 * UDP-based proxy satellite application (inspired by  int - UdpSink).
 * Receives TrackedProxyMessage packets from ProxyCarApplication.
 */
class ProxySatApplication : public inet::ApplicationBase, public inet::UdpSocket::ICallback {
  protected:
    enum SelfMsgKinds { START = 1, STOP };

    // parameters
    int localPort = -1;
    inet::L3Address multicastGroup;
    omnetpp::simtime_t startTime;
    omnetpp::simtime_t stopTime;
    omnetpp::cMessage *selfMsg = nullptr;

    // state
    inet::UdpSocket socket;

    // statistics
    int numReceived = 0;
    omnetpp::cOutVector receivedSeqVector;
    omnetpp::cOutVector endToEndDelayVector;

  protected:
    // initialization stages
    virtual int numInitStages() const override { return inet::NUM_INIT_STAGES; }
    virtual void initialize(int stage) override;
    virtual void handleMessageWhenUp(omnetpp::cMessage *msg) override;
    virtual void finish() override;
    virtual void refreshDisplay() const override;

    // socket setup
    virtual void setSocketOptions();
    virtual void processPacket(inet::Packet *pk);
    virtual void processStart();
    virtual void processStop();

    // lifecycle operations
    virtual void handleStartOperation(inet::LifecycleOperation *operation) override;
    virtual void handleStopOperation(inet::LifecycleOperation *operation) override;
    virtual void handleCrashOperation(inet::LifecycleOperation *operation) override;

    // UdpSocket::ICallback interface
    virtual void socketDataArrived(inet::UdpSocket *socket, inet::Packet *packet) override;
    virtual void socketErrorArrived(inet::UdpSocket *socket, inet::Indication *indication) override;
    virtual void socketClosed(inet::UdpSocket *socket) override;
    void sendMessageReceivedAck(std::uint64_t sequenceNumber);

  public:
    ProxySatApplication() {}
    virtual ~ProxySatApplication();
};

} // namespace space_veins::proxy
