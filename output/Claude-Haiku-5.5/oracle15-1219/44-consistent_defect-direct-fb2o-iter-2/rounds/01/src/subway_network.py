"""Subway network management: station registry, graph construction, updates
and data integrity checks.

Station numbers are assigned here (sequentially, starting at 0) and the graph
stores only numbers, as required by models.Graph.

Connections from the dataset are loaded in both directions (the subway
network is bidirectional); duplicate edges are never created.
"""
import difflib

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

# Main lines that must be covered by the dataset.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
# Representative stations used for coverage checking.
REPRESENTATIVE_STATIONS = ("Xizhimen", "Dongzhimen", "Fuxingmen")
# Plausible range for a single inter-station distance (meters).
MIN_REASONABLE_DISTANCE = 50
MAX_REASONABLE_DISTANCE = 10000
# Similarity threshold for matching unknown names to the nearest station.
FUZZY_MATCH_CUTOFF = 0.4


class StationNotFoundError(LookupError):
    """Raised when a station name cannot be resolved."""


def _normalize(name):
    """Normalize a name for comparison: lower case, letters and digits only."""
    return "".join(ch for ch in name.lower() if ch.isalnum())


class SubwayNetwork:
    """The Beijing Subway network: graph plus name/number mappings."""

    def __init__(self, data=None, data_path=None):
        """Build the network from parsed data, or from a JSON file.

        Args:
            data: parsed dataset dict (optional).
            data_path: path of the JSON file if data is None (defaults to DATA_FILE_PATH).
        """
        if data is None:
            data = load_subway_data(data_path if data_path is not None else DATA_FILE_PATH)
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self._build(data)

    # ----- construction ---------------------------------------------------
    def _build(self, data):
        for item in data.get("stations", []):
            self.add_station(item["name"], item.get("lines", []))
        for conn in data.get("connections", []):
            # Subway connections are usable in both directions.
            self.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"],
                                bidirectional=True)

    def add_station(self, name, lines=None):
        """Add a station (or merge lines into an existing one). Returns its number."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Station name must not be empty")
        lines = list(lines or [])
        if name in self.station_to_number:
            current = self.graph.get_station_lines(name)
            for line in lines:
                if line not in current:
                    current.append(line)
            self.graph.set_station_lines(name, current)
            return self.station_to_number[name]

        number = len(self.number_to_station)
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, lines)
        return number

    def add_connection(self, source, dest, distance, line, bidirectional=False):
        """Add a connection between two stations on a line.

        Unknown stations are created. The line is recorded for both stations.
        Edges that already exist (same endpoints and line) are not duplicated.
        """
        distance = int(distance)
        if distance <= 0:
            raise ValueError("Connection distance must be positive")
        src = self.add_station(source, [line])
        dst = self.add_station(dest, [line])
        if not self.graph.find_edges(src, dst, line):
            self.graph.add_edge(Edge(src, dst, distance, line))
        if bidirectional and not self.graph.find_edges(dst, src, line):
            self.graph.add_edge(Edge(dst, src, distance, line))

    # ----- lookups --------------------------------------------------------
    def station_names(self):
        """Sorted list of official station names."""
        return sorted(self.station_to_number.keys())

    def get_station_lines(self, name):
        """Lines serving the given (official) station name."""
        return self.graph.get_station_lines(name)

    def all_lines(self):
        """Sorted list of all line names in the network."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        return sorted(lines)

    def stations_on_line(self, line):
        """Sorted list of station names served by a line."""
        return sorted(name for name, lines in self.graph.station_lines.items() if line in lines)

    def standardize_name(self, name):
        """Return the official station name matching name, or None.

        Matching ignores case, spaces and punctuation.
        """
        if name is None:
            return None
        cleaned = name.strip()
        if cleaned in self.station_to_number:
            return cleaned
        key = _normalize(cleaned)
        if not key:
            return None
        for official in self.station_to_number:
            if _normalize(official) == key:
                return official
        return None

    def resolve_station(self, name):
        """Resolve a user-supplied station name.

        Returns (official_name, exact_match). If no exact match exists, the
        nearest name by string similarity is returned with exact_match False.

        Raises:
            StationNotFoundError: if no station is similar enough.
        """
        standard = self.standardize_name(name)
        if standard is not None:
            return standard, True

        keys = {}
        for official in self.station_to_number:
            keys.setdefault(_normalize(official), official)
        matches = difflib.get_close_matches(_normalize(name or ""), list(keys.keys()),
                                            n=1, cutoff=FUZZY_MATCH_CUTOFF)
        if matches:
            return keys[matches[0]], False
        raise StationNotFoundError(f"Station '{name}' does not exist, please check the station name")

    # ----- data updates ---------------------------------------------------
    def add_line(self, line_name, stations, distances, bidirectional=True):
        """Add a new line.

        Args:
            line_name: name of the new line.
            stations: ordered list of station names along the line.
            distances: list of distances (meters) between consecutive stations.
            bidirectional: whether both directions are created.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.all_lines():
            raise ValueError(f"Line '{line_name}' already exists")
        stations = [(s or "").strip() for s in stations]
        if len(stations) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        resolved = [self.standardize_name(s) or s for s in stations]
        for name in resolved:
            self.add_station(name, [line_name])
        for i, distance in enumerate(distances):
            self.add_connection(resolved[i], resolved[i + 1], distance, line_name, bidirectional)

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or lines. Returns the (possibly new) name."""
        standard = self.standardize_name(name)
        if standard is None:
            raise StationNotFoundError(f"Station '{name}' does not exist, please check the station name")
        number = self.station_to_number[standard]
        target = standard
        if new_name and new_name.strip() and new_name.strip() != standard:
            new = new_name.strip()
            if self.standardize_name(new) is not None:
                raise ValueError(f"Station '{new}' already exists")
            del self.station_to_number[standard]
            self.station_to_number[new] = number
            self.number_to_station[number] = new
            self.graph.station_lines[new] = self.graph.station_lines.pop(standard, [])
            target = new
        if lines is not None:
            self.graph.set_station_lines(target, list(lines))
        return target

    def update_distance(self, source, dest, distance, line=None, bidirectional=True):
        """Update the distance between two stations. Returns the number of edges updated."""
        src_name = self.standardize_name(source)
        dst_name = self.standardize_name(dest)
        if src_name is None or dst_name is None:
            raise StationNotFoundError("Both stations must exist to update a distance")
        distance = int(distance)
        if distance <= 0:
            raise ValueError("Distance must be positive")
        src = self.station_to_number[src_name]
        dst = self.station_to_number[dst_name]
        count = self.graph.update_edge_distance(src, dst, distance, line)
        if bidirectional:
            count += self.graph.update_edge_distance(dst, src, distance, line)
        return count

    # ----- integrity checks -----------------------------------------------
    def check_data_integrity(self):
        """Run data integrity checks.

        Returns:
            (ok, messages): ok is False only when hard errors were found;
            messages lists every finding prefixed by ERROR or WARNING.
        """
        messages = []
        errors = 0
        lines = set(self.all_lines())

        # Station coverage.
        for line in MAIN_LINES:
            if line not in lines:
                messages.append(f"WARNING: main line '{line}' is not covered by the station data")
        for rep in REPRESENTATIVE_STATIONS:
            if self.standardize_name(rep) is None:
                messages.append(f"WARNING: representative station '{rep}' not found")

        incoming = {edge.dest for edge in self.graph.edges()}
        for name, number in self.station_to_number.items():
            if not self.graph.adj(number) and number not in incoming:
                errors += 1
                messages.append(f"ERROR: station '{name}' has no connections")

        # Connection integrity and distance accuracy.
        for edge in self.graph.edges():
            src_name = self.number_to_station[edge.source]
            dst_name = self.number_to_station[edge.dest]
            if edge.source == edge.dest:
                errors += 1
                messages.append(f"ERROR: connection from '{src_name}' to itself on '{edge.line}'")
                continue
            if edge.distance <= 0:
                errors += 1
                messages.append(f"ERROR: non-positive distance between '{src_name}' and '{dst_name}'")
            elif not (MIN_REASONABLE_DISTANCE <= edge.distance <= MAX_REASONABLE_DISTANCE):
                messages.append(f"WARNING: distance {edge.distance} m between '{src_name}' and "
                                f"'{dst_name}' on '{edge.line}' is outside the expected range")
            if (edge.line not in self.graph.get_station_lines(src_name)
                    or edge.line not in self.graph.get_station_lines(dst_name)):
                messages.append(f"WARNING: line '{edge.line}' not recorded for '{src_name}' "
                                f"or '{dst_name}'")
            reverse = self.graph.find_edges(edge.dest, edge.source, edge.line)
            if not reverse:
                messages.append(f"WARNING: no reverse connection '{dst_name}' -> '{src_name}' "
                                f"on '{edge.line}'")
            elif any(r.distance != edge.distance for r in reverse):
                messages.append(f"WARNING: inconsistent distance between '{src_name}' and "
                                f"'{dst_name}' on '{edge.line}'")

        messages.append(f"Checked {self.graph.V()} stations and {self.graph.E()} connections, "
                        f"{len(lines)} lines.")
        return errors == 0, messages
