"""Subway network data management.

``SubwayNetwork`` keeps the raw station and connection records, assigns
integer station numbers, builds the weighted ``Graph`` used by the path
finder, standardizes user-supplied station names, supports data updates
(adding lines, modifying stations, updating distances), and runs data
integrity checks.
"""

from collections import deque
from typing import Dict, List, Optional, Set

from models import Edge, Graph

# Main lines that must be covered by the dataset (PRD section 4.1).
REQUIRED_MAIN_LINES = (
    "Line 1",
    "Line 2",
    "Line 4",
    "Line 5",
    "Line 6",
    "Line 8",
    "Line 10",
    "Line 13",
    "Line 14",
    "Line 15",
    "Changping Line",
    "Yizhuang Line",
    "Fangshan Line",
    "Airport Line",
)

MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 8000


def _clean_name(value) -> str:
    """Normalize a name: strip and collapse internal whitespace."""
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())


def _extend_unique(target: List[str], items: List[str]) -> None:
    """Append items to target, skipping values already present."""
    for item in items:
        if item not in target:
            target.append(item)


def _normalize_connection(item: dict) -> dict:
    """Validate and normalize one raw connection record."""
    try:
        source = _clean_name(item["source"])
        dest = _clean_name(item["dest"])
        distance = int(item["distance"])
        line = _clean_name(item["line"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Malformed connection record {item!r}: {exc}") from exc
    return {"source": source, "dest": dest, "distance": distance, "line": line}


class SubwayNetwork:
    """Subway network model with data management and integrity checking.

    Attributes:
        station_to_number: Mapping station name -> station number.
        number_to_name: Mapping station number -> station name.
        graph: Weighted undirected graph (rebuilt after every data update).
    """

    def __init__(self, data: dict) -> None:
        """Create the network from a dataset dictionary.

        Args:
            data: Dictionary with ``stations`` and ``connections`` lists.

        Raises:
            ValueError: If the data structure is malformed.
        """
        if not isinstance(data, dict):
            raise ValueError("Subway data must be a dictionary")

        self._stations: Dict[str, List[str]] = {}
        for item in data.get("stations", []):
            if not isinstance(item, dict):
                raise ValueError(f"Malformed station record {item!r}")
            name = _clean_name(item.get("name"))
            if not name:
                raise ValueError(f"Station record without a valid name: {item!r}")
            lines = [_clean_name(line) for line in item.get("lines", [])]
            existing = self._stations.setdefault(name, [])
            _extend_unique(existing, [line for line in lines if line])

        self._connections: List[dict] = [
            _normalize_connection(item) for item in data.get("connections", [])
        ]

        self.station_to_number: Dict[str, int] = {}
        self.number_to_name: Dict[int, str] = {}
        self.graph = Graph()
        self._lower_index: Dict[str, str] = {}
        self._rebuild()

    # ----- internal helpers --------------------------------------------------
    def _rebuild(self) -> None:
        """Reassign station numbers and rebuild the graph from the raw records."""
        names = list(self._stations.keys())
        self.station_to_number = {name: index for index, name in enumerate(names)}
        self.number_to_name = {index: name for index, name in enumerate(names)}
        self._lower_index = {name.lower(): name for name in names}

        graph = Graph()
        for name in names:
            number = self.station_to_number[name]
            graph.add_vertex(number)
            graph.set_station_lines(name, self._stations[name])

        for conn in self._connections:
            source = self.station_to_number.get(conn["source"])
            dest = self.station_to_number.get(conn["dest"])
            if source is None or dest is None or source == dest:
                continue  # reported by check_integrity()
            if conn["distance"] <= 0:
                continue  # reported by check_integrity()
            graph.add_edge(Edge(source, dest, conn["distance"], conn["line"]))
        self.graph = graph

    def _require_station(self, name: str) -> str:
        """Return the official station name or raise ValueError."""
        official = self.standardize_station_name(name)
        if official is None:
            raise ValueError(f"Station '{name}' does not exist")
        return official

    @staticmethod
    def _validate_distance(distance) -> int:
        """Return distance as a positive int or raise ValueError."""
        try:
            value = int(distance)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Distance must be an integer number of meters: {distance!r}") from exc
        if value <= 0:
            raise ValueError(f"Distance must be positive, got {value}")
        return value

    # ----- queries -----------------------------------------------------------
    def standardize_station_name(self, raw: str) -> Optional[str]:
        """Map user input to the official station name.

        Whitespace is normalized and matching is case-insensitive.

        Returns:
            The official station name, or None if the station does not exist.
        """
        cleaned = _clean_name(raw)
        if not cleaned:
            return None
        if cleaned in self._stations:
            return cleaned
        return self._lower_index.get(cleaned.lower())

    def get_station_number(self, name: str) -> Optional[int]:
        """Return the station number for a (standardized) station name."""
        official = self.standardize_station_name(name)
        if official is None:
            return None
        return self.station_to_number.get(official)

    def station_names(self) -> List[str]:
        """Return all official station names."""
        return list(self._stations.keys())

    def lines(self) -> List[str]:
        """Return all subway line names known to the network, sorted."""
        found: Set[str] = set()
        for station_lines in self._stations.values():
            found.update(station_lines)
        for conn in self._connections:
            found.add(conn["line"])
        return sorted(found)

    def line_stations(self, line: str) -> List[str]:
        """Return the station names of a line in travel order.

        The walk starts at a terminal station when one can be identified.
        Stations that belong to the line but are not connected to it are
        appended at the end.
        """
        adjacency: Dict[str, Set[str]] = {}
        for conn in self._connections:
            if conn["line"] != line:
                continue
            adjacency.setdefault(conn["source"], set()).add(conn["dest"])
            adjacency.setdefault(conn["dest"], set()).add(conn["source"])

        ordered_names = [name for name, lines in self._stations.items() if line in lines]
        if not adjacency:
            return ordered_names

        terminals = [name for name in ordered_names if len(adjacency.get(name, ())) == 1]
        start = terminals[0] if terminals else next(
            (name for name in ordered_names if name in adjacency), None
        )
        sequence: List[str] = []
        seen: Set[str] = set()
        current = start
        while current is not None:
            sequence.append(current)
            seen.add(current)
            unvisited = sorted(n for n in adjacency.get(current, ()) if n not in seen)
            current = unvisited[0] if unvisited else None

        for name in ordered_names:
            if name not in seen:
                sequence.append(name)
        return sequence

    def to_dict(self) -> dict:
        """Export the current dataset in the ``subway_data.json`` format."""
        return {
            "stations": [
                {"name": name, "lines": list(lines)} for name, lines in self._stations.items()
            ],
            "connections": [dict(conn) for conn in self._connections],
        }

    # ----- data updates ------------------------------------------------------
    def add_line(self, line_name: str, stations: List[str], distances: List[int]) -> None:
        """Add a new subway line.

        Args:
            line_name: Name of the new line. Must not already exist.
            stations: Ordered station names. Unknown names create new stations.
            distances: Distance in meters between consecutive stations
                (length must be ``len(stations) - 1``).

        Raises:
            ValueError: If the input is invalid.
        """
        line = _clean_name(line_name)
        if not line:
            raise ValueError("Line name must not be empty")
        if line.lower() in {existing.lower() for existing in self.lines()}:
            raise ValueError(f"Line '{line}' already exists")

        names: List[str] = []
        for raw in stations:
            resolved = self.standardize_station_name(raw) or _clean_name(raw)
            if not resolved:
                raise ValueError("Station names must not be empty")
            names.append(resolved)
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("A line must not list the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must equal the number of stations minus one")
        checked = [self._validate_distance(d) for d in distances]

        for name in names:
            if name not in self._stations:
                self._stations[name] = [line]
            else:
                _extend_unique(self._stations[name], [line])

        for index, distance in enumerate(checked):
            self._connections.append(
                {"source": names[index], "dest": names[index + 1], "distance": distance, "line": line}
            )
        self._rebuild()

    def modify_station(
        self,
        name: str,
        new_name: Optional[str] = None,
        lines: Optional[List[str]] = None,
    ) -> None:
        """Rename a station and/or replace the lines serving it.

        Raises:
            ValueError: If the station does not exist, the new name is taken,
                or the new line list is empty.
        """
        official = self._require_station(name)

        if new_name is not None:
            target = _clean_name(new_name)
            if not target:
                raise ValueError("New station name must not be empty")
            if target != official and target in self._stations:
                raise ValueError(f"Station '{target}' already exists")
            if target != official:
                renamed: Dict[str, List[str]] = {}
                for key, value in self._stations.items():
                    renamed[target if key == official else key] = value
                self._stations = renamed
                for conn in self._connections:
                    if conn["source"] == official:
                        conn["source"] = target
                    if conn["dest"] == official:
                        conn["dest"] = target
                official = target

        if lines is not None:
            cleaned = [_clean_name(line) for line in lines if _clean_name(line)]
            if not cleaned:
                raise ValueError("A station must belong to at least one line")
            unique: List[str] = []
            _extend_unique(unique, cleaned)
            self._stations[official] = unique

        self._rebuild()

    def update_distance(self, source: str, dest: str, distance: int) -> None:
        """Update the distance between two directly connected stations.

        Raises:
            ValueError: If a station is unknown, the distance is invalid, or the
                stations are not directly connected.
        """
        first = self._require_station(source)
        second = self._require_station(dest)
        value = self._validate_distance(distance)

        found = False
        for conn in self._connections:
            if {conn["source"], conn["dest"]} == {first, second}:
                conn["distance"] = value
                found = True
        if not found:
            raise ValueError(f"No direct connection between '{first}' and '{second}'")
        self._rebuild()

    # ----- integrity check ---------------------------------------------------
    def check_integrity(self) -> List[str]:
        """Run data integrity checks and return the findings.

        Checks performed:
            * coverage of the required main lines,
            * station data consistency (lines, isolated stations),
            * connection integrity (known endpoints, line membership, no self-loops),
            * distance accuracy (positive, plausible, consistent when repeated),
            * network connectivity.

        Returns:
            A list of messages prefixed with ``ERROR:`` or ``WARNING:``.
            An empty list means no problems were found.
        """
        issues: List[str] = []
        station_set = set(self._stations)

        # Coverage of main lines.
        served_lines = set(self.lines())
        for line in REQUIRED_MAIN_LINES:
            if line not in served_lines:
                issues.append(f"ERROR: main line '{line}' is not covered by the station data")
                continue
            count = sum(1 for lines in self._stations.values() if line in lines)
            if count < 2:
                issues.append(f"WARNING: main line '{line}' has only {count} station(s)")

        # Station data.
        for name, lines in self._stations.items():
            if not lines:
                issues.append(f"ERROR: station '{name}' has no subway line")

        # Connection integrity and distance accuracy.
        adjacency: Dict[str, Set[str]] = {name: set() for name in self._stations}
        pair_distances: Dict[frozenset, Set[int]] = {}
        for index, conn in enumerate(self._connections, start=1):
            label = f"connection #{index} ({conn['source']} - {conn['dest']}, {conn['line']})"
            source_ok = conn["source"] in station_set
            dest_ok = conn["dest"] in station_set
            if not source_ok:
                issues.append(f"ERROR: {label} references unknown station '{conn['source']}'")
            if not dest_ok:
                issues.append(f"ERROR: {label} references unknown station '{conn['dest']}'")
            if conn["source"] == conn["dest"]:
                issues.append(f"ERROR: {label} connects a station to itself")
            if conn["distance"] <= 0:
                issues.append(f"ERROR: {label} has non-positive distance {conn['distance']}")
            elif conn["distance"] < MIN_REASONABLE_DISTANCE_M or conn["distance"] > MAX_REASONABLE_DISTANCE_M:
                issues.append(
                    f"WARNING: {label} has a suspicious distance of {conn['distance']} m"
                )
            for endpoint, ok in ((conn["source"], source_ok), (conn["dest"], dest_ok)):
                if ok and conn["line"] not in self._stations[endpoint]:
                    issues.append(
                        f"ERROR: {label}: station '{endpoint}' is not served by line '{conn['line']}'"
                    )
            if source_ok and dest_ok and conn["source"] != conn["dest"]:
                adjacency[conn["source"]].add(conn["dest"])
                adjacency[conn["dest"]].add(conn["source"])
                key = frozenset((conn["source"], conn["dest"]))
                pair_distances.setdefault(key, set()).add(conn["distance"])

        for key, distances in pair_distances.items():
            if len(distances) > 1:
                pair = " - ".join(sorted(key))
                issues.append(f"WARNING: conflicting distances {sorted(distances)} recorded for {pair}")

        # Each station of a line should be connected to that line.
        for name, lines in self._stations.items():
            for line in lines:
                touched = any(
                    conn["line"] == line and name in (conn["source"], conn["dest"])
                    for conn in self._connections
                )
                if not touched:
                    issues.append(f"WARNING: station '{name}' has no connection on line '{line}'")

        # Isolated stations and connectivity.
        for name in self._stations:
            if not adjacency[name]:
                issues.append(f"WARNING: station '{name}' is isolated (no connections)")

        if self._stations:
            start = next(iter(self._stations))
            seen: Set[str] = {start}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for neighbour in adjacency[current]:
                    if neighbour not in seen:
                        seen.add(neighbour)
                        queue.append(neighbour)
            unreachable = [name for name in self._stations if name not in seen]
            if unreachable:
                issues.append(
                    f"WARNING: {len(unreachable)} station(s) are not reachable from '{start}'"
                )
        return issues
