"""Display helpers: status text, order/rider reports and the ASCII map."""

from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence

from order_model import STATUS_COMPLETED
from path_planner import CELL_SIZE, Point, densify
from rider import STATE_NAMES

if TYPE_CHECKING:  # pragma: no cover
    from system import SystemManager


class DisplayManager:
    """Formats simulator state for the command line.

    Attributes:
        system: The SystemManager being displayed.
        map_display_size: Number of characters per side of the ASCII map (17
            points at 50-unit spacing, i.e. a 16x16 cell grid).
    """

    MAP_STEP = 50

    def __init__(self, system: "SystemManager") -> None:
        """Create a display bound to a system manager.

        Args:
            system: The system manager to display.
        """
        self.system = system
        self.map_display_size = 800 // self.MAP_STEP + 1

    def format_status(self) -> str:
        """Return the system snapshot: funds, riders, and their order lists."""
        lines = [
            f"Tick: {self.system.tick}",
            f"System funds: {self.system.funds}",
            f"Riders: {len(self.system.riders)}",
        ]
        for rider in self.system.riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id} | location ({rider.x}, {rider.y}) | "
                f"status: {rider.status_name()} | active orders: "
                f"{rider.active_order_count()} | orders: {order_ids}"
            )
        pending = len(self.system.order_manager.pending_orders())
        lines.append(f"Pending orders: {pending}")
        return "\n".join(lines)

    def format_orders(self) -> str:
        """Return a table of all orders."""
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} | {'Start':>6} | {'Restaurant':<12} | {'Customer':<12} | "
            f"{'Distance':>8} | {'Time':>6} | {'Rider':>5} | Status"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            start = "-" if o.start_time is None else str(o.start_time)
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} | {start:>6} | {str(o.res_pos):<12} | "
                f"{str(o.cus_pos):<12} | {o.distance:>8.1f} | {taken:>6} | "
                f"{rider:>5} | {o.status}"
            )
        return "\n".join(lines)

    def format_riders(self) -> str:
        """Return the status change log for all riders."""
        riders = self.system.riders
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:<5} event={entry['event']:<22} "
                    f"order={order:<5} pos=({entry['x']}, {entry['y']}) "
                    f"state={state}"
                )
        return "\n".join(lines)

    def render_map(self, route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map.

        Symbols: '#' street, '.' empty, 'S' restaurant, 'C' customer,
        'R' rider, '*' planned route.

        Args:
            route: Optional waypoints to draw as a connected line.

        Returns:
            Multi-line string of the map with axis labels.
        """
        n = self.map_display_size
        step = self.MAP_STEP
        grid = [["." for _ in range(n)] for _ in range(n)]
        for row in range(n):
            for col in range(n):
                x, y = col * step, row * step
                if x % CELL_SIZE == 0 or y % CELL_SIZE == 0:
                    grid[row][col] = "#"

        def place(point: Point, symbol: str) -> None:
            col = min(max(round(point[0] / step), 0), n - 1)
            row = min(max(round(point[1] / step), 0), n - 1)
            grid[row][col] = symbol

        if route:
            for point in densify(list(route), step):
                place(point, "*")
        for order in self.system.order_manager.orders:
            if order.status != STATUS_COMPLETED:
                place(order.res_pos, "S")
                place(order.cus_pos, "C")
        for rider in self.system.riders:
            place((rider.x, rider.y), "R")

        lines = ["    " + "".join(str((c * step) // 100 % 10) for c in range(n))]
        for row in range(n - 1, -1, -1):
            label = f"{row * step:>4}"
            lines.append(label + " " + "".join(grid[row]))
        lines.append("Legend: R=rider S=restaurant C=customer #=street .=empty *=route")
        return "\n".join(lines)

    def format_start_result(self, result: Dict[str, Any]) -> str:
        """Return the message shown after an order is submitted.

        Args:
            result: Dictionary returned by SystemManager.submit_order.

        Returns:
            Multi-line result text.
        """
        order = result["order"]
        rider = result["rider"]
        lines = [
            f"Order #{order.id} created.",
            f"Restaurant grid position: {order.res_pos}",
            f"Customer grid position: {order.cus_pos}",
            f"New rider added: {'yes' if result['new_rider'] else 'no'}",
        ]
        if rider is None:
            lines.append(
                "No rider available: order stays pending until a rider is "
                "recruited (funds >= 300 and pending orders exceed idle riders)."
            )
        else:
            lines.append(
                f"Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick)"
            )
            lines.append(
                f"Estimated route length: {result['length']} units, "
                f"estimated time: {result['eta']} tick(s)"
            )
            lines.append("Route map:")
            lines.append(self.render_map(route=result["route"]))
        return "\n".join(lines)
