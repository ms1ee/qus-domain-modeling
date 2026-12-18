"""Status displays and ASCII map visualisation."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from path_planner import MAP_SIZE

STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}
SCALE = 50  # map units per ASCII character


def _fmt(point: Sequence[int]) -> str:
    """Format a point as ``(x,y)``."""
    return f"({point[0]},{point[1]})"


class DisplayManager:
    """Builds text output for status, orders, rider logs and the map.

    The ASCII map uses an 17x17 character grid: each character represents
    50 units, so street intersections (multiples of 100) fall on even
    indices and street lines are drawn as '#'.

    Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
    '.' empty space, '*' planned route.
    """

    def render_map(self, riders: Iterable[Any] = (),
                   orders: Iterable[Any] = (),
                   route: Optional[Sequence[Sequence[int]]] = None) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders whose locations are shown as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') points
                are shown.
            route: Optional waypoint list drawn as '*' along the streets.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = MAP_SIZE // SCALE + 1
        grid: List[List[str]] = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(size)]
            for r in range(size)
        ]

        if route:
            for a, b in zip(route, route[1:]):
                for r, c in self._segment_cells(a, b):
                    grid[r][c] = "*"

        for order in orders:
            r, c = self._cell(order.res_pos)
            grid[r][c] = "S"
            r, c = self._cell(order.cus_pos)
            grid[r][c] = "C"

        for rider in riders:
            r, c = self._cell((rider.x, rider.y))
            grid[r][c] = "R"

        header = "    " + " ".join(f"{c * SCALE // 10:>1}" if False else " "
                                    for c in range(size))
        lines = ["".join(row) for row in grid]
        legend = "Legend: R=Rider S=Restaurant C=Customer #=Street .=Empty *=Route"
        return "\n".join(lines + [legend])

    @staticmethod
    def _cell(point: Sequence[int]) -> Tuple[int, int]:
        """Convert a map point to ``(row, col)`` character indices."""
        x, y = point
        col = min(max(int(round(x / SCALE)), 0), MAP_SIZE // SCALE)
        row = min(max(int(round(y / SCALE)), 0), MAP_SIZE // SCALE)
        return row, col

    def _segment_cells(self, a: Sequence[int],
                       b: Sequence[int]) -> List[Tuple[int, int]]:
        """Return the character cells covered by an axis-aligned segment."""
        r1, c1 = self._cell(a)
        r2, c2 = self._cell(b)
        cells: List[Tuple[int, int]] = []
        if c1 == c2:
            for r in range(min(r1, r2), max(r1, r2) + 1):
                cells.append((r, c1))
        else:
            for c in range(min(c1, c2), max(c1, c2) + 1):
                cells.append((r1, c))
        return cells

    def format_status(self, funds: int, tick: int, riders: Sequence[Any],
                      issues: Sequence[str] = ()) -> str:
        """Return the system snapshot used by the 'status' command."""
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            active = rider.active_order_count()
            order_ids = [o.id for o in rider.orders if o.status != "completed"]
            lines.append(
                f"  Rider {rider.rider_id}: position {_fmt(rider.position)}, "
                f"status {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"active orders {active} {order_ids}"
            )
        for issue in issues:
            lines.append(f"  WARNING: {issue}")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Any]) -> str:
        """Return a table of all orders."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Time':>6} {'Rider':>6} {'Status':>10}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = o.duration if o.duration is not None else "-"
            rider = f"R{o.rider_id}" if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_tick:>6} {_fmt(o.res_pos):>12} "
                f"{_fmt(o.cus_pos):>12} {o.distance:>6} {str(taken):>6} "
                f"{rider:>6} {o.status:>10}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders: Sequence[Any]) -> str:
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no entries)")
            for entry in rider.log:
                order = (f"order {entry['order_id']}"
                         if entry["order_id"] is not None else "-")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | "
                    f"{order:<10} | {_fmt((entry['x'], entry['y']))} | "
                    f"{STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)

    def format_route(self, result: dict, riders: Sequence[Any],
                     orders: Sequence[Any]) -> str:
        """Return the report and route map shown after an order is accepted."""
        if result["new_rider"]:
            assign = f"New rider R{result['rider_id']} recruited and assigned."
        else:
            assign = f"Assigned to rider R{result['rider_id']}."
        route_text = " -> ".join(_fmt(p) for p in result["route"])
        lines = [
            f"Order #{result['order_id']} accepted.",
            f"Restaurant (grid): {_fmt(result['restaurant'])}   "
            f"Customer (grid): {_fmt(result['customer'])}",
            assign,
            f"Route: {route_text}",
            f"Speed: {result['speed']} units/tick | "
            f"Distance: {result['distance']} units | "
            f"Estimated time: {result['eta_ticks']} ticks",
            "",
            self.render_map(riders, orders, result["route"]),
        ]
        return "\n".join(lines)
