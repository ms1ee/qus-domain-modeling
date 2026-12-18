"""Subway network management.

``SubwayNetwork`` owns the station-name/station-number mapping, the weighted
undirected graph and the raw connection records. It also provides the data
update operations (adding lines, modifying stations, updating distances).
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from models import Edge, Graph


class SubwayNetwork:
    """Beijing Subway network model.

    Attributes:
        graph: The weighted undirected ``Graph`` of station numbers.
        station_to_number: Mapping from official station name to station number.
        number_to_station: List whose index is a station number and whose value
            is the station name.
        connections: Raw connection records (names, distance, line) kept in
            sync with the graph for persistence and checking.
    """

    def __init__(self, data: Optional[Dict[str, Any]] = None) -> None:
        self.graph = Graph()
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: List[str] = []
        self.connections: List[Dict[str, Any]] = []
        if data is None:
            data = load_subway_data(DATA_FILE_PATH)
        self._build(data)

    @classmethod
    def from_file(cls, path: str = DATA_FILE_PATH) -> "SubwayNetwork":
        """Create a network from a JSON data file."""
        return cls(load_subway_data(path))

    # ----- construction ------------------------------------------------------
    def _build(self, data: Dict[str, Any]) -> None:
        """Populate stations and connections from the raw data dictionary."""
        for station in data.get("stations", []):
            name = str(station["name"]).strip()
            lines = [str(line) for line in station.get("lines", [])]
            if self.has_station(name):
                self._merge_lines(name, lines)
            else:
                self.add_station(name, lines)

        for conn in data.get("connections", []):
            line = str(conn["line"])
            for key in ("source", "dest"):
                # Be tolerant: a connection may reference a station that is
                # not listed in the station block; create it on the fly.
                if not self.has_station(str(conn[key])):
                    self.add_station(str(conn[key]), [line])
            self.add_connection(conn["source"], conn["dest"], conn["distance"], line)

    def _merge_lines(self, name: str, lines: Iterable[str]) -> None:
        """Add lines to an existing station without duplicating them."""
        current = self.graph.get_station_lines(name)
        for line in lines:
            if line not in current:
                current.append(line)
        self.graph.set_station_lines(name, current)

    # ----- lookup helpers ----------------------------------------------------
    def standardize_name(self, name: Any) -> Optional[str]:
        """Return the official station name matching ``name``, or None.

        Matching ignores surrounding and repeated whitespace, letter case and a
        trailing Chinese "station" character (站).
        """
        if not isinstance(name, str):
            return None
        cleaned = " ".join(name.split())
        if not cleaned:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        lowered = cleaned.lower()
        for canonical in self.number_to_station:
            if canonical.lower() == lowered:
                return canonical
        if cleaned.endswith("站") and len(cleaned) > 1:
            return self.standardize_name(cleaned[:-1])
        return None

    def has_station(self, name: str) -> bool:
        """Return True if ``name`` is an exact official station name."""
        return name in self.station_to_number

    def get_station_number(self, name: str) -> int:
        """Return the station number of ``name``.

        Raises:
            ValueError: If the station does not exist.
        """
        canonical = self.standardize_name(name)
        if canonical is None:
            raise ValueError(f"Station '{name}' does not exist")
        return self.station_to_number[canonical]

    def get_station_name(self, number: int) -> str:
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def get_station_lines(self, name: str) -> List[str]:
        """Return the lines serving the station ``name``."""
        canonical = self._require(name)
        return self.graph.get_station_lines(canonical)

    def station_names(self) -> List[str]:
        """Return all station names sorted alphabetically."""
        return sorted(self.number_to_station)

    def line_names(self) -> List[str]:
        """Return all known line names sorted alphabetically."""
        lines = set()
        for name in self.number_to_station:
            lines.update(self.graph.get_station_lines(name))
        for conn in self.connections:
            lines.add(conn["line"])
        return sorted(lines)

    def stations_on_line(self, line: str) -> List[str]:
        """Return the names of stations served by ``line``."""
        return [
            name
            for name in self.number_to_station
            if line in self.graph.get_station_lines(name)
        ]

    def _require(self, name: str) -> str:
        """Return the canonical station name or raise ValueError."""
        canonical = self.standardize_name(name)
        if canonical is None:
            raise ValueError(f"Station '{name}' does not exist")
        return canonical

    # ----- construction primitives ------------------------------------------
    def add_station(self, name: str, lines: Iterable[str] = ()) -> int:
        """Add a new station and return its assigned station number.

        Raises:
            ValueError: If the name is empty or already exists.
        """
        name = " ".join(str(name).split())
        if not name:
            raise ValueError("Station name must not be empty")
        if self.has_station(name):
            raise ValueError(f"Station '{name}' already exists")
        number = len(self.number_to_station)
        self.station_to_number[name] = number
        self.number_to_station.append(name)
        self.graph.add_vertex(number)
        unique_lines: List[str] = []
        for line in lines:
            if line not in unique_lines:
                unique_lines.append(line)
        self.graph.set_station_lines(name, unique_lines)
        return number

    def add_connection(self, source: str, dest: str, distance: int, line: str) -> None:
        """Add an undirected connection between two existing stations.

        Raises:
            ValueError: If a station is missing or the distance is invalid.
        """
        src_name = self._require(source)
        dst_name = self._require(dest)
        src = self.station_to_number[src_name]
        dst = self.station_to_number[dst_name]
        distance = int(distance)
        if src == dst:
            raise ValueError("A connection cannot link a station to itself")
        if distance <= 0:
            raise ValueError("Connection distance must be a positive number of meters")
        self.graph.add_edge(Edge(src, dst, distance, line))
        self.connections.append(
            {"source": src_name, "dest": dst_name, "distance": distance, "line": line}
        )

    # ----- data update operations -------------------------------------------
    def add_line(
        self, line_name: str, station_names: List[str], distances: List[int]
    ) -> None:
        """Add a new line through an ordered list of existing stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names along the line.
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the line already exists or the input is invalid.
        """
        line_name = " ".join(str(line_name).split())
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Exactly one distance is required between consecutive stations")
        canonical = [self._require(name) for name in station_names]
        if len(set(canonical)) != len(canonical):
            raise ValueError("A line cannot visit the same station twice")
        for dist in distances:
            if int(dist) <= 0:
                raise ValueError("Connection distances must be positive")

        for name in canonical:
            current = self.graph.get_station_lines(name)
            if line_name not in current:
                current.append(line_name)
                self.graph.set_station_lines(name, current)
        for i, dist in enumerate(distances):
            self.add_connection(canonical[i], canonical[i + 1], int(dist), line_name)

    def modify_station(
        self,
        name: str,
        new_name: Optional[str] = None,
        add_lines: Iterable[str] = (),
        remove_lines: Iterable[str] = (),
    ) -> str:
        """Modify a station's name and/or line affiliations.

        Returns:
            The (possibly new) canonical name of the station.

        Raises:
            ValueError: If the station does not exist or the new name is taken.
        """
        canonical = self._require(name)
        number = self.station_to_number[canonical]
        lines = self.graph.get_station_lines(canonical)
        for line in add_lines:
            if line not in lines:
                lines.append(line)
        for line in remove_lines:
            if line in lines:
                lines.remove(line)

        target = canonical
        if new_name is not None:
            new_clean = " ".join(str(new_name).split())
            if not new_clean:
                raise ValueError("New station name must not be empty")
            if new_clean != canonical:
                if self.standardize_name(new_clean) is not None:
                    raise ValueError(f"Station '{new_clean}' already exists")
                del self.station_to_number[canonical]
                self.station_to_number[new_clean] = number
                self.number_to_station[number] = new_clean
                self.graph.station_lines.pop(canonical, None)
                for conn in self.connections:
                    if conn["source"] == canonical:
                        conn["source"] = new_clean
                    if conn["dest"] == canonical:
                        conn["dest"] = new_clean
                target = new_clean
        self.graph.set_station_lines(target, lines)
        return target

    def update_distance(
        self, a: str, b: str, distance: int, line: Optional[str] = None
    ) -> int:
        """Update the distance between two directly connected stations.

        Returns:
            The number of connections that were updated.

        Raises:
            ValueError: If the stations are not connected or the distance is invalid.
        """
        name_a = self._require(a)
        name_b = self._require(b)
        distance = int(distance)
        if distance <= 0:
            raise ValueError("Distance must be a positive number of meters")
        na = self.station_to_number[name_a]
        nb = self.station_to_number[name_b]
        edges = [
            e
            for e in self.graph.edges_between(na, nb)
            if line is None or e.line == line
        ]
        if not edges:
            raise ValueError(f"No connection between '{name_a}' and '{name_b}'")
        for edge in edges:
            edge.distance = distance
        for conn in self.connections:
            pair = {conn["source"], conn["dest"]}
            if pair == {name_a, name_b} and (line is None or conn["line"] == line):
                conn["distance"] = distance
        return len(edges)

    def to_data(self) -> Dict[str, Any]:
        """Export the network to the JSON data structure."""
        return {
            "stations": [
                {"name": name, "lines": self.graph.get_station_lines(name)}
                for name in self.number_to_station
            ],
            "connections": [dict(conn) for conn in self.connections],
        }

    def save(self, path: str = DATA_FILE_PATH) -> None:
        """Persist the current network state to a JSON file."""
        save_subway_data(self.to_data(), path)
