"""Rendering of query results as console text or JSON."""

import json


SEPARATOR = "-" * 60


def format_distance(meters):
    """Show a distance in meters and kilometers, e.g. '850 m (0.85 km)'."""
    return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"


def format_text(result):
    """Render a QueryResult as human readable console text."""
    lines = []
    lines.append("=" * 60)
    lines.append("Beijing Subway Fare Query")
    lines.append("=" * 60)
    lines.append(f"Query time     : {result.timestamp}")
    lines.append(f"From           : {result.start_station}")
    lines.append(f"To             : {result.end_station}")
    lines.append(f"Mode           : {result.mode}")
    if result.max_transfers is not None:
        lines.append(f"Max transfers  : {result.max_transfers}")
    if result.line_preference:
        lines.append(f"Line preference: {', '.join(result.line_preference)}")
    lines.append(SEPARATOR)

    lines.append(f"Route ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, start=1):
        lines.append(f"  {index:>3}. {name}")
    lines.append(SEPARATOR)

    lines.append("Line segments:")
    for segment in result.segments:
        lines.append(
            f"  {segment.line}: {segment.start} -> {segment.end} "
            f"({segment.station_count} stations, {format_distance(segment.distance_m)})"
        )
    lines.append(SEPARATOR)

    if result.transfers:
        lines.append("Transfer stations:")
        for transfer in result.transfers:
            lines.append(
                f"  {transfer.station}: {transfer.from_line} -> {transfer.to_line} "
                f"(lines at station: {', '.join(transfer.station_lines)})"
            )
    else:
        lines.append("No transfers required.")
    lines.append(SEPARATOR)

    lines.append(f"Total distance : {format_distance(result.total_distance_m)}")
    lines.append(f"Transfers      : {result.transfer_count}")
    lines.append(f"Lines involved : {', '.join(result.lines)}")
    lines.append(f"Estimated time : {result.estimated_time_minutes:.0f} min")
    lines.append(f"Fare: {result.fare_yuan} yuan")
    lines.append("=" * 60)
    return "\n".join(lines)


def format_json(result):
    """Render a QueryResult as an indented JSON document."""
    return json.dumps(result.to_dict(), ensure_ascii=False, indent=2)


def render(result, fmt="text"):
    """Render a QueryResult in the requested format ('text' or 'json')."""
    if fmt == "text":
        return format_text(result)
    if fmt == "json":
        return format_json(result)
    raise ValueError(f"Unsupported output format '{fmt}'")
