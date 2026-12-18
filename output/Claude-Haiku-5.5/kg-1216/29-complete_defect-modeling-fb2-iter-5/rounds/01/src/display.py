"""Status display and ASCII map visualization."""

import globalvar
from path_planner import CELL_SIZE, MAP_SIZE, MAP_STEP, expand_path
from rider import STATE_NAMES

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"


def _to_canvas(x: int, y: int, size: int) -> tuple:
    """Map a coordinate pair to a (row, col) index on the drawing canvas."""
    col = min(max((x + MAP_STEP // 2) // MAP_STEP, 0), size - 1)
    row = min(max((y + MAP_STEP // 2) // MAP_STEP, 0), size - 1)
    return row, col


class DisplayManager:
    """Renders status text, order and rider tables, and the ASCII map.

    The ASCII map uses a 17x17 canvas: grid lines (streets, '#') every 100
    units and cell centers (odd positions) for 8x8 cells. Rows grow downward
    with y, columns grow rightward with x.
    """

    def __init__(self, system):
        """Create a display bound to a SystemManager.

        Args:
            system: The SystemManager whose state is displayed.
        """
        self.system = system
        self.map_symbols = (
            SYMBOL_RIDER + SYMBOL_RESTAURANT + SYMBOL_CUSTOMER
            + SYMBOL_EMPTY + SYMBOL_STREET + SYMBOL_ROUTE
        )

    def render_map(self, path_points=None) -> str:
        """Render the ASCII map with streets, active orders and riders.

        Args:
            path_points: Optional dense list of (x, y) points of a route to
                draw with '*'.

        Returns:
            Multi-line string with the map and a legend.
        """
        size = MAP_SIZE // MAP_STEP + 1
        canvas = [[SYMBOL_EMPTY] * size for _ in range(size)]
        for i in range(size):
            if (i * MAP_STEP) % CELL_SIZE == 0:
                for j in range(size):
                    canvas[i][j] = SYMBOL_STREET
                    canvas[j][i] = SYMBOL_STREET

        for x, y in path_points or []:
            row, col = _to_canvas(x, y, size)
            if canvas[row][col] in (SYMBOL_EMPTY, SYMBOL_STREET):
                canvas[row][col] = SYMBOL_ROUTE

        for order in globalvar.get_value("orders") or []:
            if order.status == "completed":
                continue
            row, col = _to_canvas(order.restaurant_x, order.restaurant_y, size)
            canvas[row][col] = SYMBOL_RESTAURANT
            row, col = _to_canvas(order.customer_x, order.customer_y, size)
            canvas[row][col] = SYMBOL_CUSTOMER

        for rider in globalvar.get_value("riders") or []:
            row, col = _to_canvas(rider.x, rider.y, size)
            canvas[row][col] = SYMBOL_RIDER

        lines = ["    " + " ".join(f"{(j * MAP_STEP) % 1000:>3}"[-1] for j in range(size))]
        for i, row in enumerate(canvas):
            lines.append(f"{i * MAP_STEP:>3} " + " ".join(row))
        lines.append(
            "Legend: R=rider S=restaurant C=customer #=street "
            ".=empty *=route"
        )
        return "\n".join(lines)

    def render_status(self) -> str:
        """Render the system snapshot: funds, tick, and each rider's state."""
        riders = globalvar.get_value("riders") or []
        orders = globalvar.get_value("orders") or []
        active = [order for order in orders if order.status != "completed"]
        lines = [
            f"Simulated tick : {self.system.current_tick}",
            f"System funds   : {self.system.funds}",
            f"Riders         : {len(riders)}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} {STATE_NAMES.get(rider.state, '?'):<11} "
                f"pos=({rider.x},{rider.y}) speed={rider.speed} "
                f"orders={order_ids} special_case={rider.special_case}"
            )
        lines.append(f"Active orders  : {len(active)}")
        for order in active:
            lines.append(
                f"  Order #{order.id:<3} {order.status:<11} rider={order.rider_id}"
            )
        return "\n".join(lines)

    def render_orders(self) -> str:
        """Render a table of all orders with timing and distance data."""
        orders = globalvar.get_value("orders") or []
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.restaurant_pos):>12} {str(order.customer_pos):>12} "
                f"{order.distance:>9.1f} {taken:>6} {rider:>6} {order.status:<11}"
            )
        return "\n".join(lines)

    def render_riders(self) -> str:
        """Render every recorded status change of every rider."""
        riders = globalvar.get_value("riders") or []
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for record in rider.status_records:
                order = "-" if record["order_id"] is None else record["order_id"]
                lines.append(
                    f"  tick={record['tick']:<5} event={record['event']:<20} "
                    f"state={STATE_NAMES.get(record['state'], '?'):<11} "
                    f"pos=({record['x']},{record['y']}) order={order}"
                )
        return "\n".join(lines)

    @staticmethod
    def render_route_points(start, waypoints) -> list:
        """Expand waypoints from start into dense points for map drawing."""
        return expand_path(start, waypoints)
