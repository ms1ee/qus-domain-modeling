"""Query service: input parsing, station verification and route computation."""
from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class QueryError(Exception):
    """Raised for any user-facing query problem (input, unknown station, no route, fare error)."""


class RouteResult:
    """The complete result of a route query."""

    def __init__(self, start, end, config, station_names, distance_m, fare,
                 transfer_count, estimated_time_min, segments, transfers, lines):
        self.start = start
        self.end = end
        self.mode = config.mode
        self.max_transfers = config.max_transfers
        self.preferred_lines = list(config.preferred_lines)
        self.station_names = station_names      # ordered station names, start to end
        self.distance_m = distance_m            # total distance in meters
        self.fare = fare                        # yuan (int)
        self.transfer_count = transfer_count
        self.estimated_time_min = estimated_time_min
        self.segments = segments                # list of dict: line, stations, distance_m
        self.transfers = transfers              # list of dict: station, from_line, to_line
        self.lines = lines                      # ordered unique list of line names used


class RouteService:
    """Parses "Starting Station; Ending Station" queries and computes routes."""

    SEPARATOR = ";"
    FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"

    def __init__(self, network):
        self.network = network

    def resolve_station(self, name, role="Starting"):
        """Return the official station name for ``name`` or raise QueryError."""
        official = self.network.standardize_name(name)
        if official is None:
            raise QueryError(
                f"{role} station '{name}' does not exist, please check the station name")
        return official

    def parse_query(self, text):
        """Parse 'Starting Station; Ending Station' and return (start, end) official names."""
        if not isinstance(text, str) or self.SEPARATOR not in text:
            raise QueryError(self.FORMAT_MESSAGE)
        parts = text.split(self.SEPARATOR)
        if len(parts) != 2:
            raise QueryError(self.FORMAT_MESSAGE)
        start_raw, end_raw = parts[0].strip(), parts[1].strip()
        if not start_raw or not end_raw:
            raise QueryError(self.FORMAT_MESSAGE)
        start = self.resolve_station(start_raw, "Starting")
        end = self.resolve_station(end_raw, "Ending")
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")
        return start, end

    def find_route(self, start, end, config=None):
        """Compute the route between two station names and return a RouteResult."""
        config = config if config is not None else PathfindingConfig()
        start = self.resolve_station(start, "Starting")
        end = self.resolve_station(end, "Ending")
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        src = self.network.number_of(start)
        dst = self.network.number_of(end)
        try:
            searcher = ShortestPath(self.network.graph, src, config)
        except ValueError as exc:
            raise QueryError(f"Path calculation failed: {exc}") from exc

        if not searcher.has_path_to(dst):
            raise QueryError(
                f"No route found from '{start}' to '{end}' under the current settings "
                f"(max transfers: {config.max_transfers if config.max_transfers is not None else 'unlimited'})")

        nodes, edges = searcher.path_with_edges(dst)
        distance = sum(edge.distance for edge in edges)
        station_names = [self.network.name_of(n) for n in nodes]

        segments = self._build_segments(station_names, edges)
        transfers = self._build_transfers(segments)
        transfer_count = len(transfers)
        lines = []
        for seg in segments:
            if seg["line"] not in lines:
                lines.append(seg["line"])

        try:
            fare = Sum_money(distance)
            est_time = calculate_estimated_time(distance, transfer_count)
        except (ValueError, TypeError) as exc:
            raise QueryError(f"Fare calculation failed: {exc}") from exc

        return RouteResult(
            start=start,
            end=end,
            config=config,
            station_names=station_names,
            distance_m=distance,
            fare=fare,
            transfer_count=transfer_count,
            estimated_time_min=est_time,
            segments=segments,
            transfers=transfers,
            lines=lines,
        )

    @staticmethod
    def _build_segments(station_names, edges):
        """Group consecutive edges on the same line into segments."""
        segments = []
        if not edges:
            return segments
        seg_start = 0
        for i in range(1, len(edges) + 1):
            if i == len(edges) or edges[i].line != edges[seg_start].line:
                seg_edges = edges[seg_start:i]
                segments.append({
                    "line": edges[seg_start].line,
                    "stations": station_names[seg_start:i + 1],
                    "distance_m": sum(e.distance for e in seg_edges),
                })
                seg_start = i
        return segments

    @staticmethod
    def _build_transfers(segments):
        """Derive transfer stations from the boundaries between line segments."""
        transfers = []
        for k in range(1, len(segments)):
            prev_seg = segments[k - 1]
            transfers.append({
                "station": prev_seg["stations"][-1],
                "from_line": prev_seg["line"],
                "to_line": segments[k]["line"],
            })
        return transfers
