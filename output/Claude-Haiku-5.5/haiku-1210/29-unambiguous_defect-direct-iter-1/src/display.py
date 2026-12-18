"""Status text and ASCII map rendering for the command line."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from globalvar import get_value
from path_planner import CELL_SIZE, MAP_SIZE, is_street

Point = Tuple[int, int]

SCALE = 50            # one map character per 50 units
EMPTY = " "
STREET = "."
INTERSECTION = "+"
RESTAURANT = "R"
CUSTOMER = "C"
ROUTE = "*"
STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}


def rider_symbol(rider_id: int) -> str:
    """Return the map letter used for a rider (A-Z, cycling)."""
    return chr(ord("A") + (rider_id - 1) % 26)


def _to_cell(x: int, y: int) -> Point:
    """Convert map coordinates to map character indices."""
    return (int(x) // SCALE, int(y) // SCALE)


class DisplayManager:
    """Renders the map, rider status and order details."""

    def render_map(self, route: Optional[Sequence[Point]] = None,
                   orders: Optional[Iterable[Any]] = None) -> str:
        """Render the 8x8 grid as ASCII art.

        Args:
            route: Optional route points drawn as '*'.
            orders: Orders whose restaurant/customer markers are drawn.
                Defaults to all unfinished orders.

        Returns:
            Multi-line string containing the map and legend.
        """
        if orders is None:
            orders = [o for o in get_value("orders", []) if o.status != "completed"]
        orders = list(orders)
        riders = get_value("riders", [])
        n = MAP_SIZE // SCALE + 1
        canvas = [[EMPTY] * n for _ in range(n)]

        for gy in range(n):
            for gx in range(n):
                x, y = gx * SCALE, gy * SCALE
                if is_street(x, y):
                    both = x % CELL_SIZE == 0 and y % CELL_SIZE == 0
                    canvas[gy][gx] = INTERSECTION if both else STREET

        for order in orders:
            rx, ry = _to_cell(*order.res_pos)
            canvas[ry][rx] = RESTAURANT
            cx, cy = _to_cell(*order.cus_pos)
            canvas[cy][cx] = CUSTOMER

        if route:
            for point in route:
                gx, gy = _to_cell(*point)
                if canvas[gy][gx] not in (RESTAURANT, CUSTOMER):
                    canvas[gy][gx] = ROUTE

        for rider in riders:
            gx, gy = _to_cell(rider.x, rider.y)
            canvas[gy][gx] = rider_symbol(rider.rider_id)

        lines = []
        header = "     " + "".join(
            (str(gx * SCALE // CELL_SIZE) if (gx * SCALE) % CELL_SIZE == 0 else " ") + " "
            for gx in range(n))
        lines.append("x/100 " + header[5:])
        for gy in range(n):
            label = f"{gy * SCALE:>4}" if (gy * SCALE) % CELL_SIZE == 0 else "    "
            lines.append(f"{label} " + " ".join(canvas[gy]))
        lines.append("")
        lines.append("Legend: R restaurant  C customer  + intersection  "
                     ". street  * route  A-Z riders (y label = units)")
        return "\n".join(lines)

    def status_text(self, funds: int, tick: int, riders: Sequence[Any],
                    active_orders: int) -> str:
        """Return the system snapshot shown by the 'status' command."""
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}   Active orders: {active_orders}",
        ]
        for rider in riders:
            lines.append(self.rider_details(rider))
        return "\n".join(lines)

    @staticmethod
    def rider_details(rider: Any) -> str:
        """Return a one-line summary of a rider."""
        order_ids = [o.id for o in rider.orders]
        flag = " [special]" if rider.special_case else ""
        return (f"  Rider {rider.rider_id:>2}: pos=({rider.x},{rider.y}) "
                f"state={STATE_NAMES.get(rider.state, rider.state)} "
                f"speed={rider.speed} orders={len(order_ids)} {order_ids}{flag}")

    @staticmethod
    def orders_text(orders: Sequence[Any]) -> str:
        """Return a table of all orders."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'start':>6} {'restaurant':>12} {'customer':>12} "
                  f"{'distance':>8} {'taken':>6} {'rider':>6} {'status':>10}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.raw_restaurant):>12} "
                f"{str(o.raw_customer):>12} {o.direct_distance:>8} {taken:>6} "
                f"{rider:>6} {o.status:>10}")
        return "\n".join(lines)

    @staticmethod
    def riders_text(riders: Sequence[Any]) -> str:
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  t={entry['tick']:>5} {entry['event']:<22} order={order:>4} "
                    f"pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], entry['state'])}")
        return "\n".join(lines)

    @staticmethod
    def route_summary(route: Sequence[Point], speed: int) -> str:
        """Describe the estimated route length and travel time."""
        steps = max(0, len(route) - 1)
        ticks = (steps + speed - 1) // speed if speed > 0 else 0
        return f"Route length: {steps} units, estimated travel time: {ticks} ticks at speed {speed}"
