"""Status text, order tables, rider logs and ASCII map rendering."""

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from order_model import MAP_SIZE, STATUS_COMPLETED, Order
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]

SCALE = 50  # map units represented by one ASCII character


class DisplayManager:
    """Builds human-readable text for every command output."""

    LEGEND = "Legend: R=rider S=restaurant C=customer *=route #=street .=block"

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def format_funds(self, funds: int) -> str:
        """Return a one-line fund balance report."""
        return f"System funds: {funds}"

    def format_status(self, funds: int, riders: Sequence[Rider], pending_count: int) -> str:
        """Return a snapshot of funds, riders and their orders."""
        idle = sum(1 for r in riders if r.state == 0)
        lines = [
            "=== System Status ===",
            self.format_funds(funds),
            f"Riders: {len(riders)} (idle: {idle})",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            active = rider.active_orders()
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: location=({rider.x}, {rider.y}) "
                f"state={STATE_NAMES.get(rider.state, 'unknown')} "
                f"active_orders={len(active)} orders={order_ids}"
            )
        if not riders:
            lines.append("  No riders recruited yet.")
        return "\n".join(lines)

    def format_orders(self, orders: Iterable[Order]) -> str:
        """Return a table of all orders with timing and assignment data."""
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>5} {'Taken':>6} {'Eff':>6} {'Rider':>6} {'Status':>12}"
        )
        lines = ["=== Orders ===", header]
        count = 0
        for order in orders:
            count += 1
            taken = order.time_taken()
            eff = order.efficiency()
            lines.append(
                f"{order.id:>4} {order.created_tick:>6} "
                f"{str(order.restaurant_pos):>12} {str(order.customer_pos):>12} "
                f"{order.distance:>5} "
                f"{(str(taken) if taken is not None else '-'):>6} "
                f"{(f'{eff:.2f}' if eff is not None else '-'):>6} "
                f"{(str(order.rider_id) if order.rider_id is not None else '-'):>6} "
                f"{order.status:>12}"
            )
        if count == 0:
            lines.append("  No orders yet.")
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Return every recorded status change for every rider."""
        lines = ["=== Rider Status Log ==="]
        if not riders:
            lines.append("  No riders recruited yet.")
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order_text = (
                    f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                )
                lines.append(
                    f"  tick {entry['tick']:>4} | ({entry['x']}, {entry['y']}) | "
                    f"{entry['event']:<20} | {order_text} | state={entry['state_name']}"
                )
        return "\n".join(lines)

    def format_submission(
        self,
        result: Dict[str, Any],
        riders: Sequence[Rider],
        active_orders: Sequence[Order],
    ) -> str:
        """Return the report shown after the ``start`` command."""
        order: Order = result["order"]
        rider: Optional[Rider] = result["rider"]
        lines = [
            f"Order #{order.id} submitted.",
            f"Restaurant grid point: {order.restaurant_pos}",
            f"Customer grid point:   {order.customer_pos}",
            f"New rider added: {'yes' if result['new_rider'] else 'no'}",
        ]
        if rider is None:
            lines.append("No rider available; the order is pending.")
        else:
            lines.append(
                f"Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick)"
            )
            lines.append(
                f"Estimated time: {result['eta_ticks']} tick(s), "
                f"route length {result['route_length']} units"
            )
            lines.append("Route map:")
            lines.append(self.render_map(riders, active_orders, result["route"]))
        return "\n".join(lines)

    def format_help(self) -> str:
        """Return the command reference."""
        return "\n".join(
            [
                "Commands:",
                "  start [rx ry cx cy]  Submit an order (restaurant then customer, 0-1000)",
                "  status   (s)         Show funds and rider snapshot",
                "  orders   (o)         Show all orders",
                "  riders   (r)         Show every rider status change",
                "  map      (m)         Show the ASCII map",
                "  tick [n] (t)         Advance simulation by n ticks (default 1)",
                "  history  (h)         Show command history",
                "  help                 Show this help",
                "  quit / exit (q, e)   Exit the program",
                "Shortcuts: !! repeats the last command, !N repeats history entry N.",
            ]
        )

    # ------------------------------------------------------------------
    # Map rendering
    # ------------------------------------------------------------------
    def render_map(
        self,
        riders: Sequence[Rider],
        orders: Optional[Sequence[Order]] = None,
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the 8x8 grid as a 17x17 ASCII map.

        Each character represents 50 map units, so the 9x9 grid intersections
        (multiples of 100) fall on even character positions. Grid lines are
        streets ('#') and cell interiors are empty ('.').

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurants ('S') and customers ('C') to mark.
            route: Optional polyline to draw with '*'.

        Returns:
            The multi-line map string.
        """
        size = MAP_SIZE // SCALE + 1
        canvas = [
            ["#" if (row % 2 == 0 or col % 2 == 0) else "." for col in range(size)]
            for row in range(size)
        ]

        def put(point: Point, symbol: str) -> None:
            col = min(max(point[0] // SCALE, 0), size - 1)
            row = min(max(point[1] // SCALE, 0), size - 1)
            canvas[row][col] = symbol

        if route:
            for start, end in zip(route, route[1:]):
                span = max(abs(end[0] - start[0]), abs(end[1] - start[1])) // SCALE
                steps = max(span, 1)
                for i in range(steps + 1):
                    put(
                        (
                            start[0] + (end[0] - start[0]) * i // steps,
                            start[1] + (end[1] - start[1]) * i // steps,
                        ),
                        "*",
                    )
            put(route[0], "*")
            put(route[-1], "*")

        for order in orders or []:
            if order.status == STATUS_COMPLETED:
                continue
            put(order.restaurant_pos, "S")
            put(order.customer_pos, "C")

        for rider in riders:
            put((rider.x, rider.y), "R")

        rows = [" ".join(row) for row in canvas]
        return "\n".join(rows + [self.LEGEND])
