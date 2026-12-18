"""Status, order, rider-history and ASCII map rendering."""

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from path_planner import GridMap
from rider import STATE_LABELS


class DisplayManager:
    """Builds the text output shown to the user.

    Map legend: 'R' rider, 'S' restaurant, 'C' customer, '.' empty cell
    centre, '#' street, '*' planned route.
    """

    def __init__(self, system: Any, grid: Optional[GridMap] = None) -> None:
        """Bind the display to a SystemManager instance."""
        self.system = system
        self.grid = grid if grid is not None else GridMap()

    @staticmethod
    def format_event(entry: Dict[str, Any]) -> str:
        """Return a one-line description of a rider log entry."""
        order_id = entry.get("order_id")
        order_text = f"order #{order_id}" if order_id is not None else "no order"
        state = STATE_LABELS.get(entry["state"], "unknown")
        return (
            f"[tick {entry['tick']}] rider #{entry['rider_id']} {entry['event']} "
            f"({order_text}) at ({entry['x']}, {entry['y']}) state={state}"
        )

    def render_status(self) -> str:
        """Return the system snapshot: funds, riders, orders and consistency."""
        system = self.system
        lines = [
            "=== System Status ===",
            f"System funds: {system.funds}",
            f"Current tick: {system.current_tick}",
            f"Riders: {len(system.riders)}",
            f"Active orders: {len(system.order_manager.orders)}",
        ]
        if not system.riders:
            lines.append("No riders on duty.")
        for rider in system.riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            flag = " [special case]" if rider.special_case else ""
            lines.append(
                f"  Rider #{rider.rider_id}: ({rider.x}, {rider.y}) | "
                f"{rider.state_label} | orders: {len(rider.orders)} ({order_ids}){flag}"
            )
        issues = system.check_consistency()
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Any]) -> str:
        """Return a table of orders with timing and assignment details."""
        rows = list(orders)
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':<11}"
        )
        lines = ["=== Orders ===", header]
        if not rows:
            lines.append("No orders yet.")
        for order in rows:
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            taken = str(order.time_taken) if order.time_taken is not None else "-"
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>9.1f} {taken:>6} {rider:>6} {order.status:<11}"
            )
        return "\n".join(lines)

    def render_rider_history(self) -> str:
        """Return every recorded status change of every rider."""
        lines = ["=== Rider Status Changes ==="]
        entries: List[Dict[str, Any]] = []
        for rider in self.system.riders:
            entries.extend(rider.log)
        if not entries:
            lines.append("No rider events recorded.")
            return "\n".join(lines)
        for entry in sorted(entries, key=lambda e: (e["tick"], e["rider_id"])):
            lines.append("  " + self.format_event(entry))
        return "\n".join(lines)

    def render_map(self, route: Optional[Sequence[Tuple[int, int]]] = None) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Each cell coordinate step is 50 units, so streets (multiples of 100)
        appear on even indices and cell centres on odd indices.

        Args:
            route: Optional sequence of connected points (start included),
                drawn as line segments with '*'.

        Returns:
            Multi-line string of the map.
        """
        step = self.grid.cell_size // 2
        size = self.grid.map_size // step + 1
        canvas = [
            ["#" if (i % 2 == 0 or j % 2 == 0) else "." for i in range(size)]
            for j in range(size)
        ]

        if route and len(route) > 1:
            for (ax, ay), (bx, by) in zip(route, route[1:]):
                ix_a, iy_a = ax // step, ay // step
                ix_b, iy_b = bx // step, by // step
                if ix_a == ix_b:
                    for j in range(min(iy_a, iy_b), max(iy_a, iy_b) + 1):
                        canvas[j][ix_a] = "*"
                else:
                    for i in range(min(ix_a, ix_b), max(ix_a, ix_b) + 1):
                        canvas[iy_a][i] = "*"

        def plot(x: int, y: int, symbol: str) -> None:
            canvas[y // step][x // step] = symbol

        for order in self.system.order_manager.orders:
            plot(order.restaurant_x, order.restaurant_y, "S")
            plot(order.customer_x, order.customer_y, "C")
        for rider in self.system.riders:
            plot(rider.x, rider.y, "R")

        lines = ["=== Map (y up, x right) ==="]
        for j in reversed(range(size)):
            row = "".join(canvas[j])
            lines.append(f"{j * step:>4} |{row}|")
        lines.append("     " + "-" * size)
        lines.append("     x: 0 (left) .. 800 (right)")
        lines.append("Legend: R rider, S restaurant, C customer, . empty, # street, * route")
        return "\n".join(lines)
