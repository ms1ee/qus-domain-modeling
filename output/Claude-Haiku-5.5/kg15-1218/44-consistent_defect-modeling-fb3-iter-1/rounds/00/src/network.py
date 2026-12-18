"""Subway network model: data management, graph construction and route planning.

``SubwayNetwork`` loads the station and connection data, maintains the
weighted directed graph, resolves user-typed station names, plans routes
through ``pathfinding.ShortestPath`` and computes fares and travel times.
It also offers data update operations (new lines, station edits, distance
updates).
"""

import difflib
import re

from data_loader import DATA_FILE_PATH, load_subway_data
from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge, Graph
from pathfinding import PathfindingConfig, ShortestPath

# Minimum similarity ratio for matching an unknown station name to a known one.
NAME_MATCH_CUTOFF = 0.4


class StationNotFoundError(Exception):
    """Raised when a station name cannot be matched to any known station."""


class PathNotFoundError(Exception):
    """Raised when no route exists between two stations under the given constraints."""


def _normalize_name(name):
    """Normalize a station name for loose comparison."""
    return re.sub(r"\s+", "", str(name)).lower().removesuffix("站")


def _build_segments(names, edges):
    """Group consecutive edges that share a line into travel segments."""
    segments = []
    for index, edge in enumerate(edges):
        if not segments or segments[-1]["line"] != edge.line:
            segments.append({
                "line": edge.line,
                "start": names[index],
                "end": names[index + 1],
                "stations": [names[index], names[index + 1]],
                "distance_meters": edge.distance,
            })
        else:
            segment = segments[-1]
            segment["end"] = names[index + 1]
            segment["stations"].append(names[index + 1])
            segment["distance_meters"] += edge.distance
    return segments


class RouteResult:
    """The result of a planned route, consumed by the report generator."""

    def __init__(self, start, end, mode, max_transfers, preferred_lines, path, edges,
                 segments, transfers, distance_meters, transfer_count, fare,
                 estimated_time_minutes):
        self.start = start
        self.end = end
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines)
        self.path = list(path)
        self.edges = list(edges)
        self.segments = list(segments)
        self.transfers = list(transfers)
        self.distance_meters = distance_meters
        self.transfer_count = transfer_count
        self.fare = fare
        self.estimated_time_minutes = estimated_time_minutes

    @property
    def lines(self):
        """Ordered list of unique line names used by the route."""
        ordered = []
        for segment in self.segments:
            if segment["line"] not in ordered:
                ordered.append(segment["line"])
        return ordered


