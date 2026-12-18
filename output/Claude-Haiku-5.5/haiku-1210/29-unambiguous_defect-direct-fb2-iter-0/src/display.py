"""Status displays and ASCII map visualisation."""

from order_model import MAP_SIZE, STATUS_COMPLETED
from rider import STATE_NAMES

HALF = 50                      # one character per 50 units
GRID_CHARS = MAP_SIZE // HALF + 1   # 17 characters per side

SYMBOLS = {
    "rider": "B",
    "restaurant": "R",
    "customer": "C",
    "intersection": "+",
    "h_street": "-",
    "v_street": "|",
    "empty": " ",
    "route": "*",
}


def _place(grid, point, symbol):
    """Write ``symbol`` into the character grid at map coordinate ``point``."""
    x, y = point
    col = x // HALF
    row = (MAP_SIZE - y) // HALF
    if 0 <= row < GRID_CHARS and 0 <= col < GRID_CHARS:
        grid[row][col] = symbol


class DisplayManager:
    """Formats the system state and the ASCII map for the command line."""

    @staticmethod
    def expand_polyline(start, waypoints):
        """Expand axis-aligned waypoints into points every 50 units.

        Args:
            start: (x, y) starting point.
            waypoints: Sequence of (x, y) corner/goal points.

        Returns:
            List of (x, y) points including the start.
        """
        points = [tuple(start)]
        cx, cy = start
        for tx, ty in waypoints:
            while (cx, cy) != (tx, ty):
                if cx != tx:
                    cx += HALF if tx > cx else -HALF
                else:
                    cy += HALF if ty > cy else -HALF
                points.append((cx, cy))
        return points

    @staticmethod
    def _base_grid():
        """Return a character grid containing only streets and intersections."""
        grid = [[SYMBOLS["empty"]] * GRID_CHARS for _ in range(GRID_CHARS)]
        for row in range(GRID_CHARS):
            y = MAP_SIZE - row * HALF
            for col in range(GRID_CHARS):
                x = col * HALF
                on_h = y % 100 == 0
                on_v = x % 100 == 0
                if on_h and on_v:
                    symbol = SYMBOLS["intersection"]
                elif on_h:
                    symbol = SYMBOLS["h_street"]
                elif on_v:
                    symbol = SYMBOLS["v_street"]
                else:
                    symbol = SYMBOLS["empty"]
                grid[row][col] = symbol
        return grid

    @staticmethod
    def render_map(riders=None, orders=None, route=None):
        """Render the 8x8 grid map as text.

        Symbols: B rider, R restaurant, C customer, + intersection,
        - / | street, * route, blank empty space.

        Args:
            riders: Riders to show.
            orders: Orders whose restaurant/customer markers are shown
                (completed orders are hidden).
            route: Optional list of (x, y) points to draw as a route.

        Returns:
            Multi-line string.
        """
        grid = DisplayManager._base_grid()
        for point in route or []:
            _place(grid, point, SYMBOLS["route"])
        for order in orders or []:
            if order.status == STATUS_COMPLETED:
                continue
            _place(grid, order.res_pos, SYMBOLS["restaurant"])
            _place(grid, order.cus_pos, SYMBOLS["customer"])
        for rider in riders or []:
            _place(grid, (rider.x, rider.y), SYMBOLS["rider"])

        lines = []
        for row_index, row in enumerate(grid):
            y = MAP_SIZE - row_index * HALF
            label = f"{y:>4}" if y % 100 == 0 else "    "
            lines.append(f"{label} {''.join(row)}")
        lines.append("     x: 0 (left) .. 800 (right); y: 0 (bottom) .. 800 (top)")
        lines.append(DisplayManager.render_legend())
        return "\n".join(lines)

    @staticmethod
    def render_legend():
        """Return the map legend line."""
        return ("Legend: B rider  R restaurant  C customer  + intersection  "
                "- | street  * route  (blank) empty")

    @staticmethod
    def render_rider_table(riders):
        """Return a table with each rider's position, state and orders."""
        if not riders:
            return "No riders on duty."
        lines = ["ID   Position     Speed  State        Orders  Order IDs"]
        for rider in riders:
            ids = ",".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"{rider.rider_id:<4} ({rider.x:>3},{rider.y:>3})  "
                f"{rider.speed:<6} {STATE_NAMES[rider.state]:<12} "
                f"{len(rider.orders):<7} {ids}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders):
        """Return a table with details for every order."""
        if not orders:
            return "No orders yet."
        lines = [
            "ID   Start  Restaurant   Customer     Distance  Time  "
            "Efficiency  Rider  Status"
        ]
        for order in orders:
            taken = order.time_taken()
            eff = order.efficiency()
            rider = order.rider_id if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:<4} {order.start_tick:<6} "
                f"{str(order.res_pos):<12} {str(order.cus_pos):<12} "
                f"{order.distance():<9} "
                f"{(str(taken) if taken is not None else '-'):<5} "
                f"{(str(eff) if eff is not None else '-'):<11} "
                f"{str(rider):<6} {order.status}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_log(riders):
        """Return the tick-ordered status change log of all riders."""
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        lines = []
        for entry in entries:
            order = entry["order_id"] if entry["order_id"] is not None else "-"
            lines.append(
                f"[t={entry['tick']:>5}] Rider #{entry['rider_id']:<3} "
                f"{entry['event']:<22} order={order!s:<5} "
                f"pos=({entry['x']},{entry['y']}) "
                f"state={STATE_NAMES[entry['state']]}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_status(funds, tick, riders):
        """Return the header block of the status command."""
        return (f"Tick: {tick} | Funds: {funds} | "
                f"Riders on duty: {len(riders)}\n"
                + DisplayManager.render_rider_table(riders))
