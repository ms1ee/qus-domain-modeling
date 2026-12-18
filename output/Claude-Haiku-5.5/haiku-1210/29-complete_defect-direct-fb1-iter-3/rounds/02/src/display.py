"""Display: ASCII map, status, order tables, rider logs and route maps."""

import math

from order_model import GRID_SIZE, manhattan, to_cell_index
from rider import STATE_NAMES

EMPTY = "."
STREET = "#"
RIDER = "R"
RESTAURANT = "S"
CUSTOMER = "C"
SAMPLE_STEP = 10

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Enter restaurant and customer coordinates (0-800)
  status  (st)         Show funds, tick, and all riders
  orders  (o)          Show all order details
  riders  (r)          Show every rider status change log
  map     (m)          Show the 8x8 ASCII map
  tick [n]  (t)        Advance the simulation by n ticks (default 1)
  save [file]          Save state to JSON (default dispatch_state.json)
  history (hist)       Show recent commands
  help    (h, ?)       Show this help
  quit    (q, exit)    Exit the program
Shortcuts: !! repeats the last command, !n repeats history entry n."""


class DisplayManager:
    """Renders simulator state as text for the command line."""

    @staticmethod
    def cell_of(point):
        """Return the (column, row) grid cell containing a map point."""
        return (to_cell_index(point[0]), to_cell_index(point[1]))

    @staticmethod
    def _sample_segment(start, end):
        """Sample points along an axis-aligned segment (inclusive of end)."""
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        dist = abs(dx) + abs(dy)
        if dist == 0:
            return [start]
        sign_x = (dx > 0) - (dx < 0)
        sign_y = (dy > 0) - (dy < 0)
        points = []
        for travelled in range(0, dist + 1, SAMPLE_STEP):
            step = min(travelled, dist)
            points.append((start[0] + sign_x * min(step, abs(dx)),
                           start[1] + sign_y * min(step, abs(dy))))
        if points[-1] != tuple(end):
            points.append(tuple(end))
        return points

    @classmethod
    def route_cells(cls, start, waypoints):
        """Return the grid cells crossed by a route.

        Args:
            start: Starting point ``(x, y)``.
            waypoints: Ordered route points.

        Returns:
            List of unique ``(column, row)`` tuples in traversal order.
        """
        cells = []
        current = tuple(start)
        for waypoint in waypoints:
            for point in cls._sample_segment(current, tuple(waypoint)):
                cell = cls.cell_of(point)
                if cell not in cells:
                    cells.append(cell)
            current = tuple(waypoint)
        return cells

    def render_map(self, riders, orders=(), path_cells=()):
        """Render the 8x8 ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street/route,
        '.' empty. Riders overwrite markers, markers overwrite streets.

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of Order objects (completed ones are hidden).
            path_cells: Cells to mark as streets/route.

        Returns:
            Multi-line string.
        """
        grid = [[EMPTY] * GRID_SIZE for _ in range(GRID_SIZE)]
        for col, row in path_cells:
            grid[row][col] = STREET
        for order in orders:
            if order.status == "completed":
                continue
            col, row = self.cell_of(order.res_pos)
            grid[row][col] = RESTAURANT
            col, row = self.cell_of(order.cus_pos)
            grid[row][col] = CUSTOMER
        for rider in riders:
            col, row = self.cell_of(rider.position)
            grid[row][col] = RIDER
        lines = ["    " + " ".join(str(c) for c in range(GRID_SIZE))]
        for row in range(GRID_SIZE - 1, -1, -1):
            lines.append(f"{row} | " + " ".join(grid[row]))
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=street/route .=empty (x across, y up)")
        return "\n".join(lines)

    def render_route(self, start, waypoints, speed, riders=(), orders=()):
        """Render the route of an assigned rider as a connected map.

        Args:
            start: Rider's starting position.
            waypoints: Planned route points.
            speed: Rider speed in units per tick.
            riders: Riders to show on the map.
            orders: Orders whose markers should be shown.

        Returns:
            Multi-line string with the map and route statistics.
        """
        cells = self.route_cells(start, waypoints)
        distance = 0
        current = tuple(start)
        for waypoint in waypoints:
            distance += manhattan(current, waypoint)
            current = tuple(waypoint)
        speed = max(1, int(speed))
        ticks = math.ceil(distance / speed) if distance else 0
        lines = [self.render_map(riders, orders, cells),
                 f"Route distance: {distance} units",
                 f"Rider speed: {speed} units/tick",
                 f"Estimated time: {ticks} ticks"]
        return "\n".join(lines)

    @staticmethod
    def render_status(snapshot):
        """Render a system snapshot as text.

        Args:
            snapshot: Dictionary from ``SystemManager.snapshot()``.

        Returns:
            Multi-line string.
        """
        lines = [f"Tick: {snapshot['tick']}",
                 f"System funds: {snapshot['funds']}",
                 f"Riders: {len(snapshot['riders'])}",
                 f"Pending orders: {snapshot['pending_orders']}"]
        for rider in snapshot["riders"]:
            orders = ", ".join(f"#{oid}" for oid in rider["order_ids"]) or "-"
            state = STATE_NAMES.get(rider["state"], "unknown")
            lines.append(
                f"  Rider #{rider['rider_id']}: pos=({rider['x']}, "
                f"{rider['y']}) state={state} orders={orders} "
                f"special_case={rider['special_case']}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_orders(records):
        """Render order records as a table.

        Args:
            records: List of dictionaries from ``Order.to_dict()``.

        Returns:
            Multi-line string.
        """
        if not records:
            return "No orders yet."
        lines = ["ID   Start  Restaurant   Customer     Dist  Taken  "
                 "Rider  Status"]
        for rec in records:
            rest = f"({rec['restaurant'][0]},{rec['restaurant'][1]})"
            cust = f"({rec['customer'][0]},{rec['customer'][1]})"
            taken = "-" if rec["time_taken"] is None else str(rec["time_taken"])
            rider = "-" if rec["rider_id"] is None else f"#{rec['rider_id']}"
            lines.append(
                f"#{rec['id']:<3} {rec['start_time']:<6} {rest:<12} "
                f"{cust:<12} {rec['distance']:<5} {taken:<6} {rider:<6} "
                f"{rec['status']}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_logs(riders):
        """Render every status-change record for all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string.
        """
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None \
                    else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  tick={entry['tick']:<5} event={entry['event']:<22} "
                    f"order={order:<5} pos=({entry['x']}, {entry['y']}) "
                    f"state={state}"
                )
        return "\n".join(lines) if lines else "No riders."

    @staticmethod
    def render_help():
        """Return the help text."""
        return HELP_TEXT
