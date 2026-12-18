"""Graph data structures and the subway network model.

Station numbers are assigned by SubwayNetwork (the caller), not by Graph.
"""


class Edge:
    """A directed weighted edge between two station numbers.

    Attributes:
        source: station number of the origin.
        dest: station number of the destination.
        distance: physical distance in meters (also used as the edge weight).
        line: name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted directed graph stored as adjacency lists.

    Each connection is usable only in its listed direction.
    """

    def __init__(self):
        self._adj = {}          # station number -> list[Edge]
        self.station_lines = {}  # station name -> list[str] of line names

    def add_vertex(self, v):
        """Add a vertex if it does not already exist."""
        if v not in self._adj:
            self._adj[v] = []

    def has_vertex(self, v):
        """Return True if the vertex exists."""
        return v in self._adj

    def add_edge(self, edge):
        """Add a directed edge, creating its endpoints if needed."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)

    def adj(self, v):
        """Return the outgoing edges of vertex v."""
        return self._adj.get(v, [])

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj)

    def edges(self):
        """Return a list of all edges."""
        result = []
        for edges in self._adj.values():
            result.extend(edges)
        return result

    @property
    def vertex_count(self):
        return len(self._adj)

    @property
    def edge_count(self):
        return sum(len(edges) for edges in self._adj.values())

    def get_edges(self, source, dest):
        """Return all edges from source to dest."""
        return [e for e in self._adj.get(source, []) if e.dest == dest]

    def set_distance(self, source, dest, distance):
        """Update the distance of all edges from source to dest.

        Returns the number of edges updated.
        """
        edges = self.get_edges(source, dest)
        for edge in edges:
            edge.distance = distance
        return len(edges)

    def set_station_lines(self, station_name, lines):
        """Store the list of lines that serve a station."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the line list of a station."""
        return list(self.station_lines.get(station_name, []))


class SubwayNetwork:
    """Subway network model: station mapping, lines, connections and graph."""

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}   # station name -> station number
        self.number_to_name = {}      # station number -> station name
        self.lines = {}               # line name -> ordered list of station names
        self.connections = []         # raw connection records (dicts)
        self._next_number = 0

    @classmethod
    def from_data(cls, data):
        """Build a network from the dict loaded from subway_data.json."""
        net = cls()
        for station in data.get("stations", []):
            name = station["name"]
            net.add_station(name)
            for line in station.get("lines", []):
                net.attach_line(name, line)
        for conn in data.get("connections", []):
            source = conn["source"]
            dest = conn["dest"]
            distance = conn["distance"]
            line = conn["line"]
            src_num = net.add_station(source)
            dst_num = net.add_station(dest)
            net.graph.add_edge(Edge(src_num, dst_num, distance, line))
            net.connections.append({"source": source, "dest": dest,
                                    "distance": distance, "line": line})
            net._register_line_station(line, source)
            net._register_line_station(line, dest)
        return net

    # ----- station queries -------------------------------------------------

    def add_station(self, name, lines=None):
        """Add a station if needed, optionally attaching lines. Returns its number."""
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        for line in lines or []:
            self.attach_line(name, line)
        return self.station_to_number[name]

    def has_station(self, name):
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number for a station name."""
        self._require_station(name)
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_name[number]

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def line_names(self):
        """Return all line names."""
        return list(self.lines)

    def get_station_lines(self, name):
        """Return the lines serving a station."""
        return self.graph.get_station_lines(name)

    # ----- mutation --------------------------------------------------------

    def attach_line(self, name, line):
        """Associate a line with a station."""
        self._require_station(name)
        lines = self.graph.station_lines[name]
        if line not in lines:
            lines.append(line)
        self._register_line_station(line, name)

    def set_station_lines(self, name, lines):
        """Replace the line affiliation of a station."""
        self._require_station(name)
        new_lines = list(dict.fromkeys(lines))
        for old in self.graph.get_station_lines(name):
            if old not in new_lines:
                members = self.lines.get(old, [])
                if name in members:
                    members.remove(name)
                if not members:
                    self.lines.pop(old, None)
        self.graph.set_station_lines(name, [])
        for line in new_lines:
            self.attach_line(name, line)

    def rename_station(self, old, new):
        """Rename a station, keeping numbers, lines and connections consistent."""
        self._require_station(old)
        if not new or not new.strip():
            raise ValueError("New station name must not be empty")
        if new == old:
            return
        if new in self.station_to_number:
            raise ValueError(f"Station '{new}' already exists")
        number = self.station_to_number.pop(old)
        self.station_to_number[new] = number
        self.number_to_name[number] = new
        self.graph.station_lines[new] = self.graph.station_lines.pop(old)
        for members in self.lines.values():
            for i, name in enumerate(members):
                if name == old:
                    members[i] = new
        for rec in self.connections:
            if rec["source"] == old:
                rec["source"] = new
            if rec["dest"] == old:
                rec["dest"] = new

    def add_connection(self, source, dest, distance, line, bidirectional=True):
        """Add a connection (and optionally its reverse) between two stations."""
        if source == dest:
            raise ValueError("A connection must join two different stations")
        if not isinstance(distance, int) or isinstance(distance, bool) or distance <= 0:
            raise ValueError("Distance must be a positive integer (meters)")
        self.add_station(source)
        self.add_station(dest)
        self._add_directed(source, dest, distance, line)
        if bidirectional:
            self._add_directed(dest, source, distance, line)

    def set_distance(self, source, dest, distance, bidirectional=True):
        """Update the distance between two stations. Returns the number of edges changed."""
        if not isinstance(distance, int) or isinstance(distance, bool) or distance <= 0:
            raise ValueError("Distance must be a positive integer (meters)")
        src_num = self.number_of(source)
        dst_num = self.number_of(dest)
        changed = self.graph.set_distance(src_num, dst_num, distance)
        self._update_records(source, dest, distance)
        if bidirectional:
            changed += self.graph.set_distance(dst_num, src_num, distance)
            self._update_records(dest, source, distance)
        if changed == 0:
            raise ValueError(f"No connection exists between '{source}' and '{dest}'")
        return changed

    # ----- serialization ---------------------------------------------------

    def to_dict(self):
        """Export the network in the subway_data.json structure."""
        stations = [
            {"name": self.number_to_name[num],
             "lines": self.graph.get_station_lines(self.number_to_name[num])}
            for num in sorted(self.number_to_name)
        ]
        return {"stations": stations,
                "connections": [dict(rec) for rec in self.connections]}

    # ----- internal helpers ------------------------------------------------

    def _add_directed(self, source, dest, distance, line):
        src_num = self.station_to_number[source]
        dst_num = self.station_to_number[dest]
        self.graph.add_edge(Edge(src_num, dst_num, distance, line))
        self.connections.append({"source": source, "dest": dest,
                                 "distance": distance, "line": line})
        self.attach_line(source, line)
        self.attach_line(dest, line)

    def _update_records(self, source, dest, distance):
        for rec in self.connections:
            if rec["source"] == source and rec["dest"] == dest:
                rec["distance"] = distance

    def _register_line_station(self, line, name):
        members = self.lines.setdefault(line, [])
        if name not in members:
            members.append(name)

    def _require_station(self, name):
        if name not in self.station_to_number:
            raise KeyError(f"Unknown station: '{name}'")
