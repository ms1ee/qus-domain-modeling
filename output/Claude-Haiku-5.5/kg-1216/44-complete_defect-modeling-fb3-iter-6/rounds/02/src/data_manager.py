"""Data management: integrity checks and data update operations.

The manager works on an in-memory copy of the raw subway dataset, which has the
shape {"stations": [{"name", "lines"}], "connections": [{"source", "dest", "distance", "line"}]}.
"""

from __future__ import annotations

import copy
from collections import deque

from data_loader import DATA_FILE_PATH, save_subway_data
from network import SubwayNetwork, build_network

# Representative station of each main line, used for the coverage check.
REPRESENTATIVE_STATIONS: dict[str, str] = {
    "Line 1": "苹果园",
    "Line 2": "西直门",
    "Line 4": "海淀黄庄",
    "Line 5": "宋家庄",
    "Line 6": "车公庄",
    "Line 10": "国贸",
    "Line 13": "东直门",
}

# Upper bound for a plausible distance between two adjacent stations (meters).
MAX_SEGMENT_DISTANCE_M = 10000


def _is_positive_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _dedupe(values) -> list[str]:
    result: list[str] = []
    for value in values:
        text = str(value).strip()
        if text and text not in result:
            result.append(text)
    return result


class SubwayDataManager:
    """Maintains subway data, checks its integrity and applies updates."""

    def __init__(self, data: dict | None = None, path: str = DATA_FILE_PATH) -> None:
        if data is None:
            from data_loader import load_subway_data
            data = load_subway_data(path)
        self.path = path
        self.data: dict = {
            "stations": copy.deepcopy(list(data.get("stations", []))),
            "connections": copy.deepcopy(list(data.get("connections", []))),
        }

    # ------------------------------------------------------------------ queries
    def station_names(self) -> list[str]:
        """Return all station names in dataset order."""
        return [str(s.get("name", "")).strip() for s in self.data["stations"]]

    def find_station(self, name: str) -> dict | None:
        """Return the raw station record with the given name, or None."""
        for station in self.data["stations"]:
            if str(station.get("name", "")).strip() == name:
                return station
        return None

    def all_lines(self) -> list[str]:
        """Return every line name appearing in stations or connections (sorted)."""
        lines: set[str] = set()
        for station in self.data["stations"]:
            lines.update(str(l).strip() for l in station.get("lines", []))
        for conn in self.data["connections"]:
            if conn.get("line"):
                lines.add(str(conn["line"]).strip())
        return sorted(lines)

    def build_network(self) -> SubwayNetwork:
        """Build a graph-based SubwayNetwork from the current data."""
        return build_network(self.data, data_source=str(self.path))

    # --------------------------------------------------------- integrity check
    def check_integrity(self) -> list[str]:
        """Run coverage, connection and distance checks.

        Returns a list of human-readable problem descriptions (empty if healthy).
        """
        issues: list[str] = []
        stations = self.data["stations"]
        connections = self.data["connections"]

        names = [str(s.get("name", "")).strip() for s in stations]
        name_set = set(names)
        if len(name_set) != len(names):
            issues.append("Station data: duplicate station names found")
        station_lines = {
            str(s.get("name", "")).strip(): set(str(l).strip() for l in s.get("lines", []))
            for s in stations
        }

        # 1. Coverage of representative stations of main lines.
        for line, rep in REPRESENTATIVE_STATIONS.items():
            if rep not in name_set:
                issues.append(f"Coverage: representative station '{rep}' of {line} is missing")

        # 2. Connection integrity and 3. distance accuracy.
        adjacency: dict[str, set[str]] = {name: set() for name in name_set}
        seen: set[tuple] = set()
        lines_with_connections: set[str] = set()
        for index, conn in enumerate(connections):
            src = str(conn.get("source", "")).strip()
            dst = str(conn.get("dest", "")).strip()
            line = str(conn.get("line", "")).strip()
            distance = conn.get("distance")
            label = f"Connection #{index + 1} ({src} - {dst})"

            if not src or not dst or not line:
                issues.append(f"{label}: missing source, dest or line")
                continue
            if src not in name_set:
                issues.append(f"{label}: unknown source station '{src}'")
            if dst not in name_set:
                issues.append(f"{label}: unknown destination station '{dst}'")
            if src == dst:
                issues.append(f"{label}: source and destination are the same station")
            if not _is_positive_int(distance):
                issues.append(f"{label}: distance must be a positive integer, got {distance!r}")
            elif distance > MAX_SEGMENT_DISTANCE_M:
                issues.append(f"{label}: distance {distance} m is implausibly large")
            for endpoint in (src, dst):
                if endpoint in station_lines and line not in station_lines[endpoint]:
                    issues.append(f"{label}: station '{endpoint}' is not listed as serving {line}")
            key = (min(src, dst), max(src, dst), line)
            if key in seen:
                issues.append(f"{label}: duplicate connection on {line}")
            seen.add(key)
            if src in adjacency and dst in adjacency and src != dst:
                adjacency[src].add(dst)
                adjacency[dst].add(src)
            lines_with_connections.add(line)

        # Lines declared on stations must have at least one connection.
        for line in sorted({l for ls in station_lines.values() for l in ls}):
            if line not in lines_with_connections:
                issues.append(f"Connectivity: line '{line}' has no connections")

        # Connectivity of the whole network (BFS over undirected adjacency).
        if name_set:
            start = names[0] if names[0] in adjacency else next(iter(adjacency))
            visited = {start}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for nxt in adjacency[current]:
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
            unreachable = sorted(name_set - visited)
            if unreachable:
                preview = ", ".join(unreachable[:5])
                more = "" if len(unreachable) <= 5 else f" and {len(unreachable) - 5} more"
                issues.append(
                    f"Connectivity: {len(unreachable)} station(s) not connected to the network: "
                    f"{preview}{more}"
                )
        return issues

    # ----------------------------------------------------------------- updates
    def add_line(self, line_name: str, station_names: list[str], distances: list[int]) -> None:
        """Add a new line described by an ordered station list and segment distances.

        Raises:
            ValueError: on invalid or conflicting input.
        """
        line_name = line_name.strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.all_lines():
            raise ValueError(f"line '{line_name}' already exists")
        stations = [s.strip() for s in station_names]
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(stations)) != len(stations):
            raise ValueError("a line cannot contain the same station twice")
        if len(distances) != len(stations) - 1:
            raise ValueError("number of distances must equal number of stations minus one")
        for distance in distances:
            if not _is_positive_int(distance):
                raise ValueError(f"distance must be a positive integer, got {distance!r}")

        for name in stations:
            station = self.find_station(name)
            if station is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            else:
                lines = station.setdefault("lines", [])
                if line_name not in lines:
                    lines.append(line_name)

        for a, b, distance in zip(stations, stations[1:], distances):
            self.data["connections"].append(
                {"source": a, "dest": b, "distance": int(distance), "line": line_name}
            )

    def modify_station(self, old_name: str, new_name: str | None = None,
                       lines: list[str] | None = None) -> None:
        """Rename a station and/or replace its list of lines.

        Raises:
            ValueError: if the station does not exist or the new name is taken.
        """
        station = self.find_station(old_name)
        if station is None:
            raise ValueError(f"station '{old_name}' does not exist")
        if lines is not None:
            station["lines"] = _dedupe(lines)
        if new_name is not None:
            new_name = new_name.strip()
            if not new_name:
                raise ValueError("new station name must not be empty")
            if new_name != old_name:
                if self.find_station(new_name) is not None:
                    raise ValueError(f"station '{new_name}' already exists")
                station["name"] = new_name
                for conn in self.data["connections"]:
                    if conn.get("source") == old_name:
                        conn["source"] = new_name
                    if conn.get("dest") == old_name:
                        conn["dest"] = new_name

    def update_distance(self, src: str, dst: str, distance: int, line: str | None = None) -> int:
        """Update the distance between two adjacent stations.

        Returns the number of connection records updated.

        Raises:
            ValueError: on invalid distance or when no matching connection exists.
        """
        if not _is_positive_int(distance):
            raise ValueError(f"distance must be a positive integer, got {distance!r}")
        if src == dst:
            raise ValueError("source and destination must differ")
        updated = 0
        for conn in self.data["connections"]:
            pair = {conn.get("source"), conn.get("dest")}
            if pair == {src, dst} and (line is None or conn.get("line") == line):
                conn["distance"] = int(distance)
                updated += 1
        if updated == 0:
            raise ValueError(f"no connection found between '{src}' and '{dst}'")
        return updated

    def save(self, path: str | None = None) -> None:
        """Persist the current dataset to disk."""
        save_subway_data(self.data, path or self.path)
