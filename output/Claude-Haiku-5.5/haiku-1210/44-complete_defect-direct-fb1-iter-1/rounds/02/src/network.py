"""Subway network data management: stations, lines, connections and updates."""
import copy
import json
import os
from collections import deque

try:
    import data_loader
    from models import Edge, Graph
except ImportError:  # imported as part of the 'src' package
    from src import data_loader
    from src.models import Edge, Graph

# Representative stations of the main lines. Used by the data coverage check.
MAIN_LINE_REPRESENTATIVES = {
    "Line 1": ["苹果园", "四惠东"],
    "Line 2": ["西直门", "东直门"],
    "Line 4": ["圆明园", "公益西桥"],
    "Line 5": ["天通苑北", "北新桥"],
    "Line 6": ["草房", "潞城"],
    "Line 8": ["鼓楼大街", "朱辛庄"],
    "Line 10": ["巴沟", "芍药居"],
    "Line 13": ["回龙观", "立水桥"],
    "Line 14": ["张郭庄", "北京南站"],
    "Line 15": ["俸伯", "石门营"],
    "Changping Line": ["南邵", "昌平城"],
    "Yizhuang Line": ["宋家庄", "亦庄火车站"],
    "Fangshan Line": ["郭公庄", "良乡大学城"],
    "Airport Line": ["东直门", "首都机场"],
}

# Plausible bounds (meters) for a single inter-station distance.
MIN_REASONABLE_DISTANCE = 100
MAX_REASONABLE_DISTANCE = 10000


def _normalize_name(name):
    """Normalise a station name for lenient matching (case, spaces, trailing '站')."""
    text = name.strip().replace(" ", "").casefold()
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


