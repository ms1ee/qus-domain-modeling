"""Data update mechanisms: adding lines, modifying stations and distances, saving data."""

import json

try:
    from models import Edge
except ImportError:  # imported as part of the 'src' package
    from src.models import Edge


class DataUpdateError(Exception):
    """Raised when a requested data update is invalid."""


class DataManager:
    """Applies updates to a Graph while keeping it internally consistent."""

    def __init__(self, graph):
        self.graph = graph

    def _next_number(self):
        """Return an unused station number of the form S0001, S0002, ..."""
        highest = 0
        for number in self.graph.number_to_station:
            suffix = number[1:]
            if suffix.isdigit():
                highest = max(highest, int(suffix))
        return f"S{highest + 1:04d}"

    def add_station(self, name, lines=()):
        """Add a new station with the given line affiliations."""
        name = name.strip()
        if not name:
            raise DataUpdateError("Station name must not be empty")
        if self.graph.has_station(name):
            raise DataUpdateError(f"Station '{name}' already exists")
        self.graph.register_station(name, self._next_number())
        self.graph.set_station_lines(name, list(lines))
        return self.graph.number_of(name)

    def add_line(self, line_name, station_names, distances):
        """Add a new line through the given ordered stations.

        Args:
            line_name: name of the new line.
            station_names: ordered list of station names on the line.
            distances: list of distances in meters between consecutive stations.
                       Connections are created in both directions because a
                       physical line is traversable both ways.
        """
        line_name = line_name.strip()
        if not line_name:
            raise DataUpdateError("Line name must not be empty")
        if line_name in self.graph.all_lines():
            raise DataUpdateError(f"Line '{line_name}' already exists")

        names = [s.strip() for s in station_names]
        if len(names) < 2:
            raise DataUpdateError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise DataUpdateError("A line cannot visit the same station twice")
        if len(distances) != len(names) - 1:
            raise DataUpdateError("Expected one distance per consecutive station pair")
        for d in distances:
            if isinstance(d, bool) or not isinstance(d, (int, float)) or d <= 0:
                raise DataUpdateError(f"Invalid distance: {d!r}")

        for name in names:
            if not self.graph.has_station(name):
                self.add_station(name, [line_name])
            elif line_name not in self.graph.lines_of(name):
                self.graph.add_line_to_station(name, line_name)

        for a, b, d in zip(names, names[1:], distances):
            na = self.graph.number_of(a)
            nb = self.graph.number_of(b)
            self.graph.add_edge(Edge(na, nb, d, line_name))
            self.graph.add_edge(Edge(nb, na, d, line_name))

    def update_station_info(self, name, new_name=None, new_lines=None):
        """Modify a station's name and/or line affiliations.

        Returns:
            the (possibly new) station name.
        """
        if not self.graph.has_station(name):
            raise DataUpdateError(f"Station '{name}' does not exist")
        current = name
        if new_name is not None and new_name.strip() and new_name.strip() != name:
            current = new_name.strip()
            self.graph.rename_station(name, current)
        if new_lines is not None:
            self.graph.set_station_lines(current, list(new_lines))
        return current

    def update_distance(self, name_a, name_b, distance):
        """Update the distance between two directly connected stations (both directions)."""
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise DataUpdateError(f"Invalid distance: {distance!r}")
        na = self.graph.number_of(name_a)
        nb = self.graph.number_of(name_b)
        if na is None or nb is None:
            raise DataUpdateError("Both stations must exist")
        count = self.graph.update_distance(na, nb, distance)
        count += self.graph.update_distance(nb, na, distance)
        if count == 0:
            raise DataUpdateError(f"No connection between '{name_a}' and '{name_b}'")
        return count

    def export_dict(self):
        """Export the current network in the same schema as subway_data.json."""
        stations = [{"name": name, "lines": self.graph.lines_of(name)}
                    for name in self.graph.station_names()]
        connections = []
        for edge in self.graph.edges():
            connections.append({
                "source": self.graph.name_of(edge.source),
                "dest": self.graph.name_of(edge.dest),
                "distance": edge.distance,
                "line": edge.line,
            })
        return {"stations": stations, "connections": connections}

    def save(self, path):
        """Write the current network to a JSON file."""
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.export_dict(), fh, ensure_ascii=False, indent=2)
