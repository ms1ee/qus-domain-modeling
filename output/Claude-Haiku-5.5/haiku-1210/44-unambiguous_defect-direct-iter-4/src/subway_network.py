"""Subway network model: station registry, graph construction and data updates.

Station names are mapped to integer station numbers (``station_to_number``),
and the weighted undirected graph is stored in ``graph``.
"""

import unicodedata

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph


def _normalize(text):
    """Normalize a name for loose comparison (width, whitespace, case)."""
    return "".join(unicodedata.normalize("NFKC", text).split()).casefold()


class SubwayNetwork:
    """Beijing Subway network built from the dataset dictionary.

    Attributes:
        station_to_number: dict station name -> station number.
        graph: :class:`models.Graph` with station numbers as vertices.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data(DATA_FILE_PATH)
        self.station_to_number = {}
        self._number_to_station = {}
        self._next_number = 0
        self.graph = Graph()
        self._build(data)

    # ----- construction ---------------------------------------------------
    def _register_station(self, name, lines):
        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self._number_to_station[number] = name
        self.graph.add_node(number)
        self.graph.set_station_lines(name, lines)
        return number

    def _build(self, data):
        for station in data["stations"]:
            name = station["name"].strip()
            if not name:
                raise ValueError("station name must not be empty")
            if name in self.station_to_number:
                raise ValueError(f"duplicate station name '{name}'")
            lines = [str(line).strip() for line in station.get("lines", [])]
            self._register_station(name, lines)

        for connection in data["connections"]:
            source = connection["source"].strip()
            dest = connection["dest"].strip()
            if source not in self.station_to_number:
                raise ValueError(f"connection references unknown station '{source}'")
            if dest not in self.station_to_number:
                raise ValueError(f"connection references unknown station '{dest}'")
            distance = int(round(connection["distance"]))
            line = connection["line"].strip()
            self.graph.add_edge(
                Edge(
                    self.station_to_number[source],
                    self.station_to_number[dest],
                    distance,
                    line,
                )
            )

    # ----- lookups --------------------------------------------------------
    def station_names(self):
        """Sorted list of all station names."""
        return sorted(self.station_to_number)

    def station_number(self, name):
        """Return the station number for an exact station name, or None."""
        return self.station_to_number.get(name)

    def get_station_name(self, number):
        """Return the station name for a station number."""
        return self._number_to_station[number]

    def station_lines(self, name):
        """Return the list of lines serving a station (copy)."""
        return self.graph.get_station_lines(name)

    def lines(self):
        """Sorted list of all line names known to the network."""
        names = set()
        for station_lines in self.graph.station_lines.values():
            names.update(station_lines)
        for edge in self.graph.edges():
            names.add(edge.line)
        return sorted(names)

    def stations_on_line(self, line):
        """Sorted station names whose line list contains ``line``."""
        return sorted(
            name
            for name, station_lines in self.graph.station_lines.items()
            if line in station_lines
        )

    def standardize_station_name(self, raw):
        """Map user input to an official station name, or None if not found.

        Accepts surrounding whitespace, full-width characters, letter case and
        an optional trailing '站' (station) suffix.
        """
        if not isinstance(raw, str):
            return None
        text = unicodedata.normalize("NFKC", raw).strip()
        if not text:
            return None
        if text in self.station_to_number:
            return text
        key = _normalize(text)
        candidates = {key}
        if key.endswith("站") and len(key) > 1:
            candidates.add(key[:-1])
        for name in self.station_to_number:
            if _normalize(name) in candidates:
                return name
        return None

    def standardize_line(self, raw):
        """Map user input to an existing line name, or None if not found."""
        if not isinstance(raw, str):
            return None
        key = _normalize(raw)
        if not key:
            return None
        for line in self.lines():
            if _normalize(line) == key:
                return line
        return None

    # ----- data updates ---------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line with consecutive stations and distances (meters).

        Unknown stations are created; known stations gain the new line.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if self.standardize_line(line_name) is not None:
            raise ValueError(f"line '{line_name}' already exists")

        names = [(name or "").strip() for name in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("a line cannot visit the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("expected one distance per consecutive station pair")

        cleaned = []
        for distance in distances:
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                raise ValueError("distances must be numeric")
            if distance <= 0:
                raise ValueError("distances must be positive")
            cleaned.append(int(round(distance)))

        numbers = []
        for name in names:
            canonical = self.standardize_station_name(name) or name
            number = self.station_number(canonical)
            if number is None:
                number = self._register_station(canonical, [line_name])
            else:
                lines = self.graph.get_station_lines(canonical)
                if line_name not in lines:
                    lines.append(line_name)
                    self.graph.set_station_lines(canonical, lines)
            numbers.append(number)

        for index, distance in enumerate(cleaned):
            self.graph.add_edge(Edge(numbers[index], numbers[index + 1], distance, line_name))
        return line_name

    def modify_station(self, name, new_name=None, add_lines=None, remove_lines=None):
        """Rename a station and/or change its line membership.

        Returns the (possibly new) official station name.
        """
        current = self.standardize_station_name(name)
        if current is None:
            raise KeyError(f"station '{name}' does not exist")
        number = self.station_to_number[current]

        target = (new_name or "").strip()
        if target and target != current:
            if target in self.station_to_number:
                raise ValueError(f"station '{target}' already exists")
            del self.station_to_number[current]
            self.station_to_number[target] = number
            self._number_to_station[number] = target
            self.graph.station_lines[target] = self.graph.station_lines.pop(current, [])
            current = target

        lines = self.graph.get_station_lines(current)
        for line in add_lines or []:
            line = line.strip()
            if line and line not in lines:
                lines.append(line)
        for line in remove_lines or []:
            line = line.strip()
            if line in lines:
                lines.remove(line)
        self.graph.set_station_lines(current, lines)
        return current

    def update_distance(self, name_a, name_b, distance, line=None):
        """Update the distance (meters) between two adjacent stations.

        When ``line`` is given only the segment on that line is changed.
        Returns the number of edges updated.
        """
        station_a = self.standardize_station_name(name_a)
        station_b = self.standardize_station_name(name_b)
        if station_a is None:
            raise KeyError(f"station '{name_a}' does not exist")
        if station_b is None:
            raise KeyError(f"station '{name_b}' does not exist")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise ValueError("distance must be numeric")
        if distance <= 0:
            raise ValueError("distance must be positive")

        number_a = self.station_to_number[station_a]
        number_b = self.station_to_number[station_b]
        edges = self.graph.find_edges(number_a, number_b)
        if line is not None:
            edges = [edge for edge in edges if edge.line == line]
        if not edges:
            raise ValueError(f"no connection between '{station_a}' and '{station_b}'")
        for edge in edges:
            self.graph.set_edge_weight(edge, int(round(distance)))
        return len(edges)

    def to_data(self):
        """Export the current network in the dataset JSON structure."""
        stations = []
        for number in sorted(self._number_to_station):
            name = self._number_to_station[number]
            stations.append({"name": name, "lines": self.graph.get_station_lines(name)})
        connections = [
            {
                "source": self._number_to_station[edge.source],
                "dest": self._number_to_station[edge.dest],
                "distance": int(edge.weight),
                "line": edge.line,
            }
            for edge in self.graph.edges()
        ]
        return {"stations": stations, "connections": connections}
