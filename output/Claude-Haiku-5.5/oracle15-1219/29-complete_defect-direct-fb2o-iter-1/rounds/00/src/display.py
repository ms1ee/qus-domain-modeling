"""Text rendering: ASCII map, status, order table and rider logs.

The map shows the 800x800 area sampled every 50 units (17x17 points).
Street lines (multiples of 100) are '#', cell centers are '.'.
Legend: R rider, S restaurant, C customer, '-' and '|' route segments.
"""

from path_planner import GRID_SIZE

MAP_STEP = 50
MAP_POINTS = GRID_SIZE // MAP_STEP + 1  # 17
STREET_STEP = 100


class DisplayManager:
    """Produces formatted text for the command-line interface."""

    @staticmethod
    def _to_cell(point):
        """Convert an (x, y) coordinate to map (col, row) indices."""
        col = min(max(round(point[0] / MAP_STEP), 0), MAP_POINTS - 1)
        row = min(max(round(point[1] / MAP_STEP), 0), MAP_POINTS - 1)
        return col, row

    def render_map(self, riders=(), route=(), restaurants=(), customers=()):
        """Render the ASCII map.

        Args:
            riders: Riders whose positions are marked 'R'.
            route: Sequence of (x, y) points drawn as connected segments.
            restaurants: (x, y) restaurant positions marked 'S'.
            customers: (x, y) customer positions marked 'C'.

        Returns:
            Multi-line string.
        """
        n = MAP_POINTS
        canvas = []
        for row in range(n):
            y = row * MAP_STEP
            line = []
            for col in range(n):
                x = col * MAP_STEP
                on_street = x % STREET_STEP == 0 or y % STREET_STEP == 0
                line.append("#" if on_street else ".")
            canvas.append(line)

        cells = [self._to_cell(p) for p in route]
        for (c1, r1), (c2, r2) in zip(cells, cells[1:]):
            if c1 == c2:
                for r in range(min(r1, r2), max(r1, r2) + 1):
                    if canvas[r][c1] in ".#":
                        canvas[r][c1] = "|"
            elif r1 == r2:
                for c in range(min(c1, c2), max(c1, c2) + 1):
                    if canvas[r1][c] in ".#":
                        canvas[r1][c] = "-"

        for point in restaurants:
            c, r = self._to_cell(point)
            canvas[r][c] = "S"
        for point in customers:
            c, r = self._to_cell(point)
            canvas[r][c] = "C"
        for rider in riders:
            c, r = self._to_cell((rider.x, rider.y))
            canvas[r][c] = "R"

        lines = ["      " + "".join(
            f"{(c * MAP_STEP) // STREET_STEP:<2}" if (c * MAP_STEP) % STREET_STEP == 0 else "  "
            for c in range(n)
        )]
        for row in range(n):
            y = row * MAP_STEP
            cells_text = " ".join(canvas[row]) + " "
            lines.append(f"{y:>4}  {cells_text}")
        lines.append(
            "Legend: R rider  S restaurant  C customer  # street  "
            ". cell center  -/| route"
        )
        return "\n".join(lines)

    def format_status(self, funds, tick, riders):
        """Format the system snapshot shown by the 'status' command."""
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={rider.state_name} speed={rider.speed} "
                f"special_case={rider.special_case} orders={order_ids}"
            )
        return "\n".join(lines)

    def format_orders(self, orders):
        """Format the order table shown by the 'orders' command."""
        if not orders:
            return "No orders recorded."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Time':>6} {'Eff':>7} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            eff = "-" if o.efficiency is None else f"{o.efficiency:.2f}"
            time_taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.res_pos):>12} "
                f"{str(o.cus_pos):>12} {o.distance:>6} {time_taken:>6} "
                f"{eff:>7} {rider:>6} {o.status:<11}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Format the event history of every rider."""
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({rider.state_name}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order={order:<5} at ({entry['x']}, {entry['y']}) "
                    f"state={entry['state']}"
                )
        return "\n".join(lines)
