"""Presentation layer: status text, order tables, rider logs and ASCII maps.

Map symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty block,
'#' street. Route views expand the 8x8 map so that route segments can be
drawn between cells with '-' and '|'.
"""

from typing import Iterable, List, Optional

import globalvar
from config import GRID_SIZE
from order_model import STATUS_COMPLETED
from path_planner import is_street_cell, to_cell_index
from rider import STATE_NAMES

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_WAYPOINT = "+"
SYMBOL_ORIGIN = "R"
ROUTE_HORIZONTAL = "-"
ROUTE_VERTICAL = "|"


class DisplayManager:
    """Builds human-readable text for every monitoring command."""

    @staticmethod
    def active_orders() -> list:
        """Return orders that are not yet completed."""
        return [
            o for o in globalvar.get_value("orders", [])
            if o.status != STATUS_COMPLETED
        ]

    def render_map(self) -> str:
        """Render the 8x8 ASCII map with riders and order locations.

        Returns:
            A multi-line string with row labels, column labels and a legend.
        """
        grid = [
            [SYMBOL_STREET if is_street_cell(gx, gy) else SYMBOL_EMPTY
             for gx in range(GRID_SIZE)]
            for gy in range(GRID_SIZE)
        ]
        for order in self.active_orders():
            rx, ry = to_cell_index(*order.res_pos)
            cx, cy = to_cell_index(*order.cus_pos)
            grid[ry][rx] = SYMBOL_RESTAURANT
            grid[cy][cx] = SYMBOL_CUSTOMER
        for rider in globalvar.get_value("riders", []):
            rx, ry = to_cell_index(rider.x, rider.y)
            grid[ry][rx] = SYMBOL_RIDER

        lines = ["    " + " ".join(str(gx) for gx in range(GRID_SIZE))]
        for gy in reversed(range(GRID_SIZE)):
            lines.append(f"{gy:>2}  " + " ".join(grid[gy]))
        lines.append("")
        lines.append("Legend: R=Rider S=Restaurant C=Customer .=Empty #=Street")
        lines.append("Coordinates: (column, row), row 0 at the bottom")
        return "\n".join(lines)

    def render_route(self, rider, order) -> str:
        """Render the route taken by ``rider`` for ``order`` as a line graph.

        Args:
            rider: The rider that served the order.
            order: The order whose route is drawn.

        Returns:
            Multi-line text with a header describing speed and time.
        """
        size = 2 * GRID_SIZE - 1
        canvas = [[" "] * size for _ in range(size)]

        def node_pos(cell):
            gx, gy = cell
            return 2 * (GRID_SIZE - 1 - gy), 2 * gx

        route_cells = [to_cell_index(*p) for p in order.route]
        for a, b in zip(route_cells, route_cells[1:]):
            ra, ca = node_pos(a)
            rb, cb = node_pos(b)
            if ra == rb:
                for col in range(min(ca, cb) + 1, max(ca, cb)):
                    canvas[ra][col] = ROUTE_HORIZONTAL
            elif ca == cb:
                for row in range(min(ra, rb) + 1, max(ra, rb)):
                    canvas[row][ca] = ROUTE_VERTICAL

        for index, cell in enumerate(route_cells):
            row, col = node_pos(cell)
            if index == 0:
                symbol = SYMBOL_ORIGIN
            elif index == len(route_cells) - 1:
                symbol = SYMBOL_CUSTOMER
            else:
                symbol = SYMBOL_WAYPOINT
            canvas[row][col] = symbol
        rx, ry = to_cell_index(*order.res_pos)
        row, col = node_pos((rx, ry))
        if canvas[row][col] not in (SYMBOL_ORIGIN, SYMBOL_CUSTOMER):
            canvas[row][col] = SYMBOL_RESTAURANT
        else:
            canvas[row][col] = SYMBOL_RESTAURANT if index_is_pickup(route_cells, (rx, ry)) else canvas[row][col]

        duration = order.duration if order.duration is not None else "in progress"
        header = (
            f"Route for order #{order.id} | rider R{rider.rider_id} | "
            f"speed {rider.speed} units/tick | time {duration} ticks | "
            f"distance {order.distance} units"
        )
        lines = [header]
        for row_index, row in enumerate(canvas):
            gy = GRID_SIZE - 1 - row_index // 2
            label = f"{gy:>2}  " if row_index % 2 == 0 else "    "
            lines.append(label + "".join(row).rstrip())
        lines.append("    " + " ".join(str(gx) for gx in range(GRID_SIZE))
                     if False else "")
        lines.append("Legend: R=Start S=Restaurant C=Customer +=Waypoint -,|=Route")
        return "\n".join(lines)

    def render_status(self) -> str:
        """Return the system funds, tick, rider count and every rider's state."""
        riders = globalvar.get_value("riders", [])
        pending = globalvar.get_value("pending_orders", [])
        lines = [
            f"Funds: {globalvar.get_value('funds', 0)}",
            f"Tick: {globalvar.get_value('tick', 0)}",
            f"Riders: {len(riders)}",
            f"Pending orders: {len(pending)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  R{rider.rider_id} | state: {STATE_NAMES.get(rider.state, 'unknown')} "
                f"| pos: ({rider.x}, {rider.y}) | speed: {rider.speed} "
                f"| orders: {order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Optional[Iterable] = None) -> str:
        """Render a table of orders with timing, distance and rider data."""
        if orders is None:
            orders = globalvar.get_value("orders", [])
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>5} {'Time':>6} {'Rider':>6} {'Status':>11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = f"R{order.rider_id}" if order.rider_id is not None else "-"
            duration = "-" if order.duration is None else str(order.duration)
            restaurant = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            lines.append(
                f"{order.id:>4} {order.created_tick:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>5} {duration:>6} "
                f"{rider:>6} {order.status:>11}"
            )
        return "\n".join(lines)

    def render_rider_logs(self) -> str:
        """Render every recorded status change for all riders."""
        riders = globalvar.get_value("riders", [])
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider R{rider.rider_id}:")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] else "-"
                lines.append(
                    f"  [tick {entry['tick']:>4}] {entry['event']:<20} {order:<12} "
                    f"at ({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
