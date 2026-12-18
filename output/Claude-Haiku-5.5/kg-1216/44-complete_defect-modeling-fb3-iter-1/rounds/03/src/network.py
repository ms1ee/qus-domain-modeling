"""Builds the weighted subway network model from the raw dataset."""

from models import Edge, Graph, Station


class SubwayNetwork:
    """In-memory subway network: station numbering, graph, and line membership.

    Station numbers are assigned here (the Graph itself does not assign them).
    Malformed entries are skipped and described in self.warnings.
    """

    def __init__(self, data):
        self.data = data
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self.line_stations = {}
        self.warnings = []
        self._build()

    def _register_station_on_line(self, line, name):
        names = self.line_stations.setdefault(line, [])
        if name not in names:
            names.append(name)

    def _build(self):
        # Stations: assign numbers and record which lines serve each station.
        for entry in self.data.get("stations", []):
            name = str(entry.get("name", "")).strip()
            lines = []
            for line in entry.get("lines", []):
                line_name = str(line).strip()
                if line_name and line_name not in lines:
                    lines.append(line_name)
            if not name:
                self.warnings.append("Station entry without a name was skipped")
                continue
            if name in self.station_to_number:
                self.warnings.append(f"Duplicate station '{name}' was merged")
                existing = self.graph.station_lines[name]
                for line_name in lines:
                    if line_name not in existing:
                        existing.append(line_name)
            else:
                number = len(self.station_to_number)
                self.station_to_number[name] = number
                self.number_to_station[number] = name
                self.graph.add_vertex(number)
                self.graph.set_station_lines(name, lines)
            for line_name in lines:
                self._register_station_on_line(line_name, name)

        # Connections: weighted undirected edges between station numbers.
        for conn in self.data.get("connections", []):
            source = str(conn.get("source", "")).strip()
            dest = str(conn.get("dest", "")).strip()
            line = str(conn.get("line", "")).strip()
            distance = conn.get("distance")
            if source not in self.station_to_number or dest not in self.station_to_number:
                self.warnings.append(f"Connection {source}-{dest} references an unknown station")
                continue
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                self.warnings.append(f"Connection {source}-{dest} has an invalid distance")
                continue
            self.graph.add_edge(
                Edge(
                    self.station_to_number[source],
                    self.station_to_number[dest],
                    float(distance),
                    line,
                )
            )
            self._register_station_on_line(line, source)
            self._register_station_on_line(line, dest)

    # ------------------------------------------------------------------ lookups
    def has_station(self, name):
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number for an official station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def station(self, name):
        """Return a Station description for an official station name."""
        lines = self.lines_of(name)
        return Station(
            id=str(self.number_of(name)),
            name=name,
            is_transfer_station=len(lines) > 1,
        )

    def lines_of(self, name):
        """Return the lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def all_lines(self):
        """Return all line names known to the network."""
        return list(self.line_stations.keys())

    def stations_on_line(self, line):
        """Return the station names served by a line."""
        return list(self.line_stations.get(line, []))

    def transfer_stations(self):
        """Return names of stations where more than one line meets."""
        return [name for name in self.station_to_number if len(self.lines_of(name)) > 1]

    def standardize(self, raw_name):
        """Map user input to an official station name.

        Matching is tolerant of surrounding/extra whitespace, letter case, and a
        trailing '站' suffix. Returns None if no official station matches.
        """
        if raw_name is None:
            return None
        text = " ".join(str(raw_name).split())
        if not text:
            return None
        if text in self.station_to_number:
            return text
        folded = text.casefold()
        for name in self.station_to_number:
            if name.casefold() == folded:
                return name
        if text.endswith("站"):
            base = text[:-1].strip()
            if base in self.station_to_number:
                return base
        return None
