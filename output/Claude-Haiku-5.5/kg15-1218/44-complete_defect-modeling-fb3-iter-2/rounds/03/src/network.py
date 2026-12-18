"""Subway network modelling: station mapping, name standardization and graph building."""

import difflib

from models import Edge, Graph


def normalize_name(name):
    """Normalize a station name for case- and whitespace-insensitive lookup."""
    return " ".join(str(name).split()).casefold()


class SubwayNetwork:
    """Weighted graph of the subway network plus name <-> number mappings.

    Attributes:
        station_to_number: dict mapping station names to integer numbers.
        number_to_name: dict mapping numbers back to station names.
        graph: The weighted undirected Graph.
    """

    def __init__(self):
        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()
        self._lookup = {}
        self._line_names = set()

    @classmethod
    def from_data(cls, data):
        """Build the network from the parsed subway_data.json content.

        Raises:
            ValueError: if a connection references an unknown station.
        """
        network = cls()
        for station in data.get("stations", []):
            name = station["name"]
            lines = list(station.get("lines", []))
            if name in network.station_to_number:
                merged = network.graph.get_station_lines(name)
                for line in lines:
                    if line not in merged:
                        merged.append(line)
                network.graph.set_station_lines(name, merged)
                network._line_names.update(merged)
                continue

            number = len(network.number_to_name)
            network.station_to_number[name] = number
            network.number_to_name[number] = name
            network._lookup[normalize_name(name)] = name
            network.graph.add_node(number)
            network.graph.set_station_lines(name, lines)
            network._line_names.update(lines)

        for conn in data.get("connections", []):
            source_name = conn["source"]
            dest_name = conn["dest"]
            if source_name not in network.station_to_number:
                raise ValueError(f"connection references unknown station '{source_name}'")
            if dest_name not in network.station_to_number:
                raise ValueError(f"connection references unknown station '{dest_name}'")
            line = conn["line"]
            network._line_names.add(line)
            network.graph.add_edge(
                Edge(
                    network.station_to_number[source_name],
                    network.station_to_number[dest_name],
                    conn["distance"],
                    line,
                )
            )
        return network

    def standardize_name(self, raw_name):
        """Return the canonical station name for user input, or None if unknown."""
        return self._lookup.get(normalize_name(raw_name))

    def suggest_names(self, raw_name, count=3):
        """Return up to ``count`` official station names similar to ``raw_name``."""
        names = list(self.station_to_number.keys())
        return difflib.get_close_matches(str(raw_name).strip(), names, n=count, cutoff=0.6)

    def has_station(self, name):
        """Return True if the canonical station name exists."""
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number for a canonical station name.

        Raises:
            KeyError: if the station is unknown.
        """
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_name[number]

    def station_names(self):
        """Return all canonical station names in numbering order."""
        return list(self.station_to_number.keys())

    def line_names(self):
        """Return a sorted list of all line names in the network."""
        return sorted(self._line_names)
