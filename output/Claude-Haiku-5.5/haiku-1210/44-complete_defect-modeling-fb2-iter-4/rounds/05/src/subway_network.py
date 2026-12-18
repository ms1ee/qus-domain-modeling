"""Subway network model: station mapping, graph construction and data updates."""
import unicodedata

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from models import Edge, Graph


def normalize_station_name(name):
    """Standardise a station or line name (Unicode NFKC, trimmed, single spaces)."""
    if name is None:
        return ""
    text = unicodedata.normalize("NFKC", str(name))
    return " ".join(text.split())


def _coerce_distance(value):
    """Validate that a distance is numeric and return it."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"distance must be numeric, got {value!r}")
    return value


class SubwayNetwork:
    """Beijing Subway network loaded from the dataset file.

    Responsibilities:
      * keep the station and connection records (the data source);
      * assign station numbers and build the weighted undirected graph;
      * expose station/line queries and data update operations.
    """

    def __init__(self, data_source_path=None, data=None):
        self.name = "Beijing Subway"
        self.data_source_path = data_source_path or DATA_FILE_PATH
        if data is None:
            data = load_subway_data(self.data_source_path)
        self._stations = []        # list of {"name": str, "lines": [str]}
        self._connections = []     # list of {"source", "dest", "distance", "line"}
        self._ingest(data)
        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()
        self._lines_by_name = {}
        self._build()

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------
    def _ingest(self, data):
        """Normalise raw dataset records into internal structures."""
        index = {}
        for raw in data.get("stations", []):
            if not isinstance(raw, dict):
                raise ValueError("every station entry must be a JSON object")
            name = normalize_station_name(raw.get("name"))
            if not name:
                raise ValueError("station entry without a name")
            entry = index.get(name)
            if entry is None:
                entry = {"name": name, "lines": []}
                index[name] = entry
                self._stations.append(entry)
            for line in raw.get("lines", []):
                line = normalize_station_name(line)
                if line and line not in entry["lines"]:
                    entry["lines"].append(line)

        for raw in data.get("connections", []):
            if not isinstance(raw, dict):
                raise ValueError("every connection entry must be a JSON object")
            self._connections.append({
                "source": normalize_station_name(raw.get("source")),
                "dest": normalize_station_name(raw.get("dest")),
                "distance": _coerce_distance(raw.get("distance")),
                "line": normalize_station_name(raw.get("line")),
            })

    def _build(self):
        """(Re)build station numbering and the weighted graph."""
        self.station_to_number = {}
        self.number_to_name = {}
        self._lines_by_name = {}
        self.graph = Graph()

        for entry in self._stations:
            number = len(self.station_to_number)
            name = entry["name"]
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self._lines_by_name[name] = list(entry["lines"])
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, entry["lines"])

        for conn in self._connections:
            src = self.station_to_number.get(conn["source"])
            dst = self.station_to_number.get(conn["dest"])
            if src is None or dst is None:
                continue  # reported by the integrity checker
            self.graph.add_edge(Edge(src, dst, conn["distance"], conn["line"]))

    def _find_station_entry(self, name):
        for entry in self._stations:
            if entry["name"] == name:
                return entry
        return None

    # ------------------------------------------------------------------
    # Query API
    # ------------------------------------------------------------------
    def station_names(self):
        """All station names in data order."""
        return list(self.station_to_number.keys())

    def has_station(self, name):
        """Return True if the standardised ``name`` is a known station."""
        return normalize_station_name(name) in self.station_to_number

    def get_station_number(self, name):
        """Return the station number for ``name``; raises KeyError if unknown."""
        return self.station_to_number[normalize_station_name(name)]

    def get_station_name(self, number):
        """Return the station name for ``number``; raises KeyError if unknown."""
        return self.number_to_name[number]

    def get_station_lines(self, name):
        """Return a copy of the lines serving station ``name``."""
        key = normalize_station_name(name)
        if key not in self._lines_by_name:
            raise KeyError(name)
        return list(self._lines_by_name[key])

    def is_transfer_station(self, name):
        """True if the station is served by more than one line."""
        return len(self.get_station_lines(name)) > 1

    def transfer_stations(self):
        """Names of all transfer (multi-line) stations."""
        return [name for name in self.station_names() if self.is_transfer_station(name)]

    def line_names(self):
        """Sorted names of all lines appearing in the network."""
        names = set()
        for entry in self._stations:
            names.update(entry["lines"])
        for conn in self._connections:
            if conn["line"]:
                names.add(conn["line"])
        return sorted(names)

    def get_line_sequence(self, line_name):
        """Ordered station names of ``line_name`` obtained by walking its connections."""
        line_name = normalize_station_name(line_name)
        adjacency = {}
        for conn in self._connections:
            if conn["line"] != line_name:
                continue
            adjacency.setdefault(conn["source"], []).append(conn["dest"])
            adjacency.setdefault(conn["dest"], []).append(conn["source"])
        if not adjacency:
            return []
        start = next((n for n, nbrs in adjacency.items() if len(nbrs) == 1),
                     next(iter(adjacency)))
        sequence = [start]
        visited = {start}
        current = start
        while True:
            following = [n for n in adjacency[current] if n not in visited]
            if not following:
                break
            current = following[0]
            visited.add(current)
            sequence.append(current)
        return sequence

    @property
    def connections(self):
        """Copies of all connection records."""
        return [dict(conn) for conn in self._connections]

    def stations(self):
        """Copies of all station records ({"name", "lines"})."""
        return [{"name": e["name"], "lines": list(e["lines"])} for e in self._stations]

    def get_distance(self, station_a, station_b):
        """Distance of the connection between two stations (first match), or None."""
        a = normalize_station_name(station_a)
        b = normalize_station_name(station_b)
        for conn in self._connections:
            if {conn["source"], conn["dest"]} == {a, b}:
                return conn["distance"]
        return None

    # ------------------------------------------------------------------
    # Data update API
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line with ordered ``station_names`` and per-segment ``distances``."""
        line_name = normalize_station_name(line_name)
        names = [normalize_station_name(n) for n in station_names]
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"line '{line_name}' already exists")
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("distances must contain one value per adjacent station pair")
        for distance in distances:
            _coerce_distance(distance)
            if distance <= 0:
                raise ValueError("distances must be positive")

        for name in names:
            entry = self._find_station_entry(name)
            if entry is None:
                self._stations.append({"name": name, "lines": [line_name]})
            elif line_name not in entry["lines"]:
                entry["lines"].append(line_name)

        for i, distance in enumerate(distances):
            self._connections.append({
                "source": names[i],
                "dest": names[i + 1],
                "distance": distance,
                "line": line_name,
            })
        self._build()

    def update_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list."""
        old = normalize_station_name(old_name)
        entry = self._find_station_entry(old)
        if entry is None:
            raise KeyError(f"station '{old}' does not exist")
        if new_name is not None:
            new = normalize_station_name(new_name)
            if not new:
                raise ValueError("new station name must not be empty")
            if new != old:
                if self._find_station_entry(new) is not None:
                    raise ValueError(f"station '{new}' already exists")
                entry["name"] = new
                for conn in self._connections:
                    if conn["source"] == old:
                        conn["source"] = new
                    if conn["dest"] == old:
                        conn["dest"] = new
        if lines is not None:
            unique = []
            for line in lines:
                line = normalize_station_name(line)
                if line and line not in unique:
                    unique.append(line)
            entry["lines"] = unique
        self._build()

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance of connection(s) between two adjacent stations.

        Returns the number of connection records updated.
        """
        a = normalize_station_name(station_a)
        b = normalize_station_name(station_b)
        _coerce_distance(distance)
        if distance <= 0:
            raise ValueError("distance must be positive")
        matches = [c for c in self._connections
                   if {c["source"], c["dest"]} == {a, b}
                   and (line is None or c["line"] == normalize_station_name(line))]
        if not matches:
            raise KeyError(f"no connection between '{a}' and '{b}'")
        for conn in matches:
            conn["distance"] = distance
        self._build()
        return len(matches)

    def to_dict(self):
        """Return the network in the dataset file format."""
        return {"stations": self.stations(), "connections": self.connections}

    def save(self, path=None):
        """Persist the current network to ``path`` (defaults to the source path)."""
        save_subway_data(self.to_dict(), path or self.data_source_path)
