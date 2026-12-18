"""Status displays and ASCII map rendering for the command line."""

from typing import List, Optional, Sequence, Tuple

import globalvar
from order_model import MAP_SIZE, Order

Point = Tuple[int, int]

MAP_STEP = 50  # one map character represents 50 coordinate units


class DisplayManager:
    """Builds text output for the status, order, rider and map views.

    Attributes:
        system: The SystemManager whose state is displayed.
        map_size: Side length of the map in units.
    """

    def __init__(self, system) -> None:
        """Create a display bound to a system manager.

        Args:
            system: A SystemManager instance.
        """
        self.system = system
        self.map_size = MAP_SIZE

    def format_status(self) -> str:
        """Return the system snapshot: funds, tick, and every rider's state."""
        riders = self.system.riders
        pending = self.system.order_manager.pending_orders()
        idle = self.system.idle_rider_count()
        lines = [
            f"System funds: {self.system.funds}",
            f"Current tick: {self.system.current_tick}",
            f"Riders: {len(riders)} (idle: {idle})",
            f"Pending orders: {len(pending)}",
        ]
        for rider in riders:
            active = ", ".join(f"#{o.id}" for o in rider.active_orders()) or "none"
            all_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}) | "
                f"status: {rider.state_name()} | active orders: "
                f"{rider.active_order_count()} [{active}] | all orders: {all_ids} | "
                f"special case: {'yes' if rider.special_case else 'no'}"
            )
        return "\n".join(lines)

    def format_orders(self) -> str:
        """Return a table with every order's details."""
        orders: List[Order] = globalvar.get_value("orders") or []
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':>12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            completed = order.status == Order.STATUS_COMPLETED
            taken = str(order.time_taken) if completed else "-"
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>9.1f} {taken:>6} {rider:>6} {order.status:>12}"
            )
        return "\n".join(lines)

    def format_rider_logs(self) -> str:
        """Return every recorded status change for every rider."""
        riders = self.system.riders
        if not riders:
            return "No riders have been recruited."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (current: {rider.state_name()})")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state_text = {0: "idle", 1: "picking up", 2: "delivering"}.get(
                    entry["state"], "unknown")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | "
                    f"order {order_text:>5} | ({entry['x']}, {entry['y']}) | {state_text}"
                )
        return "\n".join(lines)

    def render_map(self, route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map of the 8x8 street grid.

        Each character is 50 units, so intersections sit on even indices.
        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty space, '*' route. Active orders are shown on the map.

        Args:
            route: Optional list of waypoints to draw as a route.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = self.map_size // MAP_STEP + 1
        canvas = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(size)]
            for r in range(size)
        ]

        def cell(value: int) -> int:
            return (int(value) + MAP_STEP // 2) // MAP_STEP

        def put(x: int, y: int, symbol: str) -> None:
            canvas[cell(y)][cell(x)] = symbol

        if route:
            for (ax, ay), (bx, by) in zip(route, route[1:]):
                c0, r0, c1, r1 = cell(ax), cell(ay), cell(bx), cell(by)
                steps = max(abs(c1 - c0), abs(r1 - r0))
                for k in range(steps + 1):
                    if steps:
                        c = c0 + (c1 - c0) * k // steps
                        r = r0 + (r1 - r0) * k // steps
                    else:
                        c, r = c0, r0
                    canvas[r][c] = "*"
            put(route[0][0], route[0][1], "*")

        orders: List[Order] = globalvar.get_value("orders") or []
        for order in orders:
            if order.status != Order.STATUS_COMPLETED:
                put(order.res_pos[0], order.res_pos[1], "S")
                put(order.cus_pos[0], order.cus_pos[1], "C")
        for rider in self.system.riders:
            put(rider.x, rider.y, "R")

        lines = []
        for r_index, row in enumerate(canvas):
            label = f"{r_index * MAP_STEP:>4} " if r_index % 2 == 0 else "     "
            lines.append(label + " ".join(row))
        lines.append("x runs 0-800 left to right; y labels on the left (units).")
        lines.append("Legend: R rider  S restaurant  C customer  # street  "
                     ". empty  * route")
        return "\n".join(lines)
