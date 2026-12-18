"""Status display and ASCII map visualisation."""

from typing import Iterable, List, Optional, Sequence

from path_planner import DISPLAY_STEP, MAP_SIZE, Point, is_on_street
from rider import STATE_NAMES

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"


class DisplayManager:
    """Renders status text, order tables, rider logs and the ASCII map."""

    def render_map(self, riders: Optional[Iterable] = None,
                   orders: Optional[Iterable] = None,
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the map as ASCII.

        Each character represents a 50x50 unit block, giving a 17x17 canvas
        that covers the 800x800 map. Streets are '#', empty blocks are '.',
        the route is '*', restaurants 'S', customers 'C' and riders 'R'.

        Args:
            riders: Riders to display.
            orders: Orders whose restaurant/customer points are displayed.
            route: Sampled route points to draw as connected segments.

        Returns:
            Multi-line string with the rendered map.
        """
        size = MAP_SIZE // DISPLAY_STEP + 1
        canvas = [[SYMBOL_EMPTY] * size for _ in range(size)]
        for row in range(size):
            for col in range(size):
                if is_on_street((col * DISPLAY_STEP, row * DISPLAY_STEP)):
                    canvas[row][col] = SYMBOL_STREET

        def put(point: Point, symbol: str) -> None:
            col = point[0] // DISPLAY_STEP
            row = point[1] // DISPLAY_STEP
            if 0 <= row < size and 0 <= col < size:
                canvas[row][col] = symbol

        for point in route or []:
            put(point, SYMBOL_ROUTE)
        for order in orders or []:
            if order.status == "completed":
                continue
            put(order.cus_pos, SYMBOL_CUSTOMER)
            put(order.res_pos, SYMBOL_RESTAURANT)
        for rider in riders or []:
            put(rider.position, SYMBOL_RIDER)

        lines = ["Map (each character = 50 units; x -> right, y -> down)"]
        lines.append("      " + " ".join(f"{c % 10}" for c in range(size)))
        for row in range(size):
            label = f"{row * DISPLAY_STEP:>4} |"
            lines.append(label + " " + " ".join(canvas[row]))
        lines.append("Legend: R=Rider S=Restaurant C=Customer "
                     "#=Street .=Empty *=Route")
        return "\n".join(lines)

    def render_status(self, funds: int, tick: int, riders: Sequence,
                      pending_count: int) -> str:
        """Render a snapshot of system funds and all riders.

        Args:
            funds: Current system funds.
            tick: Current simulated time.
            riders: All riders.
            pending_count: Number of unassigned orders.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"=== System Status (tick {tick}) ===",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            open_ids = [f"#{o.id}({o.status})" for o in rider.open_orders()]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={STATE_NAMES.get(rider.state, 'unknown')} "
                f"assigned_orders={rider.active_order_count()} "
                f"open=[{', '.join(open_ids) if open_ids else '-'}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} | {'Start':>6} | {'Restaurant':>12} | "
                  f"{'Customer':>12} | {'Distance':>8} | {'Time':>6} | "
                  f"{'Rider':>5} | Status")
        lines = [header, "-" * len(header)]
        for order in orders:
            time_taken = order.time_taken
            time_text = "-" if time_taken is None else str(time_taken)
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} | {order.start_tick:>6} | "
                f"{str(order.res_pos):>12} | {str(order.cus_pos):>12} | "
                f"{order.distance:>8} | {time_text:>6} | {rider_text:>5} | "
                f"{order.status}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Riders whose logs are displayed.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  [tick {entry['tick']:>4}] {entry['event']:<20} "
                    f"order={order_text:<6} at ({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
