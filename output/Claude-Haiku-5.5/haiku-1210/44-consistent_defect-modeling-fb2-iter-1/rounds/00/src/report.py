"""Path visualisation and report export (console text, JSON and files)."""

import json

from route_service import QueryResult  # noqa: F401  (documented type)


class PathSummary:
    """Key figures extracted from a query result."""

    def __init__(self, total_distance_m, total_fare, transfer_count, estimated_time_min):
        self.total_distance_m = total_distance_m
        self.total_fare = total_fare
        self.transfer_count = transfer_count
        self.estimated_time_min = estimated_time_min


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def summarize(result):
    """Build a PathSummary from a QueryResult."""
    return PathSummary(result.distance_m, result.fare,
                       result.transfer_count, result.estimated_minutes)


def _fare_line(result):
    if result.fare is None:
        return f"Fare: unavailable ({result.fare_error})"
    return f"Fare: {result.fare} yuan"


def _limit_text(result):
    return "unlimited" if result.max_transfers is None else str(result.max_transfers)


def _preference_text(result):
    return ", ".join(result.preferred_lines) if result.preferred_lines else "none"


def to_text(result):
    """Render a QueryResult as console-formatted text."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"Query time      : {result.timestamp}")
    out.append(f"From            : {result.start}")
    out.append(f"To              : {result.end}")
    out.append(f"Mode            : {result.mode}")
    out.append(f"Max transfers   : {_limit_text(result)}")
    out.append(f"Line preference : {_preference_text(result)}")
    out.append("")

    if not result.found:
        msg = f"No route found from '{result.start}' to '{result.end}'"
        if result.max_transfers is not None:
            msg += " within the transfer limit"
        out.append(msg)
        return "\n".join(out)

    out.append("Station sequence (end -> start):")
    for i, name in enumerate(result.station_path, 1):
        out.append(f"  {i:>3}. {name}")
    out.append("")

    out.append("Route segments (start -> end):")
    for seg in result.segments:
        out.append(f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
                   f"({seg['stop_count']} stop(s), {format_distance(seg['distance_m'])})")
    out.append("")

    out.append("Transfers:")
    if result.transfers:
        for t in result.transfers:
            out.append(f"  At {t['station']}: {t['from_line']} -> {t['to_line']}")
    else:
        out.append("  None (direct ride)")
    out.append("Lines involved: " + ", ".join(result.lines))
    out.append("")

    summary = summarize(result)
    out.append("Summary:")
    out.append(f"  Total distance : {format_distance(summary.total_distance_m)}")
    out.append(f"  Transfers      : {summary.transfer_count}")
    out.append(f"  Estimated time : {summary.estimated_time_min:.1f} min")
    out.append(_fare_line(result))
    return "\n".join(out)


def to_json_dict(result):
    """Return a JSON-serialisable dictionary describing the query result."""
    data = {
        "query": {
            "start": result.start,
            "end": result.end,
            "timestamp": result.timestamp,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "found": result.found,
    }
    if not result.found:
        data.update({"path": [], "distance_m": None, "fare": None,
                     "estimated_time_minutes": None, "transfer_count": None,
                     "lines": [], "transfers": [], "segments": []})
        return data

    data.update({
        "path": result.station_path,
        "distance_m": round(result.distance_m, 2),
        "fare": result.fare,
        "fare_error": result.fare_error,
        "estimated_time_minutes": round(result.estimated_minutes, 2),
        "transfer_count": result.transfer_count,
        "lines": result.lines,
        "transfers": result.transfers,
        "segments": [
            {"line": s["line"], "from": s["from"], "to": s["to"],
             "stop_count": s["stop_count"], "distance_m": round(s["distance_m"], 2)}
            for s in result.segments
        ],
    })
    return data


def to_json(result):
    """Render a QueryResult as a JSON string."""
    return json.dumps(to_json_dict(result), ensure_ascii=False, indent=2)


def render(result, fmt):
    """Render a QueryResult in the requested format ('text' or 'json')."""
    if fmt == "json":
        return to_json(result)
    return to_text(result)


def write_report(content, path):
    """Write rendered report content to a file (overwriting it)."""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
        if not content.endswith("\n"):
            fh.write("\n")
