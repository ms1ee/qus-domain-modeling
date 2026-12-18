"""Display helpers: ASCII grid map, route drawing and text reports."""

from config import GRID_SIZE, MAP_SIZE, CELL_SIZE
from path_planner import to_cell_index
from rider import STATE_NAMES

CANVAS_STEP = 50                      # One canvas char = 50 map units
CANVAS_SIZE = MAP_SIZE // CANVAS_STEP + 1


def _canvas_pos(x, y):
    """Map a point to (column, row) on the route canvas (row 0 is the top)."""
    col = min(x // CANVAS_STEP, CANVAS_SIZE - 1)
    row = (CANVAS_SIZE - 1) - min(y // CANVAS_STEP, CANVAS_SIZE - 1)
    return col, row


def _draw_segment(canvas, a, b):
    """Draw an axis-aligned segment between two map points on the canvas."""
    c1, r1 = _canvas_pos(*a)
    c2, r2 = _canvas_pos(*b)
    if c1 == c2:
        for row in range(min(r1, r2), max(r1, r2) + 1):
            _put(canvas, c1, row, "|")
    elif r1 == r2:
        for col in range(min(c1, c2), max(c1, c2) + 1):
            _put(canvas, col, r1, "-")
    else:  # Non axis-aligned fallback: draw a corner
        _put(canvas, c2, r1, "+")
        _put(canvas, c2, r2, "+")


def _put(canvas, col, row, char):
    """Place a route character, using '+' where horizontal and vertical meet."""
    current = canvas[row][col]
    if current == " " or current == char:
        canvas[row][col] = char
    elif current in "|-+" and char in "|-+":
        canvas[row][col] = "+"
    else:
        canvas[row][col] = char


class DisplayManager:
    """Renders the map and text reports for the CLI."""

    def render_grid(self, riders=(), orders=()):
        """Render the 8x8 cell map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty cell,
        '#' street cell.

        Args:
            riders: Iterable of riders to mark.
            orders: Iterable of orders whose active locations are marked.

        Returns:
            Multi-line string.
        """
        cells = [[("#" if (gx % 2 == 0 or gy % 2 == 0) else ".")
                  for gy in range(GRID_SIZE)] for gx in range(GRID_SIZE)]
        for order in orders:
            if order.status == "completed":
                continue
            rx, ry = to_cell_index(order.restaurant_x), to_cell_index(order.restaurant_y)
            cx, cy = to_cell_index(order.customer_x), to_cell_index(order.customer_y)
            cells[rx][ry] = "S"
            cells[cx][cy] = "C"
        for rider in riders:
            cells[to_cell_index(rider.x)][to_cell_index(rider.y)] = "R"
        lines = ["    " + " ".join(str(gx) for gx in range(GRID_SIZE))]
        for gy in reversed(range(GRID_SIZE)):
            row = " ".join(cells[gx][gy] for gx in range(GRID_SIZE))
            lines.append(f"{gy:>2}  {row}")
        lines.append("(columns = x cell, rows = y cell; # street, . empty, "
                     "S restaurant, C customer, R rider)")
        return "\n".join(lines)

    def render_route(self, start, waypoints, restaurant, customer):
        """Render a route as a connected line-segment graph.

        Args:
            start: (x, y) rider position (drawn as 'R').
            waypoints: Route points (x, y) in order.
            restaurant: (x, y) restaurant center (drawn as 'S').
            customer: (x, y) customer center (drawn as 'C').

        Returns:
            Multi-line string of the ASCII canvas.
        """
        canvas = [[" "] * CANVAS_SIZE for _ in range(CANVAS_SIZE)]
        points = [start] + list(waypoints)
        for a, b in zip(points, points[1:]):
            if a != b:
                _draw_segment(canvas, a, b)
        for point, char in ((start, "R"), (restaurant, "S"), (customer, "C")):
            col, row = _canvas_pos(*point)
            canvas[row][col] = char
        lines = ["".join(row).rstrip() for row in canvas]
        lines.append("(R rider, S restaurant, C customer, -/| route, + turn; "
                     "1 char = 50 units)")
        return "\n".join(lines)

    def format_status(self, time, funds, riders, pending_count, running):
        """Return the status report text.

        Args:
            time: Current tick.
            funds: System funds.
            riders: List of riders.
            pending_count: Number of orders waiting for a rider.
            running: Running state flag.
        """
        lines = [
            f"Time: {time}",
            f"Funds: {funds}",
            f"System running: {'yes' if running else 'no'}",
            f"Riders: {len(riders)}   Pending orders: {pending_count}",
        ]
        for rider in riders:
            state = STATE_NAMES.get(rider.state, "unknown")
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id}: pos=({rider.x},{rider.y}) "
                f"state={state} speed={rider.speed} orders={order_ids}"
            )
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table of all orders."""
        if not orders:
            return "No orders."
        lines = ["ID  Start  Restaurant   Customer     Dist  Ticks  Rider  Status"]
        for o in orders:
            rider = o.assigned_rider_id if o.assigned_rider_id is not None else "-"
            taken = o.time_taken if o.time_taken is not None else "-"
            lines.append(
                f"{o.id:<4}{o.start_time:<7}({o.restaurant_x},{o.restaurant_y})"
                f"{'':<4}({o.customer_x},{o.customer_y})"
                f"{'':<4}{o.distance:<6}{taken!s:<7}{rider!s:<7}{o.status}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Return all status-change events for all riders."""
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order={order!s:<5} at=({entry['x']},{entry['y']})"
                )
        return "\n".join(lines)
