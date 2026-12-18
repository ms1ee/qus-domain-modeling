"""Status displays and ASCII map rendering."""

import math
from typing import Iterable, List, Optional

import globalvar
from config import CELL_SIZE, GRID_DIM
from order_model import Order, grid_cell_of
from path_planner import PathPlanner, Point
from rider import STATE_NAMES, Rider

HALF_CELL = CELL_SIZE // 2
CANVAS_SIZE = 2 * GRID_DIM + 1  # 17: cells at odd indices, streets at even indices


class DisplayManager:
    """Renders status, order, rider log and ASCII map views as text."""

    def __init__(self) -> None:
        """Create the display manager with its own path planner."""
        self._planner = PathPlanner()

    @staticmethod
    def _to_canvas(point: Point) -> Point:
        """Convert a map coordinate to a (row, column) canvas index."""
        col = min(point[0] // HALF_CELL, CANVAS_SIZE - 1)
        row = min(point[1] // HALF_CELL, CANVAS_SIZE - 1)
        return (row, col)

    def render_map(
        self,
        riders: Optional[Iterable[Rider]] = None,
        orders: Optional[Iterable[Order]] = None,
        route: Optional[List[Point]] = None,
    ) -> str:
        """Render the ASCII map.

        The 8x8 cells are drawn at odd canvas indices and streets ('#') at even
        indices. Symbols: R rider, S restaurant, C customer, * route, '.' empty.

        Args:
            riders: Riders to draw.
            orders: Active orders whose restaurant and customer are drawn.
            route: Optional route points to draw as a connected line.

        Returns:
            Multi-line string with the map and a legend.
        """
        canvas = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(CANVAS_SIZE)]
            for r in range(CANVAS_SIZE)
        ]

        def place(point: Point, symbol: str) -> None:
            row, col = self._to_canvas(point)
            canvas[row][col] = symbol

        for point in route or []:
            place(point, "*")
        for order in orders or []:
            place(order.cus_pos, "C")
            place(order.res_pos, "S")
        for rider in riders or []:
            place(rider.position, "R")

        lines = [" ".join(row) for row in canvas]
        lines.append("Legend: R rider  S restaurant  C customer  * route  # street  . empty cell")
        return "\n".join(lines)

    @staticmethod
    def describe_rider_state(rider: Rider) -> str:
        """Return a human-readable state for a rider."""
        if rider.state == 0 and rider.orders:
            return "idle (order queued)"
        return STATE_NAMES.get(rider.state, "unknown")

    def render_status(self, funds: int, riders: List[Rider], active_orders: List[Order]) -> str:
        """Render a snapshot of funds, riders and active orders.

        Args:
            funds: Current system funds.
            riders: All riders.
            active_orders: Orders that are not yet completed.

        Returns:
            Multi-line status text.
        """
        tick = globalvar.get_value("tick", 0)
        lines = [
            f"=== System status (tick {tick}) ===",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Active orders: {len(active_orders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            special = "yes" if rider.special_case else "no"
            lines.append(
                f"  Rider #{rider.rider_id}: {self.describe_rider_state(rider)} | "
                f"pos ({rider.x},{rider.y}) | speed {rider.speed} | "
                f"orders {order_ids} | special_case {special}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: List[Order]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>14} {'Customer':>14} "
            f"{'Dist':>5} {'Taken':>6} {'Rider':>6} {'Status':<10}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.raw_coords[0]},{order.raw_coords[1]})"
            customer = f"({order.raw_coords[2]},{order.raw_coords[3]})"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>14} {customer:>14} "
                f"{order.distance:>5} {taken:>6} {rider:>6} {order.status:<10}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: List[Rider]) -> str:
        """Render the status-change history of every rider.

        Args:
            riders: Riders whose logs are shown.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} history:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | "
                    f"order {order_text:<5} | pos ({entry['x']},{entry['y']}) | {state}"
                )
        return "\n".join(lines)

    def estimate_route(self, rider: Rider, order: Order) -> List[Point]:
        """Plan the route from the rider to the restaurant and then to the customer.

        Args:
            rider: Assigned rider.
            order: Order being assigned.

        Returns:
            Unit-step route points.
        """
        to_restaurant = self._planner.plan(rider.position, order.res_pos)
        to_customer = self._planner.plan(order.res_pos, order.cus_pos)
        return to_restaurant + to_customer

    def render_start_summary(self, order: Order, rider: Rider, new_rider_added: bool) -> str:
        """Render the result of the ``start`` command.

        Args:
            order: The newly created order.
            rider: The rider the order was assigned to.
            new_rider_added: Whether a new rider was recruited for this order.

        Returns:
            Multi-line summary including the route map.
        """
        route = self.estimate_route(rider, order)
        ticks = math.ceil(len(route) / rider.speed) if route else 0
        queued_ahead = len(rider.orders) - 1
        rest_cell = grid_cell_of(order.raw_coords[0], order.raw_coords[1])
        cust_cell = grid_cell_of(order.raw_coords[2], order.raw_coords[3])
        lines = [
            f"Order #{order.id} created at tick {order.start_time}.",
            f"Restaurant: input ({order.raw_coords[0]},{order.raw_coords[1]}) -> "
            f"grid cell {rest_cell} center {order.res_pos}",
            f"Customer:   input ({order.raw_coords[2]},{order.raw_coords[3]}) -> "
            f"grid cell {cust_cell} center {order.cus_pos}",
            f"New rider added: {'yes' if new_rider_added else 'no'}",
            f"Assigned to rider #{rider.rider_id} at ({rider.x},{rider.y}), speed {rider.speed} units/tick",
            f"Route length: {len(route)} units, estimated time: {ticks} tick(s)"
            + (f" (plus {queued_ahead} queued order(s) ahead)" if queued_ahead > 0 else ""),
            "Route map:",
            self.render_map(riders=[rider], orders=[order], route=route),
        ]
        return "\n".join(lines)

    @staticmethod
    def render_help() -> str:
        """Return the command reference text."""
        return "\n".join([
            "Commands (shortcut in parentheses):",
            "  start [rx ry cx cy] (n)  Create an order; prompts if no coordinates are given.",
            "  status (s)               Show system funds, riders and active orders.",
            "  orders (o)               Show all orders with time, distance and rider.",
            "  riders (r)               Show every rider's status-change history.",
            "  map (m)                  Show the ASCII map of riders and orders.",
            "  tick [n] (t)             Advance the simulation by n ticks (default 1).",
            "  help (h, ?)              Show this help.",
            "  quit (q) / exit          Save state and exit.",
            "Coordinates are integers in 0-800. Each loop iteration also advances one tick.",
        ])
