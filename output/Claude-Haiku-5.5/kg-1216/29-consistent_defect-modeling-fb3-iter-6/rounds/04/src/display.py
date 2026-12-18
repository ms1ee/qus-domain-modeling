"""Status display and ASCII map rendering."""

from typing import Iterable, List, Optional, Sequence, Tuple

from path_planner import CELL_SIZE, GRID_SIZE
from rider import STATE_NAMES

Point = Tuple[int, int]

# Map units represented by one character: two characters per grid cell.
STEP = CELL_SIZE // 2
LEGEND = "Legend: R rider  S restaurant  C customer  # street  . empty  * route"


class DisplayManager:
    """Renders the simulation status, order tables and the ASCII map."""

    def __init__(self) -> None:
        """Create a display with a 17x17 character map (8x8 cells plus borders)."""
        self.map_rows: int = GRID_SIZE * 2 + 1
        self.map_cols: int = GRID_SIZE * 2 + 1

    def _cell(self, value: int) -> int:
        """Convert a map coordinate to a character index."""
        return min(max(value, 0) // STEP, self.map_cols - 1)

    def render_map(self, riders: Iterable = (), orders: Iterable = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map with riders, active orders and an optional route.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurants ('S') and customers ('C') to mark.
                Completed orders are not shown.
            route: Optional sequence of points drawn with '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        grid: List[List[str]] = []
        for row in range(self.map_rows):
            y = row * STEP
            line = []
            for col in range(self.map_cols):
                x = col * STEP
                on_street = x % CELL_SIZE == 0 or y % CELL_SIZE == 0
                line.append("#" if on_street else ".")
            grid.append(line)

        def put(x: int, y: int, symbol: str) -> None:
            grid[self._cell(y)][self._cell(x)] = symbol

        if route:
            for x, y in route:
                put(x, y, "*")
        for order in orders:
            if order.status == "completed":
                continue
            put(order.restaurant_x, order.restaurant_y, "S")
            put(order.customer_x, order.customer_y, "C")
        for rider in riders:
            put(rider.x, rider.y, "R")

        lines = ["     " + " ".join(f"{c * STEP // 100:>1}" for c in range(self.map_cols))]
        for row_index, row in enumerate(grid):
            label = f"{row_index * STEP:>4} "
            lines.append(label + " ".join(row))
        lines.append("(map labels are in hundreds of units; each char = 50 units)")
        lines.append(LEGEND)
        return "\n".join(lines)

    def render_status(self, funds: int, riders: Sequence, current_time: int) -> str:
        """Render the system status snapshot.

        Args:
            funds: Current fund balance.
            riders: All riders in the system.
            current_time: Current simulated time.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Simulated time: {current_time}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            active = rider.active_orders()
            order_desc = ", ".join(f"#{o.id}({o.status})" for o in active) or "none"
            lines.append(
                f"  Rider {rider.rider_id}: pos=({rider.x},{rider.y}) "
                f"state={STATE_NAMES.get(rider.state, 'unknown')} "
                f"active_orders={len(active)} [{order_desc}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Formatted multi-line table.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'START':>6} {'RESTAURANT':>12} {'CUSTOMER':>12} "
                  f"{'DISTANCE':>9} {'TIME':>6} {'RIDER':>6} STATUS")
        lines = [header, "-" * len(header)]
        for o in orders:
            time_taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{'(' + str(o.restaurant_x) + ',' + str(o.restaurant_y) + ')':>12} "
                f"{'(' + str(o.customer_x) + ',' + str(o.customer_y) + ')':>12} "
                f"{o.distance:>9.1f} {time_taken:>6} {rider:>6} {o.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence) -> str:
        """Render the status-change history of every rider.

        Args:
            riders: Riders whose detailed records should be shown.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} history:")
            for entry in rider.records:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} order={order:<6} "
                    f"pos=({entry['x']},{entry['y']}) state={entry['state']}"
                )
        return "\n".join(lines)
