"""Text rendering for status reports and the ASCII street map.

The ASCII map has 17x17 characters: one character per 50 units, so the 9
street lines (multiples of 100) fall on even indices and the 8 cell centres
fall on odd-odd indices. Legend: 'R' rider, 'S' restaurant, 'C' customer,
'*' planned route, '#' street, '.' empty space.
"""

from typing import Iterable, List, Sequence, Tuple

from rider import STATE_NAMES

Point = Tuple[int, int]

STEP = 50
CANVAS_SIZE = 17
SYMBOL_STREET = "#"
SYMBOL_EMPTY = "."
SYMBOL_ROUTE = "*"
SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
LEGEND = ("Legend: R=rider S=restaurant C=customer "
          "*=route #=street .=empty (1 char = 50 units, y grows downward)")


def _to_index(value: int) -> int:
    """Map a coordinate to a canvas index."""
    return min(max(value, 0) // STEP, CANVAS_SIZE - 1)


def _segment_cells(p1: Point, p2: Point) -> List[Tuple[int, int]]:
    """Return canvas ``(row, col)`` cells covered by an axis-aligned segment."""
    c1, r1 = _to_index(p1[0]), _to_index(p1[1])
    c2, r2 = _to_index(p2[0]), _to_index(p2[1])
    if c1 == c2:
        return [(r, c1) for r in range(min(r1, r2), max(r1, r2) + 1)]
    if r1 == r2:
        return [(r1, c) for c in range(min(c1, c2), max(c1, c2) + 1)]
    return [(r1, c1), (r2, c2)]


class DisplayManager:
    """Produce text output for the command-line interface."""

    def render_map(self, riders: Iterable, active_orders: Sequence = (),
                   route: Sequence[Point] = ()) -> str:
        """Render the 8x8 grid map as ASCII art.

        Args:
            riders: Riders whose positions are shown as 'R'.
            active_orders: Orders whose restaurant ('S') and customer ('C')
                locations are shown.
            route: Ordered route points drawn as connected '*' segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = [
            [SYMBOL_STREET if (r % 2 == 0 or c % 2 == 0) else SYMBOL_EMPTY
             for c in range(CANVAS_SIZE)]
            for r in range(CANVAS_SIZE)
        ]
        for p1, p2 in zip(route, route[1:]):
            for r, c in _segment_cells(p1, p2):
                canvas[r][c] = SYMBOL_ROUTE
        for p in route:
            canvas[_to_index(p[1])][_to_index(p[0])] = SYMBOL_ROUTE
        for order in active_orders:
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[_to_index(ry)][_to_index(rx)] = SYMBOL_RESTAURANT
            canvas[_to_index(cy)][_to_index(cx)] = SYMBOL_CUSTOMER
        for rider in riders:
            canvas[_to_index(rider.y)][_to_index(rider.x)] = SYMBOL_RIDER

        lines = ["Map (8x8 grid, 800x800 units):"]
        lines.extend(" ".join(row) for row in canvas)
        lines.append(LEGEND)
        return "\n".join(lines)

    def format_status(self, funds: int, riders: Sequence,
                      tick: int) -> str:
        """Return the system snapshot: funds and every rider's state.

        Args:
            funds: Current system funds.
            riders: The rider list.
            tick: Current simulated tick.

        Returns:
            Multi-line status report.
        """
        lines = [
            f"=== System status (tick {tick}) ===",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES[rider.state]:<10} "
                f"speed={rider.speed} orders={len(rider.orders)} [{ids}]")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Return a table with details of every order.

        Args:
            orders: All orders, in creation order.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        lines = ["=== Orders ==="]
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            lines.append(
                f"  Order {o.id:<4} start_tick={o.start_tick:<5} "
                f"restaurant={o.res_pos} customer={o.cus_pos} "
                f"distance={o.distance} time_taken={taken} "
                f"rider={rider} status={o.status}")
        return "\n".join(lines)

    def format_rider_log(self, riders: Sequence) -> str:
        """Return every recorded status change for all riders.

        Args:
            riders: The rider list.

        Returns:
            Multi-line log text grouped by rider.
        """
        if not riders:
            return "No riders."
        lines = ["=== Rider event log ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                oid = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<20} | "
                    f"order {oid} | pos ({entry['x']}, {entry['y']}) | "
                    f"status {STATE_NAMES[entry['state']]}")
        return "\n".join(lines)
