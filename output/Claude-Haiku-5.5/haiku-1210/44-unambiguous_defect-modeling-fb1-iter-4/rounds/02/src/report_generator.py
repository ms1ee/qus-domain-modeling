"""Path reports (console text and JSON) and path summaries."""

import json
from typing import Any, Dict, List, Optional, Tuple

from models import InputValidationError, Path, Query, SubwayError

REPORT_FORMATS: Tuple[str, ...] = ("text", "json")


def summarize_path(path: Path) -> Dict[str, Any]:
    """Extract key information from a path.

    Returns:
        Dictionary with total distance (m and km), fare, transfer count,
        estimated time, and station count.
    """
    return {
        "totalDistanceMeters": round(path.totalDistanceMeters, 1),
        "totalDistanceKm": path.totalDistanceKm,
        "totalFare": path.totalFare,
        "transferCount": path.transferCount,
        "estimatedTimeMinutes": path.estimatedTimeMinutes,
        "stationCount": len(path.stations),
    }


class ReportGenerator:
    """Formats query results for the console or for file export.

    Attributes:
        format: ``"text"`` or ``"json"``.
        outputFile: Optional file path used by ``write``.
    """

    def __init__(self, format: str = "text", outputFile: Optional[str] = None) -> None:
        if format not in REPORT_FORMATS:
            raise InputValidationError(f"Unsupported output format '{format}'")
        self.format = format
        self.outputFile = outputFile

    def generate(self, query: Query, path: Path) -> str:
        """Render a single query result in the configured format."""
        if self.format == "json":
            return json.dumps(self.to_dict(query, path), ensure_ascii=False, indent=2)
        return self.render_text(query, path)

    def export(self, results: List[Tuple[Query, Path]]) -> str:
        """Render all results of a session in the configured format.

        JSON output is a list of result objects; text output is the
        concatenation of the text reports separated by blank lines.
        """
        if self.format == "json":
            return json.dumps(
                [self.to_dict(query, path) for query, path in results],
                ensure_ascii=False,
                indent=2,
            )
        return "\n\n".join(self.render_text(query, path) for query, path in results)

    def write(self, results: List[Tuple[Query, Path]]) -> None:
        """Write all results to ``outputFile`` (overwriting it).

        Raises:
            SubwayError: If the file cannot be written.
        """
        if not self.outputFile:
            return
        content = self.export(results)
        try:
            with open(self.outputFile, "w", encoding="utf-8") as handle:
                handle.write(content + "\n")
        except OSError as exc:
            raise SubwayError(f"Cannot write output file '{self.outputFile}': {exc}") from exc

    def to_dict(self, query: Query, path: Path) -> Dict[str, Any]:
        """Build the structured (JSON-serializable) representation of a result."""
        summary = summarize_path(path)
        return {
            "query": {
                "startStation": query.startStation,
                "endStation": query.endStation,
                "mode": query.mode,
                "maxTransfers": query.maxTransfers,
                "linePreference": query.linePreference,
            },
            "path": {
                "stations": list(path.stations),
                "segments": [
                    {
                        "order": seg.order,
                        "line": seg.line,
                        "startStation": seg.startStation,
                        "endStation": seg.endStation,
                        "distanceMeters": round(seg.distanceMeters, 1),
                        "hopCount": seg.hopCount,
                    }
                    for seg in path.segments
                ],
                "transfers": [
                    {
                        "stationName": t.stationName,
                        "fromLine": t.fromLine,
                        "toLine": t.toLine,
                        "stationLines": list(t.stationLines),
                    }
                    for t in path.transfers
                ],
            },
            "distanceMeters": summary["totalDistanceMeters"],
            "distanceKm": summary["totalDistanceKm"],
            "fare": summary["totalFare"],
            "estimatedTimeMinutes": summary["estimatedTimeMinutes"],
            "transferCount": summary["transferCount"],
            "lines": list(path.lines),
        }

    def render_text(self, query: Query, path: Path) -> str:
        """Render a human-readable console report."""
        summary = summarize_path(path)
        out: List[str] = []
        out.append("=" * 60)
        out.append("Beijing Subway Route")
        out.append("=" * 60)
        out.append(f"From: {query.startStation}")
        out.append(f"To:   {query.endStation}")
        out.append(f"Mode: {query.mode}")
        if query.maxTransfers is not None:
            out.append(f"Max transfers: {query.maxTransfers}")
        if query.linePreference:
            out.append(f"Line preference: {query.linePreference}")
        out.append("")

        out.append(f"Station sequence ({summary['stationCount']} stations):")
        for index, name in enumerate(path.stations, start=1):
            out.append(f"  {index:>3}. {name}")
        out.append("")

        out.append("Line segments:")
        for seg in path.segments:
            out.append(
                f"  [{seg.order}] {seg.line}: {seg.startStation} -> {seg.endStation} "
                f"({seg.hopCount} hops, {seg.distanceMeters / 1000.0:.2f} km)"
            )
        out.append("")

        out.append("Transfer details:")
        if not path.transfers:
            out.append("  No transfers required.")
        for t in path.transfers:
            out.append(
                f"  - Transfer at {t.stationName}: {t.fromLine} -> {t.toLine} "
                f"(lines at this station: {', '.join(t.stationLines)})"
            )
        out.append("")

        out.append(
            f"Total distance: {summary['totalDistanceMeters']:.0f} m "
            f"({summary['totalDistanceKm']:.2f} km)"
        )
        out.append(f"Transfers: {summary['transferCount']}")
        out.append(f"Lines involved: {', '.join(path.lines)}")
        out.append(f"Estimated travel time: {summary['estimatedTimeMinutes']:.1f} minutes")
        out.append(f"Fare: {summary['totalFare']} yuan")
        out.append("=" * 60)
        return "\n".join(out)
