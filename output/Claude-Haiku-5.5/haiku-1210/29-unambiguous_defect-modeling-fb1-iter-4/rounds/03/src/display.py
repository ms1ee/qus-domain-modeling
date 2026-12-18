"""Status display and ASCII map visualization."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from order_model import COMPLETED
from path_planner import DEFAULT_PLANNER, PathPlanner
from rider import STATE_NAMES

Point = Tuple[int, int]

LEGEND = (
    "Legend: + intersection  - / | street  S restaurant  C customer  "
    "0-9 rider (id mod 10)  * planned route"
)


class DisplayManager:
    """Render system status, order tables, rider logs and the ASCII map.

    Attributes:
        planner: The path planner that defines the map geometry.
    """

    def __init__(self, planner: Optional[PathPlanner] = None) -> None:
        """Create a display bound to a map geometry.

        Args:
            planner: Planner describing the map; defaults to the shared one.
        """
        self.planner = planner or DEFAULT_PLANNER

    def _base_symbol(self, point: Point) -> str:
        """Return the static map symbol for a lattice point."""
        cell = self.planner.cell_size
        x, y = point
        if x % cell == 0 and y % cell == 0:
            return "+"
        if x % cell == 0:
            return "|"
        if y % cell == 0:
            return "-"
        return " "

    def render_map(
        self,
        riders: Optional[Iterable[Any]] = None,
        orders: Optional[Iterable[Any]] = None,
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the 8x8 grid as an ASCII map.

        Args:
            riders: Riders to draw as digits (last digit of the rider id).
            orders: Orders whose restaurant (S) and customer (C) points are
                drawn; completed orders are omitted.
            route: Waypoints to draw as ``*``.

        Returns:
            The multi-line map string including a legend.
        """
        step = self.planner.step
        size = self.planner.map_size
        n = size // step + 1
        grid: List[List[str]] = [[" "] * n for _ in range(n)]
        for x in range(0, size + 1, step):
            for y in range(0, size + 1, step):
                grid[y // step][x // step] = self._base_symbol((x, y))

        def put(point: Point, symbol: str) -> None:
            grid[point[1] // step][point[0] // step] = symbol

        for point in route or []:
            if grid[point[1] // step][point[0] // step] in (" ", "-", "|", "+"):
                put(point, "*")
        for order in orders or []:
            if order.status == COMPLETED:
                continue
            put(order.restaurant, "S")
            put(order.customer, "C")
        for rider in riders or []:
            put(rider.position, str(rider.rider_id % 10))

        lines = [" ".join(row) for row in grid]
        lines.append(LEGEND)
        return "\n".join(lines)

    def render_status(self, system: Any) -> str:
        """Render a snapshot of funds, time, riders and active orders.

        Args:
            system: The ``SystemManager`` instance.

        Returns:
            The formatted status text.
        """
        lines = [
            f"Simulated time : {system.simulated_time}",
            f"System funds   : {system.funds}",
            f"Riders         : {len(system.riders)} / {system.max_riders}",
        ]
        for rider in system.riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id:>2} | pos=({rider.x:>3},{rider.y:>3}) | "
                f"{rider.state_name:<10} | speed={rider.speed:>3} | "
                f"orders={len(order_ids)} {order_ids}"
            )
        active = system.order_manager.active_orders()
        lines.append(f"Active orders  : {len(active)}")
        for order in active:
            lines.append(
                f"  Order {order.id:>3} | {order.status:<10} | rider={order.rider_id}"
            )
        problems = system.check_consistency()
        if problems:
            lines.append("Consistency issues:")
            lines.extend(f"  ! {problem}" for problem in problems)
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of orders with timing and distance data.

        Args:
            orders: Orders to display.

        Returns:
            The formatted table, or a message if there are no orders.
        """
        if not orders:
            return "No orders recorded."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {str(order.restaurant):>12} "
                f"{str(order.customer):>12} {order.distance:>6} {taken:>6} "
                f"{rider:>6} {order.status:<11}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Any], max_entries: int = 20) -> str:
        """Render the status-change history of each rider.

        Args:
            riders: Riders whose logs are shown.
            max_entries: Maximum number of most recent entries per rider.

        Returns:
            The formatted log text.
        """
        if not riders:
            return "No riders employed."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} ({len(rider.log)} events):")
            entries = rider.log[-max_entries:]
            if len(rider.log) > max_entries:
                lines.append(f"  ... {len(rider.log) - max_entries} earlier events omitted")
            for entry in entries:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:>4} {entry['event']:<22} order={order:>4} "
                    f"pos=({entry['x']},{entry['y']}) state={state}"
                )
        return "\n".join(lines)
