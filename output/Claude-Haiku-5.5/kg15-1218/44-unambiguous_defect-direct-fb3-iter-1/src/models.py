"""Core graph data structures for the subway network.

Station identifiers (numbers) are assigned by the caller; the Graph only
stores them. The graph is weighted and undirected: every Edge added is
stored in the adjacency lists of both of its endpoints.
"""

from collections import deque


class Edge:
    """A weighted connection between two adjacent stations on one line.

    Attributes:
        source: station number of the first endpoint.
        dest: station number of the second endpoint.
        distance: physical distance between the stations in meters.
        line: name of the subway line the connection belongs to.
    The ``weight`` property is an alias of ``distance`` and is used as the
    edge weight by the shortest-path algorithm.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by the shortest-path algorithm (meters)."""
        return self.distance

    def reversed(self):
        """Return a copy of this edge oriented from ``dest`` to ``source``."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def connects(self, u, v):
        """Return True if this edge joins stations ``u`` and ``v`` (either direction)."""
        return (self.source == u and self.dest == v) or (
            self.source == v and self.dest == u
        )

    def __repr__(self):
        return (
            f"Edge({self.source!r}, {self.dest!r}, "
            f"{self.distance!r}, {self.line!r})"
        )


class Graph:
    """Weighted undirected graph of subway stations.

    Vertices are station numbers. ``station_lines`` maps station names to the
    list of lines serving them, which is how transfer stations (stations
    served by more than one line) are identified.
    """

    def __init__(self):
        self._adj = {}          # station number -> list[Edge] (oriented outward)
        self._edges = []        # canonical undirected edges
        self.station_lines = {}  # station name -> list[str]

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, v):
        """Add a vertex if it does not already exist."""
        if v not in self._adj:
            self._adj[v] = []

    def has_vertex(self, v):
        """Return True if vertex ``v`` exists in the graph."""
        return v in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    @property
    def num_vertices(self):
        """Number of vertices in the graph."""
        return len(self._adj)

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, creating missing endpoints automatically.

        Raises:
            ValueError: for self-loops or non-positive distances.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loop edges are not allowed")
        if edge.distance <= 0:
            raise ValueError("edge distance must be positive")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge.reversed())
        self._edges.append(edge)

    def adjacent(self, v):
        """Return the list of edges leaving vertex ``v`` (empty if unknown)."""
        return self._adj.get(v, [])

    def edges(self):
        """Return a list of all undirected edges (one entry per connection)."""
        return list(self._edges)

    @property
    def num_edges(self):
        """Number of undirected edges in the graph."""
        return len(self._edges)

    def remove_edges(self, u, v, line=None):
        """Remove connections between ``u`` and ``v``.

        Args:
            u, v: station numbers.
            line: if given, only connections on this line are removed.

        Returns:
            Number of undirected edges removed.
        """

        def _match(edge):
            return edge.connects(u, v) and (line is None or edge.line == line)

        removed = sum(1 for edge in self._edges if _match(edge))
        self._edges = [edge for edge in self._edges if not _match(edge)]
        for vertex in (u, v):
            if vertex in self._adj:
                self._adj[vertex] = [e for e in self._adj[vertex] if not _match(e)]
        return removed

    def set_edge_distance(self, u, v, distance, line=None):
        """Update the distance of connections between ``u`` and ``v``.

        Returns:
            Number of undirected edges updated.
        """

        def _match(edge):
            return edge.connects(u, v) and (line is None or edge.line == line)

        count = 0
        for edge in self._edges:
            if _match(edge):
                edge.distance = distance
                count += 1
        for vertex in (u, v):
            for edge in self._adj.get(vertex, []):
                if _match(edge):
                    edge.distance = distance
        return count

    # ----- station metadata --------------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    # ----- analysis ----------------------------------------------------------
    def connected_components(self):
        """Return a list of sets, each containing the vertices of one component."""
        seen = set()
        components = []
        for start in self._adj:
            if start in seen:
                continue
            component = {start}
            seen.add(start)
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for edge in self._adj[current]:
                    if edge.dest not in seen:
                        seen.add(edge.dest)
                        component.add(edge.dest)
                        queue.append(edge.dest)
            components.append(component)
        return components
