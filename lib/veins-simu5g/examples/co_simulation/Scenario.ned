//
// Copyright (C) 2017 Christoph Sommer <sommer@ccs-labs.org>
// Copyright (C) 2026 Touhid Hossain Pritom <pritom.touhid@gmail.com>
// Copyright (C) 2026 Paul Hempel <paul.hempel@mailbox.org>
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

package examples.co_simulation;

//#if INET_VERSION < 0x0403
import inet.visualizer*.integrated.IntegratedVisualizer;
//#else
import inet.visualizer*.common.IntegratedVisualizer;
//#endif
import inet.environment.common.PhysicalEnvironment;
import inet.networklayer.configurator.ipv4.Ipv4NetworkConfigurator;
import inet.node.ethernet.Eth10G;
import inet.node.inet.Router;
import inet.node.inet.StandardHost;

import org.car2x.veins.modules.world.annotations.AnnotationManager;
import org.car2x.veins.subprojects.veins_inet.VeinsInetManager;
import org.car2x.veins.visualizer.roads.RoadsCanvasVisualizer;
import org.car2x.veins.visualizer.roads.RoadsOsgVisualizer;
import org.car2x.veins.modules.interface.GrpcInterface;

import simu5g.common.binder.Binder;
import simu5g.common.carrierAggregation.CarrierAggregation;
import simu5g.nodes.cars.NRCar;
import simu5g.nodes.NR.gNodeB;
import simu5g.nodes.Upf;
import simu5g.world.radio.LteChannelControl;

import veins_simu5g.proxy.GlobalMessageTracker;


network Scenario {
	parameters:
		double playgroundSizeX @unit(m); // x size of the area the nodes are in (in meters)
		double playgroundSizeY @unit(m); // y size of the area the nodes are in (in meters)
		double playgroundSizeZ @unit(m); // z size of the area the nodes are in (in meters)
		@display("bgb=dropUnit($playgroundSizeX),dropUnit($playgroundSizeY)");

		int intermediateRouters = default(1);

		bool useOsg = default(false);

	submodules:
		// Visualization.
		visualizer: IntegratedVisualizer {
			@display("p=50,325;is=s");
		}
		
		roadsCanvasVisualizer: RoadsCanvasVisualizer {
			@display("p=50,425;is=s");
		}
		roadsOsgVisualizer: RoadsOsgVisualizer if useOsg {
			@display("p=200,425;is=s");
		}
		annotations: AnnotationManager {
			@display("p=260,50;is=s");
		}

		// Simu5G.
		physicalEnvironment: PhysicalEnvironment {
			@display("p=200,225;is=s");
		}
		channelControl: LteChannelControl {
			@display("p=50,275;is=s");
		}
		carrierAggregation: CarrierAggregation {
			@display("p=200,275;is=s");
		}
		binder: Binder {
			@display("p=100,175;is=s");
		}
		configurator: Ipv4NetworkConfigurator {
			@display("p=50,175;is=s");
		}

		// Veins.
		trafficManager: VeinsInetManager {
			@display("p=200,325;is=s");
		}

		// Internet.
		operator: StandardHost {
			@display("p=1250,2000;i=device/pc;is=s");
		}
		routers[intermediateRouters + 1]: Router {
			@display("i=device/smallrouter;is=s");
		}
		// 5G Core.
		upf: Upf {
			@display("p=2000,2100;is=s");
		}
		gnb: gNodeB {
			@display("p=2000,2000;is=s");
		}
		grpcInterface: GrpcInterface {
            @display("p=200,50");
        }
		globalMessageTracker: GlobalMessageTracker;
		// User equipment.
		car[0]: NRCar;

	connections:
		operator.pppg++ <--> Eth10G <--> routers[0].pppg++;
		for i = 1..intermediateRouters {
			routers[i - 1].pppg++ <--> Eth10G <--> routers[i].pppg++;
		}
		routers[intermediateRouters].pppg++ <--> Eth10G <--> upf.filterGate;
		upf.pppg++ <--> Eth10G <--> gnb.ppp;
}
