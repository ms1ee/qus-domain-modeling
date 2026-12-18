"""Data management: loading/saving the dataset and integrity checking."""

import json
import os
import tempfile
from collections import deque
from typing import List

from .data_loader import DATA_FILE_PATH, load_subway_data
from .network import SubwayNetwork

# Main lines that must be represented in the dataset.
MAIN_LINES = (
    "Line 1",
    "Line 2",
    "Line 4",
    "Line 5",
    "Line 6",
    "Line 8",
    "Line 10",
    "Line 13",
    "Line 14",
    "Line 15",
    "Changping Line",
    "Yizhuang Line",
    "Fangshan Line",
    "Airport Line",
)

# Plausible range of inter-station distances in meters (outside it: warning).
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000


class DataManager:
    """Loads the subway network from disk and saves updated network data."""

    def __init__(self, data_source_path: str = DATA_FILE_PATH) -> None:
        self.data_source_path = str(data_source_path)
        self.network = None

    def load_network(self) -> SubwayNetwork:
        """Load ``subway_data.json`` and build the network model."""
        data = load_subway_data(self.data_source_path)
        self.network = SubwayNetwork(data, data_source=self.data_source_path)
        return self.network

    def save_network(self, network: SubwayNetwork, path: str = None) -> str:
        """Write the network to JSON atomically. Returns the written path."""
        target = path or self.data_source_path
        directory = os.path.dirname(os.path.abspath(target))
        fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(network.to_dict(), handle, ensure_ascii=False, indent=2)
            os.replace(tmp_path, target)
        except OSError:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise
        return target


class DataIntegrityChecker:
    """Validates coverage, connection integrity and distance accuracy of the network.

    Attributes:
        mainLinesCovered: True if every main line in MAIN_LINES is present.
        errorCount: Number of errors found by the last run.
    """

    def __init__(self, network: SubwayNetwork) -> None:
        self.network = network
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.mainLinesCovered = False
        self.errorCount = 0

    def run(self) -> bool:
        """Run all checks. Returns True if no errors were found."""
        self.errors = []
        self.warnings = []
        self._check_main_line_coverage()
        self._check_station_data()
        self._check_connections()
        self._check_distances()
        self._check_connectivity()
        self.errorCount = len(self.errors)
        return self.errorCount == 0

    def _check_main_line_coverage(self) -> None:
        available = set(self.network.line_names())
        missing = [line for line in MAIN_LINES if line not in available]
        for line in missing:
            self.errors.append(f"Main line '{line}' is missing from the network data")
        self.mainLinesCovered = not missing
        for line in MAIN_LINES:
            if line in available and len(self.network.stations_on_line(line)) < 2:
                self.errors.append(f"Main line '{line}' has fewer than two stations")

    def _check_station_data(self) -> None:
        for name in self.network.station_names():
            if not self.network.lines_of(name):
                self.errors.append(f"Station '{name}' is not assigned to any line")

    def _check_connections(self) -> None:
        seen = {}
        for conn in self.network.connections():
            src, dst = conn["source"], conn["dest"]
            line, distance = conn["line"], conn["distance"]
            if src == dst:
                self.errors.append(f"Connection on '{line}' links station '{src}' to itself")
                continue
            for endpoint in (src, dst):
                if line not in self.network.lines_of(endpoint):
                    self.errors.append(
                        f"Connection {src} - {dst} is on '{line}', but '{endpoint}' is not served by it"
                    )
            key = (line, frozenset((src, dst)))
            if key in seen:
                if seen[key] != distance:
                    self.errors.append(
                        f"Conflicting distances for {src} - {dst} on '{line}': {seen[key]} m vs {distance} m"
                    )
                else:
                    self.warnings.append(f"Duplicate connection {src} - {dst} on '{line}'")
            else:
                seen[key] = distance

    def _check_distances(self) -> None:
        for conn in self.network.connections():
            distance = conn["distance"]
            label = f"{conn['source']} - {conn['dest']} on '{conn['line']}'"
            if not isinstance(distance, int) or distance <= 0:
                self.errors.append(f"Invalid distance for {label}: {distance}")
            elif not MIN_REASONABLE_DISTANCE_M <= distance <= MAX_REASONABLE_DISTANCE_M:
                self.warnings.append(f"Distance {distance} m for {label} is outside the expected range")

    def _check_connectivity(self) -> None:
        graph = self.network.graph
        vertices = graph.vertices()
        if not vertices:
            self.errors.append("Network contains no stations")
            return
        seen = {vertices[0]}
        queue = deque([vertices[0]])
        while queue:
            vertex = queue.popleft()
            for edge in graph.adjacent(vertex):
                neighbour = edge.other(vertex)
                if neighbour not in seen:
                    seen.add(neighbour)
                    queue.append(neighbour)
        if len(seen) < len(vertices):
            self.errors.append(
                f"{len(vertices) - len(seen)} station(s) are not connected to the rest of the network"
            )

    def report_lines(self) -> List[str]:
        """Return a human-readable summary of the last run."""
        lines = [
            f"Stations: {len(self.network.station_names())}",
            f"Connections: {len(self.network.connections())}",
            f"Main lines covered: {'yes' if self.mainLinesCovered else 'no'}",
        ]
        lines.extend(f"ERROR: {msg}" for msg in self.errors)
        lines.extend(f"WARNING: {msg}" for msg in self.warnings)
        lines.append("Integrity check passed." if self.errorCount == 0
                     else f"Integrity check failed with {self.errorCount} error(s).")
        return lines
