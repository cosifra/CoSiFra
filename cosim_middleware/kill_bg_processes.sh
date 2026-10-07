#!/usr/bin/env bash
echo ">>> sumo port pid list"
lsof -ti :9999
echo ">>> sumo translator port pid list"

lsof -ti :50051

echo ">>> omnet translator port pid list"

lsof -ti :50052

echo ">>> AirMobiSim translator port pid list"

lsof -ti :50053

echo ">>> killing all processes on ports 9999, 9998, 50051, 50052, 50053, 50055 and 50056"
lsof -ti :9999 | xargs kill -9 
lsof -ti :9998 | xargs kill -9 
lsof -ti :50051 | xargs kill -9 
lsof -ti :50052 | xargs kill -9 
lsof -ti :50053 | xargs kill -9 
lsof -ti :50055 | xargs kill -9 
lsof -ti :50056 | xargs kill -9 