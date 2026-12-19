"""Status display and ASCII map rendering."""

import config
from path_planner import PathPlanner

MAP_SIZE = config.MAP_SIZE
CELL = config.CELL_SIZE
UNIT = 50                              # one ASCII character = 50 units
GRID_DIM = MAP_SIZE // UNIT + 1        # 17 characters per side

EMPTY = " "
INTERSECTION = "+"
H_STREET = "-"
V_STREET = "|"
RESTAURANT = "R"
CUSTOMER = "C"
RIDER = "@"
ROUTE = "*"


class DisplayManager:
    """Formats status tables, order results and the ASCII map."""

    @staticmethod
    def to_cell(point):
        """Convert ``(x, y)`` into ``(row, col)`` on the character canvas.

        Row 0 is the top of the map (y = 800); column 0 is x = 0.
        """
        x, y = point
        col = min(GRID_DIM - 1, max(0, x // UNIT))
        row = min(GRID_DIM - 1, max(0, (MAP_SIZE - y) // UNIT))
        return row, col

    @staticmethod
    def _segment_points(a, b):
        """Return the sampled points along an axis-aligned segment ``a``-``b``."""
        (ax, ay), (bx, by) = a, b
        if ax == bx:
            step = UNIT if by >= ay else -UNIT
            return [(ax, y) for y in range(ay, by + step, step)]
        if ay == by:
            step = UNIT if bx >= ax else -UNIT
            return [(x, ay) for x in range(ax, bx + step, step)]
        return [a, b]

    def render_map(self, riders=(), orders=(), route=None):
        """Render the map as multi-line ASCII text.

        Args:
            riders: Rider objects to mark with '@'.
            orders: Order objects whose restaurant (R) and customer (C)
                positions are marked while the order is not completed.
            route: Optional list of waypoints drawn as a connected line ('*').

        Returns:
            The rendered map as a string.
        """
        canvas = [[EMPTY] * GRID_DIM for _ in range(GRID_DIM)]

        for x in range(0, MAP_SIZE + 1, UNIT):
            for y in range(0, MAP_SIZE + 1, UNIT):
                if PathPlanner.is_intersection((x, y)):
                    symbol = INTERSECTION
                elif x % CELL == 0:
                    symbol = V_STREET
                elif y % CELL == 0:
                    symbol = H_STREET
                else:
                    continue
                row, col = self.to_cell((x, y))
                canvas[row][col] = symbol

        if route:
            for a, b in zip(route, route[1:]):
                for point in self._segment_points(a, b):
                    row, col = self.to_cell(point)
                    canvas[row][col] = ROUTE

        def put(point, symbol):
            row, col = self.to_cell(point)
            canvas[row][col] = symbol

        for order in orders:
            if getattr(order, "status", "") == "completed":
                continue
            put(order.res_pos, RESTAURANT)
            put(order.cus_pos, CUSTOMER)
        for rider in riders:
            put((rider.x, rider.y), RIDER)

        lines = []
        for index, row in enumerate(canvas):
            y = MAP_SIZE - index * UNIT
            label = f"{y:>4} " if y % CELL == 0 else "     "
            lines.append(label + "".join(row))
        lines.append("     x: 0 .. 800 (1 char = 50 units)")
        lines.append("     Legend: + intersection  - | street  R restaurant  "
                     "C customer  @ rider  * route")
        return "\n".join(lines)

    # ----- text tables -------------------------------------------------------
    def format_status(self, snapshot):
        """Format the system snapshot produced by ``SystemManager.snapshot``."""
        lines = [
            f"=== System status (tick {snapshot['tick']}) ===",
            f"System funds : {snapshot['funds']}",
            f"Riders       : {snapshot['rider_count']} / {snapshot['max_riders']}",
            f"Busy riders  : {snapshot['busy_riders']}",
            f"Orders       : {snapshot['active_orders']} active, "
            f"{snapshot['completed_orders']} completed",
        ]
        if not snapshot["riders"]:
            lines.append("  (no riders on duty)")
        for info in snapshot["riders"]:
            ids = ", ".join(str(i) for i in info["order_ids"]) or "-"
            lines.append(
                f"  Rider {info['rider_id']:>2} | pos ({info['x']:>3},{info['y']:>3}) | "
                f"{info['state_name']:<10} | speed {info['speed']:>3} | "
                f"orders {info['order_count']} [{ids}]")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Format a table with the details of all orders."""
        if not orders:
            return "No orders have been created yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':<10}")
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            res = f"({order.res_pos[0]},{order.res_pos[1]})"
            cus = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            lines.append(
                f"{order.id:>4} {order.created_tick:>6} {res:>12} {cus:>12} "
                f"{order.distance:>6} {taken:>6} {rider:>6} {order.status:<10}")
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Format every recorded rider status change, ordered by time."""
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded yet."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = ["=== Rider events ==="]
        for entry in entries:
            order = "-" if entry["order_id"] is None else str(entry["order_id"])
            lines.append(
                f"t={entry['time']:>4} | rider {entry['rider_id']:>2} | "
                f"{entry['event']:<22} | order {order:>4} | "
                f"pos ({entry['x']:>3},{entry['y']:>3}) | "
                f"state {config.STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)

    def format_order_result(self, result):
        """Format the result returned by ``SystemManager.dispatch_order``."""
        res = result["restaurant"]
        cus = result["customer"]
        if result["new_rider"]:
            new_text = f"yes (rider {result['new_rider_id']})"
        else:
            new_text = "no"
        lines = [
            f"Order #{result['order_id']} accepted.",
            f"  Restaurant grid : ({res[0] // CELL}, {res[1] // CELL}) "
            f"coordinates ({res[0]}, {res[1]})",
            f"  Customer grid   : ({cus[0] // CELL}, {cus[1] // CELL}) "
            f"coordinates ({cus[0]}, {cus[1]})",
            f"  New rider added : {new_text}",
            f"  Assigned rider  : {result['rider_id']} (speed {result['speed']} units/tick)",
            f"  Route           : {result['distance']} units, "
            f"estimated {result['eta_ticks']} ticks",
            "  Route map (* = route, @ = rider):",
        ]
        return "\n".join(lines)
