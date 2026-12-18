"""Data update mechanisms: add lines, modify stations, update distances.

DataManager works on a private copy of the raw dataset dict. Changes can be
turned into a graph with ``build_graph`` or written back with ``save``.
"""

import copy
import json

try:
    from .data_loader import DATA_FILE_PATH, validate_structure
    from .network import build_graph, normalize_name
except ImportError:  # executed when src/ is on sys.path directly
    from data_loader import DATA_FILE_PATH, validate_structure
    from network import build_graph, normalize_name


def _is_valid_distance(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


class DataManager:
    """Mutable wrapper around the subway dataset."""

    def __init__(self, data):
        validate_structure(data)
        self.data = copy.deepcopy(data)

    # ----- helpers ------------------------------------------------------------
    def _find_station_entry(self, name):
        target = normalize_name(name)
        for entry in self.data["stations"]:
            if normalize_name(entry["name"]) == target:
                return entry
        return None

    def existing_lines(self):
        lines = set()
        for entry in self.data["stations"]:
            lines.update(entry.get("lines", []))
        for conn in self.data["connections"]:
            lines.add(conn["line"])
        return sorted(lines)

    # ----- updates ------------------------------------------------------------
    def add_line(self, line_name, station_names, distances, bidirectional=True):
        """Add a new line.

        ``station_names`` lists the stations in order; ``distances`` gives the
        distance in meters between consecutive stations. Existing stations are
        reused and gain the new line; unknown stations are created.
        """
        line = normalize_name(line_name)
        if not line:
            raise ValueError("line name must not be empty")
        if line in self.existing_lines():
            raise ValueError(f"line '{line}' already exists")
        stations = [normalize_name(name) for name in station_names]
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(stations)) != len(stations):
            raise ValueError("a line cannot visit the same station twice")
        if len(distances) != len(stations) - 1:
            raise ValueError("expected one distance per pair of consecutive stations")
        if not all(_is_valid_distance(d) for d in distances):
            raise ValueError("distances must be positive integers (meters)")

        for name in stations:
            entry = self._find_station_entry(name)
            if entry is None:
                self.data["stations"].append({"name": name, "lines": [line]})
            elif line not in entry.get("lines", []):
                entry.setdefault("lines", []).append(line)

        for index, distance in enumerate(distances):
            source, dest = stations[index], stations[index + 1]
            self.data["connections"].append(
                {"source": source, "dest": dest, "distance": distance, "line": line})
            if bidirectional:
                self.data["connections"].append(
                    {"source": dest, "dest": source, "distance": distance, "line": line})

    def modify_station(self, name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change the lines serving it."""
        entry = self._find_station_entry(name)
        if entry is None:
            raise KeyError(f"unknown station '{name}'")

        if new_name is not None:
            target = normalize_name(new_name)
            if not target:
                raise ValueError("new station name must not be empty")
            current = normalize_name(entry["name"])
            if target != current and self._find_station_entry(target) is not None:
                raise ValueError(f"station '{target}' already exists")
            entry["name"] = target
            for conn in self.data["connections"]:
                if normalize_name(conn["source"]) == current:
                    conn["source"] = target
                if normalize_name(conn["dest"]) == current:
                    conn["dest"] = target

        lines = list(entry.get("lines", []))
        for line in add_lines:
            text = normalize_name(line)
            if text and text not in lines:
                lines.append(text)
        for line in remove_lines:
            text = normalize_name(line)
            if text in lines:
                lines.remove(text)
        entry["lines"] = lines

    def update_distance(self, source, dest, distance, bidirectional=True):
        """Update the distance of an existing connection. Returns updated count."""
        if not _is_valid_distance(distance):
            raise ValueError("distance must be a positive integer (meters)")
        a, b = normalize_name(source), normalize_name(dest)
        updated = 0
        for conn in self.data["connections"]:
            s, d = normalize_name(conn["source"]), normalize_name(conn["dest"])
            if (s, d) == (a, b) or (bidirectional and (s, d) == (b, a)):
                conn["distance"] = distance
                updated += 1
        if updated == 0:
            raise KeyError(f"no connection between '{a}' and '{b}'")
        return updated

    # ----- output -------------------------------------------------------------
    def build_graph(self):
        return build_graph(self.data)

    def save(self, path=DATA_FILE_PATH):
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
