"""Text rendering: ASCII map, status, order and rider reports."""

from config import CELL_SIZE, GRID_CELLS, MAP_SIZE, ORDER_COMPLETED

# The map is drawn on a canvas with one character per 50 units, so both grid
# lines (multiples of 100) and cell centres (50 + 100k) get their own position.
STEP = CELL_SIZE // 2
CANVAS = MAP_SIZE // STEP + 1  # 17 characters per side


class DisplayManager:
    """Builds the textual output shown to the user.

    Map legend: ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street,
    ``.`` empty cell interior, ``*`` route. The top row is y = 0 and the
    left column is x = 0.
    """

    @staticmethod
    def to_canvas(point) -> tuple:
        """Map an ``(x, y)`` coordinate to a canvas ``(row, col)`` index."""
        col = min(max(round(point[0] / STEP), 0), CANVAS - 1)
        row = min(max(round(point[1] / STEP), 0), CANVAS - 1)
        return (row, col)

    @staticmethod
    def _base_symbol(row: int, col: int) -> str:
        """Return the background symbol for a canvas cell."""
        if row % 2 == 0 or col % 2 == 0:
            return "#"
        return "."

    def _put(self, canvas, point, symbol: str) -> None:
        """Place a symbol at the canvas position of a point."""
        row, col = self.to_canvas(point)
        canvas[row][col] = symbol

    def _draw_line(self, canvas, start, end) -> None:
        """Draw a connected route segment (horizontal first, then vertical)."""
        r1, c1 = self.to_canvas(start)
        r2, c2 = self.to_canvas(end)
        for col in range(min(c1, c2), max(c1, c2) + 1):
            if canvas[r1][col] not in ("S", "C", "R"):
                canvas[r1][col] = "*"
        for row in range(min(r1, r2), max(r1, r2) + 1):
            if canvas[row][c2] not in ("S", "C", "R"):
                canvas[row][c2] = "*"

    def render_map(self, riders=(), orders=(), route=None) -> str:
        """Render the 8x8 grid map with riders, orders and an optional route.

        Args:
            riders: Riders whose current positions are marked with ``R``.
            orders: Orders whose restaurants (``S``) and customers (``C``) are marked.
            route: Optional list of ``(x, y)`` points drawn as a connected line.

        Returns:
            str: Multi-line map text.
        """
        canvas = [[self._base_symbol(r, c) for c in range(CANVAS)]
                  for r in range(CANVAS)]
        if route:
            for start, end in zip(route, route[1:]):
                self._draw_line(canvas, start, end)
        for order in orders:
            self._put(canvas, order.res_pos, "S")
            self._put(canvas, order.cus_pos, "C")
        for rider in riders:
            self._put(canvas, rider.position, "R")

        lines = ["     " + " ".join(str(c * STEP // 100) if c % 2 == 0 else " "
                                     for c in range(CANVAS))]
        for r, row in enumerate(canvas):
            label = f"{r * STEP:>4} "
            lines.append(label + " ".join(row))
        lines.append("")
        lines.append("Legend: R=rider S=restaurant C=customer #=street .=cell *=route")
        lines.append(f"Grid: {GRID_CELLS}x{GRID_CELLS} cells of {CELL_SIZE}x{CELL_SIZE} units; "
                     "x runs left to right, y runs top to bottom (0-800)")
        return "\n".join(lines)

    def format_status(self, snapshot: dict) -> str:
        """Format the output of ``SystemManager.snapshot``.

        Args:
            snapshot: Dictionary produced by ``SystemManager.snapshot``.

        Returns:
            str: Human readable status report.
        """
        lines = [
            f"System funds : {snapshot['funds']}",
            f"Current tick : {snapshot['tick']}",
            f"Rider count  : {len(snapshot['riders'])}",
        ]
        for rider in snapshot["riders"]:
            order_ids = ", ".join(f"#{i}" for i in rider["order_ids"]) or "none"
            lines.append(
                f"  Rider #{rider['rider_id']:<3} pos=({rider['x']}, {rider['y']})"
                f"  status={rider['state_name']:<10}"
                f"  orders={len(rider['order_ids'])} [{order_ids}]"
            )
        return "\n".join(lines)

    def format_orders(self, orders) -> str:
        """Format the complete order history as a table.

        Args:
            orders: Iterable of Order objects.

        Returns:
            str: Table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':>11}")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>9.1f} {taken:>6} {rider:>6} {order.status:>11}"
            )
        completed = sum(1 for o in orders if o.status == ORDER_COMPLETED)
        lines.append(f"Total: {len(orders)} order(s), {completed} completed")
        return "\n".join(lines)

    def format_rider_log(self, riders) -> str:
        """Format the status-change log of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            str: Log text grouped by rider.
        """
        riders = list(riders)
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}/tick, "
                         f"status {rider.state_name}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5}  {entry['event']:<22} "
                    f"order {order:<5} at ({entry['x']}, {entry['y']})"
                )
        return "\n".join(lines)
