"""Subway network data management: loading, graph construction, updates and integrity checks."""

import copy
import json
import os

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

# Main lines that must be covered by the dataset (PRD section 4.1).
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Distances outside this range (meters) between adjacent stations are suspicious.
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000

STATION_SUFFIX = "站"


class DataManager:
    """Owns the subway dataset and the derived graph.

    Attributes:
        data_file: Path of the JSON file the data was loaded from.
        data: Raw dataset dict with 'stations' and 'connections' lists.
        station_to_number: dict mapping station name -> station number.
        number_to_station: dict mapping station number -> station name.
        graph: The Graph built from the dataset.
    """

    def __init__(self, data_file=DATA_FILE_PATH):
        self.data_file = data_file
        self.data = load_subway_data(data_file)
        self._validate_structure()
        self.station_to_number = {}
        self.number_to_station = {}
        self._folded_names = {}
        self.graph = Graph()
        self.build_graph()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _validate_structure(self):
        """Ensure every station and connection entry has the required fields."""
        for station in self.data["stations"]:
            if not isinstance(station, dict) or not isinstance(station.get("name"), str):
                raise ValueError(f"Invalid station entry: {station!r}")
            station.setdefault("lines", [])
        for connection in self.data["connections"]:
            if not isinstance(connection, dict):
                raise ValueError(f"Invalid connection entry: {connection!r}")
            for key in ("source", "dest", "distance", "line"):
                if key not in connection:
                    raise ValueError(f"Connection entry missing '{key}': {connection!r}")

    def _station_line_map(self):
        """Return an ordered dict of station name -> unique line names (including connection lines)."""
        mapping = {}
        for station in self.data["stations"]:
            entry = mapping.setdefault(station["name"], [])
            for line in station.get("lines", []):
                if line not in entry:
                    entry.append(line)
        for connection in self.data["connections"]:
            for name in (connection["source"], connection["dest"]):
                entry = mapping.setdefault(name, [])
                if connection["line"] not in entry:
                    entry.append(connection["line"])
        return mapping

    def build_graph(self):
        """(Re)build the station mapping and the weighted undirected graph from the raw data."""
        mapping = self._station_line_map()
        self.station_to_number = {}
        self.number_to_station = {}
        self._folded_names = {}
        self.graph = Graph()

        for number, (name, lines) in enumerate(mapping.items()):
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self._folded_names[name.casefold()] = name
            self.graph.add_node(number)
            self.graph.set_station_lines(name, lines)

        seen_pairs = set()
        for connection in self.data["connections"]:
            a, b = connection["source"], connection["dest"]
            if a == b:
                continue
            key = frozenset((a, b))
            if key in seen_pairs:
                continue  # bidirectional duplicates are stored once
            seen_pairs.add(key)
            self.graph.add_edge(Edge(
                self.station_to_number[a],
                self.station_to_number[b],
                connection["distance"],
                connection["line"],
            ))

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def resolve_station(self, name):
        """Standardize a user-entered station name to the official name.

        Matching order: exact name, case-insensitive name, and optional
        trailing station suffix. Returns None if no station matches.
        """
        if not isinstance(name, str):
            return None
        cleaned = " ".join(name.split())
        if not cleaned:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        candidates = [cleaned]
        if cleaned.endswith(STATION_SUFFIX):
            candidates.append(cleaned[:-len(STATION_SUFFIX)].strip())
        else:
            candidates.append(cleaned + STATION_SUFFIX)
        for candidate in candidates:
            if candidate in self.station_to_number:
                return candidate
            official = self._folded_names.get(candidate.casefold())
            if official is not None:
                return official
        return None

    def station_number(self, name):
        """Return the station number for an official station name."""
        if name not in self.station_to_number:
            raise ValueError(f"Unknown station '{name}'")
        return self.station_to_number[name]

    def station_lines(self, name):
        """Return the list of lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def lines(self):
        """Return all line names in the dataset, in first-seen order."""
        return list(dict.fromkeys(
            line for lines in self._station_line_map().values() for line in lines
        ))

    def line_stations(self, line):
        """Return the names of the stations served by a line, in dataset order."""
        return [name for name, lines in self.graph.station_lines.items() if line in lines]

    # ------------------------------------------------------------------
    # Updates
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line from an ordered station sequence and per-segment distances.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered list of at least two station names.
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: On invalid input.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name cannot be empty")
        if line_name in self.lines():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Exactly one distance per adjacent station pair is required")
        if any(not isinstance(d, (int, float)) or d <= 0 for d in distances):
            raise ValueError("All distances must be positive numbers of meters")
        if len(set(station_names)) != len(station_names):
            raise ValueError("Station sequence cannot repeat a station")

        stations = self.data["stations"]
        by_name = {s["name"]: s for s in stations}
        for name in station_names:
            if name not in by_name:
                entry = {"name": name, "lines": [line_name]}
                stations.append(entry)
                by_name[name] = entry
            elif line_name not in by_name[name]["lines"]:
                by_name[name]["lines"].append(line_name)

        for (a, b), distance in zip(zip(station_names, station_names[1:]), distances):
            self.data["connections"].append({
                "source": a, "dest": b, "distance": int(distance), "line": line_name,
            })
        self.build_graph()

    def update_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Args:
            old_name: Current official station name.
            new_name: New name (optional).
            lines: Replacement list of line names (optional).

        Raises:
            ValueError: If the station is unknown or the new name is taken.
        """
        if old_name not in self.station_to_number:
            raise ValueError(f"Unknown station '{old_name}'")
        target = new_name.strip() if new_name else old_name
        if not target:
            raise ValueError("Station name cannot be empty")
        if target != old_name and target in self.station_to_number:
            raise ValueError(f"Station '{target}' already exists")

        entry = next((s for s in self.data["stations"] if s["name"] == old_name), None)
        if entry is None:
            entry = {"name": old_name, "lines": []}
            self.data["stations"].append(entry)
        entry["name"] = target
        if lines is not None:
            entry["lines"] = list(dict.fromkeys(lines))

        if target != old_name:
            for connection in self.data["connections"]:
                if connection["source"] == old_name:
                    connection["source"] = target
                if connection["dest"] == old_name:
                    connection["dest"] = target
        self.build_graph()

    def update_distance(self, a, b, distance):
        """Update the distance between two directly connected stations.

        Raises:
            ValueError: If the stations are not directly connected or distance is invalid.
        """
        if not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("Distance must be a positive number of meters")
        matched = 0
        for connection in self.data["connections"]:
            if {connection["source"], connection["dest"]} == {a, b}:
                connection["distance"] = int(distance)
                matched += 1
        if matched == 0:
            raise ValueError(f"No direct connection between '{a}' and '{b}'")
        self.build_graph()

    def save(self, path=None):
        """Write the (possibly updated) dataset to a JSON file."""
        target = path or self.data_file
        with open(target, "w", encoding="utf-8") as fh:
            json.dump(copy.deepcopy(self.data), fh, ensure_ascii=False, indent=2)

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_data(self):
        """Run data integrity checks.

        Returns:
            (errors, warnings): two lists of human-readable messages.
        """
        errors = []
        warnings = []
        declared = {s["name"] for s in self.data["stations"]}
        connections = self.data["connections"]

        # Station data coverage
        used = set()
        for connection in connections:
            used.add(connection["source"])
            used.add(connection["dest"])
            for key in ("source", "dest"):
                if connection[key] not in declared:
                    warnings.append(f"Connection references undeclared station '{connection[key]}'")
        for name in self.station_to_number:
            if not self.graph.station_lines.get(name):
                errors.append(f"Station '{name}' has no line information")
            if name not in used:
                warnings.append(f"Station '{name}' has no connections")

        present_lines = set(self.lines())
        for line in MAIN_LINES:
            if line not in present_lines:
                warnings.append(f"Main line '{line}' is not covered by the dataset")

        # Connection and distance integrity
        pair_distance = {}
        station_connection_lines = {}
        for connection in connections:
            a, b = connection["source"], connection["dest"]
            distance = connection["distance"]
            if a == b:
                errors.append(f"Connection from '{a}' to itself")
                continue
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                errors.append(f"Invalid distance {distance!r} between '{a}' and '{b}'")
            elif distance < MIN_REASONABLE_DISTANCE_M or distance > MAX_REASONABLE_DISTANCE_M:
                warnings.append(f"Suspicious distance {distance} m between '{a}' and '{b}'")
            key = frozenset((a, b))
            if key in pair_distance and pair_distance[key] != distance:
                errors.append(
                    f"Inconsistent distances between '{a}' and '{b}': "
                    f"{pair_distance[key]} m vs {distance} m"
                )
            pair_distance.setdefault(key, distance)
            station_connection_lines.setdefault(a, set()).add(connection["line"])
            station_connection_lines.setdefault(b, set()).add(connection["line"])

        for name, lines in self.graph.station_lines.items():
            for line in lines:
                if line not in station_connection_lines.get(name, set()):
                    warnings.append(f"Station '{name}' lists line '{line}' but no connection uses it")

        # Connectivity
        if self.station_to_number:
            unvisited = set(self.graph.nodes())
            components = 0
            while unvisited:
                components += 1
                start = unvisited.pop()
                stack = [start]
                while stack:
                    node = stack.pop()
                    for edge in self.graph.adjacent(node):
                        if edge.dest in unvisited:
                            unvisited.discard(edge.dest)
                            stack.append(edge.dest)
            if components > 1:
                warnings.append(f"Network is disconnected: {components} separate components")

        return errors, warnings
