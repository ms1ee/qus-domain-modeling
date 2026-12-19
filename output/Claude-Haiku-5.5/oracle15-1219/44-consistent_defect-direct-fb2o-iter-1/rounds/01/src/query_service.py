"""Path query service: resolves stations, computes routes, fares and summaries."""

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath
from station_matcher import StationMatcher, StationNotFoundError


class QueryError(Exception):
    """User-facing error raised while answering a query."""


class PathQueryService:
    """Answers route and fare queries against a SubwayNetwork."""

    def __init__(self, network):
        self._network = network
        self._matcher = StationMatcher(network.station_names())

    def resolve_station(self, raw, role):
        """Resolve user input to an official station name.

        Args:
            raw: User-provided station name.
            role: "Starting" or "Ending", used in error messages.

        Returns:
            tuple: ``(official_name, is_exact)``.
        """
        try:
            return self._matcher.match(raw)
        except StationNotFoundError as exc:
            raise QueryError(
                f"{role} station '{exc}' does not exist, please check the station name"
            ) from exc

    def query(
        self,
        start_raw,
        end_raw,
        mode=PathfindingConfig.MODE_SHORTEST_DISTANCE,
        max_transfers=None,
        line_preference=None,
    ):
        """Compute the route, distance, transfers, fare and time between two stations.

        Returns:
            dict: Result with keys ``query``, ``notices``, ``path`` (start to end),
            ``segments``, ``transfers``, ``lines``, ``distance_m``, ``fare``,
            ``transfer_count`` and ``estimated_time_min``.

        Raises:
            QueryError: For any user-facing problem (bad names, same station,
                unreachable destination, invalid options, calculation failures).
        """
        notices = []
        start, start_exact = self.resolve_station(start_raw, "Starting")
        end, end_exact = self.resolve_station(end_raw, "Ending")
        if not start_exact:
            notices.append(
                f"Starting station '{str(start_raw).strip()}' is not an exact name; "
                f"matched to nearest station '{start}'"
            )
        if not end_exact:
            notices.append(
                f"Ending station '{str(end_raw).strip()}' is not an exact name; "
                f"matched to nearest station '{end}'"
            )
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        preferred = []
        if line_preference is not None and str(line_preference).strip():
            line = str(line_preference).strip()
            if line not in self._network.all_line_names():
                raise QueryError(f"Unknown line preference '{line}'")
            preferred = [line]

        try:
            config = PathfindingConfig(mode, max_transfers, preferred)
        except ValueError as exc:
            raise QueryError(str(exc)) from exc

        target_number = self._network.number_of(end)
        try:
            sp = ShortestPath(self._network.graph, self._network.number_of(start), config)
            if not sp.has_path_to(target_number):
                raise QueryError(f"No route found from '{start}' to '{end}'")
            nodes, edges = sp.path_with_edges(target_number)
            transfer_count = sp.get_transfer_count(target_number)
        except QueryError:
            raise
        except Exception as exc:  # defensive: any unexpected path-calculation failure
            raise QueryError(f"Path calculation failed: {exc}") from exc

        names = [self._network.name_of(n) for n in nodes]
        distance = sum(edge.distance for edge in edges)

        try:
            fare = Sum_money(distance)
            estimated = calculate_estimated_time(distance, transfer_count)
        except (TypeError, ValueError) as exc:
            raise QueryError(f"Fare calculation failed: {exc}") from exc

        segments = self._build_segments(names, edges)
        transfers = self._build_transfers(names, edges)
        lines = []
        for segment in segments:
            if segment["line"] not in lines:
                lines.append(segment["line"])

        return {
            "query": {
                "start": start,
                "end": end,
                "mode": mode,
                "max_transfers": max_transfers,
                "line_preference": preferred[0] if preferred else None,
            },
            "notices": notices,
            "path": names,
            "segments": segments,
            "transfers": transfers,
            "lines": lines,
            "distance_m": distance,
            "fare": fare,
            "transfer_count": transfer_count,
            "estimated_time_min": round(estimated, 1),
        }

    @staticmethod
    def _build_segments(names, edges):
        """Group consecutive edges on the same line into route segments."""
        segments = []
        index = 0
        while index < len(edges):
            line = edges[index].line
            end_index = index
            seg_distance = 0
            while end_index < len(edges) and edges[end_index].line == line:
                seg_distance += edges[end_index].distance
                end_index += 1
            segments.append(
                {
                    "line": line,
                    "from": names[index],
                    "to": names[end_index],
                    "stations": end_index - index + 1,
                    "distance_m": seg_distance,
                }
            )
            index = end_index
        return segments

    def _build_transfers(self, names, edges):
        """Describe every line change, including all lines serving the station."""
        transfers = []
        for index in range(1, len(edges)):
            previous, current = edges[index - 1], edges[index]
            if previous.line != current.line:
                station = names[index]
                transfers.append(
                    {
                        "station": station,
                        "from_line": previous.line,
                        "to_line": current.line,
                        "station_lines": self._network.lines_of(station),
                    }
                )
        return transfers
