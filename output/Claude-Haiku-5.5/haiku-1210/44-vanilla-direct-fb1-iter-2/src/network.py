"""Subway network model: builds the Graph from the dataset and manages updates.

The network is the "caller" that assigns station numbers. It also keeps the
mapping between official station names and numbers, and offers name
standardization and data update operations.
"""
from models import Edge, Graph


class SubwayNetwork:
    """Weighted undirected model of the Beijing Subway network.

    Attributes:
        graph: models.Graph instance.
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        unlisted_stations: set of names referenced by connections but missing from the station list.
        build_issues: list of human-readable problems found while loading the data.
    """

    def __init__(self, data):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.unlisted_stations = set()
        self.build_issues = []
        self._next_number = 0
        self._build(data)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build(self, data):
        for record in data.get("stations", []):
            if not isinstance(record, dict):
                self.build_issues.append(f"invalid station record: {record!r}")
                continue
            name = self._clean_name(record.get("name"))
            if name is None:
                self.build_issues.append(f"station record without a valid name: {record!r}")
                continue
            self._ensure_station(name, self._as_line_list(record.get("lines", [])))

        for record in data.get("connections", []):
            self._load_connection(record)

    def _load_connection(self, record):
        if not isinstance(record, dict):
            self.build_issues.append(f"invalid connection record: {record!r}")
            return
        src = self._clean_name(record.get("source"))
        dst = self._clean_name(record.get("dest"))
        line = self._clean_name(record.get("line"))
        distance = record.get("distance")
        if src is None or dst is None or line is None:
            self.build_issues.append(f"connection with missing source/dest/line: {record!r}")
            return
        if (not isinstance(distance, (int, float)) or isinstance(distance, bool)
                or distance <= 0):
            self.build_issues.append(
                f"connection {src} - {dst} on {line} has invalid distance {distance!r}")
            return
        if src == dst:
            self.build_issues.append(f"connection from '{src}' to itself is ignored")
            return
        for name in (src, dst):
            if name not in self.station_to_number:
                self.unlisted_stations.add(name)
        u = self._ensure_station(src, [line])
        v = self._ensure_station(dst, [line])
        existing = self.graph.find_edge(u, v, line)
        if existing is not None:
            if existing.distance != int(round(distance)):
                self.build_issues.append(
                    f"conflicting distances for {src} - {dst} on {line}: "
                    f"{existing.distance} vs {distance}")
            return
        self.graph.add_edge(Edge(u, v, int(round(distance)), line))

    def _ensure_station(self, name, lines=()):
        """Return the number of a station, creating it if necessary, and merge its lines."""
        number = self.station_to_number.get(name)
        if number is None:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        self._merge_lines(name, lines)
        return number

    def _merge_lines(self, name, lines):
        existing = self.graph.get_station_lines(name)
        for line in lines:
            if line not in existing:
                existing.append(line)
        self.graph.set_station_lines(name, existing)

    @staticmethod
    def _clean_name(value):
        """Normalize whitespace; return None for non-strings or empty strings."""
        if not isinstance(value, str):
            return None
        cleaned = " ".join(value.split())
        return cleaned or None

    def _as_line_list(self, value):
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            return []
        result = []
        for item in value:
            cleaned = self._clean_name(item)
            if cleaned is not None:
                result.append(cleaned)
        return result

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def standardize_name(self, name):
        """Return the official station name matching ``name``, or None.

        Matching ignores surrounding/extra whitespace and letter case.
        """
        cleaned = self._clean_name(name)
        if cleaned is None:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        key = cleaned.casefold()
        matches = [n for n in self.station_to_number if n.casefold() == key]
        return matches[0] if len(matches) == 1 else None

    def number_of(self, name):
        """Return the station number for an official station name (KeyError if unknown)."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return the list of lines serving a station."""
        return self.graph.get_station_lines(name)

    def transfer_stations(self):
        """Return sorted names of stations served by more than one line."""
        return sorted(name for name in self.station_to_number if len(self.lines_of(name)) > 1)

    def line_names(self):
        """Return sorted names of all lines in the network."""
        names = set()
        for lines in self.graph.station_lines.values():
            names.update(lines)
        for edge in self.graph.edges():
            names.add(edge.line)
        return sorted(names)

    def line_matches(self, line):
        """Return the official line name matching ``line`` (case/space-insensitive), or None."""
        key = "".join(str(line).split()).casefold()
        for official in self.line_names():
            if "".join(official.split()).casefold() == key:
                return official
        return None

    def stations_on_line(self, line):
        """Return sorted names of stations that have at least one segment on ``line``."""
        numbers = set()
        for edge in self.graph.edges():
            if edge.line == line:
                numbers.add(edge.source)
                numbers.add(edge.dest)
        return sorted(self.name_of(n) for n in numbers)

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    def add_station(self, name, lines=()):
        """Add a new station. Raises ValueError if it already exists."""
        cleaned = self._clean_name(name)
        if cleaned is None:
            raise ValueError("station name must be a non-empty string")
        if cleaned in self.station_to_number:
            raise ValueError(f"station '{cleaned}' already exists")
        return self._ensure_station(cleaned, self._as_line_list(list(lines)))

    def add_line(self, line_name, stations, distances):
        """Add a new line with its ordered stations and consecutive distances (meters).

        Missing stations are created. Raises ValueError for invalid input or if the
        line already exists.
        """
        line = self._clean_name(line_name)
        if line is None:
            raise ValueError("line name must be a non-empty string")
        if self.line_matches(line) is not None:
            raise ValueError(f"line '{line}' already exists")
        names = [self._clean_name(s) for s in stations]
        if len(names) < 2 or any(n is None for n in names):
            raise ValueError("a line needs at least two valid station names")
        if len(set(names)) != len(names):
            raise ValueError("a line cannot visit the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("distances must contain one value per consecutive station pair")
        for d in distances:
            if isinstance(d, bool) or not isinstance(d, (int, float)) or d <= 0:
                raise ValueError(f"invalid distance {d!r}")
        for i, (a, b) in enumerate(zip(names, names[1:])):
            u = self._ensure_station(a, [line])
            v = self._ensure_station(b, [line])
            self.graph.add_edge(Edge(u, v, int(round(distances[i])), line))

    def modify_station_lines(self, name, lines):
        """Replace the line list of an existing station."""
        if name not in self.station_to_number:
            raise KeyError(f"station '{name}' does not exist")
        cleaned = self._as_line_list(list(lines))
        self.graph.set_station_lines(name, cleaned)

    def rename_station(self, old_name, new_name):
        """Rename an existing station (exact name match)."""
        if old_name not in self.station_to_number:
            raise KeyError(f"station '{old_name}' does not exist")
        new_clean = self._clean_name(new_name)
        if new_clean is None:
            raise ValueError("new station name must be a non-empty string")
        if new_clean != old_name and new_clean in self.station_to_number:
            raise ValueError(f"station '{new_clean}' already exists")
        number = self.station_to_number.pop(old_name)
        self.station_to_number[new_clean] = number
        self.number_to_station[number] = new_clean
        self.graph.station_lines[new_clean] = self.graph.station_lines.pop(old_name)

    def update_distance(self, a, b, distance, line=None):
        """Update the distance between two stations (optionally only on one line).

        Returns the number of updated segments. Raises ValueError for invalid
        distances or if no connection exists.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError(f"invalid distance {distance!r}")
        u = self.number_of(a)
        v = self.number_of(b)
        count = 0
        for edge in list(self.graph.adj(u)):
            if edge.other(u) == v and (line is None or edge.line == line):
                edge.distance = int(round(distance))
                count += 1
        if count == 0:
            raise ValueError(f"no connection between '{a}' and '{b}'")
        return count
