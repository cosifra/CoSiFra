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

class TraCIRegionOfInterest:
    """Class representing a Region of Interest (ROI) for a simulation."""

    class ConstraintResult:
        NONE = 0
        SATISFY = 1
        BREAK = 2

    def __init__(self):
        """Initialize the Region of Interest with no constraints."""
        self.roiRoads = set()  # Stores road IDs that are part of the ROI
        self.roiRects = []  # Stores rectangles as (TraCICoord, TraCICoord) pairs

    def add_roads(self, roads: str):
        """Add roads to the constraints.
        
        Args:
            roads (str): Road IDs separated by spaces.
        """
        self.roiRoads.update(roads.split())

    def add_rectangles(self, rects: str):
        """Add rectangles to the constraints.
        
        Args:
            rects (str): Rectangles given as x1,y1-x2,y2 pairs separated by spaces.
        """
        for rect in rects.split():
            try:
                x1, y1, x2, y2 = map(float, rect.replace('-', ',').split(','))
                self.roiRects.append(((x1, y1), (x2, y2)))
            except ValueError:
                raise RuntimeError("Parsing ROI rectangle failed")

    def clear(self):
        """Remove all constraints."""
        self.roiRoads.clear()
        self.roiRects.clear()

    def on_any_rectangle(self, position):
        """Check if a position lies on any ROI rectangle.
        
        Args:
            position (tuple): A tuple (x, y) representing the position.
        
        Returns:
            bool: True if the position lies within any rectangle, otherwise False.
        """
        for (x1, y1), (x2, y2) in self.roiRects:
            if x1 <= position[0] <= x2 and y1 <= position[1] <= y2:
                return True
        return False

    def part_of_roads(self, road_id: str) -> bool:
        """Check if a given road is part of the ROI roads.
        
        Args:
            road_id (str): The road ID to check.
        
        Returns:
            bool: True if the road is part of the ROI, otherwise False.
        """
        return road_id in self.roiRoads

    def has_constraints(self) -> bool:
        """Check if any constraints are defined.
        
        Returns:
            bool: True if constraints exist, otherwise False.
        """
        return bool(self.roiRoads or self.roiRects)

    def get_rectangles(self):
        """Get the list of rectangles defining the ROI.
        
        Returns:
            list: A list of (TraCICoord, TraCICoord) pairs.
        """
        return self.roiRects
