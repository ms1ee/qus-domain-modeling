"""Subway network management: station registry, name resolution and updates."""

import difflib
import re

from models import Edge, Graph


class StationNotFoundError(LookupError):
    """Raised when a station name cannot be resolved to an official station."""


_SEPARATOR_RE = re.compile(r"[\s_\-\u00b7\u2022]+")


def normalize_name(name) -> str:
    """Normalise a station name for matching.

    Removes whitespace and separators, lowercases the text and drops a
    trailing Chinese "station" character (站).
    """
    text = _SEPARATOR_RE.sub("", str(name).strip().lower())
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


class SubwayNetwork:
    """Holds the subway graph together with station and line registries.

    Station numbers are assigned sequentially by this class and used as
    vertex identifiers in the Graph.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}   # official name -> number
        self.number_to_name = []      # number -> official name
        self.line_names = []          # ordered unique line names
        self.line_stations = {}       # line name -> list of station names
        self._norm_index = {}         # normalised name -> official name

    # ----------------------------------------------------------- construction
    @classmethod
    def from_data(cls, data: dict):
        """Build the network from the dataset dictionary.

        Every connection is listed with a direction in the dataset. Travel is
        allowed in both directions, so the reverse edge is added automatically
        unless the dataset already lists it explicitly.
        """
        net = cls()
        for station in data.get("stations", []):
            net.add_station(station["name"], station.get("lines", []))

        prepared = []
        for conn in data.get("connections", []):
            line = str(conn["line"])
            src = net.add_station(conn["source"], [line])
            dst = net.add_station(conn["dest"], [line])
            prepared.append((src, dst, int(conn["distance"]), line))

        listed = {(s, d) for s, d, _, _ in prepared}
        added = set()
        for src, dst, dist, line in prepared:
            if (src, dst) not in added:
                net.graph.add_edge(Edge(src, dst, dist, line))
                added.add((src, dst))
            if (dst, src) not in listed and (dst, src) not in added:
                net.graph.add_edge(Edge(dst, src, dist, line))
                added.add((dst, src))
        return net

    def _register_line(self, line, station_name):
        if line not in self.line_names:
            self.line_names.append(line)
        members = self.line_stations.setdefault(line, [])
        if station_name not in members:
            members.append(station_name)

    def add_station(self, name, lines=()) -> int:
        """Add a station (or merge lines into an existing one). Returns its number."""
        name = str(name).strip()
        if not name:
            raise ValueError("station name must not be empty")
        if name in self.station_to_number:
            number = self.station_to_number[name]
        else:
            number = len(self.number_to_name)
            self.station_to_number[name] = number
            self.number_to_name.append(name)
            self._norm_index[normalize_name(name)] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        station_lines = self.graph.station_lines[name]
        for line in lines:
            line = str(line)
            if line not in station_lines:
                station_lines.append(line)
            self._register_line(line, name)
        return number

    # -------------------------------------------------------------- lookup
    def has_station(self, name) -> bool:
        return name in self.station_to_number

    def station_number(self, name) -> int:
        """Return the number of an official station name."""
        return self.station_to_number[name]

    def station_name(self, number) -> str:
        return self.number_to_name[number]

    def lines_of(self, name) -> list:
        return list(self.graph.station_lines.get(name, []))

    def all_station_names(self) -> list:
        return list(self.number_to_name)

    def transfer_stations(self) -> list:
        """Official names of stations served by more than one line."""
        return [n for n in self.number_to_name if len(self.lines_of(n)) > 1]

    def resolve(self, name):
        """Map a user-entered name to an official station name.

        Returns:
            (official_name, exact_match) where exact_match is False when the
            name was matched to the nearest station instead.

        Raises:
            StationNotFoundError: If no reasonably close station exists.
        """
        if not isinstance(name, str) or not name.strip():
            raise StationNotFoundError("station name must not be empty")
        key = normalize_name(name)
        if key in self._norm_index:
            return self._norm_index[key], True

        candidates = list(self._norm_index.keys())
        matches = difflib.get_close_matches(key, candidates, n=1, cutoff=0.6)
        if not matches and len(key) >= 2:
            # Substring fallback, e.g. "Dongzhi" -> "Dongzhimen".
            for cand in candidates:
                if len(cand) >= 2 and (key in cand or cand in key):
                    matches = [cand]
                    break
        if matches:
            return self._norm_index[matches[0]], False
        raise StationNotFoundError(
            f"Station '{name.strip()}' does not exist, please check the station name"
        )

    def _exact(self, name) -> str:
        if name in self.station_to_number:
            return name
        raise StationNotFoundError(f"Station '{name}' does not exist")

    # ------------------------------------------------------------ updates
    def add_line(self, line, station_names, distances, bidirectional=True):
        """Add a new line through the given ordered stations.

        Args:
            line: Name of the new line (must not already exist).
            station_names: Ordered station names along the line (at least 2).
            distances: Distances in meters between consecutive stations.
            bidirectional: If True, also add the reverse direction of each link.
        """
        if line in self.line_names:
            raise ValueError(f"line '{line}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("distances must have one entry per consecutive station pair")
        for d in distances:
            if not isinstance(d, int) or isinstance(d, bool) or d <= 0:
                raise ValueError("distances must be positive integers (meters)")
        numbers = [self.add_station(name, [line]) for name in station_names]
        for i, d in enumerate(distances):
            a, b = numbers[i], numbers[i + 1]
            self.graph.add_edge(Edge(a, b, d, line))
            if bidirectional:
                self.graph.add_edge(Edge(b, a, d, line))

    def modify_station(self, name, new_name=None, add_lines=(), remove_lines=()) -> str:
        """Rename a station and/or change the lines serving it.

        Returns:
            The official name of the station after modification.
        """
        official = self._exact(name)
        number = self.station_to_number[official]

        if new_name and new_name.strip() and new_name.strip() != official:
            nn = new_name.strip()
            if nn in self.station_to_number:
                raise ValueError(f"station '{nn}' already exists")
            del self.station_to_number[official]
            self.station_to_number[nn] = number
            self.number_to_name[number] = nn
            self.graph.station_lines[nn] = self.graph.station_lines.pop(official)
            for members in self.line_stations.values():
                for i, member in enumerate(members):
                    if member == official:
                        members[i] = nn
            self._norm_index = {normalize_name(n): n for n in self.number_to_name}
            official = nn

        lines = self.graph.station_lines[official]
        for line in add_lines:
            line = str(line)
            if line not in lines:
                lines.append(line)
            self._register_line(line, official)
        for line in remove_lines:
            if line in lines:
                lines.remove(line)
            members = self.line_stations.get(line, [])
            if official in members:
                members.remove(official)
        return official

    def update_distance(self, src, dst, distance, bidirectional=True) -> int:
        """Update the distance of the link src -> dst (and dst -> src if requested).

        Returns:
            Number of edges updated.

        Raises:
            ValueError: If the link does not exist or distance is invalid.
        """
        if not isinstance(distance, int) or isinstance(distance, bool) or distance <= 0:
            raise ValueError("distance must be a positive integer (meters)")
        a = self.station_to_number[self._exact(src)]
        b = self.station_to_number[self._exact(dst)]
        updated = 0
        for edge in self.graph.find_edges(a, b):
            edge.distance = distance
            updated += 1
        if bidirectional:
            for edge in self.graph.find_edges(b, a):
                edge.distance = distance
                updated += 1
        if updated == 0:
            raise ValueError(f"no connection between '{src}' and '{dst}'")
        return updated
