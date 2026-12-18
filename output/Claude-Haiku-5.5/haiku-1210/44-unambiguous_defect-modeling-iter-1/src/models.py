"""Graph data structures and the Beijing Subway network model.

Station numbers are assigned by the caller (SubwayNetwork), not by Graph.
"""

import re
from collections import deque


class Edge:
    """A weighted connection between two stations on one subway line.

    ``source`` and ``dest`` are station numbers. ``weight`` equals the physical
    distance in meters and is the quantity minimised by shortest-path search.
    """

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path search (distance in meters)."""
        return self.distance

    def reverse(self):
        """Return the same connection seen from the other end."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, line={self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Adjacency lists hold outgoing Edge objects for every node, so each
    undirected connection is stored twice (once per direction).
    """

    def __init__(self):
        self._adj = {}
        self._pairs = set()
        self._edge_count = 0
        # station name -> list of line names
        self.station_lines = {}

    @property
    def node_count(self):
        """Number of stations (nodes) in the graph."""
        return len(self._adj)

    @property
    def edge_count(self):
        """Number of undirected connections (edges) in the graph."""
        return self._edge_count

    @property
    def nodeCount(self):
        """Alias of node_count."""
        return self.node_count

    @property
    def edgeCount(self):
        """Alias of edge_count."""
        return self.edge_count

    def __contains__(self, node):
        return node in self._adj

    def add_node(self, node):
        """Add a station number as a node if it is not present yet."""
        self._adj.setdefault(node, [])

    def nodes(self):
        """Return the list of station numbers."""
        return list(self._adj.keys())

    def set_station_lines(self, station_name, lines):
        """Register lines serving a station name (lines are merged, no duplicates)."""
        current = self.station_lines.setdefault(station_name, [])
        for line in lines:
            if line not in current:
                current.append(line)

    def has_edge(self, a, b):
        """Return True if an undirected connection between a and b exists."""
        return frozenset((a, b)) in self._pairs

    def add_edge(self, edge):
        """Add an undirected edge. Returns False if the pair is already connected.

        Raises:
            ValueError: for self-loops or non-positive distances.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        if edge.distance is None or edge.distance <= 0:
            raise ValueError("Edge distance must be positive")
        if self.has_edge(edge.source, edge.dest):
            return False
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge.reverse())
        self._pairs.add(frozenset((edge.source, edge.dest)))
        self._edge_count += 1
        return True

    def neighbors(self, node):
        """Return the outgoing edges of a node (empty list if unknown)."""
        return self._adj.get(node, [])

    def edges(self):
        """Yield each undirected edge exactly once (source number < dest number)."""
        for adj in self._adj.values():
            for edge in adj:
                if edge.source < edge.dest:
                    yield edge

    def set_edge_distance(self, a, b, distance):
        """Update the distance of the connection between a and b.

        Returns:
            True if the connection exists and was updated, False otherwise.
        """
        found = False
        for edge in self._adj.get(a, []):
            if edge.dest == b:
                edge.distance = distance
                found = True
        for edge in self._adj.get(b, []):
            if edge.dest == a:
                edge.distance = distance
        return found

    def connected_components(self):
        """Return a list of sets, one per connected component of station numbers."""
        seen = set()
        components = []
        for start in self._adj:
            if start in seen:
                continue
            component = set()
            queue = deque([start])
            seen.add(start)
            while queue:
                node = queue.popleft()
                component.add(node)
                for edge in self._adj[node]:
                    if edge.dest not in seen:
                        seen.add(edge.dest)
                        queue.append(edge.dest)
            components.append(component)
        return components


def normalize_station_name(name):
    """Normalize a station name for lenient matching.

    Removes whitespace and common separators, lowercases the text and drops a
    trailing "站" (station) suffix.
    """
    text = re.sub(r"[\s\-·・'’\"]", "", str(name)).lower()
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


def canonical_line_key(name):
    """Return a canonical key for a line name.

    Numbered lines map to "line<N>", so "Line 1", "line1" and "1号线" are equal.
    Other names are lowercased with whitespace removed.
    """
    text = re.sub(r"\s+", "", str(name)).lower()
    match = re.fullmatch(r"(?:line)?(\d+)(?:号线)?", text)
    if match:
        return f"line{int(match.group(1))}"
    return text


class SubwayNetwork:
    """Subway network: the graph plus station name <-> number mappings."""

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_name = {}
        self._next_number = 1
        self._normalized = {}

    def add_station(self, name, lines=()):
        """Add a station (or update its lines) and return its station number."""
        name = str(name).strip()
        if not name:
            raise ValueError("Station name must not be empty")
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.add_node(number)
            self._normalized.setdefault(normalize_station_name(name), name)
        clean_lines = [str(line).strip() for line in lines if str(line).strip()]
        self.graph.set_station_lines(name, clean_lines)
        return self.station_to_number[name]

    def add_connection(self, source_name, dest_name, distance, line):
        """Connect two existing stations. Returns False if already connected."""
        a = self.station_to_number[source_name]
        b = self.station_to_number[dest_name]
        return self.graph.add_edge(Edge(a, b, distance, line))

    def resolve_station(self, name):
        """Map user input to the official station name, or None if unknown."""
        if name is None:
            return None
        text = str(name).strip()
        if not text:
            return None
        if text in self.station_to_number:
            return text
        return self._normalized.get(normalize_station_name(text))

    def rename_station(self, old_name, new_name):
        """Rename a station while keeping its number and connections."""
        if old_name not in self.station_to_number:
            raise KeyError(f"Station '{old_name}' does not exist")
        if new_name in self.station_to_number:
            raise ValueError(f"Station '{new_name}' already exists")
        number = self.station_to_number.pop(old_name)
        self.station_to_number[new_name] = number
        self.number_to_name[number] = new_name
        self.graph.station_lines[new_name] = self.graph.station_lines.pop(old_name, [])
        self._rebuild_index()

    def _rebuild_index(self):
        self._normalized = {}
        for number in sorted(self.number_to_name):
            name = self.number_to_name[number]
            self._normalized.setdefault(normalize_station_name(name), name)

    def station_names(self):
        """Return all official station names, sorted."""
        return sorted(self.station_to_number)

    def line_names(self):
        """Return all line names known to the network, sorted."""
        names = set()
        for lines in self.graph.station_lines.values():
            names.update(lines)
        return sorted(names)

    def resolve_line(self, name):
        """Map user input to the official line name, or None if unknown."""
        if name is None:
            return None
        text = str(name).strip()
        known = self.line_names()
        if text in known:
            return text
        key = canonical_line_key(text)
        for line in known:
            if canonical_line_key(line) == key:
                return line
        return None

    def lines_of(self, station_name):
        """Return the lines serving a station (copy of the list)."""
        return list(self.graph.station_lines.get(station_name, []))

    def transfer_stations(self):
        """Return names of stations served by more than one line."""
        return [name for name in self.station_names() if len(self.lines_of(name)) > 1]
