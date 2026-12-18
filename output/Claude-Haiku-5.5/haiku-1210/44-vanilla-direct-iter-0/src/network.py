"""Subway network model and data management.

SubwayNetwork owns the raw station/connection records, assigns station
numbers, builds the weighted undirected Graph, and supports data updates
(adding lines, modifying stations, updating distances). Every update
rebuilds the graph so that it always reflects the stored records.
"""

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph


class SubwayNetwork:
    """Beijing Subway network with station mapping and graph representation.

    Attributes:
        station_to_number: Mapping station name -> station number.
        number_to_name: Mapping station number -> station name.
        graph: The weighted undirected Graph (vertices are station numbers).
    """

    def __init__(self, data):
        self._stations = {}        # name -> list of line names (insertion ordered)
        self._connections = []     # list of dicts: source, dest, distance, line
        self._undeclared = set()   # stations referenced by connections only
        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()
        self._load(data)

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network from the subway dataset file."""
        return cls(load_subway_data(path))

    # ----- construction ------------------------------------------------------
    def _load(self, data):
        declared = []
        lines_map = {}
        for station in data["stations"]:
            name = " ".join(station["name"].split())
            declared.append(name)
            lst = lines_map.setdefault(name, [])
            for line in station.get("lines", []):
                if line not in lst:
                    lst.append(line)

        connections = []
        for conn in data["connections"]:
            src = " ".join(conn["source"].split())
            dst = " ".join(conn["dest"].split())
            line = conn["line"].strip()
            connections.append({"source": src, "dest": dst,
                                "distance": conn["distance"], "line": line})
            for name in (src, dst):
                lst = lines_map.setdefault(name, [])
                if line not in lst:
                    lst.append(line)

        declared_set = set(declared)
        self._undeclared = {name for name in lines_map if name not in declared_set}
        self._stations = lines_map
        self._connections = connections
        self._rebuild()

    def _rebuild(self):
        """Recompute station numbers and the graph from the stored records."""
        s2n = {}
        n2s = {}
        for index, name in enumerate(self._stations):
            s2n[name] = index
            n2s[index] = name

        graph = Graph()
        for name, number in s2n.items():
            graph.add_vertex(number)
            graph.set_station_lines(name, self._stations[name])
        for conn in self._connections:
            graph.add_edge(Edge(s2n[conn["source"]], s2n[conn["dest"]],
                                conn["distance"], conn["line"]))

        self.station_to_number = s2n
        self.number_to_name = n2s
        self.graph = graph

    # ----- name standardization ---------------------------------------------
    def standardize_name(self, raw):
        """Map user input to the official station name.

        Accepts surrounding/extra whitespace, case differences and an optional
        trailing "站". Returns None if no unique official station matches.
        """
        if not isinstance(raw, str):
            return None
        cleaned = " ".join(raw.split())
        if not cleaned:
            return None
        candidates = [cleaned]
        if cleaned.endswith("站") and len(cleaned) > 1:
            candidates.append(cleaned[:-1].rstrip())
        for candidate in candidates:
            if candidate in self._stations:
                return candidate
            folded = candidate.casefold()
            matches = [name for name in self._stations if name.casefold() == folded]
            if len(matches) == 1:
                return matches[0]
        return None

    def station_exists(self, name) -> bool:
        return self.standardize_name(name) is not None

    def _require(self, name):
        std = self.standardize_name(name)
        if std is None:
            raise ValueError(f"station '{name}' does not exist")
        return std

    # ----- read access -------------------------------------------------------
    def station_names(self) -> list:
        return list(self._stations.keys())

    def station_lines(self) -> dict:
        """Return a copy of the mapping station name -> list of lines."""
        return {name: list(lines) for name, lines in self._stations.items()}

    def get_lines(self, name) -> list:
        """Return the lines serving a station (empty list if the station is unknown)."""
        std = self.standardize_name(name)
        if std is None:
            return []
        return list(self._stations[std])

    def is_transfer_station(self, name) -> bool:
        return len(self.get_lines(name)) > 1

    def transfer_stations(self) -> list:
        return [name for name in self._stations if len(self._stations[name]) > 1]

    def line_names(self) -> list:
        """Return the sorted list of all line names in the network."""
        names = set()
        for lines in self._stations.values():
            names.update(lines)
        for conn in self._connections:
            names.add(conn["line"])
        return sorted(names)

    def line_stations(self, line) -> list:
        """Return the station names served by a line."""
        return [name for name, lines in self._stations.items() if line in lines]

    def connections(self) -> list:
        """Return a copy of the connection records."""
        return [dict(conn) for conn in self._connections]

    @property
    def undeclared_stations(self) -> list:
        """Stations referenced by connections but missing from the station list."""
        return sorted(self._undeclared)

    def connected_components(self) -> list:
        """Return the connected components as lists of station names."""
        seen = set()
        components = []
        for number in self.graph.vertices():
            if number in seen:
                continue
            stack = [number]
            seen.add(number)
            component = []
            while stack:
                cur = stack.pop()
                component.append(self.number_to_name[cur])
                for edge in self.graph.adj(cur):
                    nxt = edge.other(cur)
                    if nxt not in seen:
                        seen.add(nxt)
                        stack.append(nxt)
            components.append(component)
        return components

    # ----- data updates ------------------------------------------------------
    def add_line(self, line_name, stops):
        """Add a new line.

        Args:
            line_name: Name of the new line (must not exist yet).
            stops: Ordered list of (station_name, distance_to_next_stop_m) pairs;
                the last station's distance is ignored and may be omitted, but
                each pair must still be a 2-tuple (name, distance) with
                distance > 0 for all but the last stop.

        Raises:
            ValueError: If the input is invalid.
        """
        line_name = " ".join(str(line_name).split())
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"line '{line_name}' already exists")
        if len(stops) < 2:
            raise ValueError("a line needs at least two stations")

        resolved = []
        for index, (name, distance) in enumerate(stops):
            if index < len(stops) - 1:
                if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                    raise ValueError(f"distance after station '{name}' must be a positive number")
            std = self.standardize_name(name)
            resolved.append((std if std is not None else " ".join(str(name).split()), distance))

        for (a, _), (b, _) in zip(resolved, resolved[1:]):
            if a == b:
                raise ValueError(f"consecutive duplicate station '{a}'")

        for name, _ in resolved:
            lst = self._stations.setdefault(name, [])
            if line_name not in lst:
                lst.append(line_name)
        for (a, dist), (b, _) in zip(resolved, resolved[1:]):
            self._connections.append({"source": a, "dest": b,
                                      "distance": dist, "line": line_name})
        self._undeclared = {n for n in self._undeclared if n in self._stations}
        self._rebuild()

    def modify_station(self, name, new_name=None, add_lines=None, remove_lines=None):
        """Rename a station and/or change its line affiliations.

        Raises:
            ValueError: If the station does not exist, the new name is taken,
                or a removed line is still used by a connection of the station.
        """
        std = self._require(name)
        target = " ".join(new_name.split()) if new_name else std
        if target != std and target in self._stations:
            raise ValueError(f"station '{target}' already exists")

        lines = list(self._stations[std])
        removed = set(remove_lines or [])
        for line in add_lines or []:
            if line not in lines:
                lines.append(line)
        lines = [line for line in lines if line not in removed]

        for conn in self._connections:
            if conn["line"] in removed and std in (conn["source"], conn["dest"]):
                raise ValueError(f"line '{conn['line']}' is still used by a connection of '{std}'")

        new_stations = {}
        for key, value in self._stations.items():
            if key == std:
                new_stations[target] = lines
            else:
                new_stations[key] = value
        self._stations = new_stations
        if target != std:
            for conn in self._connections:
                if conn["source"] == std:
                    conn["source"] = target
                if conn["dest"] == std:
                    conn["dest"] = target
            if std in self._undeclared:
                self._undeclared.discard(std)
                self._undeclared.add(target)
        self._rebuild()

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance of the connection(s) between two adjacent stations.

        Raises:
            ValueError: If no matching connection exists or distance is invalid.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("distance must be a positive number of meters")
        a = self._require(station_a)
        b = self._require(station_b)
        matches = [conn for conn in self._connections
                   if {conn["source"], conn["dest"]} == {a, b}
                   and (line is None or conn["line"] == line)]
        if not matches:
            raise ValueError(f"no connection between '{a}' and '{b}'")
        for conn in matches:
            conn["distance"] = distance
        self._rebuild()
