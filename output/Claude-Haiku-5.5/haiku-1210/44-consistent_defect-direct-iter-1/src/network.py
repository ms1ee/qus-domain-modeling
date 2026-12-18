"""Subway network model and data management.

``SubwayNetwork`` owns the raw station and connection records, builds the
``models.Graph`` with integer station numbers, and provides name resolution
and data update operations (adding lines, modifying stations, updating
distances). Every update rebuilds the graph so that it stays consistent with
the stored records.
"""

import difflib

from data_loader import DATA_FILE_PATH, load_subway_data
from errors import DataError, LogicError, StationNotFoundError
from models import Edge, Graph

#: Minimum difflib similarity for an unknown name to be matched to a station.
FUZZY_MATCH_CUTOFF = 0.6


def _normalize(text):
    """Normalize a station name for comparison (case, spaces, trailing '站')."""
    key = text.strip().replace(" ", "").replace("\u3000", "").lower()
    if len(key) > 1 and key.endswith("站"):
        key = key[:-1]
    return key


def _coerce_distance(value):
    """Validate a distance in meters and return it as an int."""
    if isinstance(value, bool):
        raise LogicError("distance must be a positive integer number of meters")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int) or value <= 0:
        raise LogicError("distance must be a positive integer number of meters")
    return value


class SubwayNetwork:
    """In-memory Beijing Subway network with graph and data management."""

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        self._declared = {}          # station name -> declared lines (ordered)
        self._connections = []       # list of dicts: source, dest, distance, line
        self._station_lines = {}     # station name -> all lines serving it
        self.graph = None
        self.station_to_number = {}
        self.number_to_station = []
        self._normalized = {}
        self._parse(data)
        self._rebuild()

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network from the JSON dataset at ``path``."""
        return cls(load_subway_data(path))

    # ----- construction ------------------------------------------------------
    def _parse(self, data):
        for entry in data.get("stations", []):
            if not isinstance(entry, dict):
                raise DataError("each station entry must be an object")
            name = entry.get("name")
            if not isinstance(name, str) or not name.strip():
                raise DataError("station entries must have a non-empty 'name'")
            name = name.strip()
            bucket = self._declared.setdefault(name, [])
            for line in entry.get("lines", []) or []:
                if line not in bucket:
                    bucket.append(line)

        for conn in data.get("connections", []):
            try:
                source = conn["source"]
                dest = conn["dest"]
                distance = conn["distance"]
                line = conn["line"]
            except (KeyError, TypeError) as exc:
                raise DataError(f"malformed connection record: {conn!r}") from exc
            try:
                distance = int(distance)
            except (TypeError, ValueError) as exc:
                raise DataError(f"connection distance must be numeric: {conn!r}") from exc
            self._connections.append(
                {"source": source, "dest": dest, "distance": distance, "line": line}
            )

    def _rebuild(self):
        """Recompute station numbering, station lines, graph and name index."""
        names = []
        seen = set()

        def add_name(name):
            if name not in seen:
                seen.add(name)
                names.append(name)

        for name in self._declared:
            add_name(name)
        for conn in self._connections:
            add_name(conn["source"])
            add_name(conn["dest"])

        station_lines = {name: [] for name in names}
        for name in names:
            for line in self._declared.get(name, []):
                if line not in station_lines[name]:
                    station_lines[name].append(line)
        for conn in self._connections:
            for name in (conn["source"], conn["dest"]):
                if conn["line"] not in station_lines[name]:
                    station_lines[name].append(conn["line"])

        graph = Graph()
        station_to_number = {}
        number_to_station = []
        for name in names:
            number = len(number_to_station)
            number_to_station.append(name)
            station_to_number[name] = number
            graph.add_node(number)
            graph.set_station_lines(name, station_lines[name])

        for conn in self._connections:
            graph.add_edge(
                Edge(
                    station_to_number[conn["source"]],
                    station_to_number[conn["dest"]],
                    conn["distance"],
                    conn["line"],
                )
            )

        self.graph = graph
        self.station_to_number = station_to_number
        self.number_to_station = number_to_station
        self._station_lines = station_lines
        self._normalized = {}
        for name in names:
            self._normalized.setdefault(_normalize(name), name)

    # ----- queries -----------------------------------------------------------
    def station_names(self):
        """Return all station names (declared or referenced) sorted."""
        return sorted(self.station_to_number)

    def declared_station_names(self):
        """Return names listed in the stations section of the dataset."""
        return list(self._declared)

    def declared_lines(self, name):
        """Return the lines declared for a station in the stations section."""
        return list(self._declared.get(name, []))

    def has_station(self, name):
        """Return True if ``name`` is an exact station name in the network."""
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number for an exact station name."""
        try:
            return self.station_to_number[name]
        except KeyError as exc:
            raise StationNotFoundError(name) from exc

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def station_lines(self, name):
        """Return all lines serving a station."""
        return list(self._station_lines.get(name, []))

    def connections(self):
        """Return copies of all connection records."""
        return [dict(conn) for conn in self._connections]

    def line_names(self):
        """Return the sorted names of all lines in the network."""
        names = set()
        for lines in self._station_lines.values():
            names.update(lines)
        return sorted(names)

    def stations_on_line(self, line):
        """Return the stations served by ``line`` in order of appearance."""
        ordered = []
        seen = set()
        for conn in self._connections:
            if conn["line"] != line:
                continue
            for name in (conn["source"], conn["dest"]):
                if name not in seen:
                    seen.add(name)
                    ordered.append(name)
        return ordered

    def transfer_stations(self):
        """Return names of stations served by more than one line."""
        return [name for name in self.station_names() if len(self._station_lines[name]) > 1]

    def resolve_station(self, query, role="Starting"):
        """Resolve a user-supplied name to an official station name.

        Matching is case-insensitive and ignores spaces and a trailing '站'.
        If there is no exact match, the nearest name by string similarity is
        used when it is similar enough.

        Returns:
            tuple: ``(official_name, exact_match)``.

        Raises:
            StationNotFoundError: If no station is close enough to ``query``.
        """
        if query is None:
            raise StationNotFoundError("", role)
        key = _normalize(str(query))
        if not key:
            raise StationNotFoundError(str(query), role)
        if key in self._normalized:
            return self._normalized[key], True
        matches = difflib.get_close_matches(
            key, list(self._normalized), n=1, cutoff=FUZZY_MATCH_CUTOFF
        )
        if matches:
            return self._normalized[matches[0]], False
        raise StationNotFoundError(str(query), role)

    # ----- data management ---------------------------------------------------
    def add_line(self, line, station_names, distances):
        """Add a new line as a chain of stations.

        Args:
            line: Name of the new line (must not already exist).
            station_names: Ordered station names (at least two, unique).
            distances: Distances in meters between consecutive stations.
                Each segment is added in both directions.

        Raises:
            LogicError: If the input is invalid.
        """
        line = (line or "").strip()
        if not line:
            raise LogicError("line name must not be empty")
        if line in self.line_names():
            raise LogicError(f"line '{line}' already exists")
        names = [str(name).strip() for name in station_names]
        if len(names) < 2:
            raise LogicError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise LogicError("station names on a line must be unique")
        if len(distances) != len(names) - 1:
            raise LogicError("exactly one distance is required per adjacent station pair")
        coerced = [_coerce_distance(d) for d in distances]

        for name in names:
            bucket = self._declared.setdefault(name, [])
            if line not in bucket:
                bucket.append(line)
        for index, distance in enumerate(coerced):
            a, b = names[index], names[index + 1]
            self._connections.append({"source": a, "dest": b, "distance": distance, "line": line})
            self._connections.append({"source": b, "dest": a, "distance": distance, "line": line})
        self._rebuild()

    def modify_station(self, name, new_name=None, add_lines=None, remove_lines=None):
        """Rename a station and/or change the lines it is declared to serve.

        Args:
            name: Existing station name (fuzzy matching is applied).
            new_name: Optional new official name.
            add_lines: Optional iterable of lines to add.
            remove_lines: Optional iterable of lines to remove.

        Raises:
            StationNotFoundError: If the station does not exist.
            LogicError: If the new name is already used.
        """
        old = self.resolve_station(name, "Starting")[0]

        if new_name is not None and new_name.strip() and new_name.strip() != old:
            target = new_name.strip()
            if target in self.station_to_number or target in self._declared:
                raise LogicError(f"station '{target}' already exists")
            self._declared[target] = self._declared.pop(old, [])
            for conn in self._connections:
                if conn["source"] == old:
                    conn["source"] = target
                if conn["dest"] == old:
                    conn["dest"] = target
            old = target

        bucket = self._declared.setdefault(old, [])
        for line in add_lines or []:
            if line not in bucket:
                bucket.append(line)
        for line in remove_lines or []:
            if line in bucket:
                bucket.remove(line)
        self._rebuild()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two adjacent stations (both directions).

        Args:
            source: Name of one station of the pair.
            dest: Name of the other station of the pair.
            distance: New distance in meters.
            line: Optional line restriction for the update.

        Raises:
            LogicError: If no matching connection exists or the distance is invalid.
        """
        value = _coerce_distance(distance)
        matched = 0
        for conn in self._connections:
            same_pair = (conn["source"] == source and conn["dest"] == dest) or (
                conn["source"] == dest and conn["dest"] == source
            )
            if same_pair and (line is None or conn["line"] == line):
                conn["distance"] = value
                matched += 1
        if matched == 0:
            raise LogicError(f"no connection between '{source}' and '{dest}'")
        self._rebuild()
