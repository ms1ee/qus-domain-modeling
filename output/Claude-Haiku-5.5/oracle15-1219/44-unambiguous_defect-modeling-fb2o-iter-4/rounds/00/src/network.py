"""Subway network management: model building, station lookup, routing and
data update operations (add line, modify station, update distance).
"""

import copy
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge, Graph, normalize_line_name, normalize_station_name
from pathfinding import PathfindingConfig, ShortestPath


class StationNotFoundError(Exception):
    """Raised when a station name cannot be resolved to an official station."""

    def __init__(self, query, suggestions=None):
        self.query = query
        self.suggestions = list(suggestions or [])
        super().__init__(f"station '{query}' does not exist")


@dataclass
class RouteResult:
    """Result of a passenger route query."""

    start: str
    end: str
    mode: str
    station_names: List[str]
    edges: List[Edge]
    total_distance_meters: float
    transfer_count: int
    lines: List[str]
    transfer_stations: List[dict] = field(default_factory=list)
    fare_yuan: int = 0
    estimated_time_minutes: float = 0.0


class SubwayNetwork:
    """Holds the subway dataset, its graph model and supports updates."""

    def __init__(self, data=None, data_path=DATA_FILE_PATH):
        self._data_path = data_path
        source = data if data is not None else load_subway_data(data_path)
        self._data = copy.deepcopy(source)
        self.graph = Graph()
        self.station_to_number: Dict[str, int] = {}
        self.number_to_name: Dict[int, str] = {}
        self.invalid_connections: List[dict] = []
        self._station_order: List[str] = []
        self._name_index: Dict[str, str] = {}
        self.build()

    # ----- model building --------------------------------------------------
    def build(self):
        """(Re)build the graph and lookup tables from the raw dataset."""
        stations = self._data.get("stations", [])
        connections = self._data.get("connections", [])

        lines_by_name: Dict[str, List[str]] = {}
        order: List[str] = []

        def ensure(name):
            if name not in lines_by_name:
                lines_by_name[name] = []
                order.append(name)
            return lines_by_name[name]

        def add_line(name, line):
            bucket = ensure(name)
            if line and line not in bucket:
                bucket.append(line)

        for station in stations:
            name = station.get("name")
            if not name:
                continue
            ensure(name)
            for line in station.get("lines", []):
                add_line(name, line)
        for conn in connections:
            for end in (conn.get("source"), conn.get("dest")):
                if end:
                    add_line(end, conn.get("line"))

        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_name = {}
        for number, name in enumerate(order):
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.set_station_lines(name, lines_by_name[name])
            self.graph.add_node(number)

        self.invalid_connections = []
        for conn in connections:
            src = conn.get("source")
            dst = conn.get("dest")
            if src not in self.station_to_number or dst not in self.station_to_number:
                self.invalid_connections.append(conn)
                continue
            s_num = self.station_to_number[src]
            d_num = self.station_to_number[dst]
            if s_num == d_num:
                self.invalid_connections.append(conn)
                continue
            try:
                self.graph.add_edge(Edge(s_num, d_num, conn.get("distance"), conn.get("line")))
            except (TypeError, ValueError):
                self.invalid_connections.append(conn)

        self._station_order = order
        self._name_index = {}
        for name in order:
            self._name_index.setdefault(normalize_station_name(name), name)

    # ----- lookups ---------------------------------------------------------
    def station_names(self):
        """Return all official station names in network order."""
        return list(self._station_order)

    def line_names(self):
        """Return the sorted list of all line names in the network."""
        lines = set()
        for line_list in self.graph.station_lines.values():
            lines.update(line_list)
        return sorted(lines)

    def station_lines(self, name):
        """Return the lines serving the station called ``name``."""
        canonical = self.resolve_station(name)
        return list(self.graph.station_lines.get(canonical, []))

    def is_transfer_station(self, name):
        """A station is an interchange when it serves more than one line."""
        return len(self.graph.station_lines.get(name, [])) > 1

    def transfer_stations(self):
        """Return names of all interchange stations."""
        return [name for name in self._station_order if self.is_transfer_station(name)]

    def suggest_stations(self, text, limit=5):
        """Return up to ``limit`` station names containing the query text."""
        key = normalize_station_name(text)
        if not key:
            return []
        hits = [name for name in self._station_order if key in normalize_station_name(name)]
        return hits[:limit]

    def resolve_station(self, text):
        """Standardise a user-supplied station name to the official name.

        Raises StationNotFoundError when no station matches.
        """
        raw = "" if text is None else str(text).strip()
        if raw and raw in self.station_to_number:
            return raw
        key = normalize_station_name(raw)
        if key and key in self._name_index:
            return self._name_index[key]
        raise StationNotFoundError(raw, self.suggest_stations(raw))

    # ----- routing ---------------------------------------------------------
    def route(self, start, end, config=None):
        """Compute the route between two stations and build a RouteResult."""
        config = config if config is not None else PathfindingConfig()
        start_name = self.resolve_station(start)
        end_name = self.resolve_station(end)
        if start_name == end_name:
            raise ValueError("Starting station cannot be the same as the ending station")

        source = self.station_to_number[start_name]
        target = self.station_to_number[end_name]
        search = ShortestPath(self.graph, source, config)
        numbers, edges = search.path_with_edges(target)
        transfer_count = search.get_transfer_count(target)

        station_names = [self.number_to_name[n] for n in numbers]
        total = sum(edge.distance for edge in edges)
        fare = Sum_money(total)
        minutes = calculate_estimated_time(total, transfer_count)

        lines: List[str] = []
        for edge in edges:
            if edge.line not in lines:
                lines.append(edge.line)

        transfers = []
        for i in range(1, len(edges)):
            if edges[i - 1].line != edges[i].line:
                transfers.append({
                    "station": station_names[i],
                    "from_line": edges[i - 1].line,
                    "to_line": edges[i].line,
                })

        return RouteResult(
            start=start_name,
            end=end_name,
            mode=config.mode,
            station_names=station_names,
            edges=edges,
            total_distance_meters=total,
            transfer_count=transfer_count,
            lines=lines,
            transfer_stations=transfers,
            fare_yuan=fare,
            estimated_time_minutes=minutes,
        )

    # ----- data management -------------------------------------------------
    def data_snapshot(self):
        """Return a deep copy of the raw dataset dictionary."""
        return copy.deepcopy(self._data)

    def add_line(self, line_name, station_names, distances_meters):
        """Add a new line given its ordered station names and segment distances."""
        line = str(line_name).strip()
        if not line:
            raise ValueError("line name must not be empty")
        existing_lines = {normalize_line_name(name) for name in self.line_names()}
        if normalize_line_name(line) in existing_lines:
            raise ValueError(f"line '{line}' already exists")

        names = [str(name).strip() for name in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances_meters) != len(names) - 1:
            raise ValueError("number of distances must equal number of stations minus one")
        if len({normalize_station_name(n) for n in names}) != len(names):
            raise ValueError("station names on a line must be unique")

        canonical = []
        for name in names:
            try:
                canonical.append(self.resolve_station(name))
            except StationNotFoundError:
                canonical.append(name)

        stations = self._data.setdefault("stations", [])
        index = {station.get("name"): station for station in stations}
        for name in canonical:
            entry = index.get(name)
            if entry is None:
                entry = {"name": name, "lines": []}
                stations.append(entry)
                index[name] = entry
            if line not in entry.setdefault("lines", []):
                entry["lines"].append(line)

        connections = self._data.setdefault("connections", [])
        for first, second, distance in zip(canonical, canonical[1:], distances_meters):
            value = _validate_distance(distance)
            connections.append({"source": first, "dest": second, "distance": value, "line": line})

        self.build()

    def modify_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or the lines it serves."""
        canonical = self.resolve_station(name)
        stations = self._data.setdefault("stations", [])
        entry = next((s for s in stations if s.get("name") == canonical), None)
        if entry is None:
            entry = {"name": canonical, "lines": []}
            stations.append(entry)

        if lines is not None:
            entry["lines"] = [str(line).strip() for line in lines if str(line).strip()]

        if new_name is not None and str(new_name).strip() and str(new_name).strip() != canonical:
            target = str(new_name).strip()
            if target in self.station_to_number:
                raise ValueError(f"station '{target}' already exists")
            entry["name"] = target
            for conn in self._data.get("connections", []):
                if conn.get("source") == canonical:
                    conn["source"] = target
                if conn.get("dest") == canonical:
                    conn["dest"] = target
        self.build()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of every connection between two stations.

        Returns the number of connections updated.
        """
        a = self.resolve_station(source)
        b = self.resolve_station(dest)
        value = _validate_distance(distance)
        matches = []
        for conn in self._data.get("connections", []):
            if {conn.get("source"), conn.get("dest")} != {a, b}:
                continue
            if line is not None and normalize_line_name(conn.get("line")) != normalize_line_name(line):
                continue
            matches.append(conn)
        if not matches:
            raise ValueError(f"no connection found between '{a}' and '{b}'")
        for conn in matches:
            conn["distance"] = value
        self.build()
        return len(matches)

    def save(self, path=None):
        """Persist the current dataset to a JSON file."""
        return save_subway_data(self._data, path or self._data_path)


def _validate_distance(distance):
    """Validate a distance in meters and return it as an int."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("distance must be a number of meters")
    if distance <= 0:
        raise ValueError("distance must be positive")
    return int(distance)
