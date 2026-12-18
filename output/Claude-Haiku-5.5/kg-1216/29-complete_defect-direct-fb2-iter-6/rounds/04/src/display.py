"""Status displays and ASCII map visualisation.

The map is drawn on a 15x15 character canvas that expands the 8x8 cell grid:
cell centres are the nodes (even positions), streets are the lines between
them, and block interiors are blank. Symbols:
    'R' rider, 'S' restaurant, 'C' customer, '.' empty intersection,
    '#' street, '*' route segment travelled by a rider, ' ' block interior.
"""

from typing import Iterable, List, Sequence

import grid
from order_model import ORDER_COMPLETED
from rider import STATE_NAMES

CANVAS_SIZE = grid.GRID_DIM * 2 - 1

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"
SYMBOL_BLOCK = " "

LEGEND = (
    "Legend: R=rider  S=restaurant  C=customer  .=empty intersection  "
    "#=street  *=route  (blank)=block"
)


def _canvas_index(value) -> int:
    """Map a coordinate (cell centre based) to a canvas index 0-14."""
    index = int(round((value - grid.CELL_HALF) / (grid.CELL_SIZE / 2)))
    return max(0, min(CANVAS_SIZE - 1, index))


class DisplayManager:
    """Render status, order, rider log and map views as text."""

    def render_status(self, funds: int, riders: Sequence, active_orders: Sequence) -> str:
        """Return a snapshot of funds, riders and active orders."""
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            cell = grid.point_to_cell(rider.position)
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: state={rider.state_name} "
                f"position=({rider.x},{rider.y}) cell={cell} speed={rider.speed} "
                f"orders={order_ids if order_ids else 'none'}"
            )
        lines.append(f"Active orders: {len(active_orders)}")
        for order in active_orders:
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"  Order #{order.id}: status={order.status} rider={rider_text} "
                f"restaurant={order.raw_restaurant} customer={order.raw_customer}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Return a table with the details of every order."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>5} {'Status':<10} {'Rider':>6} {'Time':>6} {'Eff':>7}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            time_text = "-" if order.time_taken is None else str(order.time_taken)
            eff_text = "-" if order.efficiency is None else f"{order.efficiency:.2f}"
            restaurant = f"({order.raw_restaurant[0]},{order.raw_restaurant[1]})"
            customer = f"({order.raw_customer[0]},{order.raw_customer[1]})"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>5} {order.status:<10} {rider_text:>6} "
                f"{time_text:>6} {eff_text:>7}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Iterable) -> str:
        """Return every recorded status change for every rider."""
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['tick']:>5}  {entry['event']:<22} order={order_text:<6} "
                    f"pos=({entry['x']},{entry['y']})  state={state}"
                )
        return "\n".join(lines) if lines else "No riders."

    def render_map(self, riders: Iterable, active_orders: Iterable) -> str:
        """Return the city map with riders and active order locations."""
        canvas = self._base_canvas()
        for order in active_orders:
            if order.status == ORDER_COMPLETED:
                continue
            self._place(canvas, order.restaurant, SYMBOL_RESTAURANT)
            self._place(canvas, order.customer, SYMBOL_CUSTOMER)
        for rider in riders:
            self._place(canvas, rider.position, SYMBOL_RIDER)
        return "\n".join([self._to_text(canvas), LEGEND])

    def render_route_map(self, route_points: Sequence, order, rider_id: int,
                         speed: int, ticks: int) -> str:
        """Return the route travelled by a rider as a connected line graph.

        Args:
            route_points: Ordered waypoints from the rider's route history.
            order: The order that was delivered.
            rider_id: Identifier of the rider that performed the delivery.
            speed: Rider speed in units per tick.
            ticks: Ticks taken from order creation to delivery.
        """
        canvas = self._base_canvas()
        self._draw_route(canvas, route_points)
        self._place(canvas, order.restaurant, SYMBOL_RESTAURANT)
        self._place(canvas, order.customer, SYMBOL_CUSTOMER)
        if route_points:
            self._place(canvas, route_points[0], SYMBOL_RIDER)
        header = (
            f"Route map for rider #{rider_id}: speed={speed} units/tick, "
            f"time={ticks} ticks, distance={order.distance}"
        )
        return "\n".join([header, self._to_text(canvas), LEGEND])

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _base_canvas() -> List[List[str]]:
        """Return an empty street canvas with intersections and streets."""
        canvas = []
        for row in range(CANVAS_SIZE):
            line = []
            for col in range(CANVAS_SIZE):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(SYMBOL_EMPTY)
                elif row % 2 == 0 or col % 2 == 0:
                    line.append(SYMBOL_STREET)
                else:
                    line.append(SYMBOL_BLOCK)
            canvas.append(line)
        return canvas

    @staticmethod
    def _place(canvas: List[List[str]], point, symbol: str) -> None:
        """Place ``symbol`` at the canvas position of ``point``."""
        canvas[_canvas_index(point[1])][_canvas_index(point[0])] = symbol

    @staticmethod
    def _draw_route(canvas: List[List[str]], points: Sequence) -> None:
        """Draw consecutive waypoints as route segments."""
        indices = [(_canvas_index(x), _canvas_index(y)) for x, y in points]
        for (c1, r1), (c2, r2) in zip(indices, indices[1:]):
            if c1 == c2:
                for row in range(min(r1, r2), max(r1, r2) + 1):
                    canvas[row][c1] = SYMBOL_ROUTE
            elif r1 == r2:
                for col in range(min(c1, c2), max(c1, c2) + 1):
                    canvas[r1][col] = SYMBOL_ROUTE
            else:
                # Non-adjacent waypoints should not occur; draw an L-shape.
                for col in range(min(c1, c2), max(c1, c2) + 1):
                    canvas[r1][col] = SYMBOL_ROUTE
                for row in range(min(r1, r2), max(r1, r2) + 1):
                    canvas[row][c2] = SYMBOL_ROUTE

    @staticmethod
    def _to_text(canvas: List[List[str]]) -> str:
        """Convert the canvas to printable text."""
        return "\n".join(" ".join(row).rstrip() for row in canvas)
