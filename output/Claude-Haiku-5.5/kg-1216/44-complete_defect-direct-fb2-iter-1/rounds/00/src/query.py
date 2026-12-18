"""Query processing: input parsing, validation and route computation."""

from errors import InputFormatError, LogicalInputError, PathfindingError, PathNotFoundError
from pathfinding import PathfindingConfig, ShortestPath
from report import build_path_summary

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


def parse_query_input(text):
    """Split a user query 'Starting Station; Ending Station' into two names.

    Raises:
        InputFormatError: If the separator is missing or a name is empty.
    """
    if text is None or text.count(";") != 1:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start_raw, end_raw = text.split(";")
    start = start_raw.strip()
    end = end_raw.strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def run_query(network, start_input, end_input, config=None):
    """Validate a query, compute the optimal route and build its summary.

    Args:
        network: SubwayNetwork instance.
        start_input, end_input: Station names typed by the user.
        config: PathfindingConfig (defaults to shortest distance mode).

    Returns:
        PathSummary

    Raises:
        StationNotFoundError, LogicalInputError, PathNotFoundError,
        FareCalculationError (all subclasses of SubwayError).
    """
    if config is None:
        config = PathfindingConfig()

    start_name = network.standardize_station(start_input, role="Starting")
    end_name = network.standardize_station(end_input, role="Ending")
    if start_name == end_name:
        raise LogicalInputError("Starting station cannot be the same as the ending station")

    start_num = network.resolve(start_name)
    end_num = network.resolve(end_name)

    try:
        search = ShortestPath(network.graph, start_num, config)
    except PathfindingError as exc:
        raise PathNotFoundError(f"path calculation failed: {exc}") from exc

    if not search.has_path_to(end_num):
        if config.max_transfers is not None:
            message = (f"No route found from '{start_name}' to '{end_name}' "
                       f"within {config.max_transfers} transfer(s)")
        else:
            message = f"No route found from '{start_name}' to '{end_name}'"
        raise PathNotFoundError(message)

    vertices, edges = search.path_with_edges(end_num)
    station_names = [network.name_of(v) for v in vertices]
    return build_path_summary(start_name, end_name, config, station_names, edges)
