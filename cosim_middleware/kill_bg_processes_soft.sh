#!/usr/bin/env bash
echo ">>> sumo port pid list"
lsof -ti :9998
echo ">>> sumo translator port pid list"

lsof -ti :50051

echo ">>> omnet translator port pid list"

lsof -ti :50052

echo ">>> AirMobiSim translator port pid list"

lsof -ti :50053

echo ">>> killing all processes on ports 9998, 50051, 50052, 50053, 50055, 50056"
lsof -ti :9998 | xargs kill 
lsof -ti :50051 | xargs kill 
lsof -ti :50052 | xargs kill 
lsof -ti :50053 | xargs kill 
lsof -ti :50055 | xargs kill 
lsof -ti :50056 | xargs kill 