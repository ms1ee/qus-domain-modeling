"""Subway network modelling: stations, lines, connections and data management.

This module builds the weighted graph from the dataset, assigns station
numbers, offers station-name standardization, supports data updates
(adding lines, modifying stations, updating distances) and runs the data
integrity checks used by ``--check_data``.
"""

from __future__ import annotations

from typing import Iterable, Optional

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from models import Edge, Graph

# Representative main lines that must be covered by the dataset.
REQUIRED_LINES = [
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
]

# Plausible range for a single inter-station distance, in meters.
MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 10000


class StationNotFoundError(Exception):
    """Raised when a station name does not match any known station."""

    def __init__(self, name: str) -> None:
        super().__init__(f"Station '{name}' does not exist")
        self.name = name


class SubwayNetwork:
    """Weighted graph model of the Beijing Subway network.

    Attributes:
        station_to_number: Mapping from canonical station name to station number.
        number_to_station: Reverse mapping from station number to name.
        graph: The weighted undirected ``Graph``.
        edges: All unique connection edges.
    """

    def __init__(self, data: Optional[dict] = None) -> None:
        self.station_to_number: dict[str, int] = {}
        self.number_to_station: dict[int, str] = {}
        self.graph = Graph()
        self.edges: list[Edge] = []
        self._norm_index: dict[str, str] = {}
        if data is None:
            data = load_subway_data()
        self._load(data)

    # ----- construction ------------------------------------------------------
    def _load(self, data: dict) -> None:
        """Populate the network from the dataset dictionary."""
        for station in data.get("stations", []):
            self.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            # Stations referenced only by connections are added without lines;
            # the integrity check reports them.
            self.add_station(conn["source"], [])
            self.add_station(conn["dest"], [])
            self.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])

    @staticmethod
    def normalize(name: str) -> str:
        """Normalize a station name for matching (ignores spaces and case)."""
        return "".join(str(name).split()).casefold()

    # ----- station handling --------------------------------------------------
    def add_station(self, name: str, lines: Iterable[str] = ()) -> int:
        """Add a station (or merge lines into an existing one) and return its number."""
        name = str(name).strip()
        if not name:
            raise ValueError("Station name must not be empty")
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self._norm_index[self.normalize(name)] = name
        merged = list(self.graph.station_lines.get(name, []))
        for line in lines:
            if line not in merged:
                merged.append(line)
        self.graph.set_station_lines(name, merged)
        return self.station_to_number[name]

    def resolve_station(self, name: str) -> str:
        """Map user input to the canonical official station name.

        Raises:
            StationNotFoundError: If no station matches.
        """
        canonical = self._norm_index.get(self.normalize(name))
        if canonical is None:
            raise StationNotFoundError(name)
        return canonical

    def has_station(self, name: str) -> bool:
        """Return True if ``name`` (after standardization) is a known station."""
        return self.normalize(name) in self._norm_index

    def station_lines(self, name: str) -> list[str]:
        """Return the lines serving a station (canonical or equivalent name)."""
        return self.graph.get_station_lines(self.resolve_station(name))

    def transfer_stations(self) -> list[str]:
        """Return names of stations served by more than one line."""
        return [
            name
            for number, name in sorted(self.number_to_station.items())
            if len(self.graph.station_lines.get(name, [])) > 1
        ]

    def all_lines(self) -> list[str]:
        """Return all line names known to the network, sorted."""
        lines: set[str] = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        for edge in self.edges:
            lines.add(edge.line)
        return sorted(lines)

    def line_stations(self, line: str) -> list[str]:
        """Return the names of stations served by ``line`` in station-number order."""
        return [
            name
            for number, name in sorted(self.number_to_station.items())
            if line in self.graph.station_lines.get(name, [])
        ]

    # ----- connections -------------------------------------------------------
    def add_connection(self, source: str, dest: str, distance: float, line: str) -> Edge:
        """Add a connection between two existing stations.

        Raises:
            StationNotFoundError: If either station does not exist.
            ValueError: If the distance is invalid or the line name is empty.
        """
        src = self.resolve_station(source)
        dst = self.resolve_station(dest)
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise ValueError("Connection distance must be a number")
        if distance < 0:
            raise ValueError("Connection distance must be non-negative")
        if not line:
            raise ValueError("Connection line must not be empty")
        edge = Edge(self.station_to_number[src], self.station_to_number[dst], distance, line)
        self.graph.add_edge(edge)
        self.edges.append(edge)
        return edge

    def update_distance(self, source: str, dest: str, distance: float) -> int:
        """Update the distance of all connections between two stations.

        Returns:
            The number of edges updated.

        Raises:
            ValueError: If no connection exists or the distance is invalid.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
            raise ValueError("Distance must be a non-negative number")
        s_num = self.station_to_number[self.resolve_station(source)]
        d_num = self.station_to_number[self.resolve_station(dest)]
        found = [e for e in self.edges if {e.source, e.dest} == {s_num, d_num}]
        if not found:
            raise ValueError("No connection exists between these stations")
        for edge in found:
            edge.weight = distance
        return len(found)

    # ----- data updates ------------------------------------------------------
    def add_line(self, line_name: str, station_names: list[str], distances: list[float]) -> None:
        """Add a new line with its ordered station sequence and segment distances.

        Stations that do not yet exist are created; existing stations are reused
        and gain the new line.

        Raises:
            ValueError: If the line already exists or the input is inconsistent.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.all_lines():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for distance in distances:
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
                raise ValueError("Distances must be non-negative numbers")

        canonical: list[str] = []
        for raw in station_names:
            if self.has_station(raw):
                name = self.resolve_station(raw)
            else:
                self.add_station(raw, [])
                name = str(raw).strip()
            self.add_station(name, [line_name])
            canonical.append(name)
        for i, distance in enumerate(distances):
            self.add_connection(canonical[i], canonical[i + 1], distance, line_name)

    def update_station(
        self,
        old_name: str,
        new_name: Optional[str] = None,
        lines: Optional[Iterable[str]] = None,
    ) -> str:
        """Rename a station and/or replace its line list.

        Returns:
            The final canonical name of the station.

        Raises:
            StationNotFoundError: If the station does not exist.
            ValueError: If the new name is empty or already used.
        """
        old = self.resolve_station(old_name)
        final = old
        if new_name is not None:
            new = str(new_name).strip()
            if not new:
                raise ValueError("New station name must not be empty")
            if new != old and new in self.station_to_number:
                raise ValueError(f"Station '{new}' already exists")
            if new != old:
                number = self.station_to_number.pop(old)
                self.station_to_number[new] = number
                self.number_to_station[number] = new
                self.graph.station_lines[new] = self.graph.station_lines.pop(old)
                self._norm_index.pop(self.normalize(old), None)
                self._norm_index[self.normalize(new)] = new
                final = new
        if lines is not None:
            self.graph.set_station_lines(final, list(lines))
        return final

    # ----- persistence -------------------------------------------------------
    def to_data(self) -> dict:
        """Export the network in the dataset format."""
        stations = [
            {"name": name, "lines": list(self.graph.station_lines.get(name, []))}
            for number, name in sorted(self.number_to_station.items())
        ]
        connections = [
            {
                "source": self.number_to_station[e.source],
                "dest": self.number_to_station[e.dest],
                "distance": e.weight,
                "line": e.line,
            }
            for e in self.edges
        ]
        return {"stations": stations, "connections": connections}

    def save(self, path: str = DATA_FILE_PATH) -> None:
        """Save the current network to a JSON dataset file."""
        save_subway_data(self.to_data(), path)

    # ----- integrity checks --------------------------------------------------
    def check_integrity(self) -> list[str]:
        """Run data integrity checks.

        Checks performed:
            * coverage of representative main lines (stations and connections),
            * connection integrity (endpoints serve the connection line, no
              self-loops, no duplicate connections, stations have lines),
            * distance accuracy (values within a plausible range),
            * graph connectivity.

        Returns:
            A list of human-readable issue descriptions. Empty means healthy.
        """
        issues: list[str] = []
        present_lines = set(self.all_lines())
        edge_lines = {e.line for e in self.edges}

        # 1. Coverage of main lines.
        for line in REQUIRED_LINES:
            if line not in present_lines:
                issues.append(f"Coverage: main line '{line}' has no stations in the dataset")
            elif line not in edge_lines:
                issues.append(f"Coverage: main line '{line}' has no connections")

        # 2. Connection integrity.
        seen: set[tuple[int, int, str]] = set()
        for edge in self.edges:
            src = self.number_to_station[edge.source]
            dst = self.number_to_station[edge.dest]
            if edge.source == edge.dest:
                issues.append(f"Connection: self-loop at station '{src}' on line '{edge.line}'")
            for name in {src, dst}:
                if edge.line not in self.graph.station_lines.get(name, []):
                    issues.append(
                        f"Connection: station '{name}' is not listed on line '{edge.line}'"
                        f" ({src} - {dst})"
                    )
            key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
            if key in seen:
                issues.append(f"Connection: duplicate connection {src} - {dst} on '{edge.line}'")
            seen.add(key)

        for name, number in sorted(self.station_to_number.items(), key=lambda kv: kv[1]):
            if not self.graph.station_lines.get(name):
                issues.append(f"Station '{name}' is not assigned to any line")
            if not self.graph.adj(number):
                issues.append(f"Station '{name}' has no connections")

        # 3. Distance accuracy.
        for edge in self.edges:
            if not (MIN_PLAUSIBLE_DISTANCE_M <= edge.weight <= MAX_PLAUSIBLE_DISTANCE_M):
                src = self.number_to_station[edge.source]
                dst = self.number_to_station[edge.dest]
                issues.append(
                    f"Distance: {src} - {dst} on '{edge.line}' is {edge.weight} m,"
                    f" outside the plausible range"
                    f" [{MIN_PLAUSIBLE_DISTANCE_M}, {MAX_PLAUSIBLE_DISTANCE_M}] m"
                )

        # 4. Connectivity.
        components = self._connected_components()
        if len(components) > 1:
            issues.append(f"Connectivity: network has {len(components)} disconnected components")
            for comp in components[1:]:
                first = self.number_to_station[min(comp)]
                issues.append(f"Connectivity: station '{first}' is not connected to the main network")
        return issues

    def _connected_components(self) -> list[list[int]]:
        """Return connected components (lists of station numbers), largest first."""
        visited: set[int] = set()
        components: list[list[int]] = []
        for start in sorted(self.graph.vertices()):
            if start in visited:
                continue
            stack = [start]
            visited.add(start)
            comp: list[int] = []
            while stack:
                v = stack.pop()
                comp.append(v)
                for edge in self.graph.adj(v):
                    w = edge.other(v)
                    if w not in visited:
                        visited.add(w)
                        stack.append(w)
            components.append(comp)
        components.sort(key=len, reverse=True)
        return components
