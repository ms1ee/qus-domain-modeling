"""Data management: integrity checks and data update operations."""

import json

from data_loader import DATA_FILE_PATH, build_network, load_subway_data

# Representative stations of main lines, used for coverage checks.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "天安门西", "四惠东"],
    "Line 2": ["西直门", "建国门", "东直门"],
    "Line 4": ["圆明园", "北京南站"],
    "Line 5": ["天通苑北", "宋家庄"],
    "Line 6": ["海淀五路居", "草房"],
    "Line 8": ["朱辛庄", "鼓楼大街"],
    "Line 10": ["巴沟", "国贸"],
    "Line 13": ["西直门", "立水桥"],
    "Line 14": ["张郭庄", "园博园"],
    "Line 15": ["望京西", "后沙峪"],
}

MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 5000


def _check_distance(value):
    """Raise ValueError unless value is a positive number of meters."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError(f"Invalid distance {value!r}: must be a positive number of meters")
    return value


class DataManager:
    """Loads the subway dataset, checks its integrity and applies updates.

    Attributes:
        data_file: path of the JSON dataset.
        data: raw dataset dict (after load).
        network: SubwayNetwork built from the dataset.
        last_check_passed: result of the last integrity check.
    """

    def __init__(self, data_file=DATA_FILE_PATH):
        self.data_file = data_file
        self.data = None
        self.network = None
        self.last_check_passed = False
        self.last_issues = ([], [])

    def load(self):
        """Load the dataset file and build the network. Returns the network."""
        self.data = load_subway_data(self.data_file)
        self.network = build_network(self.data)
        return self.network

    def _ensure_loaded(self):
        if self.network is None:
            self.load()

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run all integrity checks.

        Returns:
            tuple (errors, warnings) of lists of human-readable messages.
            The check passes when there are no errors.
        """
        self._ensure_loaded()
        errors = []
        warnings = []
        self._check_coverage(warnings)
        self._check_stations(errors, warnings)
        self._check_connections(errors, warnings)
        self._check_connectivity(warnings)
        self.last_check_passed = not errors
        self.last_issues = (errors, warnings)
        return errors, warnings

    def _check_coverage(self, warnings):
        for line, stations in REPRESENTATIVE_STATIONS.items():
            if self.network.resolve_line(line) is None:
                warnings.append(f"Main line '{line}' is not present in the network")
                continue
            missing = [name for name in stations if self.network.resolve_station(name) is None]
            if missing:
                warnings.append(
                    f"Representative stations of {line} missing: {', '.join(missing)}"
                )

    def _check_stations(self, errors, warnings):
        seen = set()
        for entry in self.data.get("stations", []):
            name = entry.get("name") if isinstance(entry, dict) else None
            if not isinstance(name, str) or not name.strip():
                errors.append("Station entry without a valid name")
                continue
            if name != name.strip():
                warnings.append(f"Station name '{name}' has surrounding whitespace")
            if name in seen:
                errors.append(f"Duplicate station name '{name}'")
            seen.add(name)
            if not entry.get("lines"):
                warnings.append(f"Station '{name}' has no line information")

    def _check_connections(self, errors, warnings):
        station_names = {
            entry["name"].strip()
            for entry in self.data.get("stations", [])
            if isinstance(entry, dict) and isinstance(entry.get("name"), str)
        }
        seen = {}
        lines_by_station = {}
        for conn in self.data.get("connections", []):
            if not isinstance(conn, dict):
                errors.append(f"Malformed connection entry: {conn!r}")
                continue
            source = str(conn.get("source", "")).strip()
            dest = str(conn.get("dest", "")).strip()
            line = str(conn.get("line", "")).strip()
            distance = conn.get("distance")
            label = f"{source}-{dest} ({line})"

            if source not in station_names or dest not in station_names:
                warnings.append(f"Connection {label} references a station missing from the station list")
            if source == dest:
                errors.append(f"Connection {label} links a station to itself")
                continue
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                errors.append(f"Connection {label} has invalid distance {distance!r}")
                continue
            if not (MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M):
                warnings.append(f"Connection {label} has an implausible distance of {distance} m")

            key = frozenset((source, dest))
            if key in seen:
                previous_distance = seen[key]
                if previous_distance != distance:
                    errors.append(
                        f"Conflicting distances between {source} and {dest}: "
                        f"{previous_distance} m vs {distance} m"
                    )
                else:
                    warnings.append(f"Duplicate connection between {source} and {dest}")
            else:
                seen[key] = distance

            lines_by_station.setdefault(source, set()).add(line)
            lines_by_station.setdefault(dest, set()).add(line)

        for entry in self.data.get("stations", []):
            if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
                continue
            name = entry["name"].strip()
            for line in entry.get("lines", []) or []:
                if line not in lines_by_station.get(name, set()):
                    warnings.append(f"Station '{name}' is listed on {line} but has no connection on that line")

    def _check_connectivity(self, warnings):
        components = self.network.graph.connected_components()
        if len(components) > 1:
            ordered = sorted(components, key=len)
            smallest = [self.network.number_to_name[n] for n in sorted(ordered[0])]
            warnings.append(
                f"Network has {len(components)} disconnected components; "
                f"smallest contains: {', '.join(smallest)}"
            )

    # ------------------------------------------------------------------
    # Updates
    # ------------------------------------------------------------------
    def _resolve_existing(self, name):
        resolved = self.network.resolve_station(name)
        if resolved is None:
            raise ValueError(f"Station '{name}' does not exist")
        return resolved

    def add_line(self, line_name, station_names, distances):
        """Add a new line through the given ordered stations.

        Unknown stations are created. distances[i] is the distance in meters
        between station_names[i] and station_names[i + 1].
        """
        self._ensure_loaded()
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if self.network.resolve_line(line_name) is not None:
            raise ValueError(f"Line '{line_name}' already exists")

        names = []
        for raw in station_names:
            text = str(raw).strip()
            if not text:
                raise ValueError("Station name must not be empty")
            names.append(self.network.resolve_station(text) or text)
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("Exactly one distance per consecutive station pair is required")
        for distance in distances:
            _check_distance(distance)

        for a, b in zip(names, names[1:]):
            if a == b:
                raise ValueError(f"Station '{a}' cannot be connected to itself")
            if a in self.network.station_to_number and b in self.network.station_to_number:
                if self.network.graph.has_edge(self.network.station_to_number[a],
                                               self.network.station_to_number[b]):
                    raise ValueError(f"Connection {a}-{b} already exists")

        for name in names:
            self.network.add_station(name)
        for a, b, distance in zip(names, names[1:], distances):
            self.network.add_connection(a, b, distance, line_name)
        for name in names:
            self.network.graph.set_station_lines(name, [line_name])

    def update_station_lines(self, station_name, lines):
        """Replace the list of lines serving a station."""
        self._ensure_loaded()
        name = self._resolve_existing(station_name)
        cleaned = [str(line).strip() for line in lines if str(line).strip()]
        if not cleaned:
            raise ValueError("A station must be served by at least one line")
        self.network.graph.station_lines[name] = cleaned

    def rename_station(self, old_name, new_name):
        """Rename an existing station."""
        self._ensure_loaded()
        old = self._resolve_existing(old_name)
        new = str(new_name).strip()
        if not new:
            raise ValueError("New station name must not be empty")
        self.network.rename_station(old, new)

    def update_distance(self, station_a, station_b, distance):
        """Update the distance between two directly connected stations."""
        self._ensure_loaded()
        a = self._resolve_existing(station_a)
        b = self._resolve_existing(station_b)
        _check_distance(distance)
        ok = self.network.graph.set_edge_distance(
            self.network.station_to_number[a],
            self.network.station_to_number[b],
            distance,
        )
        if not ok:
            raise ValueError(f"No direct connection between '{a}' and '{b}'")

    def save_data(self, path):
        """Write the current in-memory network to a JSON file in dataset format."""
        self._ensure_loaded()
        network = self.network
        stations = []
        for number in sorted(network.number_to_name):
            name = network.number_to_name[number]
            stations.append({"name": name, "lines": network.lines_of(name)})
        connections = []
        for edge in network.graph.edges():
            connections.append({
                "source": network.number_to_name[edge.source],
                "dest": network.number_to_name[edge.dest],
                "distance": edge.distance,
                "line": edge.line,
            })
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"stations": stations, "connections": connections},
                      handle, ensure_ascii=False, indent=2)
