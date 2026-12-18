"""Status text and ASCII map rendering.

The ASCII map shows the 800x800 coordinate space as a 16x16 character grid,
each character representing a 50x50 unit block (top-left origin, y grows
downward). Symbols:
    R -- rider          S -- restaurant (active order)
    C -- customer (active order)     * -- planned route
    # -- street (grid line at multiples of 100)     . -- empty
"""
from rider import STATE_NAMES

MAP_CELLS = 16
POINT_STEP = 50
MAP_LIMIT = MAP_CELLS - 1


class DisplayManager:
    """Builds text output for status, orders, rider history and maps."""

    @staticmethod
    def _to_cell(value):
        """Map a coordinate to a character column/row index (0-15)."""
        return min(max(int(value), 0) // POINT_STEP, MAP_LIMIT)

    def _put(self, grid, row, col, symbol, overwrite_all):
        """Place a symbol in the grid.

        Args:
            grid: 2D list of characters.
            row: Row index.
            col: Column index.
            symbol: Character to place.
            overwrite_all: When False only '.' and '#' are overwritten.
        """
        current = grid[row][col]
        if overwrite_all or current in (".", "#"):
            grid[row][col] = symbol

    def _draw_segment(self, grid, start, end, symbol):
        """Draw an axis-aligned route segment with ``symbol``."""
        sx, sy = start
        ex, ey = end
        c1, c2 = self._to_cell(sx), self._to_cell(ex)
        r1, r2 = self._to_cell(sy), self._to_cell(ey)
        if r1 == r2:
            for col in range(min(c1, c2), max(c1, c2) + 1):
                self._put(grid, r1, col, symbol, False)
        elif c1 == c2:
            for row in range(min(r1, r2), max(r1, r2) + 1):
                self._put(grid, row, c1, symbol, False)
        else:
            # Non-axis-aligned input: draw both legs of an L shape.
            for col in range(min(c1, c2), max(c1, c2) + 1):
                self._put(grid, r1, col, symbol, False)
            for row in range(min(r1, r2), max(r1, r2) + 1):
                self._put(grid, row, c2, symbol, False)

    def build_grid(self, riders, orders, route=None):
        """Create the character grid for the current simulation state.

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of Order objects; only active ones are shown.
            route: Optional list of (x, y) waypoints drawn as '*'.

        Returns:
            2D list of single characters, indexed [row][col].
        """
        grid = [["." for _ in range(MAP_CELLS)] for _ in range(MAP_CELLS)]
        for row in range(MAP_CELLS):
            y = row * POINT_STEP
            for col in range(MAP_CELLS):
                x = col * POINT_STEP
                if x % 100 == 0 or y % 100 == 0:
                    grid[row][col] = "#"
        if route:
            for start, end in zip(route, route[1:]):
                self._draw_segment(grid, start, end, "*")
        for order in orders:
            if order.status == "completed":
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            self._put(grid, self._to_cell(ry), self._to_cell(rx), "S", True)
            self._put(grid, self._to_cell(cy), self._to_cell(cx), "C", True)
        for rider in riders:
            self._put(grid, self._to_cell(rider.y), self._to_cell(rider.x), "R", True)
        return grid

    def render_map(self, riders, orders, route=None):
        """Return the ASCII map as a multi-line string.

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of Order objects.
            route: Optional route waypoints to draw.

        Returns:
            Printable map text including a legend.
        """
        grid = self.build_grid(riders, orders, route)
        lines = ["      " + " ".join(f"{c * POINT_STEP // 100:<1}" if False else
                                    ("|" if (c * POINT_STEP) % 100 == 0 else " ")
                                    for c in range(MAP_CELLS))]
        for row in range(MAP_CELLS):
            label = f"{row * POINT_STEP:>4} |"
            lines.append(label + " " + " ".join(grid[row]))
        lines.append("")
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "*=route #=street .=empty")
        lines.append("Each character = 50x50 units; y increases downward.")
        return "\n".join(lines)

    def format_status(self, funds, time, riders):
        """Return a status snapshot for all riders.

        Args:
            funds: Current system funds.
            time: Current tick.
            riders: Iterable of Rider objects.

        Returns:
            Multi-line status text.
        """
        riders = list(riders)
        lines = [
            f"System funds : {funds}",
            f"Current tick : {time}",
            f"Rider count  : {len(riders)}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            active = rider.active_orders()
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x},{rider.y}) "
                f"status={STATE_NAMES.get(rider.state, 'unknown')} "
                f"active_orders={len(active)} "
                f"order_list={order_ids if order_ids else '[]'}"
            )
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line text table.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Ticks':>6} {'Rider':>6} {'Status':>10}")
        lines = [header, "-" * len(header)]
        for o in orders:
            ticks = "-" if o.ticks_taken is None else str(o.ticks_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.res_pos):>12} "
                f"{str(o.cus_pos):>12} {o.distance:>6} {ticks:>6} "
                f"{rider:>6} {o.status:>10}"
            )
        return "\n".join(lines)

    def format_rider_history(self, riders):
        """Return the status-change history of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line text listing each logged event.
        """
        riders = list(riders)
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} order={order:<6} "
                    f"pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)

    def format_order_created(self, order, rider, new_rider, ticks, funds):
        """Return the summary shown after a successful ``start`` command.

        Args:
            order: The created Order.
            rider: Rider that received the order.
            new_rider: Newly recruited Rider, or None.
            ticks: Estimated ticks to complete the delivery.
            funds: Current system funds.

        Returns:
            Multi-line summary text.
        """
        recruit_text = (f"yes (Rider #{new_rider.rider_id}, funds now {funds})"
                        if new_rider else "no")
        return "\n".join([
            f"Order #{order.id} accepted.",
            f"Restaurant grid point : {order.res_pos}",
            f"Customer grid point   : {order.cus_pos}",
            f"Distance (R->C)       : {order.distance} units",
            f"New rider added       : {recruit_text}",
            f"Assigned rider        : #{rider.rider_id} "
            f"(speed {rider.speed} units/tick)",
            f"Estimated time        : {ticks} ticks",
        ])
