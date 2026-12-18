"""Data management: builds the graph from the dataset and supports updates."""

import json
from typing import Optional

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

STATION_NUMBER_PREFIX = "S"


def standardize_name(text: Optional[str], known_names) -> Optional[str]:
    """Match user text to an official name.

    Whitespace is normalised and comparison is case-insensitive. Returns the
    official name, or None if no match exists.
    """
    if text is None:
        return None
    normalized = " ".join(str(text).split())
    if not normalized:
        return None
    names = list(known_names)
    if normalized in names:
        return normalized
    folded = normalized.casefold()
    for name in names:
        if name.casefold() == folded:
            return name
    return None


class DataManager:
    """Loads the subway dataset, builds the weighted graph and applies updates.

    Attributes:
        data_file: Path of the dataset file.
        data: Raw dataset dictionary with ``stations`` and ``connections`` lists.
        graph: The current ``Graph`` built from ``data``.
    """

    def __init__(self, data_file: Optional[str] = None) -> None:
        self.data_file = data_file if data_file is not None else DATA_FILE_PATH
        self.data: dict = {"stations": [], "connections": []}
        self.graph: Graph = Graph()

    # ----- loading ----------------------------------------------------------
    def load(self) -> Graph:
        """Load the dataset file and build the graph."""
        self.data = load_subway_data(self.data_file)
        self.graph = self.build_graph()
        return self.graph

    def build_graph(self) -> Graph:
        """Build a ``Graph`` from the raw dataset.

        Station numbers are assigned here (``S0001``, ``S0002``, ...). Stations
        appearing only in connections are also registered. Self-loop connections
        are ignored.
        """
        station_lines: dict[str, list[str]] = {}
        for entry in self.data.get("stations", []):
            name = str(entry["name"]).strip()
            lines = station_lines.setdefault(name, [])
            for line in entry.get("lines", []):
                if line not in lines:
                    lines.append(line)

        connections = [
            conn for conn in self.data.get("connections", [])
            if str(conn["source"]).strip() != str(conn["dest"]).strip()
        ]
        for conn in connections:
            line = conn["line"]
            for name in (str(conn["source"]).strip(), str(conn["dest"]).strip()):
                lines = station_lines.setdefault(name, [])
                if line not in lines:
                    lines.append(line)

        graph = Graph()
        for index, name in enumerate(station_lines, start=1):
            graph.register_station(name, f"{STATION_NUMBER_PREFIX}{index:04d}")
        for name, lines in station_lines.items():
            graph.set_station_lines(name, lines)
        for conn in connections:
            src = str(conn["source"]).strip()
            dst = str(conn["dest"]).strip()
            distance = float(conn["distance"])
            graph.add_edge(Edge(graph.number_of(src), graph.number_of(dst),
                                distance, conn["line"]))
        return graph

    # ----- queries ----------------------------------------------------------
    def station_names(self) -> list[str]:
        """Return all official station names, sorted."""
        return self.graph.station_names()

    def line_names(self) -> list[str]:
        """Return all line names, sorted."""
        return self.graph.line_names()

    def resolve_station(self, text: Optional[str]) -> Optional[str]:
        """Return the official station name matching the text, or None."""
        return standardize_name(text, self.graph.station_to_number.keys())

    def resolve_line(self, text: Optional[str]) -> Optional[str]:
        """Return the official line name matching the text, or None."""
        return standardize_name(text, self.line_names())

    # ----- updates ----------------------------------------------------------
    def add_line(self, line_name: str, station_names, distances_meters) -> Graph:
        """Add a new line given its ordered station names and the distances
        between consecutive stations (in meters).

        Raises:
            ValueError: If the input is inconsistent or the line already exists.
        """
        line_name = str(line_name).strip()
        names = [str(name).strip() for name in station_names]
        distances = [int(d) for d in distances_meters]
        if not line_name:
            raise ValueError("line name must not be empty")
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("expected one distance per pair of consecutive stations")
        if any(d <= 0 for d in distances):
            raise ValueError("distances must be positive")
        for conn in self.data.get("connections", []):
            if conn.get("line") == line_name:
                raise ValueError(f"line '{line_name}' already exists")

        entries = {str(entry["name"]).strip(): entry for entry in self.data.get("stations", [])}
        for name in names:
            if name not in entries:
                entry = {"name": name, "lines": []}
                self.data.setdefault("stations", []).append(entry)
                entries[name] = entry
            if line_name not in entries[name]["lines"]:
                entries[name]["lines"].append(line_name)

        for src, dst, distance in zip(names, names[1:], distances):
            self.data.setdefault("connections", []).append(
                {"source": src, "dest": dst, "distance": distance, "line": line_name}
            )
        self.graph = self.build_graph()
        return self.graph

    def modify_station(self, old_name: str, new_name: Optional[str] = None,
                       lines=None) -> Graph:
        """Rename a station and/or replace its list of lines.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used by another station.
        """
        old_name = str(old_name).strip()
        known = {str(entry["name"]).strip() for entry in self.data.get("stations", [])}
        for conn in self.data.get("connections", []):
            known.add(str(conn["source"]).strip())
            known.add(str(conn["dest"]).strip())
        if old_name not in known:
            raise KeyError(f"unknown station '{old_name}'")

        target = str(new_name).strip() if new_name else old_name
        if target != old_name and target in known:
            raise ValueError(f"station '{target}' already exists")

        found = False
        for entry in self.data.get("stations", []):
            if str(entry["name"]).strip() == old_name:
                entry["name"] = target
                if lines is not None:
                    entry["lines"] = list(lines)
                found = True
        if not found:
            self.data.setdefault("stations", []).append(
                {"name": target, "lines": list(lines) if lines is not None else []}
            )
        for conn in self.data.get("connections", []):
            if str(conn["source"]).strip() == old_name:
                conn["source"] = target
            if str(conn["dest"]).strip() == old_name:
                conn["dest"] = target
        self.graph = self.build_graph()
        return self.graph

    def update_distance(self, station_a: str, station_b: str, distance_meters: int,
                        line: Optional[str] = None) -> int:
        """Update the distance between two adjacent stations.

        Returns:
            The number of connections updated.

        Raises:
            KeyError: If no matching connection exists.
            ValueError: If the distance is not positive.
        """
        a = str(station_a).strip()
        b = str(station_b).strip()
        if distance_meters <= 0:
            raise ValueError("distance must be positive")
        matched = [
            conn for conn in self.data.get("connections", [])
            if {str(conn["source"]).strip(), str(conn["dest"]).strip()} == {a, b}
            and (line is None or conn.get("line") == line)
        ]
        if not matched:
            raise KeyError(f"no connection between '{a}' and '{b}'")
        for conn in matched:
            conn["distance"] = int(distance_meters)
        self.graph = self.build_graph()
        return len(matched)

    def save(self, path: Optional[str] = None) -> None:
        """Write the current dataset to a JSON file."""
        target = path if path is not None else self.data_file
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
