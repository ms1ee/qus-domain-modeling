"""Display helpers: status text, order/rider reports and the ASCII map.

The ASCII map is drawn on a 17x17 canvas. Even canvas indices lie on streets
(grid lines), odd-odd indices are cell interiors. Canvas index = coordinate // 50.
"""

from grid import GRID_SIZE
from rider import STATE_NAMES

CANVAS_SIZE = GRID_SIZE * 2 + 1
_MAX_INDEX = CANVAS_SIZE - 1


class DisplayManager:
    """Produces text output for the command-line interface."""

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def render_status(self, tick: int, funds: int, riders: list, pending_count: int) -> str:
        """Return a snapshot of the system state."""
        lines = [
            f"=== System status (tick {tick}) ===",
            f"Funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            lines.append(self._rider_line(rider))
        return "\n".join(lines)

    @staticmethod
    def _rider_line(rider) -> str:
        """Return a one-line summary for a rider."""
        order_ids = [o.id for o in rider.orders] or "-"
        return (
            f"  Rider #{rider.rider_id}: {STATE_NAMES[rider.state]} at "
            f"({rider.x}, {rider.y}), speed={rider.speed}, orders={order_ids}"
        )

    def render_orders(self, orders: list) -> str:
        """Return details for all orders."""
        if not orders:
            return "No orders yet."
        lines = ["=== Orders ==="]
        for o in orders:
            time_txt = "-" if o.time_taken is None else str(o.time_taken)
            rider_txt = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"  Order #{o.id}: start_tick={o.start_tick} "
                f"restaurant={o.res_pos} customer={o.cus_pos} "
                f"distance={o.distance} time_taken={time_txt} "
                f"rider={rider_txt} status={o.status}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: list) -> str:
        """Return the status-change history of every rider."""
        if not riders:
            return "No riders recruited yet."
        lines = ["=== Rider event log ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_txt = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | "
                    f"order {order_txt:<5} | pos ({entry['x']}, {entry['y']}) | "
                    f"state {STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # ASCII map
    # ------------------------------------------------------------------
    @staticmethod
    def _canvas_index(pos) -> tuple:
        """Map a coordinate pair to ``(column, row)`` canvas indices."""
        x, y = pos
        col = min(max(x // 50, 0), _MAX_INDEX)
        row = min(max(y // 50, 0), _MAX_INDEX)
        return (col, row)

    @staticmethod
    def _put(canvas: list, index: tuple, char: str) -> None:
        """Write a character at a canvas ``(column, row)`` index."""
        col, row = index
        canvas[row][col] = char

    def _draw_segment(self, canvas: list, start: tuple, end: tuple) -> None:
        """Draw an axis-aligned connecting line between two canvas indices."""
        col, row = start
        while col != end[0]:
            col += 1 if end[0] > col else -1
            self._put(canvas, (col, row), "-")
        while row != end[1]:
            row += 1 if end[1] > row else -1
            self._put(canvas, (col, row), "|")

    def render_map(self, riders=(), orders=(), trail=None) -> str:
        """Render the 8x8 grid as an ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' cell interior,
        '#' street. Route trails are drawn as connected '-' and '|' segments.

        Args:
            riders: Riders whose current positions are shown.
            orders: Orders whose restaurant and customer points are shown.
            trail: Optional list of ``(x, y)`` points forming a route.

        Returns:
            The multi-line map string.
        """
        canvas = [
            [
                "." if (col % 2 == 1 and row % 2 == 1) else "#"
                for col in range(CANVAS_SIZE)
            ]
            for row in range(CANVAS_SIZE)
        ]
        if trail:
            points = [self._canvas_index(p) for p in trail]
            for start, end in zip(points, points[1:]):
                self._draw_segment(canvas, start, end)
        for order in orders:
            if order is None:
                continue
            self._put(canvas, self._canvas_index(order.res_pos), "S")
            self._put(canvas, self._canvas_index(order.cus_pos), "C")
        for rider in riders:
            self._put(canvas, self._canvas_index((rider.x, rider.y)), "R")

        legend = "Legend: R=rider S=restaurant C=customer .=cell #=street -,|=route"
        rows = [" ".join(row) for row in canvas]
        return "\n".join([legend, *rows])
