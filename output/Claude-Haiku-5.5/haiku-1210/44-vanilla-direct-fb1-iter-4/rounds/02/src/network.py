"""Subway network model.

Responsible for:
    * building the station registry (names <-> numbers) and the graph;
    * name standardisation and station lookup;
    * data update operations (new lines, station line edits, distance edits);
    * data integrity checks (coverage, connectivity, distances, symmetry).
"""

from __future__ import annotations

import difflib
from collections import deque
from typing import Any, Dict, Iterable, List, Optional

from data_loader import load_subway_data
from models import Edge, Graph

# Representative main lines that must be present in the dataset.
REQUIRED_MAIN_LINES = (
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

# Upper bound used by the distance accuracy check (meters).
MAX_SEGMENT_DISTANCE_M = 10000


class SubwayNetwork:
    """In-memory model of the subway network.

    Attributes:
        station_to_number: Station name -> station number (graph vertex id).
        number_to_station: Station number -> station name.
        graph: The weighted undirected ``Graph``.
    """

    def __init__(self, data: Optional[Dict[str, Any]] = None) -> None:
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.graph = Graph()
        # Normalised name -> canonical station name.
        self._lookup: Dict[str, str] = {}

        if data is None:
            data = load_subway_data()
        self._build(data)

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #
    def _build(self, data: Dict[str, Any]) -> None:
        """Populate stations and connections from the raw dataset."""
        for item in data.get("stations", []):
            self.add_station(item["name"], item.get("lines", []))
        for conn in data.get("connections", []):
            self.add_connection(
                conn["source"], conn["dest"], conn["distance"], conn["line"]
            )

    @staticmethod
    def _normalize(name: str) -> str:
        """Normalise a station name for case/whitespace-insensitive lookup."""
        return " ".join(str(name).split()).casefold()

    def add_station(self, name: str, lines: Iterable[str] = ()) -> int:
        """Register a station (or merge lines into an existing one).

        Returns:
            The station number assigned to the station.
        """
        name = str(name).strip()
        if not name:
            raise ValueError("Station name must not be empty")
        new_lines = [str(line).strip() for line in lines if str(line).strip()]

        if name in self.station_to_number:
            number = self.station_to_number[name]
            merged = self.graph.get_station_lines(name)
            merged += [line for line in new_lines if line not in merged]
            self.graph.set_station_lines(name, merged)
            return number

        number = len(self.station_to_number)
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self._lookup[self._normalize(name)] = name
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, new_lines)
        return number

    def add_connection(self, source: str, dest: str, distance: Any, line: str) -> None:
        """Add a bidirectional connection between two existing stations."""
        a = self.get_number(source)
        b = self.get_number(dest)
        if a == b:
            raise ValueError(f"Connection cannot link station '{source}' to itself")
        meters = int(distance)
        if meters <= 0:
            raise ValueError(f"Distance between '{source}' and '{dest}' must be positive")
        self.graph.add_edge(Edge(a, b, meters, str(line)))

    # ------------------------------------------------------------------ #
    # Lookup helpers
    # ------------------------------------------------------------------ #
    def get_number(self, name: str) -> int:
        """Return the station number for an exact station name.

        Raises:
            ValueError: If the station is unknown.
        """
        if name not in self.station_to_number:
            raise ValueError(f"Unknown station '{name}'")
        return self.station_to_number[name]

    def find_station(self, raw: str) -> Optional[str]:
        """Standardise a user-entered station name.

        Matching ignores case and extra whitespace, and accepts names with or
        without a trailing '站' (station) suffix.

        Returns:
            The canonical station name, or None if no station matches.
        """
        key = self._normalize(raw)
        if not key:
            return None
        if key in self._lookup:
            return self._lookup[key]
        alternatives = []
        if key.endswith("站"):
            alternatives.append(key[:-1])
        else:
            alternatives.append(key + "站")
        for alt in alternatives:
            if alt in self._lookup:
                return self._lookup[alt]
        return None

    def suggest_stations(self, raw: str, limit: int = 3) -> List[str]:
        """Return up to ``limit`` station names similar to ``raw``."""
        return difflib.get_close_matches(
            str(raw).strip(), self.station_names(), n=limit, cutoff=0.5
        )

    def station_names(self) -> List[str]:
        """Return all station names, sorted."""
        return sorted(self.station_to_number)

    def lines(self) -> List[str]:
        """Return all line names known to the network, sorted."""
        found = set()
        for line_list in self.graph.station_lines.values():
            found.update(line_list)
        return sorted(found)

    def stations_on_line(self, line: str) -> List[str]:
        """Return the sorted names of stations served by ``line``."""
        return sorted(
            name
            for name, line_list in self.graph.station_lines.items()
            if line in line_list
        )

    def lines_of(self, name: str) -> List[str]:
        """Return the lines serving a station."""
        return self.graph.get_station_lines(name)

    def is_transfer_station(self, name: str) -> bool:
        """Return True if a station is served by more than one line."""
        return len(self.graph.get_station_lines(name)) > 1

    def statistics(self) -> Dict[str, int]:
        """Return basic size statistics of the network."""
        transfer_count = sum(
            1 for name in self.station_to_number if self.is_transfer_station(name)
        )
        return {
            "stations": len(self.station_to_number),
            "connections": self.graph.num_edges(),
            "lines": len(self.lines()),
            "transfer_stations": transfer_count,
        }

    # ------------------------------------------------------------------ #
    # Data update operations
    # ------------------------------------------------------------------ #
    def add_line(
        self, line_name: str, station_names: List[str], distances: List[int]
    ) -> None:
        """Add a new line given its ordered station list and segment distances.

        Existing stations are reused (the new line is appended to their line
        list); unknown stations are created.

        Raises:
            ValueError: On invalid input or if the line already exists.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.lines():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than stations")
        if any(int(d) <= 0 for d in distances):
            raise ValueError("All distances must be positive")

        # Validate before mutating anything.
        for i in range(len(station_names) - 1):
            a = self.find_station(station_names[i])
            b = self.find_station(station_names[i + 1])
            if a is not None and b is not None:
                if self.graph.has_edge(self.get_number(a), self.get_number(b)):
                    raise ValueError(
                        f"Connection between '{a}' and '{b}' already exists"
                    )

        for name in station_names:
            self.add_station(name, [line_name])
        for i, distance in enumerate(distances):
            self.add_connection(
                station_names[i], station_names[i + 1], distance, line_name
            )

    def update_station_lines(self, name: str, lines: List[str]) -> None:
        """Replace the line list of an existing station."""
        canonical = self.find_station(name)
        if canonical is None:
            raise ValueError(f"Unknown station '{name}'")
        cleaned = [str(line).strip() for line in lines if str(line).strip()]
        if not cleaned:
            raise ValueError("A station must belong to at least one line")
        self.graph.set_station_lines(canonical, cleaned)

    def update_distance(self, source: str, dest: str, distance: int) -> int:
        """Update the distance between two directly connected stations.

        Returns:
            The number of connections updated.
        """
        a = self.find_station(source)
        b = self.find_station(dest)
        if a is None or b is None:
            raise ValueError("Both stations must exist")
        meters = int(distance)
        if meters <= 0:
            raise ValueError("Distance must be positive")
        updated = self.graph.update_edge_weight(
            self.get_number(a), self.get_number(b), meters
        )
        if updated == 0:
            raise ValueError(f"'{a}' and '{b}' are not directly connected")
        return updated

    # ------------------------------------------------------------------ #
    # Integrity checks
    # ------------------------------------------------------------------ #
    def check_integrity(self) -> List[str]:
        """Run data integrity checks.

        Checks performed:
            * coverage of representative main lines;
            * every station has at least one line;
            * connection lines are served by both endpoint stations;
            * distances are positive and plausible;
            * connections are symmetric in both directions;
            * the network is connected.

        Returns:
            A list of human-readable problems (empty if the data is valid).
        """
        problems: List[str] = []

        present_lines = set(self.lines())
        for line in REQUIRED_MAIN_LINES:
            if line not in present_lines:
                problems.append(f"Main line '{line}' has no stations in the dataset")

        for name in self.station_names():
            if not self.graph.get_station_lines(name):
                problems.append(f"Station '{name}' has no line information")

        for v in self.graph.vertices():
            src_name = self.number_to_station[v]
            for edge in self.graph.adj(v):
                dst_name = self.number_to_station[edge.dest]
                if edge.weight <= 0 or edge.weight > MAX_SEGMENT_DISTANCE_M:
                    problems.append(
                        f"Distance {edge.weight} m between '{src_name}' and "
                        f"'{dst_name}' is out of the expected range"
                    )
                if edge.line not in self.graph.get_station_lines(src_name):
                    problems.append(
                        f"Line '{edge.line}' is not served by station '{src_name}'"
                    )
                if edge.line not in self.graph.get_station_lines(dst_name):
                    problems.append(
                        f"Line '{edge.line}' is not served by station '{dst_name}'"
                    )
                has_reverse = any(
                    rev.dest == edge.source
                    and rev.weight == edge.weight
                    and rev.line == edge.line
                    for rev in self.graph.adj(edge.dest)
                )
                if not has_reverse:
                    problems.append(
                        f"Connection '{src_name}' -> '{dst_name}' is not bidirectional"
                    )

        if self.graph.num_vertices() > 0:
            start = next(iter(self.graph.vertices()))
            seen = {start}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for edge in self.graph.adj(current):
                    if edge.dest not in seen:
                        seen.add(edge.dest)
                        queue.append(edge.dest)
            for v in self.graph.vertices():
                if v not in seen:
                    problems.append(
                        f"Station '{self.number_to_station[v]}' is not connected "
                        "to the rest of the network"
                    )

        return list(dict.fromkeys(problems))