class SubwayNetwork:
    """The Beijing Subway network: stations, connections, lines and graph."""

    def __init__(self, data=None, data_path=None):
        """Create the network.

        Args:
            data: Optional already-loaded dataset dict. If None, the dataset is
                loaded from ``data_path`` (default ``DATA_FILE_PATH``).
            data_path: Optional path of the JSON dataset.
        """
        if data is None:
            data_path = data_path or DATA_FILE_PATH
            data = load_subway_data(data_path)
            self.data_source = data_path
        else:
            self.data_source = "<memory>"

        self.name = data.get("name", "Beijing Subway")
        self.station_names = []          # ordered official station names
        self.station_lines = {}          # name -> list of line names
        self.station_number = {}         # name -> integer station number
        self.number_to_name = {}         # integer station number -> name
        self.connections = []            # list of dicts with name-based connections
        self.line_stations = {}          # line name -> ordered list of station names
        self.undeclared_stations = set() # names used by connections but not in stations
        self.graph = Graph()

        self._load(data)
        self._rebuild()

    # ------------------------------------------------------------------ loading

    def _load(self, data):
        """Populate the name-based station and connection tables from raw data."""
        for station in data.get("stations", []):
            name = str(station["name"]).strip()
            if name not in self.station_lines:
                self.station_names.append(name)
                self.station_lines[name] = []
            for line in station.get("lines", []):
                line = str(line)
                if line not in self.station_lines[name]:
                    self.station_lines[name].append(line)

        for conn in data.get("connections", []):
            source = str(conn["source"]).strip()
            dest = str(conn["dest"]).strip()
            line = str(conn["line"])
            distance = int(conn["distance"])
            for name in (source, dest):
                if name not in self.station_lines:
                    self.station_names.append(name)
                    self.station_lines[name] = []
                    self.undeclared_stations.add(name)
            self.connections.append({
                "source": source,
                "dest": dest,
                "distance": distance,
                "line": line,
            })

    def _rebuild(self):
        """Recompute station numbers, the graph and the line index from the tables."""
        self.station_number = {name: idx for idx, name in enumerate(self.station_names)}
        self.number_to_name = {idx: name for name, idx in self.station_number.items()}

        self.graph = Graph()
        for name in self.station_names:
            self.graph.add_node(self.station_number[name])
            self.graph.set_station_lines(name, self.station_lines[name])

        self.line_stations = {}
        listed = {(c["source"], c["dest"]) for c in self.connections}
        added = set()

        for conn in self.connections:
            source = self.station_number[conn["source"]]
            dest = self.station_number[conn["dest"]]
            line = conn["line"]
            distance = conn["distance"]

            self._add_edge_once(source, dest, distance, line, added)
            # Bidirectional travel: add the reverse direction when it is not listed.
            if (conn["dest"], conn["source"]) not in listed:
                self._add_edge_once(dest, source, distance, line, added)

            for name in (conn["source"], conn["dest"]):
                stations = self.line_stations.setdefault(line, [])
                if name not in stations:
                    stations.append(name)

    def _add_edge_once(self, source, dest, distance, line, added):
        """Add an edge unless an identical edge was already added."""
        key = (source, dest, line)
        if key in added:
            return
        added.add(key)
        self.graph.add_edge(Edge(source, dest, distance, line))

    # ------------------------------------------------------------ query helpers

    def line_names(self):
        """Return the sorted list of all line names in the network."""
        names = set(self.line_stations)
        for lines in self.station_lines.values():
            names.update(lines)
        return sorted(names)

    def resolve_station(self, query):
        """Resolve a user-typed station name to an official station name.

        Exact, normalized (whitespace, case and the '站' suffix ignored) and
        nearest-match lookups are attempted in that order.

        Returns:
            tuple: ``(official_name, is_exact_match)``.

        Raises:
            StationNotFoundError: If the name is empty or no station is similar enough.
        """
        text = (query or "").strip()
        if not text:
            raise StationNotFoundError("station name is empty")
        if text in self.station_number:
            return text, True

        normalized = {}
        for name in self.station_names:
            normalized.setdefault(_normalize_name(name), name)
        key = _normalize_name(text)
        if key in normalized:
            return normalized[key], True

        matches = difflib.get_close_matches(text, self.station_names, n=1, cutoff=NAME_MATCH_CUTOFF)
        if matches:
            return matches[0], False
        raise StationNotFoundError(f"station '{text}' does not exist")

    def _transfer_points(self, names, edges):
        """Describe every station where the route changes line."""
        transfers = []
        for index in range(1, len(edges)):
            previous, current = edges[index - 1], edges[index]
            if previous.line != current.line:
                station = names[index]
                transfers.append({
                    "station": station,
                    "from_line": previous.line,
                    "to_line": current.line,
                    "lines": list(self.station_lines.get(station, [])),
                })
        return transfers

    def plan_route(self, start_query, end_query, config=None):
        """Plan the optimal route between two stations.

        Args:
            start_query: Starting station name (may be approximate).
            end_query: Ending station name (may be approximate).
            config: ``PathfindingConfig`` describing mode and constraints.

        Returns:
            RouteResult: The planned route with fare and time estimates.

        Raises:
            StationNotFoundError: If a station name cannot be resolved.
            ValueError: If the start and end stations are identical.
            PathNotFoundError: If no route satisfies the constraints.
            RuntimeError: If the fare calculation fails.
        """
        config = config if config is not None else PathfindingConfig()
        start, _ = self.resolve_station(start_query)
        end, _ = self.resolve_station(end_query)
        if start == end:
            raise ValueError("Starting station cannot be the same as the ending station")

        finder = ShortestPath(self.graph, self.station_number[start], config)
        target = self.station_number[end]
        if not finder.has_path_to(target):
            raise PathNotFoundError(
                f"no route found from '{start}' to '{end}' under the current settings"
            )

        numbers, edges = finder.path_with_edges(target)
        names = [self.number_to_name[number] for number in numbers]
        distance = sum(edge.distance for edge in edges)
        transfer_count = finder.get_transfer_count(target)
        segments = _build_segments(names, edges)
        transfers = self._transfer_points(names, edges)

        try:
            fare = Sum_money(distance)
        except Exception as exc:
            raise RuntimeError(f"fare calculation failed: {exc}") from exc
        estimated_time = calculate_estimated_time(distance, transfer_count)

        return RouteResult(
            start=start,
            end=end,
            mode=config.mode,
            max_transfers=config.max_transfers,
            preferred_lines=config.preferred_lines,
            path=names,
            edges=edges,
            segments=segments,
            transfers=transfers,
            distance_meters=distance,
            transfer_count=transfer_count,
            fare=fare,
            estimated_time_minutes=estimated_time,
        )

    # ------------------------------------------------------------ data updates

    def add_line(self, line_name, stations, distances):
        """Add a new line described by its ordered station list and segment distances.

        Args:
            line_name: Name of the new line (must not already exist).
            stations: Ordered list of station names (at least two).
            distances: List of positive integer distances (meters), one per consecutive pair.

        Raises:
            ValueError: On duplicate line names or invalid input.
        """
        if line_name in self.line_names():
            raise ValueError(f"line '{line_name}' already exists")
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise ValueError("distances must have one entry per consecutive station pair")
        for distance in distances:
            if int(distance) <= 0:
                raise ValueError("distances must be positive")

        for name in stations:
            name = str(name).strip()
            if name not in self.station_lines:
                self.station_names.append(name)
                self.station_lines[name] = []
            if line_name not in self.station_lines[name]:
                self.station_lines[name].append(line_name)

        for index, distance in enumerate(distances):
            self.connections.append({
                "source": str(stations[index]).strip(),
                "dest": str(stations[index + 1]).strip(),
                "distance": int(distance),
                "line": line_name,
            })
        self._rebuild()

    def modify_station(self, name, new_name=None, add_lines=None, remove_lines=None):
        """Rename a station and/or change its line affiliations.

        Raises:
            StationNotFoundError: If the station does not exist.
            ValueError: If the new name is already used by another station.
        """
        if name not in self.station_lines:
            raise StationNotFoundError(f"station '{name}' does not exist")
        target = name
        if new_name and new_name != name:
            if new_name in self.station_lines:
                raise ValueError(f"station '{new_name}' already exists")
            index = self.station_names.index(name)
            self.station_names[index] = new_name
            self.station_lines[new_name] = self.station_lines.pop(name)
            for conn in self.connections:
                if conn["source"] == name:
                    conn["source"] = new_name
                if conn["dest"] == name:
                    conn["dest"] = new_name
            target = new_name

        lines = self.station_lines[target]
        for line in add_lines or []:
            if line not in lines:
                lines.append(line)
        for line in remove_lines or []:
            if line in lines:
                lines.remove(line)
        self._rebuild()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection between two adjacent stations.

        Both listed directions of the pair are updated when present.

        Raises:
            ValueError: If no matching connection exists or the distance is invalid.
        """
        if int(distance) <= 0:
            raise ValueError("distance must be positive")
        updated = 0
        for conn in self.connections:
            pair = (conn["source"], conn["dest"])
            reverse = (conn["dest"], conn["source"])
            if (pair == (source, dest) or reverse == (source, dest)) and (line is None or conn["line"] == line):
                conn["distance"] = int(distance)
                updated += 1
        if updated == 0:
            raise ValueError(f"no connection between '{source}' and '{dest}'")
        self._rebuild()
