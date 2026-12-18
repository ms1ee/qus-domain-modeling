"""
Path visualization and export for query results.

Builds a PathReport from a computed route and renders it as:
  - console-formatted text (station sequence, distance, transfers, fare)
  - a structured dictionary / JSON document for programmatic use
"""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters):
    """
    Format a distance showing both meters and kilometers.

    Short distances (< 1000 m) are led by meters, long ones by kilometers.
    """
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def _number(value):
    """Return an int for whole numbers, otherwise a rounded float."""
    if float(value).is_integer():
        return int(value)
    return round(float(value), 2)


class PathReport:
    """Summary and details of a computed subway route."""

    def __init__(self, start, end, mode, max_transfers, preferred_lines,
                 stations, distance_m, fare, transfer_count, estimated_time,
                 segments, transfer_stations, lines):
        self.start = start
        self.end = end
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines)
        self.stations = list(stations)
        self.distance_m = distance_m
        self.fare = fare
        self.transfer_count = transfer_count
        self.estimated_time = estimated_time
        self.segments = segments
        self.transfer_stations = transfer_stations
        self.lines = lines

    @classmethod
    def from_path(cls, network, config, stations, edges, transfer_count):
        """
        Build a report from backtracked path data.

        Args:
            network: models.SubwayNetwork used for name lookup.
            config: pathfinding.PathfindingConfig used for the query.
            stations: Station numbers from source to target.
            edges: Edge objects between consecutive stations.
            transfer_count: Transfer count reported by the search.

        Returns:
            PathReport
        """
        if not stations:
            raise ValueError("path must contain at least one station")
        names = [network.name_of(s) for s in stations]
        distance = float(sum(edge.weight for edge in edges))
        fare = Sum_money(distance)

        # Group consecutive edges on the same line into segments.
        segments = []
        for i, edge in enumerate(edges):
            if segments and segments[-1]["line"] == edge.line:
                seg = segments[-1]
                seg["end"] = names[i + 1]
                seg["distance_m"] += float(edge.weight)
                seg["station_count"] += 1
            else:
                segments.append({
                    "line": edge.line,
                    "start": names[i],
                    "end": names[i + 1],
                    "distance_m": float(edge.weight),
                    "station_count": 1,
                })

        transfer_stations = []
        for k in range(len(segments) - 1):
            transfer_stations.append({
                "station": segments[k]["end"],
                "from_line": segments[k]["line"],
                "to_line": segments[k + 1]["line"],
            })

        lines = []
        for seg in segments:
            if seg["line"] not in lines:
                lines.append(seg["line"])

        estimated_time = calculate_estimated_time(distance, transfer_count)

        return cls(
            start=names[0],
            end=names[-1],
            mode=config.mode,
            max_transfers=config.max_transfers,
            preferred_lines=config.preferred_lines,
            stations=names,
            distance_m=distance,
            fare=fare,
            transfer_count=transfer_count,
            estimated_time=estimated_time,
            segments=segments,
            transfer_stations=transfer_stations,
            lines=lines,
        )

    def summary(self):
        """Return the key summary figures of the route."""
        return {
            "total_distance_km": round(self.distance_m / 1000.0, 3),
            "total_fare_yuan": self.fare,
            "transfer_count": self.transfer_count,
            "estimated_time_minutes": self.estimated_time,
        }

    def to_dict(self):
        """Return a JSON-serialisable dictionary of the report."""
        return {
            "query": {
                "start": self.start,
                "end": self.end,
                "mode": self.mode,
                "max_transfers": self.max_transfers,
                "line_preference": self.preferred_lines or None,
            },
            "path": list(self.stations),
            "distance": {
                "meters": _number(self.distance_m),
                "kilometers": round(self.distance_m / 1000.0, 3),
            },
            "fare": self.fare,
            "estimated_time_minutes": self.estimated_time,
            "transfer_count": self.transfer_count,
            "lines": list(self.lines),
            "segments": [
                {
                    "line": seg["line"],
                    "start": seg["start"],
                    "end": seg["end"],
                    "distance_m": _number(seg["distance_m"]),
                    "station_count": seg["station_count"],
                }
                for seg in self.segments
            ],
            "transfer_stations": list(self.transfer_stations),
            "summary": self.summary(),
        }

    def to_json(self, indent=2):
        """Return the report as a JSON string."""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    def to_text(self):
        """Return the console-formatted report."""
        out = []
        out.append("=" * 60)
        out.append(f"Route query: {self.start} -> {self.end}")
        out.append(f"Search mode: {self.mode}")
        if self.max_transfers is not None:
            out.append(f"Max transfers: {self.max_transfers}")
        if self.preferred_lines:
            out.append(f"Line preference: {', '.join(self.preferred_lines)}")
        out.append("-" * 60)
        out.append(f"Station sequence ({len(self.stations)} stations):")
        out.append("  " + " -> ".join(self.stations))
        out.append("")
        out.append("Line segments:")
        for seg in self.segments:
            out.append(
                f"  [{seg['line']}] {seg['start']} -> {seg['end']} "
                f"({seg['station_count']} hop(s), {format_distance(seg['distance_m'])})"
            )
        out.append("")
        out.append("Transfer stations:")
        if not self.transfer_stations:
            out.append("  None (direct route)")
        for t in self.transfer_stations:
            out.append(f"  {t['station']}: {t['from_line']} -> {t['to_line']}")
        out.append("")
        out.append("-" * 60)
        out.append(f"Total distance: {format_distance(self.distance_m)}")
        out.append(f"Transfers: {self.transfer_count}")
        out.append(f"Lines involved: {', '.join(self.lines)}")
        out.append(f"Estimated travel time: {self.estimated_time:.1f} min")
        out.append(f"Fare: {self.fare} yuan")
        out.append("=" * 60)
        return "\n".join(out)
