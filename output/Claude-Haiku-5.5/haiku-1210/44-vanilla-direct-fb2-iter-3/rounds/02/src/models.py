"""Graph data structures and the Beijing Subway network model.

Station numbers are assigned by :class:`SubwayNetwork` (the caller), never
by :class:`Graph` itself.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple


class Edge:
    """Undirected weighted edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line this segment belongs to.
        weight: Alias of ``distance`` (used as the graph weight).
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: int, line: str) -> None:
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> int:
        """Graph weight of the edge (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Vertices are station numbers. The graph also keeps a mapping from
    station names to the lines serving them (``station_lines``).
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}

    def add_vertex(self, vertex: int) -> None:
        """Add a vertex if it does not exist yet."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists."""
        return vertex in self._adj

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge (it is visible from both endpoints).

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)

    def adj(self, vertex: int) -> List[Edge]:
        """Return the incident edges of ``vertex``.

        Raises:
            KeyError: If the vertex does not exist.
        """
        if vertex not in self._adj:
            raise KeyError(f"unknown vertex {vertex}")
        return self._adj[vertex]

    def vertices(self) -> List[int]:
        """Return all vertex numbers."""
        return list(self._adj)

    def edges(self) -> List[Edge]:
        """Return every undirected edge exactly once."""
        result: List[Edge] = []
        for vertex, incident in self._adj.items():
            for edge in incident:
                if edge.source == vertex:
                    result.append(edge)
        return result

    def num_vertices(self) -> int:
        """Return the number of vertices."""
        return len(self._adj)

    def num_edges(self) -> int:
        """Return the number of undirected edges."""
        return sum(1 for vertex, incident in self._adj.items()
                   for edge in incident if edge.source == vertex)

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Set the list of lines serving a station (by name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name: str) -> List[str]:
        """Return the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))


class SubwayNetwork:
    """Subway network: graph plus name/number mappings and line membership.

    The network assigns station numbers sequentially and is the single
    place that knows which names correspond to which vertices.
    """

    def __init__(self) -> None:
        self.graph = Graph()
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.line_stations: Dict[str, Set[str]] = {}
        self._edge_keys: Set[Tuple[frozenset, str]] = set()

    # ------------------------------------------------------------------ build
    def add_station(self, name: str, lines: Iterable[str] = ()) -> int:
        """Add a station (or merge lines into an existing one).

        Returns:
            The station number assigned to the station.
        """
        if name in self.station_to_number:
            number = self.station_to_number[name]
        else:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)

        merged = self.graph.get_station_lines(name)
        for line in lines:
            if line not in merged:
                merged.append(line)
            self.line_stations.setdefault(line, set()).add(name)
        self.graph.set_station_lines(name, merged)
        return number

    def add_connection(self, source_name: str, dest_name: str,
                       distance: int, line: str) -> bool:
        """Add a bidirectional connection between two stations on a line.

        Missing endpoint stations are created with no line affiliation.
        A repeated connection between the same pair on the same line is
        ignored; the same pair on a different line is kept as a parallel
        segment.

        Returns:
            True if a new edge was added, False if it was a duplicate.
        """
        if source_name == dest_name:
            raise ValueError(f"connection from '{source_name}' to itself")
        key = (frozenset((source_name, dest_name)), line)
        if key in self._edge_keys:
            return False
        a = self.add_station(source_name)
        b = self.add_station(dest_name)
        self.graph.add_edge(Edge(a, b, int(distance), line))
        self._edge_keys.add(key)
        self.line_stations.setdefault(line, set()).update((source_name, dest_name))
        return True

    @classmethod
    def from_data(cls, data: Mapping[str, Any]) -> "SubwayNetwork":
        """Build the network from the parsed JSON data structure."""
        network = cls()
        for station in data.get("stations", []):
            network.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            network.add_connection(conn["source"], conn["dest"],
                                   conn["distance"], conn["line"])
        return network

    # ------------------------------------------------------------ query API
    def has_station(self, name: str) -> bool:
        """Return True if a station with this exact name exists."""
        return name in self.station_to_number

    def number_of(self, name: str) -> int:
        """Return the station number for a name.

        Raises:
            KeyError: If the station does not exist.
        """
        if name not in self.station_to_number:
            raise KeyError(f"unknown station '{name}'")
        return self.station_to_number[name]

    def name_of(self, number: int) -> str:
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def station_names(self) -> List[str]:
        """Return all station names, sorted."""
        return sorted(self.station_to_number)

    def lines_of(self, name: str) -> List[str]:
        """Return the lines serving a station."""
        return self.graph.get_station_lines(name)

    def line_names(self) -> List[str]:
        """Return all line names, sorted."""
        return sorted(self.line_stations)

    def stations_on_line(self, line: str) -> List[str]:
        """Return the sorted names of stations on a line."""
        return sorted(self.line_stations.get(line, set()))

    def num_stations(self) -> int:
        """Return the number of stations."""
        return len(self.station_to_number)

    def find_edge_pair(self, name_a: str, name_b: str) -> Optional[Edge]:
        """Return the first edge joining two stations by name, or None."""
        if not (self.has_station(name_a) and self.has_station(name_b)):
            return None
        a = self.number_of(name_a)
        b = self.number_of(name_b)
        for edge in self.graph.adj(a):
            if edge.other(a) == b:
                return edge
        return None
