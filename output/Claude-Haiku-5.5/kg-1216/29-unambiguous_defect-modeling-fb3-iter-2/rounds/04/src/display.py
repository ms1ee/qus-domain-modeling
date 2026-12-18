"""Status display and ASCII map visualisation."""

import globalvar
from path_planner import GRID_SIZE, SUB_STEP, CELL_SIZE, cell_index, is_road
from rider import STATE_NAMES


def rider_symbol(rider_id):
    """Return the map letter used for a rider (1 -> 'a', 2 -> 'b', ...)."""
    return chr(ord("a") + (rider_id - 1) % 26)


def _segment_points(a, b):
    """Yield integer points along an axis-aligned segment, inclusive."""
    (x1, y1), (x2, y2) = a, b
    if x1 == x2:
        step = SUB_STEP if y2 >= y1 else -SUB_STEP
        for y in range(y1, y2 + step, step):
            yield (x1, y)
    else:
        step = SUB_STEP if x2 >= x1 else -SUB_STEP
        for x in range(x1, x2 + step, step):
            yield (x, y1)


class DisplayManager:
    """Renders the map, status, order and rider-log views as text.

    Attributes:
        map_symbols (dict): Symbol mapping for map elements.
    """

    def __init__(self):
        """Create a display manager with the default symbol mapping."""
        self.map_symbols = {
            "empty": ".",
            "street_h": "-",
            "street_v": "|",
            "intersection": "+",
            "restaurant": "M",
            "customer": "C",
            "route": "*",
        }

    def _road_symbol(self, x, y):
        """Return the base map symbol for a point."""
        if not is_road(x, y):
            return self.map_symbols["empty"]
        if x % CELL_SIZE == 0 and y % CELL_SIZE == 0:
            return self.map_symbols["intersection"]
        if y % CELL_SIZE == 0:
            return self.map_symbols["street_h"]
        return self.map_symbols["street_v"]

    def render_map(self, route=None):
        """Render the 17x17 ASCII map (50-unit resolution).

        Args:
            route: Optional list of (x, y) waypoints to highlight.

        Returns:
            Multi-line string containing the map and a legend.
        """
        n = GRID_SIZE // SUB_STEP + 1
        canvas = [
            [self._road_symbol(ix * SUB_STEP, iy * SUB_STEP) for ix in range(n)]
            for iy in range(n)
        ]
        if route:
            for a, b in zip(route, route[1:]):
                for x, y in _segment_points(a, b):
                    canvas[y // SUB_STEP][x // SUB_STEP] = self.map_symbols["route"]

        for order in globalvar.get_value("orders", []):
            if order.status == "completed":
                continue
            rx, ry = order.restaurant_pos
            cx, cy = order.customer_pos
            canvas[ry // SUB_STEP][rx // SUB_STEP] = self.map_symbols["restaurant"]
            canvas[cy // SUB_STEP][cx // SUB_STEP] = self.map_symbols["customer"]

        for rider in globalvar.get_value("riders", []):
            canvas[rider.y // SUB_STEP][rider.x // SUB_STEP] = rider_symbol(rider.rider_id)

        lines = ["     " + " ".join(
            str(x // CELL_SIZE) if x % CELL_SIZE == 0 else " "
            for x in range(0, GRID_SIZE + 1, SUB_STEP)
        )]
        for iy in range(n - 1, -1, -1):
            y = iy * SUB_STEP
            label = f"{y:>4} " if y % CELL_SIZE == 0 else "     "
            lines.append(label + " ".join(canvas[iy]))
        lines.append(self.legend())
        return "\n".join(lines)

    def legend(self):
        """Return a one-line legend for the map symbols."""
        s = self.map_symbols
        return (
            f"Legend: {s['intersection']} intersection, {s['street_h']}/{s['street_v']} street, "
            f"{s['empty']} empty, {s['restaurant']} restaurant, {s['customer']} customer, "
            f"{s['route']} route, a-z riders (a = rider 1). Axis labels show hundreds."
        )

    def render_status(self):
        """Return the system snapshot: funds and every rider's details."""
        riders = globalvar.get_value("riders", [])
        lines = [
            f"System funds: {globalvar.get_value('funds', 0)}",
            f"Current tick: {globalvar.get_value('current_tick', 0)}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id} at ({rider.x}, {rider.y}) "
                f"[cell {cell_index(rider.x)},{cell_index(rider.y)}] "
                f"state: {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"speed: {rider.speed}, orders: {len(rider.orders)} {order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self):
        """Return a table of every order in the system."""
        orders = globalvar.get_value("orders", [])
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} | {'Start':>6} | {'Restaurant':<12} | {'Customer':<12} | "
                  f"{'Distance':>8} | {'Taken':>6} | {'Rider':>5} | Status")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} | {order.start_time:>6} | "
                f"{str(order.restaurant_pos):<12} | {str(order.customer_pos):<12} | "
                f"{order.distance:>8.1f} | {taken:>6} | {rider:>5} | {order.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self):
        """Return every recorded rider status change, ordered by tick."""
        entries = []
        for rider in globalvar.get_value("riders", []):
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        lines = []
        for e in entries:
            order = "-" if e["order_id"] is None else f"#{e['order_id']}"
            lines.append(
                f"tick {e['tick']:>4} | rider #{e['rider_id']:<3} | {e['event']:<22} | "
                f"order {order:<5} | pos ({e['x']}, {e['y']}) | "
                f"state {STATE_NAMES.get(e['state'], 'unknown')}"
            )
        return "\n".join(lines)
