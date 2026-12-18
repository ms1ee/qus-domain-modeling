"""Query orchestration: validation, path calculation, fare and report generation.

``QueryService`` is the single entry point used by the CLI. It converts raw
user input into a validated ``Query``, runs the path search, prices the route
and renders the requested report. All user-facing failures are raised as
``QueryError`` with a message suitable for display.
"""

from dataclasses import dataclass

from fare_calculator import FareResult, calculate_fare_result
from models import Query, normalize_line
from path_report import (
    PathSummary,
    Report,
    SUPPORTED_FORMATS,
    build_path,
    build_report,
    build_summary,
)
from pathfinding import PathfindingConfig, ShortestPath, VALID_MODES, MODE_SHORTEST_DISTANCE


class QueryError(Exception):
    """A user-facing query error (invalid input, unknown station, no route, ...)."""


@dataclass
class QueryResult:
    """Everything produced by a successful query."""

    query: Query
    path: object
    summary: PathSummary
    fare: FareResult
    report: Report


class QueryService:
    """Runs passenger queries against a ``SubwayNetwork``."""

    def __init__(self, network):
        self._network = network

    @property
    def network(self):
        return self._network

    def run_query(
        self,
        start_input,
        end_input,
        mode=MODE_SHORTEST_DISTANCE,
        max_transfers=None,
        line_preference=None,
        output_format="text",
    ) -> QueryResult:
        """Execute a query and return a ``QueryResult``.

        Raises:
            QueryError: On any validation, routing, fare or report error.
        """
        network = self._network

        # Station validation (standardization and existence).
        start = network.resolve_station(start_input) if start_input is not None else None
        if start is None:
            raise QueryError(
                f"Starting station '{str(start_input).strip()}' does not exist, "
                "please check the station name"
            )
        end = network.resolve_station(end_input) if end_input is not None else None
        if end is None:
            raise QueryError(
                f"Ending station '{str(end_input).strip()}' does not exist, "
                "please check the station name"
            )

        # Logical validation.
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        # Option validation.
        if mode not in VALID_MODES:
            raise QueryError(f"Unknown query mode '{mode}'")
        if output_format not in SUPPORTED_FORMATS:
            raise QueryError(f"Unsupported output format '{output_format}'")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) \
                    or max_transfers < 0:
                raise QueryError("Maximum transfers must be a non-negative integer")
        preferred = []
        if line_preference is not None and str(line_preference).strip():
            pref = str(line_preference).strip()
            known = {normalize_line(x) for x in network.line_names()}
            if normalize_line(pref) not in known:
                raise QueryError(f"Line preference '{pref}' does not exist")
            preferred = [pref]
        else:
            line_preference = None

        query = Query(
            start_station=start,
            end_station=end,
            mode=mode,
            max_transfers=max_transfers,
            line_preference=line_preference,
            output_format=output_format,
        )

        # Path calculation.
        try:
            config = PathfindingConfig(mode=mode, max_transfers=max_transfers,
                                       preferred_lines=preferred)
            source_number = network.get_number(start)
            target_number = network.get_number(end)
            finder = ShortestPath(network.graph, source_number, config)
            if not finder.has_path(target_number):
                limit_note = ""
                if max_transfers is not None:
                    limit_note = f" within {max_transfers} transfer(s)"
                raise QueryError(f"No route found between '{start}' and '{end}'{limit_note}")
            nodes, edges = finder.path_with_edges(target_number)
            names = [network.name_of(n) for n in nodes]
            path = build_path(names, edges, mode)
        except QueryError:
            raise
        except Exception as exc:  # defensive: unexpected algorithm failure
            raise QueryError(f"Path calculation failed: {exc}") from exc

        # Fare calculation.
        try:
            fare = calculate_fare_result(path.total_distance_m)
        except (TypeError, ValueError) as exc:
            raise QueryError(f"Fare calculation failed: {exc}") from exc

        summary = build_summary(path)

        try:
            report = build_report(output_format, query, path, summary, fare)
        except ValueError as exc:
            raise QueryError(f"Report generation failed: {exc}") from exc

        return QueryResult(query=query, path=path, summary=summary, fare=fare, report=report)
