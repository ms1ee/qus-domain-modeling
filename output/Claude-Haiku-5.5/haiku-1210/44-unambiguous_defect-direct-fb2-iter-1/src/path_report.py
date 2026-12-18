"""Path visualisation and report export (console text and JSON)."""

import json

from query_service import QueryResult  # noqa: F401  (documented return type)

FORMAT_TEXT = "text"
FORMAT_JSON = "json"


def build_summary(result):
    """Return the key figures of a query result as a dict."""
    return {
        "total_distance_m": result.total_distance_m,
        "total_distance_km": round(result.total_distance_m / 1000.0, 2),
        "fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time_min,
        "lines": list(result.lines),
    }


def format_text(result):
    """Return a console-formatted report with path details and fare."""
    summary = build_summary(result)
    out = []
    out.append("=" * 60)
    out.append(f"Route: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.preferred_lines:
        out.append(f"Preferred lines: {', '.join(result.preferred_lines)}")
    out.append("-" * 60)

    out.append(f"Station sequence ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for segment in result.segments:
        out.append(
            f"  [{segment.line}] {segment.start} -> {segment.end}: "
            f"{segment.stop_count} stop(s), {segment.distance} m"
        )
    out.append("")

    out.append("Transfers:")
    if not result.transfers:
        out.append("  None (direct trip)")
    else:
        for transfer in result.transfers:
            out.append(f"  At {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    out.append("")

    out.append(
        f"Total distance: {summary['total_distance_m']} m "
        f"({summary['total_distance_km']:.2f} km)"
    )
    out.append(f"Transfers: {result.transfer_count}")
    out.append(f"Lines involved: {', '.join(result.lines) if result.lines else 'none'}")
    out.append(f"Estimated time: {result.estimated_time_min:.1f} min")
    out.append(f"Fare: {result.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def to_json(result, indent=2):
    """Return the query result as a JSON document string."""
    summary = build_summary(result)
    payload = {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "preferred_lines": result.preferred_lines,
        },
        "path": result.stations,
        "segments": [
            {
                "line": segment.line,
                "start": segment.start,
                "end": segment.end,
                "stations": segment.stations,
                "stop_count": segment.stop_count,
                "distance_m": segment.distance,
            }
            for segment in result.segments
        ],
        "transfers": [
            {
                "station": transfer.station,
                "from_line": transfer.from_line,
                "to_line": transfer.to_line,
            }
            for transfer in result.transfers
        ],
        "distance": {
            "meters": summary["total_distance_m"],
            "kilometers": summary["total_distance_km"],
        },
        "fare_yuan": result.fare,
        "estimated_time_minutes": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "lines": result.lines,
    }
    return json.dumps(payload, ensure_ascii=False, indent=indent)


def render_result(result, fmt=FORMAT_TEXT):
    """Render a query result in the requested format ("text" or "json")."""
    if fmt == FORMAT_TEXT:
        return format_text(result)
    if fmt == FORMAT_JSON:
        return to_json(result)
    raise ValueError(f"unsupported output format {fmt!r}")
