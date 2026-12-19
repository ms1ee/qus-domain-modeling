"""Text rendering for the map, status, order and rider log views."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Sequence

from grid import GridMap, Location
from order_model import STATUS_COMPLETED, STATUS_REJECTED
from rider import STATE_NAMES


class DisplayManager:
    """Builds ASCII views of the simulation.

    The map is drawn on a lattice with one character per 50 units, so both
    intersections and cell centres are visible:

    * ``+`` street intersection, ``-`` horizontal street, ``|`` vertical street.
    * ``.`` empty cell centre, ``R`` restaurant, ``C`` customer.
    * ``*`` planned route, ``0``-``9`` rider id modulo 10.
    """

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create the display.

        Args:
            grid_map: Map used for the layout (default 800x800 map).
        """
        self.grid = grid_map or GridMap()
        self.step = self.grid.cell_size // 2
        self.lattice = self.grid.map_size // self.step + 1
        self.symbol_map: Dict[str, str] = {
            "empty": ".",
            "intersection": "+",
            "horizontal_road": "-",
            "vertical_road": "|",
            "restaurant": "R",
            "customer": "C",
            "route": "*",
        }

    def _index(self, value: int) -> int:
        """Convert a coordinate to a clamped lattice index."""
        idx = int(round(value / self.step))
        return max(0, min(self.lattice - 1, idx))

    def _cell(self, loc: Location) -> tuple:
        """Return the ``(row, col)`` lattice position of ``loc``."""
        return self._index(loc.y), self._index(loc.x)

    def _base_canvas(self) -> List[List[str]]:
        """Return the street and empty-cell background of the map."""
        sym = self.symbol_map
        canvas: List[List[str]] = []
        for row in range(self.lattice):
            line: List[str] = []
            for col in range(self.lattice):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(sym["intersection"])
                elif row % 2 == 0:
                    line.append(sym["horizontal_road"])
                elif col % 2 == 0:
                    line.append(sym["vertical_road"])
                else:
                    line.append(sym["empty"])
            canvas.append(line)
        return canvas

    def _sample(self, a: Location, b: Location) -> List[Location]:
        """Return points sampled along the segment from ``a`` to ``b``."""
        dx = b.x - a.x
        dy = b.y - a.y
        steps = max(abs(dx), abs(dy)) // self.step
        if steps == 0:
            return [a]
        return [
            Location(round(a.x + dx * k / steps), round(a.y + dy * k / steps))
            for k in range(steps + 1)
        ]

    def render_map(
        self,
        riders: Optional[Iterable[Any]] = None,
        orders: Optional[Iterable[Any]] = None,
        route_start: Optional[Location] = None,
        route_waypoints: Sequence[Location] = (),
    ) -> str:
        """Render the city map with riders, active orders and an optional route.

        Args:
            riders: Riders to mark on the map.
            orders: Orders whose restaurant and customer points are shown.
                Completed and rejected orders are skipped.
            route_start: Start point of a route to draw, or None.
            route_waypoints: Route points following ``route_start``.

        Returns:
            Multi-line string.
        """
        canvas = self._base_canvas()
        sym = self.symbol_map
        roads = {
            sym["empty"],
            sym["intersection"],
            sym["horizontal_road"],
            sym["vertical_road"],
        }

        for order in orders or []:
            if order.status in (STATUS_COMPLETED, STATUS_REJECTED):
                continue
            row, col = self._cell(order.res_pos)
            canvas[row][col] = sym["restaurant"]
            row, col = self._cell(order.cus_pos)
            canvas[row][col] = sym["customer"]

        if route_start is not None:
            points = [route_start, *route_waypoints]
            for a, b in zip(points, points[1:]):
                for loc in self._sample(a, b):
                    row, col = self._cell(loc)
                    if canvas[row][col] in roads:
                        canvas[row][col] = sym["route"]

        for rider in riders or []:
            row, col = self._cell(rider.location)
            canvas[row][col] = str(rider.rider_id % 10)

        return self._format(canvas)

    def _format(self, canvas: List[List[str]]) -> str:
        """Join the canvas into printable lines with axis labels."""
        lines = ["Map (y in units, top = 800):"]
        for row in reversed(range(self.lattice)):
            y_value = row * self.step
            label = f"{y_value:>4} " if row % 2 == 0 else "     "
            lines.append(label + " ".join(canvas[row]))
        footer = "     " + " ".join(
            str(col * self.step // 100) if col % 2 == 0 else " "
            for col in range(self.lattice)
        )
        lines.append(footer + "   (x in hundreds)")
        lines.append(
            "Legend: + intersection, -/| street, R restaurant, C customer, "
            "* route, 0-9 riders, . cell centre"
        )
        return "\n".join(lines)

    def render_status(
        self,
        tick: int,
        funds: int,
        riders: Sequence[Any],
        problems: Sequence[str] = (),
    ) -> str:
        """Render the system snapshot.

        Args:
            tick: Current simulation tick.
            funds: Current system funds.
            riders: Riders to list.
            problems: Consistency problems to report.

        Returns:
            Multi-line string.
        """
        lines = [
            f"Tick: {tick} | Funds: {funds} | Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  No riders recruited yet.")
        for rider in riders:
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"  Rider {rider.rider_id}: {rider.state_name:<11} at "
                f"({rider.x}, {rider.y}) | speed {rider.speed} | "
                f"orders {len(rider.orders)} [{order_ids}]"
                + (" | special case" if rider.special_case else "")
            )
        if problems:
            lines.append("Consistency warnings:")
            lines.extend(f"  - {problem}" for problem in problems)
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of all orders.

        Args:
            orders: Order objects to show.

        Returns:
            Multi-line string.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':>10}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.res_pos.x},{order.res_pos.y})"
            customer = f"({order.cus_pos.x},{order.cus_pos.y})"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>6} {taken:>6} {rider:>6} {order.status:>10}"
            )
        return "\n".join(lines)

    def render_rider_events(self, riders: Sequence[Any]) -> str:
        """Render every status-change record of all riders in time order.

        Args:
            riders: Riders whose logs are merged.

        Returns:
            Multi-line string.
        """
        entries = [entry for rider in riders for entry in rider.log]
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        return self.render_events(entries)

    def render_events(self, entries: Sequence[Dict[str, Any]]) -> str:
        """Render a list of log entries.

        Args:
            entries: Dictionaries as stored in :attr:`rider.Rider.log`.

        Returns:
            Multi-line string.
        """
        lines = []
        for entry in entries:
            order = "-" if entry["order_id"] is None else str(entry["order_id"])
            state = STATE_NAMES.get(entry["state"], "unknown")
            lines.append(
                f"  t={entry['tick']:<5} rider {entry['rider_id']:<3} "
                f"{entry['event']:<20} order {order:<4} "
                f"at ({entry['x']}, {entry['y']}) state {state}"
            )
        return "\n".join(lines)
