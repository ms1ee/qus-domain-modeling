"""Path visualisation and export: text reports, JSON reports and summaries."""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters) -> str:
    """Meters for short distances, kilometres (with meters) for long ones."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


class PathSummary:
    """Key figures extracted from a route."""

    def __init__(self, total_distance_m, fare, transfer_count, estimated_time_min):
        self.total_distance_m = total_distance_m
        self.fare = fare
        self.transfer_count = transfer_count
        self.estimated_time_min = estimated_time_min


class PathReporter:
    """Builds summaries and textual/JSON reports for a computed route."""

    def __init__(self, network):
        self.network = network

    # ----------------------------------------------------------- helpers
    def _name(self, number):
        return self.network.station_name(number)

    def station_names(self, route) -> list:
        """Station names in travel order (source first)."""
        return [self._name(n) for n in route.stations]

    def segments(self, route) -> list:
        """Group consecutive edges by line.

        Returns a list of dicts with keys: line, names (station names in
        travel order), distance (meters).
        """
        if not route.edges:
            return []
        names = self.station_names(route)
        segs = []
        current = {"line": route.edges[0].line, "names": [names[0]], "distance": 0}
        for i, edge in enumerate(route.edges):
            if edge.line != current["line"]:
                segs.append(current)
                current = {"line": edge.line, "names": [names[i]], "distance": 0}
            current["names"].append(names[i + 1])
            current["distance"] += edge.distance
        segs.append(current)
        return segs

    def transfer_details(self, route) -> list:
        """Transfer stations with the lines before and after each change."""
        segs = self.segments(route)
        details = []
        for k in range(1, len(segs)):
            station = segs[k]["names"][0]
            details.append({
                "station": station,
                "from_line": segs[k - 1]["line"],
                "to_line": segs[k]["line"],
                "lines_at_station": self.network.lines_of(station),
            })
        return details

    def involved_lines(self, route) -> list:
        """Unique line names used by the route, in travel order."""
        return route.lines

    # ----------------------------------------------------------- summary
    def summary(self, route) -> PathSummary:
        distance = route.distance
        return PathSummary(
            total_distance_m=distance,
            fare=Sum_money(distance),
            transfer_count=route.transfer_count,
            estimated_time_min=round(
                calculate_estimated_time(distance, route.transfer_count), 1
            ),
        )

    # ------------------------------------------------------------ text
    def to_text(self, query, route, summary, notes=()) -> str:
        names = self.station_names(route)
        out = []
        out.append("=" * 60)
        out.append("Beijing Subway Fare Query")
        out.append("=" * 60)
        for note in notes:
            out.append(note)
        out.append(f"From: {query['start']}    To: {query['end']}    Mode: {query['mode']}")
        out.append("")
        out.append("Station sequence (end to start):")
        out.append("  " + " -> ".join(reversed(names)))
        out.append("")
        out.append("Route segments (travel order):")
        for seg in self.segments(route):
            out.append(
                f"  [{seg['line']}] {' -> '.join(seg['names'])} "
                f"({format_distance(seg['distance'])})"
            )
        out.append("")
        transfers = self.transfer_details(route)
        if transfers:
            out.append(f"Transfers: {len(transfers)}")
            for t in transfers:
                out.append(
                    f"  Transfer at {t['station']}: {t['from_line']} -> {t['to_line']} "
                    f"(lines at station: {', '.join(t['lines_at_station'])})"
                )
        else:
            out.append("Transfers: 0")
        out.append(f"Lines involved: {', '.join(self.involved_lines(route))}")
        out.append("")
        out.append(f"Total distance: {format_distance(summary.total_distance_m)}")
        out.append(f"Estimated time: {summary.estimated_time_min} min")
        out.append(f"Fare: {summary.fare} yuan")
        out.append("=" * 60)
        return "\n".join(out)

    # ------------------------------------------------------------ json
    def to_dict(self, query, route, summary) -> dict:
        return {
            "query": {
                "start": query["start"],
                "end": query["end"],
                "mode": query["mode"],
                "max_transfers": query["max_transfers"],
                "line_preference": query["line_preference"],
            },
            "path": self.station_names(route),
            "distance_m": summary.total_distance_m,
            "distance_km": round(summary.total_distance_m / 1000.0, 3),
            "fare": summary.fare,
            "estimated_time_min": summary.estimated_time_min,
            "transfer_count": summary.transfer_count,
            "transfers": self.transfer_details(route),
            "lines": self.involved_lines(route),
            "segments": self.segments(route),
        }

    def to_json(self, query, route, summary) -> str:
        return json.dumps(self.to_dict(query, route, summary), ensure_ascii=False, indent=2)
