"""Subway network model: builds the weighted graph from the raw dataset."""

from __future__ import annotations

from data_loader import DATA_FILE_PATH
from models import Edge, Graph


class SubwayNetwork:
    """Holds the graph plus the mapping between station names and station numbers."""

    def __init__(self, name: str = "Beijing Subway", data_source: str = str(DATA_FILE_PATH)) -> None:
        self.name = name
        self.data_source = data_source
        self.graph = Graph()
        self.station_to_number: dict[str, str] = {}
        self.number_to_name: dict[str, str] = {}

    @property
    def station_count(self) -> int:
        """Number of stations in the network."""
        return len(self.station_to_number)

    def add_station(self, name: str, lines: list[str] | tuple = ()) -> str:
        """Register a station (if new), merge its lines and return its station number."""
        if name not in self.station_to_number:
            number = f"{len(self.station_to_number) + 1:04d}"
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.add_vertex(number)
        existing = list(self.graph.station_lines.get(name, []))
        merged = existing + [line for line in lines if line not in existing]
        self.graph.set_station_lines(name, merged)
        return self.station_to_number[name]

    def known_lines(self) -> list[str]:
        """All line names in the network, sorted."""
        lines: set[str] = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        for edge in self.graph.edges():
            lines.add(edge.line)
        return sorted(lines)

    def lines_of(self, name: str) -> list[str]:
        """Lines serving the given station name."""
        return list(self.graph.station_lines.get(name, []))


def build_network(data: dict, name: str = "Beijing Subway",
                  data_source: str = str(DATA_FILE_PATH)) -> SubwayNetwork:
    """Build a SubwayNetwork from the subway dataset dictionary."""
    network = SubwayNetwork(name=name, data_source=data_source)

    for station in data.get("stations", []):
        station_name = str(station["name"]).strip()
        lines = [str(line).strip() for line in station.get("lines", [])]
        network.add_station(station_name, lines)

    for conn in data.get("connections", []):
        src = str(conn["source"]).strip()
        dst = str(conn["dest"]).strip()
        line = str(conn["line"]).strip()
        if src == dst:
            # Self-loops carry no travel information; they are reported by the integrity check.
            continue
        src_no = network.add_station(src, [line])
        dst_no = network.add_station(dst, [line])
        network.graph.add_edge(Edge(src_no, dst_no, int(conn["distance"]), line))

    return network
