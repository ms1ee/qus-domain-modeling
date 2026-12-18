"""Text rendering: system status, order/rider tables and the ASCII map."""

from typing import Iterable, List, Optional

from rider import STATE_NAMES

CANVAS_SIZE = 15
EMPTY_SYMBOL = "."
STREET_SYMBOL = "#"
ROUTE_SYMBOL = "*"
RIDER_SYMBOL = "R"
RESTAURANT_SYMBOL = "S"
CUSTOMER_SYMBOL = "C"
ACTIVE_STATUSES = {"assigned", "picking_up", "delivering"}


class DisplayManager:
    """Builds textual status reports and the command-line map.

    The 8x8 cell grid is drawn on a 15x15 character canvas: cell centres sit
    on even rows/columns (shown as '.'), while streets lie between them and
    are shown as '#'. Planned routes are drawn with '*', and labels for
    restaurants (S), customers (C) and riders (R) are placed on top.
    """

    @staticmethod
    def canvas_index(value: int) -> int:
        """Map a coordinate (0-800) onto a canvas index (0-14).

        Args:
            value: Map coordinate.

        Returns:
            Canvas index, clamped to the canvas.
        """
        index = (value - 25) // 50
        return max(0, min(CANVAS_SIZE - 1, index))

    @staticmethod
    def _build_canvas() -> List[List[str]]:
        """Create the empty map with cells and streets."""
        return [
            [
                EMPTY_SYMBOL if row % 2 == 0 and col % 2 == 0 else STREET_SYMBOL
                for col in range(CANVAS_SIZE)
            ]
            for row in range(CANVAS_SIZE)
        ]

    def _mark_point(self, canvas, point, symbol: str) -> None:
        """Place ``symbol`` at the canvas position of a map point."""
        col = self.canvas_index(point[0])
        row = self.canvas_index(point[1])
        canvas[row][col] = symbol

    def _mark_segment(self, canvas, start, end) -> None:
        """Draw an axis-aligned route segment with the route symbol."""
        c0, c1 = sorted((self.canvas_index(start[0]), self.canvas_index(end[0])))
        r0, r1 = sorted((self.canvas_index(start[1]), self.canvas_index(end[1])))
        for row in range(r0, r1 + 1):
            for col in range(c0, c1 + 1):
                canvas[row][col] = ROUTE_SYMBOL

    def render_map(self, riders: Iterable, orders: Iterable,
                   route: Optional[List[tuple]] = None) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to display.
            orders: Orders whose restaurant/customer should be shown.
            route: Optional list of waypoints drawn as a connected graph.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = self._build_canvas()
        if route:
            for start, end in zip(route, route[1:]):
                self._mark_segment(canvas, start, end)
        for order in orders:
            if order.status in ACTIVE_STATUSES:
                self._mark_point(canvas, order.restaurant, RESTAURANT_SYMBOL)
                self._mark_point(canvas, order.customer, CUSTOMER_SYMBOL)
        for rider in riders:
            self._mark_point(canvas, rider.position, RIDER_SYMBOL)
        lines = [" ".join(row) for row in canvas]
        lines.append(
            "Legend: R=Rider S=Restaurant C=Customer .=cell #=street *=route"
        )
        return "\n".join(lines)

    def status_text(self, funds: int, riders: list, tick: int) -> str:
        """Return a snapshot of funds and all riders.

        Args:
            funds: Current system funds.
            riders: Riders to describe.
            tick: Current simulated tick.

        Returns:
            Multi-line status report.
        """
        lines = [
            f"Tick: {tick} | Funds: {funds} | Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            order_ids = [order.id for order in rider.orders] or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES[rider.state]} "
                f"at ({rider.x}, {rider.y}) speed={rider.speed} "
                f"orders={order_ids} special_case={'yes' if rider.special_case else 'no'}"
            )
        return "\n".join(lines)

    def orders_text(self, orders: list) -> str:
        """Return a table with the details of every order.

        Args:
            orders: Orders to describe.

        Returns:
            Multi-line table.
        """
        if not orders:
            return "No orders yet."
        lines = [
            "ID | Start | Restaurant | Customer | Distance | Time | Rider | Status"
        ]
        for order in orders:
            duration = order.duration
            time_text = f"{duration} ticks" if duration is not None else "in progress"
            start_text = order.start_time if order.start_time is not None else "-"
            rider_text = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id} | {start_text} | {order.restaurant} | "
                f"{order.customer} | {order.distance} | {time_text} | "
                f"{rider_text} | {order.status}"
            )
        return "\n".join(lines)

    def riders_text(self, riders: list) -> str:
        """Return the status-change history of every rider.

        Args:
            riders: Riders whose logs should be printed.

        Returns:
            Multi-line history report.
        """
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order_text = (
                    f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                )
                lines.append(
                    f"  t={entry['time']:<4} {entry['event']:<22} {order_text:<12} "
                    f"pos=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)
