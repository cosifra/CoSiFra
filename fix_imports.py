#
# Copyright (C) 2026 Touhid Hossain Pritom <pritom.touhid@gmail.com>
#
# Documentation for these modules is at https://www.cms-labs.org/research/software/cosifra/
#
# SPDX-License-Identifier: GPL-2.0-or-later
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
#
import os


def fix_imports(directory, module_base_name):
    module_name = f"{module_base_name}_pb2"  # Automatically add _pb2 suffix
    grpc_file = os.path.join(directory, f"{module_name}_grpc.py")
    if os.path.exists(grpc_file):
        with open(grpc_file, "r") as file:
            content = file.read()
        
        # Replace the import line using the provided base module name
        # This assumes the generated code uses `import helloworld_pb2 as helloworld__pb2`
        content = content.replace(f"import {module_name} as {module_base_name}__pb2", 
                                  f"from . import {module_name} as {module_base_name}__pb2")
        
        with open(grpc_file, "w") as file:
            file.write(content)
        print(f"Fixed imports in {module_name}_grpc.py")
    else:
        print(f"{module_name}_grpc.py does not exist in the specified directory.")

# Run the fix on the generated files directory
# fix_imports("./polibaSumoServer/protoc_generated", "coSim")


fix_imports("./cosim_middleware/protoc_generated", "coSim")

fix_imports("./federates/omnet/protoc_generated", "coSim")
fix_imports("./federates/omnet/protoc_generated", "veinsserver")

fix_imports("./federates/sumo/protoc_generated", "coSim")
# for airmobisim fed
fix_imports("./federates/airmobisim/protoc_generated", "coSim")
fix_imports("./federates/airmobisim/protoc_generated", "airmobisim")


#for application sim 
fix_imports("./lib/application_sim/src/rpc/pb", "coSim")
