"""Status display and ASCII map rendering.

Map symbols: 'R' rider, 'S' restaurant, 'C' customer, '*' planned route,
'#' street, '.' empty cell. Rows are printed from y=700 (top) to y=0 (bottom).
"""

from typing import Any, List, Optional, Sequence

from grid_map import CELL_SIZE, grid_index
from rider import STATE_NAMES


class DisplayManager:
    """Renders system state as text.

    Attributes:
        street_symbol: Character used for street cells.
        empty_symbol: Character used for non-street cells.
    """

    RIDER_SYMBOL = "R"
    RESTAURANT_SYMBOL = "S"
    CUSTOMER_SYMBOL = "C"
    ROUTE_SYMBOL = "*"

    def __init__(self, street_symbol: str = "#", empty_symbol: str = ".") -> None:
        """Create a display manager.

        Args:
            street_symbol: Symbol for street cells.
            empty_symbol: Symbol for empty (block) cells.
        """
        self.street_symbol = street_symbol
        self.empty_symbol = empty_symbol

    def render_map(self, system: Any, route_points: Optional[Sequence[Sequence[int]]] = None) -> str:
        """Render the 8x8 grid with riders, orders and an optional route.

        Args:
            system: SystemManager providing grid, riders and orders.
            route_points: Optional coordinate points to draw as a route.

        Returns:
            Multi-line string containing the map and a legend.
        """
        grid_map = system.grid_map
        dim = grid_map.grid_dimension
        canvas = {}
        for gx in range(dim):
            for gy in range(dim):
                cell = grid_map.cell(gx, gy)
                canvas[(gx, gy)] = self.street_symbol if cell.is_street else self.empty_symbol

        for x, y in route_points or []:
            key = (grid_index(x), grid_index(y))
            if key in canvas:
                canvas[key] = self.ROUTE_SYMBOL

        for order in system.order_manager.active_orders():
            canvas[(grid_index(order.restaurant_x), grid_index(order.restaurant_y))] = self.RESTAURANT_SYMBOL
            canvas[(grid_index(order.customer_x), grid_index(order.customer_y))] = self.CUSTOMER_SYMBOL

        for rider in system.riders:
            canvas[(grid_index(rider.x), grid_index(rider.y))] = self.RIDER_SYMBOL

        lines: List[str] = [
            f"Map (x: column, y: row, one cell = {CELL_SIZE} units)",
            "    " + " ".join(str(gx) for gx in range(dim)),
        ]
        for gy in reversed(range(dim)):
            row = " ".join(canvas[(gx, gy)] for gx in range(dim))
            lines.append(f"{gy:>2}  {row}")
        lines.append("Legend: R rider  S restaurant  C customer  "
                     "* route  # street  . empty")
        return "\n".join(lines)

    def render_status(self, system: Any) -> str:
        """Render the system status snapshot.

        Args:
            system: SystemManager instance.

        Returns:
            Multi-line status text.
        """
        lines = [
            "=== System Status ===",
            f"Simulated tick : {system.current_tick}",
            f"System funds   : {system.funds}",
            f"Riders         : {len(system.riders)}",
            f"Pending orders : {len(system.order_manager.pending)}",
            f"Active orders  : {len(system.order_manager.active_orders())}",
        ]
        if not system.riders:
            lines.append("No riders on duty.")
        for rider in system.riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x},{rider.y}) "
                f"state={STATE_NAMES[rider.state]:<10} speed={rider.speed} "
                f"orders={order_ids}")
        return "\n".join(lines)

    def render_orders(self, order_manager: Any) -> str:
        """Render a table with details for every order.

        Args:
            order_manager: OrderManager instance.

        Returns:
            Multi-line table text.
        """
        if not order_manager.orders:
            return "No orders yet."
        header = (f"{'ID':<5}{'Start':<7}{'Restaurant':<13}{'Customer':<13}"
                  f"{'Distance':<10}{'Time':<7}{'Rider':<7}{'Status'}")
        lines = [header, "-" * len(header)]
        for order in order_manager.orders:
            rest = f"({order.restaurant_x},{order.restaurant_y})"
            cust = f"({order.customer_x},{order.customer_y})"
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:<5}{order.start_time:<7}{rest:<13}{cust:<13}"
                f"{order.distance:<10}{time_taken:<7}{rider:<7}{order.status}")
        return "\n".join(lines)

    def render_riders(self, system: Any) -> str:
        """Render every rider with its full status-change log.

        Args:
            system: SystemManager instance.

        Returns:
            Multi-line text.
        """
        if not system.riders:
            return "No riders on duty."
        lines: List[str] = []
        for rider in system.riders:
            lines.append(f"Rider #{rider.rider_id} at ({rider.x},{rider.y}) "
                         f"state={STATE_NAMES[rider.state]}")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | "
                    f"order {order:<5} | pos ({entry['x']},{entry['y']})")
        return "\n".join(lines)
