"""Status displays and ASCII map rendering."""

import globalvar
from path_planner import GRID_CELLS, MAP_SIZE
from rider import STATE_NAMES

RENDER_STEP = 50
MAP_SIZE_CELLS = GRID_CELLS * 2 + 1
ROAD_CHARS = {" ", "-", "|", "+"}


class DisplayManager:
    """Produces text output for status, orders, rider logs and the map."""

    def __init__(self, system):
        """Create a display manager bound to the system manager.

        Args:
            system: SystemManager instance providing configuration.
        """
        self.system = system

    @staticmethod
    def _riders():
        """Return the current rider list."""
        return globalvar.get_value("riders") or []

    @staticmethod
    def _orders():
        """Return the current order list."""
        return globalvar.get_value("orders") or []

    def status_text(self):
        """Return a snapshot of funds, riders and their orders."""
        riders = self._riders()
        active = [o for o in self._orders() if o.status != "completed"]
        lines = [
            "=== System Status ===",
            f"Tick: {globalvar.get_value('tick', 0)}",
            f"Funds: {globalvar.get_value('funds', 0)}",
            f"Riders: {len(riders)}",
            f"Active orders: {len(active)}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"  Rider {rider.rider_id:>3} | pos ({rider.x:>3},{rider.y:>3}) | "
                f"{STATE_NAMES.get(rider.state, '?'):<10} | speed {rider.speed:>3} | "
                f"orders {len(rider.orders)} [{order_ids}]")
        return "\n".join(lines)

    def orders_text(self):
        """Return a table of every order with its timing and assignment."""
        orders = self._orders()
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>5} {'Time':>5} {'Rider':>6} {'Status':<12}")
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {str(order.res_pos):>12} "
                f"{str(order.cus_pos):>12} {order.distance:>5} {taken:>5} "
                f"{rider:>6} {order.status:<12}")
        return "\n".join(lines)

    def riders_log_text(self):
        """Return every recorded status change of every rider."""
        riders = self._riders()
        if not riders:
            return "No riders on duty."
        lines = ["=== Rider Event Log ==="]
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  t={entry['time']:>5} | {entry['event']:<20} | "
                    f"pos ({entry['x']:>3},{entry['y']:>3}) | order {order}")
        return "\n".join(lines)

    @staticmethod
    def _to_cell(x, y):
        """Convert map coordinates to (row, col) on the render canvas."""
        col = max(0, min(MAP_SIZE_CELLS - 1, int(x) // RENDER_STEP))
        row = max(0, min(MAP_SIZE_CELLS - 1, (MAP_SIZE - int(y)) // RENDER_STEP))
        return row, col

    def render_map(self, route_points=None):
        """Render the ASCII map with roads, riders, orders and an optional route.

        Args:
            route_points: Optional list of (x, y) points drawn as a connected
                route using '*'.

        Returns:
            str: Multi-line map text including a legend.
        """
        size = MAP_SIZE_CELLS
        canvas = []
        for row in range(size):
            line = []
            for col in range(size):
                if row % 2 == 0 and col % 2 == 0:
                    line.append("+")
                elif row % 2 == 0:
                    line.append("-")
                elif col % 2 == 0:
                    line.append("|")
                else:
                    line.append(" ")
            canvas.append(line)

        if route_points and len(route_points) > 1:
            for index in range(len(route_points) - 1):
                ax, ay = route_points[index]
                bx, by = route_points[index + 1]
                steps = max(abs(bx - ax), abs(by - ay)) // RENDER_STEP
                if steps == 0:
                    steps = 1
                for k in range(steps + 1):
                    px = ax + round((bx - ax) * k / steps)
                    py = ay + round((by - ay) * k / steps)
                    row, col = self._to_cell(px, py)
                    if canvas[row][col] in ROAD_CHARS:
                        canvas[row][col] = "*"

        for order in self._orders():
            if order.status == "completed":
                continue
            row, col = self._to_cell(*order.res_pos)
            canvas[row][col] = "R"
            row, col = self._to_cell(*order.cus_pos)
            canvas[row][col] = "C"

        for rider in self._riders():
            row, col = self._to_cell(rider.x, rider.y)
            canvas[row][col] = str(rider.rider_id % 10)

        lines = ["=== Map (x: 0-800 left to right, y: 0-800 bottom to top) ==="]
        for row in range(size):
            if row % 2 == 0:
                label = f"{(MAP_SIZE - row * RENDER_STEP) // 100:>2}"
            else:
                label = "  "
            lines.append(f"{label} " + "".join(canvas[row]))
        axis = "".join(str((col * RENDER_STEP) // 100) if col % 2 == 0 else " "
                       for col in range(size))
        lines.append("   " + axis)
        lines.append("Legend: + intersection  - | street  * route  R restaurant  "
                     "C customer  0-9 rider (last digit of ID)")
        return "\n".join(lines)
