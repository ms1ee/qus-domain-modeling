"""Status reports and ASCII map visualisation.

The map canvas has a point every 50 units (17x17 points for 0-800). Grid
lines at multiples of 100 are streets ('#'). Cell centres (50, 150, ...) are
shown as '.' unless occupied by a restaurant ('S'), customer ('C') or rider
('R'). Route segments are drawn with '*'.
"""

from rider import STATE_NAMES

MAP_SIZE = 800
CANVAS_STEP = 50
CANVAS_SIZE = MAP_SIZE // CANVAS_STEP + 1

SYMBOL_STREET = "#"
SYMBOL_EMPTY = "."
SYMBOL_ROUTE = "*"
SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"


class DisplayManager:
    """Produces text output for the command-line interface."""

    @staticmethod
    def to_canvas(x, y):
        """Convert map coordinates to canvas ``(row, col)`` indices.

        Args:
            x (int): X coordinate (0-800).
            y (int): Y coordinate (0-800), increasing upwards.

        Returns:
            tuple[int, int]: Canvas row (top = 0) and column.
        """
        col = min(max(round(x / CANVAS_STEP), 0), CANVAS_SIZE - 1)
        row = min(max(CANVAS_SIZE - 1 - round(y / CANVAS_STEP), 0), CANVAS_SIZE - 1)
        return row, col

    @classmethod
    def _draw_segment(cls, canvas, start, end):
        """Draw an axis-aligned route segment onto the canvas."""
        r1, c1 = cls.to_canvas(*start)
        r2, c2 = cls.to_canvas(*end)
        for r in range(min(r1, r2), max(r1, r2) + 1):
            for c in range(min(c1, c2), max(c1, c2) + 1):
                canvas[r][c] = SYMBOL_ROUTE

    @classmethod
    def render_map(cls, riders, orders, route=None):
        """Render the ASCII map.

        Args:
            riders (list[Rider]): Riders to mark with 'R'.
            orders (list[Order]): Active orders; their restaurant and customer
                cells are marked 'S' and 'C'.
            route (list[tuple[int, int]] | None): Optional polyline to draw.

        Returns:
            str: Multi-line map with a legend.
        """
        n = CANVAS_SIZE
        canvas = [
            [SYMBOL_STREET if (r % 2 == 0 or c % 2 == 0) else SYMBOL_EMPTY
             for c in range(n)]
            for r in range(n)
        ]
        if route and len(route) > 1:
            for start, end in zip(route, route[1:]):
                cls._draw_segment(canvas, start, end)
        for order in orders:
            if order.status == "completed":
                continue
            r, c = cls.to_canvas(*order.res_pos)
            canvas[r][c] = SYMBOL_RESTAURANT
            r, c = cls.to_canvas(*order.cus_pos)
            canvas[r][c] = SYMBOL_CUSTOMER
        for rider in riders:
            r, c = cls.to_canvas(rider.x, rider.y)
            canvas[r][c] = SYMBOL_RIDER

        lines = []
        for idx, row in enumerate(canvas):
            y_value = MAP_SIZE - idx * CANVAS_STEP
            label = f"{y_value:>4} " if idx % 2 == 0 else "     "
            lines.append(label + " ".join(row))
        lines.append("     x: 0 (left) .. 800 (right); y: 0 (bottom) .. 800 (top)")
        lines.append("     Legend: R=Rider S=Restaurant C=Customer "
                     "#=Street .=Empty *=Route")
        return "\n".join(lines)

    @staticmethod
    def status_report(riders, funds, tick):
        """Build the system snapshot shown by the ``status`` command.

        Args:
            riders (list[Rider]): All riders.
            funds (int): Current fund balance.
            tick (int): Current simulated time.

        Returns:
            str: Formatted report.
        """
        lines = [f"Tick: {tick}", f"Funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            state = STATE_NAMES.get(rider.state, "unknown")
            if rider.state == 0 and rider.orders:
                state = "idle (queued)"
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: pos=({rider.x}, {rider.y}) "
                f"status={state} orders={len(order_ids)} {order_ids}"
            )
        return "\n".join(lines)

    @staticmethod
    def orders_report(orders):
        """Build the table of all orders.

        Args:
            orders (list[Order]): All orders.

        Returns:
            str: Formatted report.
        """
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"#{o.id} | start t={o.start_time} | restaurant={o.res_pos} | "
                f"customer={o.cus_pos} | distance={o.distance} | "
                f"time={taken} | rider={rider} | status={o.status}"
            )
        return "\n".join(lines)

    @staticmethod
    def riders_report(riders):
        """Build the status-change history for all riders.

        Args:
            riders (list[Rider]): All riders.

        Returns:
            str: Formatted history.
        """
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['tick']:>5} {entry['event']:<22} "
                    f"order={order} at ({entry['x']}, {entry['y']}) "
                    f"state={entry['state']}"
                )
        return "\n".join(lines)
