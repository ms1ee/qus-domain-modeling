"""Display helpers: ASCII map, status, order, rider-log and route output."""

from __future__ import annotations

from typing import Any, Iterable, Sequence

from constants import (
    GRID_CELLS,
    HALF_CELL,
    MAP_SIZE,
    ORDER_COMPLETED,
    STATE_NAMES,
)


class DisplayManager:
    """Formats simulator state as human-readable text.

    The ASCII map uses one character per 50 units on each axis, so the 8x8
    cell grid appears as a 17x17 canvas where even indices are streets ('#'),
    odd-odd indices are cell interiors ('.'), and markers are drawn on top:

    * ``R`` rider, ``S`` restaurant, ``C`` customer.
    * ``*`` planned route segment.
    """

    MAP_LABEL_STEP: int = HALF_CELL * 2  # 100 units between street labels

    def render_map(
        self,
        riders: Iterable[Any],
        orders: Iterable[Any] = (),
        route: Sequence[tuple[int, int]] | None = None,
    ) -> str:
        """Render riders, active orders and an optional route as ASCII art.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') markers
                should be drawn; completed orders are skipped.
            route: Optional list of points drawn as '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = GRID_CELLS * 2 + 1

        def idx(value: float) -> int:
            return min(max(round(value / HALF_CELL), 0), size - 1)

        canvas = [
            ["#" if (row % 2 == 0 or col % 2 == 0) else "." for col in range(size)]
            for row in range(size)
        ]
        if route:
            for x, y in route:
                canvas[idx(y)][idx(x)] = "*"
        for order in orders:
            if order.status == ORDER_COMPLETED:
                continue
            rx, ry = order.restaurant_pos
            cx, cy = order.customer_pos
            canvas[idx(ry)][idx(rx)] = "S"
            canvas[idx(cy)][idx(cx)] = "C"
        for rider in riders:
            canvas[idx(rider.y)][idx(rider.x)] = "R"

        lines = [f"Map ({MAP_SIZE}x{MAP_SIZE} units, 1 char = {HALF_CELL} units)"]
        for row_index, row in enumerate(canvas):
            label = (
                f"{row_index * HALF_CELL:>4} "
                if row_index % 2 == 0
                else "     "
            )
            lines.append(label + " ".join(row))
        lines.append("Legend: R=rider S=restaurant C=customer #=street .=cell *=route")
        return "\n".join(lines)

    def render_status(self, funds: int, riders: Sequence[Any], now: int) -> str:
        """Render system funds and each rider's location, state and orders.

        Args:
            funds: Current system funds.
            riders: All riders.
            now: Current simulated tick.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"System time: t={now}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  No riders yet.")
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: location=({rider.x}, {rider.y}) "
                f"state={rider.state_name} orders={len(rider.orders)} "
                f"order_ids={order_ids or '-'} special_case={rider.special_case}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.restaurant_pos[0]},{order.restaurant_pos[1]})"
            customer = f"({order.customer_pos[0]},{order.customer_pos[1]})"
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>9.2f} {time_taken:>6} "
                f"{rider:>6} {order.status:<11}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Any]) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders yet."
        lines: list[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed} units/tick):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry.get("state"), "?")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order={order_text:<5} location=({entry['x']}, {entry['y']}) "
                    f"state={state}"
                )
        return "\n".join(lines)

    def render_events(self, entries: Sequence[dict[str, Any]]) -> str:
        """Render a list of tick events.

        Args:
            entries: Log entries produced by a simulation tick.

        Returns:
            Multi-line event text, or a message when there are none.
        """
        if not entries:
            return "  No rider events."
        lines = []
        for entry in entries:
            order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
            lines.append(
                f"  t={entry['time']} rider #{entry['rider_id']}: "
                f"{entry['event']} (order {order_text})"
            )
        return "\n".join(lines)

    def render_route(self, rider: Any, points: Sequence[tuple[int, int]], ticks: int) -> str:
        """Render the planned route of a rider with speed and time estimates.

        Args:
            rider: The assigned rider.
            points: Route points from :meth:`PathPlanner.plan_route`.
            ticks: Estimated number of ticks to finish the route.

        Returns:
            Header line followed by the route map.
        """
        distance = max(len(points) - 1, 0)
        header = (
            f"Route for rider #{rider.rider_id}: speed={rider.speed} units/tick, "
            f"path length={distance} units, estimated time={ticks} tick(s)"
        )
        return header + "\n" + self.render_map([rider], rider.orders, points)

    def render_help(self) -> str:
        """Return the command reference text."""
        return "\n".join(
            [
                "Commands (shortcut in brackets):",
                "  start [rx ry cx cy]  [s]  Submit an order (restaurant then customer, 0-800)",
                "  status               [st] Show funds, riders, states and orders",
                "  orders               [o]  Show all orders",
                "  riders               [r]  Show every rider status-change record",
                "  map                  [m]  Show the ASCII map",
                "  tick [n]             [t]  Advance the simulation by n ticks (default 1)",
                "  check                [c]  Verify system state consistency",
                "  save [path]               Save state to a JSON file",
                "  history                   Show command history",
                "  !! / !n                   Repeat last command / history entry n",
                "  help                 [h]  Show this help",
                "  quit / exit          [q]  Exit the program",
            ]
        )
