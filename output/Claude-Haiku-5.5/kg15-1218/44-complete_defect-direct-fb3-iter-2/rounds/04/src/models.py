"""Graph data structures and the subway network model.

Station numbers are integers assigned by ``SubwayNetwork`` (the caller),
not by ``Graph`` itself.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Actual distance between the stations in meters.
        line: Name of the subway line that serves this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest path algorithms (equal to distance in meters)."""
        return self.distance

    @weight.setter
    def weight(self, value: float) -> None:
        self.distance = value

    def other(self, vertex: int) -> int:
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Attributes:
        station_lines: Mapping from station name to the list of line names serving it.
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self._edge_count = 0
        self.station_lines: Dict[str, List[str]] = {}

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Set (replace) the lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def add_vertex(self, vertex: int) -> None:
        """Ensure a vertex exists in the graph."""
        self._adj.setdefault(vertex, [])

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge between its two endpoints.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loop edges are not supported")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edge_count += 1

    def neighbors(self, vertex: int) -> List[Edge]:
        """Return the edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        return vertex in self._adj

    def vertices(self) -> List[int]:
        return list(self._adj.keys())

    def edges(self) -> List[Edge]:
        """Return every edge exactly once."""
        result: List[Edge] = []
        for vertex, incident in self._adj.items():
            for edge in incident:
                if edge.source == vertex:
                    result.append(edge)
        return result

    @property
    def num_vertices(self) -> int:
        return len(self._adj)

    @property
    def num_edges(self) -> int:
        return self._edge_count


class SubwayNetwork:
    """Subway network model: station mapping, weighted graph and line data.

    Attributes:
        station_to_number: Mapping from station name to station number.
        number_to_station: Mapping from station number to station name.
        graph: The weighted undirected network graph.
        line_stations: Mapping from line name to its stations (in connection order).
    """

    def __init__(self) -> None:
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.graph = Graph()
        self.line_stations: Dict[str, List[str]] = {}
        self._next_number = 0

    @classmethod
    def from_data(cls, data: Mapping[str, Any]) -> "SubwayNetwork":
        """Build a network from the dataset dictionary loaded from subway_data.json."""
        network = cls()
        for station in data.get("stations", []):
            network.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            line = conn["line"]
            for endpoint in (conn["source"], conn["dest"]):
                if not network.has_station(endpoint):
                    network.add_station(endpoint, [line])
            network.add_connection(conn["source"], conn["dest"], int(conn["distance"]), line)
        return network

    # ----- station management -------------------------------------------------

    def add_station(self, name: str, lines: Iterable[str] = ()) -> int:
        """Add a station (or merge lines into an existing one) and return its number."""
        new_lines = list(dict.fromkeys(lines))
        if name in self.station_to_number:
            existing = self.graph.station_lines.setdefault(name, [])
            for line in new_lines:
                if line not in existing:
                    existing.append(line)
            return self.station_to_number[name]

        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.set_station_lines(name, new_lines)
        self.graph.add_vertex(number)
        return number

    def has_station(self, name: str) -> bool:
        return name in self.station_to_number

    def get_number(self, name: str) -> int:
        """Return the station number for ``name``.

        Raises:
            KeyError: If the station does not exist.
        """
        return self.station_to_number[name]

    def get_name(self, number: int) -> str:
        return self.number_to_station[number]

    def lines_of(self, name: str) -> List[str]:
        """Return the lines serving a station (empty list if unknown)."""
        return list(self.graph.station_lines.get(name, []))

    def all_stations(self) -> List[str]:
        return sorted(self.station_to_number.keys())

    def all_lines(self) -> List[str]:
        names = set(self.line_stations.keys())
        for lines in self.graph.station_lines.values():
            names.update(lines)
        return sorted(names)

    def transfer_stations(self) -> List[str]:
        """Return names of stations served by more than one line."""
        return [name for name in self.all_stations() if len(self.lines_of(name)) > 1]

    def modify_station(
        self,
        old_name: str,
        new_name: Optional[str] = None,
        lines: Optional[Iterable[str]] = None,
    ) -> None:
        """Rename a station and/or replace its line list, keeping its number and edges.

        Raises:
            KeyError: If ``old_name`` does not exist.
            ValueError: If ``new_name`` already exists.
        """
        number = self.get_number(old_name)
        final_name = old_name
        if new_name and new_name != old_name:
            if new_name in self.station_to_number:
                raise ValueError(f"station '{new_name}' already exists")
            del self.station_to_number[old_name]
            self.station_to_number[new_name] = number
            self.number_to_station[number] = new_name
            self.graph.station_lines[new_name] = self.graph.station_lines.pop(old_name, [])
            for line_list in self.line_stations.values():
                for index, name in enumerate(line_list):
                    if name == old_name:
                        line_list[index] = new_name
            final_name = new_name
        if lines is not None:
            self.graph.set_station_lines(final_name, list(dict.fromkeys(lines)))

    # ----- connection management ---------------------------------------------

    def add_connection(self, source_name: str, dest_name: str, distance: int, line: str) -> Edge:
        """Add a connection between two existing stations.

        Raises:
            KeyError: If a station does not exist.
            ValueError: If the connection is a self-loop or a duplicate on the same line.
        """
        source = self.get_number(source_name)
        dest = self.get_number(dest_name)
        if source == dest:
            raise ValueError("a station cannot be connected to itself")
        if self.find_edge(source_name, dest_name, line) is not None:
            raise ValueError(f"connection {source_name}-{dest_name} on {line} already exists")
        edge = Edge(source, dest, distance, line)
        self.graph.add_edge(edge)
        stations = self.line_stations.setdefault(line, [])
        for name in (source_name, dest_name):
            if name not in stations:
                stations.append(name)
        return edge

    def find_edge(self, a_name: str, b_name: str, line: Optional[str] = None) -> Optional[Edge]:
        """Return the edge between two stations (optionally on a given line), or None."""
        if not (self.has_station(a_name) and self.has_station(b_name)):
            return None
        a = self.get_number(a_name)
        b = self.get_number(b_name)
        for edge in self.graph.neighbors(a):
            if edge.other(a) == b and (line is None or edge.line == line):
                return edge
        return None

    def update_distance(
        self, a_name: str, b_name: str, distance: int, line: Optional[str] = None
    ) -> int:
        """Update the distance of the connection(s) between two stations.

        Returns:
            Number of edges updated.

        Raises:
            ValueError: If distance is not a positive integer.
            KeyError: If no matching connection exists.
        """
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer (meters)")
        a = self.get_number(a_name)
        b = self.get_number(b_name)
        count = 0
        for edge in self.graph.neighbors(a):
            if edge.other(a) == b and (line is None or edge.line == line):
                edge.distance = distance
                count += 1
        if count == 0:
            raise KeyError(f"no connection between '{a_name}' and '{b_name}'")
        return count

    def add_line(self, line_name: str, stations: List[str], distances: List[int]) -> None:
        """Add a new line described by an ordered station list and segment distances.

        Raises:
            ValueError: If the line already exists or the inputs are inconsistent.
        """
        if line_name in self.line_stations:
            raise ValueError(f"line '{line_name}' already exists")
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        self.line_stations[line_name] = []
        for name in stations:
            if self.has_station(name):
                self.add_station(name, [line_name])
            else:
                self.add_station(name, [line_name])
        for index, distance in enumerate(distances):
            self.add_connection(stations[index], stations[index + 1], distance, line_name)
