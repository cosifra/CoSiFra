#!/usr/bin/env bash


echo ">>> killing all processes inside contianers on ports 9998, 50051, 50052, 50053, 50055, 50056"
# airobisim
# podman exec airmobisim_translator sh -c 'kill -15 $(lsof -t -i:50053)'
echo ">>> kill sumo ports"
# sumo
podman exec sumo_translator sh -c 'kill -15 $(lsof -t -i:9998)'
podman exec sumo_translator sh -c 'kill -15 $(lsof -t -i:50051)'
echo ">>> kill veins ports"
# veins or veins_simu5g
podman exec veins_translator sh -c 'kill -15 $(lsof -t -i:50052)'

echo ">>> kill space_veins ports"
# space_veins
podman exec space_veins_translator sh -c 'kill -15 $(lsof -t -i:50056)'

echo ">>> kill application ports"
# application 
lsof -ti :50055 | xargs kill 


echo ">>> all processes on the above ports have been killed"