"""Graph data structures for the subway network.

``Graph`` is a weighted undirected graph whose nodes are integer station
numbers. Station numbers are assigned by the caller (see
``subway_network.SubwayNetwork``), not by ``Graph`` itself.
"""


class Edge:
    """A weighted, line-labelled connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line that operates this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("Edge distance must be a number of meters")
        if distance < 0:
            raise ValueError("Edge distance must not be negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equal to distance)."""
        return self.distance

    def other(self, node):
        """Return the endpoint of this edge that is not ``node``.

        Raises:
            ValueError: If ``node`` is not an endpoint of this edge.
        """
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"Node {node} is not an endpoint of this edge")

    def __repr__(self):
        return (f"Edge({self.source!r}, {self.dest!r}, "
                f"distance={self.distance!r}, line={self.line!r})")


class Graph:
    """A weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of line names that
            serve the station (used for transfer detection).
    """

    def __init__(self):
        # Adjacency lists: node number -> list of incident Edge objects.
        self._adj = {}
        self.station_lines = {}

    # ------------------------------------------------------------------
    # Node management
    # ------------------------------------------------------------------
    def add_node(self, node):
        """Add a node if it does not already exist."""
        self._adj.setdefault(node, [])

    def has_node(self, node):
        """Return True if the node exists in the graph."""
        return node in self._adj

    def nodes(self):
        """Return the list of node numbers."""
        return list(self._adj.keys())

    def num_nodes(self):
        """Return the number of nodes (V)."""
        return len(self._adj)

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return the lines serving a station, or an empty list if unknown."""
        return list(self.station_lines.get(station_name, []))

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if necessary."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)

    def adj(self, node):
        """Return the list of edges incident to ``node``.

        Raises:
            KeyError: If the node does not exist.
        """
        if node not in self._adj:
            raise KeyError(f"Unknown node {node}")
        return self._adj[node]

    def neighbors(self, node):
        """Return the neighbour node numbers of ``node``."""
        return [edge.other(node) for edge in self.adj(node)]

    def edges(self):
        """Return every distinct edge in the graph exactly once."""
        seen = set()
        result = []
        for edge_list in self._adj.values():
            for edge in edge_list:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    result.append(edge)
        return result

    def num_edges(self):
        """Return the number of distinct edges (E)."""
        return len(self.edges())
