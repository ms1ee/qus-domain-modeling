"""Status text formatting and ASCII map rendering."""

from path_planner import CELL_SIZE, GRID_MAX, PathPlanner
from rider import STATE_NAMES

MAP_STEP = 50
MAP_CELLS = GRID_MAX // MAP_STEP + 1  # 17 characters per axis (0..800 in 50-unit steps)
ROUTE_SAMPLE = 10

SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_RIDER = "R"
SYMBOL_ROUTE = "*"


def _cell_index(value: float) -> int:
    """Map a coordinate in map units to a character index, clamped to the map."""
    index = int(round(value / MAP_STEP))
    return max(0, min(index, MAP_CELLS - 1))


def _segment_samples(start, end):
    """Yield sample points along an axis-aligned segment from start to end."""
    (x1, y1), (x2, y2) = start, end
    if x1 == x2:
        low, high = sorted((y1, y2))
        for value in range(low, high + 1, ROUTE_SAMPLE):
            yield (x1, value)
        yield (x1, high)
    elif y1 == y2:
        low, high = sorted((x1, x2))
        for value in range(low, high + 1, ROUTE_SAMPLE):
            yield (value, y1)
        yield (high, y1)
    else:
        # Diagonal segments should not occur with street routing; draw endpoints only.
        yield start
        yield end


class DisplayManager:
    """Formats the status snapshot, order table, rider logs and the map."""

    @staticmethod
    def format_status(funds: int, riders) -> str:
        """Return a snapshot of funds and each rider's state and orders."""
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            active = rider.active_orders()
            active_ids = [order.id for order in active]
            lines.append(
                f"  Rider {rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {rider.state_name}, assigned orders {len(active)}"
            )
            lines.append(
                f"    order list: {active_ids if active_ids else 'none'} "
                f"(history total: {len(rider.orders)})"
            )
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders) -> str:
        """Return a table of all orders with time, distance and assigned rider."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':>10}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken if order.time_taken is not None else "-"
            rider = order.rider_id if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {str(order.res_pos):>12} "
                f"{str(order.cus_pos):>12} {order.distance:>6} {str(taken):>6} "
                f"{str(rider):>6} {order.status:>10}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_rider_logs(riders) -> str:
        """Return every recorded status change for every rider."""
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = entry["order_id"] if entry["order_id"] is not None else "-"
                state_text = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:>4}  {entry['event']:<20} order={order_text:>4}  "
                    f"pos=({entry['x']}, {entry['y']})  state={state_text}"
                )
        return "\n".join(lines)

    @staticmethod
    def render_map(riders, orders, route=None) -> str:
        """Render the 800x800 map as a 17x17 ASCII grid (1 character = 50 units).

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '*' planned route, '.' empty space. Only active orders are shown.

        Args:
            riders: Iterable of ``Rider`` objects.
            orders: Iterable of ``Order`` objects (completed ones are hidden).
            route: Optional list of ``(x, y)`` corner points to draw as a line.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = MAP_CELLS
        grid = [[SYMBOL_EMPTY] * size for _ in range(size)]
        for row in range(size):
            for col in range(size):
                if PathPlanner.is_street(col * MAP_STEP, row * MAP_STEP):
                    grid[row][col] = SYMBOL_STREET

        if route:
            for start, end in zip(route, route[1:]):
                for px, py in _segment_samples(start, end):
                    grid[_cell_index(py)][_cell_index(px)] = SYMBOL_ROUTE

        for order in orders:
            if not order.is_active():
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            grid[_cell_index(ry)][_cell_index(rx)] = SYMBOL_RESTAURANT
            grid[_cell_index(cy)][_cell_index(cx)] = SYMBOL_CUSTOMER

        for rider in riders:
            grid[_cell_index(rider.y)][_cell_index(rider.x)] = SYMBOL_RIDER

        lines = [
            "Map (800x800 units, 1 char = 50 units, origin top-left)",
            "Legend: R rider, S restaurant, C customer, # street, * route, . empty",
        ]
        for row in range(size):
            label = f"{row * MAP_STEP:>4} "
            lines.append(label + "".join(grid[row]))
        lines.append("     x: 0 (left) .. 800 (right)")
        return "\n".join(lines)
