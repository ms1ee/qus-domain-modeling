"""Construction and querying of the subway network built from raw dataset content."""

from collections import deque
from typing import Dict, List, Optional, Set

from models import Edge, Graph


class SubwayNetwork:
    """Subway network model: a weighted graph plus station name/number mappings.

    Station numbers are assigned here (the caller of Graph), in order of first
    appearance in the dataset. Station names are the official names.
    """

    def __init__(self, data: dict) -> None:
        self.graph = Graph()
        self._name_to_number: Dict[str, int] = {}
        self._number_to_name: Dict[int, str] = {}
        self._lower_index: Dict[str, str] = {}
        self._build(data)

    # ----- construction -------------------------------------------------
    def _register_station(self, name: str) -> int:
        """Return the number of a station, creating it if necessary."""
        if name in self._name_to_number:
            return self._name_to_number[name]
        number = len(self._number_to_name) + 1
        self._name_to_number[name] = number
        self._number_to_name[number] = name
        self._lower_index[name.casefold()] = name
        self.graph.add_node(number)
        return number

    def _build(self, data: dict) -> None:
        """Populate the graph from the 'stations' and 'connections' sections."""
        for station in data.get("stations", []):
            name = str(station["name"]).strip()
            self._register_station(name)
            self.graph.set_station_lines(name, station.get("lines", []))

        for conn in data.get("connections", []):
            src_name = str(conn["source"]).strip()
            dst_name = str(conn["dest"]).strip()
            line = str(conn["line"]).strip()
            src = self._register_station(src_name)
            dst = self._register_station(dst_name)
            self.graph.add_edge(Edge(src, dst, float(conn["distance"]), line))
            # Make sure every endpoint lists the line serving the connection.
            for name in (src_name, dst_name):
                lines = self.graph.station_lines.setdefault(name, [])
                if line not in lines:
                    lines.append(line)

    # ----- queries ------------------------------------------------------
    def official_name(self, user_input: Optional[str]) -> Optional[str]:
        """Standardize a user supplied station name.

        Whitespace is normalized and matching is case-insensitive. Returns the
        official name, or None if no such station exists.
        """
        if user_input is None:
            return None
        text = " ".join(str(user_input).split())
        if not text:
            return None
        if text in self._name_to_number:
            return text
        return self._lower_index.get(text.casefold())

    def has_station(self, name: str) -> bool:
        """Return True if the official station name exists."""
        return name in self._name_to_number

    def number_of(self, name: str) -> int:
        """Return the station number of an official station name.

        Raises:
            KeyError: if the station does not exist.
        """
        return self._name_to_number[name]

    def name_of(self, number: int) -> str:
        """Return the official name of a station number.

        Raises:
            KeyError: if the number does not exist.
        """
        return self._number_to_name[number]

    def station_names(self) -> List[str]:
        """Return all official station names, sorted."""
        return sorted(self._name_to_number.keys())

    def lines_of(self, name: str) -> List[str]:
        """Return the lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def is_transfer(self, name: str) -> bool:
        """Return True if the station is a multi-line interchange station."""
        return len(self.lines_of(name)) > 1

    def all_lines(self) -> List[str]:
        """Return the sorted list of all line names in the network."""
        lines: Set[str] = set()
        for edges in self.graph.adjacency.values():
            for edge in edges:
                lines.add(edge.line)
        return sorted(lines)

    def connected_components(self) -> List[Set[int]]:
        """Return the connected components of the graph as sets of station numbers."""
        seen: Set[int] = set()
        components: List[Set[int]] = []
        for start in self.graph.nodes():
            if start in seen:
                continue
            component: Set[int] = {start}
            seen.add(start)
            queue = deque([start])
            while queue:
                node = queue.popleft()
                for edge in self.graph.get_edges(node):
                    nxt = edge.other_end(node)
                    if nxt not in seen:
                        seen.add(nxt)
                        component.add(nxt)
                        queue.append(nxt)
            components.append(component)
        return components
