"""Subway network management: station/line/connection data and maintenance."""

import difflib

from data_loader import DATA_FILE_PATH, save_subway_data
from models import Edge, Graph

# Main lines that the integrity check expects to find in the dataset.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
# Plausible inter-station distance range in meters (accuracy check).
MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 10000


class SubwayNetwork:
    """Subway network model built on top of :class:`models.Graph`.

    Station numbers (1-based integers) are assigned here, not by Graph.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self._next_number = 1

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    @classmethod
    def from_data(cls, data):
        """Build a network from the dataset dictionary (see data_loader)."""
        net = cls()
        for station in data.get("stations", []):
            net.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            net.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])
        return net

    def add_station(self, name, lines=None):
        """Add a station (or merge lines into an existing one).

        Returns:
            int: The station number.
        """
        name = (name or "").strip()
        if not name:
            raise ValueError("Station name must not be empty")
        lines = list(lines or [])
        if name in self.station_to_number:
            number = self.station_to_number[name]
            if lines:
                current = list(self.graph.station_lines.get(name, []))
                for line in lines:
                    if line not in current:
                        current.append(line)
                self.graph.set_station_lines(name, current)
            return number

        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_node(number)
        self.graph.set_station_lines(name, list(dict.fromkeys(lines)))
        return number

    def add_connection(self, source, dest, distance, line):
        """Add a bidirectional connection between two existing stations."""
        src = self._require_number(source)
        dst = self._require_number(dest)
        if src == dst:
            raise ValueError("A station cannot be connected to itself")
        _check_distance(distance)
        self.graph.add_edge(Edge(src, dst, distance, line))

    # ------------------------------------------------------------------
    # Lookup and name standardisation
    # ------------------------------------------------------------------
    def _require_number(self, name):
        if name not in self.station_to_number:
            raise ValueError(f"Unknown station '{name}'")
        return self.station_to_number[name]

    def number_of(self, name):
        """Return the station number for an official name, or None."""
        return self.station_to_number.get(name)

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def has_station(self, name):
        """Return True if the official station name exists."""
        return name in self.station_to_number

    def station_names(self):
        """Return all official station names in insertion order."""
        return list(self.station_to_number)

    def lines(self):
        """Return a sorted list of all line names in the network."""
        names = set()
        for lines in self.graph.station_lines.values():
            names.update(lines)
        for edge in self.graph.edges():
            names.add(edge.line)
        return sorted(names)

    def standardize_station_name(self, raw):
        """Map user input to the official station name.

        Tolerates surrounding/duplicate whitespace, full-width spaces, letter
        case, and a missing or superfluous trailing '站'.

        Returns:
            str or None: The official name, or None if no station matches.
        """
        if not isinstance(raw, str):
            return None
        cleaned = " ".join(raw.replace("\u3000", " ").split())
        if not cleaned:
            return None
        candidates = [cleaned]
        if cleaned.endswith("站"):
            candidates.append(cleaned[:-1])
        else:
            candidates.append(cleaned + "站")

        for candidate in candidates:
            if candidate in self.station_to_number:
                return candidate

        folded = {name.casefold(): name for name in self.station_to_number}
        for candidate in candidates:
            hit = folded.get(candidate.casefold())
            if hit is not None:
                return hit
        return None

    def suggest_stations(self, raw, limit=3):
        """Return up to ``limit`` station names similar to ``raw``."""
        return difflib.get_close_matches(str(raw), self.station_names(), n=limit, cutoff=0.5)

    # ------------------------------------------------------------------
    # Data update mechanisms
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line through the given ordered stations.

        Args:
            line_name: Name of the new line (must not exist yet).
            station_names: Ordered list of station names (new or existing).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: On invalid or conflicting input (no change is made).
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.lines():
            raise ValueError(f"Line '{line_name}' already exists")
        stations = [s.strip() for s in station_names]
        if len(stations) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(stations)) != len(stations):
            raise ValueError("A line cannot visit the same station twice")
        if len(distances) != len(stations) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for distance in distances:
            _check_distance(distance)

        for name in stations:
            self.add_station(name, [line_name])
        for a, b, distance in zip(stations, stations[1:], distances):
            self.add_connection(a, b, distance, line_name)

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace the lines it serves.

        Returns:
            str: The station's official name after modification.
        """
        number = self._require_number(old_name)
        final_name = old_name
        if new_name is not None and new_name.strip() and new_name.strip() != old_name:
            new_name = new_name.strip()
            if new_name in self.station_to_number:
                raise ValueError(f"Station '{new_name}' already exists")
            del self.station_to_number[old_name]
            self.station_to_number[new_name] = number
            self.number_to_station[number] = new_name
            self.graph.station_lines[new_name] = self.graph.station_lines.pop(old_name, [])
            final_name = new_name
        if lines is not None:
            self.graph.set_station_lines(final_name, lines)
        return final_name

    def update_distance(self, name_a, name_b, distance):
        """Update the distance of an existing connection.

        Raises:
            ValueError: If the stations are unknown, not connected, or the distance is invalid.
        """
        _check_distance(distance)
        edge = self.graph.find_edge(self._require_number(name_a), self._require_number(name_b))
        if edge is None:
            raise ValueError(f"No direct connection between '{name_a}' and '{name_b}'")
        edge.distance = distance

    # ------------------------------------------------------------------
    # Integrity check
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            list[str]: Issue messages prefixed with 'ERROR:' or 'WARNING:'.
            An empty list means no problems were found.
        """
        issues = []
        station_lines = self.graph.station_lines

        # 1. Coverage of main lines.
        for line in MAIN_LINES:
            if not any(line in lines for lines in station_lines.values()):
                issues.append(f"ERROR: main line '{line}' has no stations in the network")

        # 2. Stations without any line.
        for name, lines in station_lines.items():
            if not lines:
                issues.append(f"WARNING: station '{name}' is not assigned to any line")

        # 3. Connection validity and accuracy.
        seen_pairs = set()
        incident_lines = {}
        for edge in self.graph.edges():
            src_name = self.name_of(edge.source)
            dst_name = self.name_of(edge.dest)
            incident_lines.setdefault(edge.source, set()).add(edge.line)
            incident_lines.setdefault(edge.dest, set()).add(edge.line)

            if not isinstance(edge.distance, (int, float)) or edge.distance <= 0:
                issues.append(f"ERROR: connection {src_name}-{dst_name} has invalid distance {edge.distance}")
            elif not MIN_PLAUSIBLE_DISTANCE <= edge.distance <= MAX_PLAUSIBLE_DISTANCE:
                issues.append(
                    f"WARNING: connection {src_name}-{dst_name} distance {edge.distance} m "
                    "is outside the plausible range"
                )
            for endpoint in (src_name, dst_name):
                if edge.line not in station_lines.get(endpoint, []):
                    issues.append(
                        f"ERROR: connection {src_name}-{dst_name} is on '{edge.line}' but "
                        f"station '{endpoint}' is not listed on that line"
                    )
            pair = frozenset((src_name, dst_name))
            if pair in seen_pairs:
                issues.append(f"WARNING: duplicate connection between {src_name} and {dst_name}")
            seen_pairs.add(pair)

        # 4. Lines listed for a station but with no connection on them.
        for name, lines in station_lines.items():
            number = self.number_of(name)
            for line in lines:
                if line not in incident_lines.get(number, set()):
                    issues.append(f"WARNING: station '{name}' lists line '{line}' but has no connection on it")

        # 5. Network connectivity.
        nodes = self.graph.nodes()
        if nodes:
            seen = set()
            components = 0
            for start in nodes:
                if start in seen:
                    continue
                components += 1
                seen.add(start)
                stack = [start]
                while stack:
                    current = stack.pop()
                    for edge in self.graph.neighbors(current):
                        nxt = edge.other(current)
                        if nxt not in seen:
                            seen.add(nxt)
                            stack.append(nxt)
            if components > 1:
                issues.append(f"WARNING: network is split into {components} disconnected components")
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_data(self):
        """Export the network in the subway_data.json structure."""
        stations = [
            {"name": name, "lines": list(self.graph.station_lines.get(name, []))}
            for name in self.station_to_number
        ]
        connections = [
            {
                "source": self.name_of(edge.source),
                "dest": self.name_of(edge.dest),
                "distance": edge.distance,
                "line": edge.line,
            }
            for edge in self.graph.edges()
        ]
        return {"stations": stations, "connections": connections}

    def save(self, path=DATA_FILE_PATH):
        """Persist the current network to a JSON file."""
        save_subway_data(self.to_data(), path)


def _check_distance(distance):
    """Validate a distance value in meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
        raise ValueError(f"Distance must be a positive number of meters, got {distance!r}")