def _validate_distance(distance):
    """Return distance as int after checking it is a positive integer."""
    if isinstance(distance, bool):
        raise ValueError("distance must be a positive integer (meters)")
    try:
        value = int(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError("distance must be a positive integer (meters)") from exc
    if value <= 0:
        raise ValueError("distance must be a positive integer (meters)")
    return value


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Stations are stored with their line affiliations; connections store the
    physical distance between adjacent stations on a line. The weighted graph
    (``self.graph``) is rebuilt whenever the data changes. Station numbers are
    assigned here (the Graph itself does not assign them).

    Attributes:
        stations: list of {"name": str, "lines": [str]}.
        connections: list of {"source", "dest", "distance", "line"} dicts.
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        graph: Graph instance built from the current data.
    """

    def __init__(self, data=None, data_path=None):
        if data is None:
            data = data_loader.load_subway_data(data_path or data_loader.DATA_FILE_PATH)
        self.stations = []
        self.connections = []
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self._load(data)
        self.rebuild_graph()

    # ------------------------------------------------------------------
    # Loading and graph construction
    # ------------------------------------------------------------------
    def _load(self, data):
        """Copy raw dataset content into internal structures."""
        index = {}
        for raw in data.get("stations", []):
            name = str(raw["name"]).strip()
            lines = [str(line) for line in raw.get("lines", [])]
            if name in index:
                # Merge duplicate station records.
                for line in lines:
                    if line not in index[name]["lines"]:
                        index[name]["lines"].append(line)
                continue
            entry = {"name": name, "lines": []}
            for line in lines:
                if line not in entry["lines"]:
                    entry["lines"].append(line)
            index[name] = entry
            self.stations.append(entry)

        for raw in data.get("connections", []):
            self.connections.append({
                "source": str(raw["source"]).strip(),
                "dest": str(raw["dest"]).strip(),
                "distance": int(raw["distance"]),
                "line": str(raw["line"]),
            })

    def rebuild_graph(self):
        """Recompute station numbers and rebuild the weighted graph."""
        ordered = []
        seen = set()
        for station in self.stations:
            if station["name"] not in seen:
                seen.add(station["name"])
                ordered.append(station["name"])
        for conn in self.connections:
            for key in ("source", "dest"):
                if conn[key] not in seen:
                    seen.add(conn[key])
                    ordered.append(conn[key])

        self.station_to_number = {name: idx for idx, name in enumerate(ordered)}
        self.number_to_station = {idx: name for name, idx in self.station_to_number.items()}

        graph = Graph()
        for number in self.number_to_station:
            graph.add_vertex(number)
        for station in self.stations:
            graph.set_station_lines(station["name"], station["lines"])
        for conn in self.connections:
            graph.add_edge(Edge(
                self.station_to_number[conn["source"]],
                self.station_to_number[conn["dest"]],
                conn["distance"],
                conn["line"],
            ))
        self.graph = graph

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def _entry(self, name):
        """Return the station record with the given exact name, or None."""
        for station in self.stations:
            if station["name"] == name:
                return station
        return None

    def _lines_of(self, name):
        """Return the registered lines of a station (empty list if unknown)."""
        entry = self._entry(name)
        return list(entry["lines"]) if entry else []

    def has_station(self, name):
        """Return True if a station with this exact name exists in the network."""
        return name in self.station_to_number

    def station_names(self):
        """Return all station names ordered by station number."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    def standardize_name(self, raw):
        """Map user input to the official station name.

        Matching is lenient: surrounding spaces, case, inner spaces and a
        trailing '站' are ignored. Returns None if no station matches.
        """
        if raw is None:
            return None
        text = raw.strip()
        if text in self.station_to_number:
            return text
        target = _normalize_name(text) if text else ""
        if not target:
            return None
        for name in self.station_names():
            if _normalize_name(name) == target:
                return name
        return None

    def station_number(self, name):
        """Return the station number for a name.

        Raises:
            KeyError: If the station does not exist.
        """
        return self.station_to_number[name]

    def station_name(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def lines_of_station(self, name):
        """Return the list of lines serving a station."""
        return self._lines_of(name)

    def all_lines(self):
        """Return a sorted list of all line names present in the data."""
        lines = set()
        for station in self.stations:
            lines.update(station["lines"])
        for conn in self.connections:
            lines.add(conn["line"])
        return sorted(lines)

    def line_stations(self, line):
        """Return the names of stations served by a line, ordered by station number."""
        names = set()
        for station in self.stations:
            if line in station["lines"]:
                names.add(station["name"])
        for conn in self.connections:
            if conn["line"] == line:
                names.add(conn["source"])
                names.add(conn["dest"])
        return sorted(names, key=lambda n: self.station_to_number[n])

    # ------------------------------------------------------------------
    # Data update mechanisms
    # ------------------------------------------------------------------
    def add_line(self, line, stations, distances):
        """Add a new line described by an ordered station list and segment distances.

        Args:
            line: New line name.
            stations: Ordered list of station names on the line.
            distances: Distances (meters) between consecutive stations;
                must contain len(stations) - 1 positive integers.

        Raises:
            ValueError: If the input is inconsistent or the line already exists.
        """
        line = (line or "").strip()
        if not line:
            raise ValueError("Line name must not be empty")
        if line in self.all_lines():
            raise ValueError(f"Line '{line}' already exists")
        if len(stations) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(stations)) != len(stations):
            raise ValueError("Station names on a line must be unique")
        if len(distances) != len(stations) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        values = [_validate_distance(d) for d in distances]

        for name in stations:
            name = name.strip()
            entry = self._entry(name)
            if entry is None:
                self.stations.append({"name": name, "lines": [line]})
            elif line not in entry["lines"]:
                entry["lines"].append(line)
        for idx, distance in enumerate(values):
            self.connections.append({
                "source": stations[idx].strip(),
                "dest": stations[idx + 1].strip(),
                "distance": distance,
                "line": line,
            })
        self.rebuild_graph()

    def update_station(self, old_name, new_name=None, lines=None):
        """Modify a station's name and/or line affiliations.

        Args:
            old_name: Existing official station name.
            new_name: Optional new name (renames connections as well).
            lines: Optional new list of lines for the station.

        Returns:
            str: The station's name after the update.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used or lines are empty.
        """
        if not self.has_station(old_name):
            raise KeyError(f"Station '{old_name}' does not exist")
        entry = self._entry(old_name)
        final_name = old_name

        if new_name and new_name.strip() and new_name.strip() != old_name:
            new_name = new_name.strip()
            if self.has_station(new_name):
                raise ValueError(f"Station '{new_name}' already exists")
            final_name = new_name
            if entry is not None:
                entry["name"] = new_name
            for conn in self.connections:
                if conn["source"] == old_name:
                    conn["source"] = new_name
                if conn["dest"] == old_name:
                    conn["dest"] = new_name

        if lines is not None:
            cleaned = []
            for line in lines:
                if line not in cleaned:
                    cleaned.append(str(line))
            if not cleaned:
                raise ValueError("A station must belong to at least one line")
            if entry is None:
                entry = {"name": final_name, "lines": []}
                self.stations.append(entry)
            entry["lines"] = cleaned

        self.rebuild_graph()
        return final_name

    def update_distance(self, source, dest, line, distance):
        """Update the distance of the connection between two adjacent stations.

        Raises:
            KeyError: If no matching connection exists.
            ValueError: If the distance is not a positive integer.
        """
        value = _validate_distance(distance)
        found = False
        for conn in self.connections:
            if conn["line"] == line and {conn["source"], conn["dest"]} == {source, dest}:
                conn["distance"] = value
                found = True
        if not found:
            raise KeyError(f"No connection between '{source}' and '{dest}' on '{line}'")
        self.rebuild_graph()

    # ------------------------------------------------------------------
    # Persistence and integrity
    # ------------------------------------------------------------------
    def to_dict(self):
        """Return the network as a dataset dict in the subway_data.json format."""
        return {
            "stations": copy.deepcopy(self.stations),
            "connections": copy.deepcopy(self.connections),
        }

    def save(self, path):
        """Write the current network data to a JSON file."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)

    def check_integrity(self):
        """Run data integrity checks.

        Checks performed:
            * coverage of representative stations of main lines;
            * station records have line affiliations;
            * connections reference registered stations on their line;
            * distances are within a plausible range and not duplicated;
            * stations registered on a line have a connection on that line;
            * the whole network is connected.

        Returns:
            list[str]: Human-readable issue descriptions (empty if all checks pass).
        """
        issues = []
        registered = {station["name"] for station in self.stations}
        all_lines = set(self.all_lines())

        # Station data coverage
        for line, representatives in MAIN_LINE_REPRESENTATIVES.items():
            if line not in all_lines:
                issues.append(f"Main line '{line}' is missing from the network data")
            for rep in representatives:
                if rep not in registered:
                    issues.append(f"Representative station '{rep}' of {line} is not included")
        for station in self.stations:
            if not station["lines"]:
                issues.append(f"Station '{station['name']}' has no line affiliation")

        # Connection relationships and distance accuracy
        seen = set()
        for idx, conn in enumerate(self.connections, 1):
            src, dst, line, dist = conn["source"], conn["dest"], conn["line"], conn["distance"]
            label = f"connection #{idx} ({src} - {dst}, {line})"
            for endpoint in (src, dst):
                if endpoint not in registered:
                    issues.append(f"{label}: station '{endpoint}' is not registered in station data")
                elif line not in self._lines_of(endpoint):
                    issues.append(f"{label}: station '{endpoint}' is not registered on line '{line}'")
            if src == dst:
                issues.append(f"{label}: connection links a station to itself")
            if dist < MIN_REASONABLE_DISTANCE or dist > MAX_REASONABLE_DISTANCE:
                issues.append(f"{label}: distance {dist} m is outside the plausible range "
                              f"{MIN_REASONABLE_DISTANCE}-{MAX_REASONABLE_DISTANCE} m")
            key = (frozenset((src, dst)), line)
            if key in seen:
                issues.append(f"{label}: duplicated connection")
            seen.add(key)

        for station in self.stations:
            for line in station["lines"]:
                linked = any(
                    conn["line"] == line and station["name"] in (conn["source"], conn["dest"])
                    for conn in self.connections
                )
                if not linked:
                    issues.append(f"Station '{station['name']}' is registered on line '{line}' "
                                  f"but has no connection on that line")

        # Network connectivity
        if self.graph.num_vertices():
            start = self.graph.vertices()[0]
            visited = {start}
            queue = deque([start])
            while queue:
                vertex = queue.popleft()
                for edge in self.graph.adj(vertex):
                    neighbour = edge.other(vertex)
                    if neighbour not in visited:
                        visited.add(neighbour)
                        queue.append(neighbour)
            for number in self.graph.vertices():
                if number not in visited:
                    issues.append(f"Station '{self.number_to_station[number]}' is not connected "
                                  f"to the rest of the network")
        return issues
