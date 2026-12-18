"""Text rendering: ASCII map, status, order and rider log views."""

from __future__ import annotations

from typing import Any

from rider import STATE_NAMES

MAP_SIZE_CELLS = 16
SAMPLE_STEP = 50


def _cell(value: float) -> int:
    """Convert a map coordinate to a clamped character-cell index.

    Args:
        value: Coordinate in map units (0-800).

    Returns:
        Index in the range 0-15.
    """
    return min(max(int(round(value / SAMPLE_STEP)), 0), MAP_SIZE_CELLS - 1)


def _segment_samples(a: tuple[int, int], b: tuple[int, int]) -> list[tuple[int, int]]:
    """Sample points along an axis-aligned segment every ``SAMPLE_STEP`` units.

    Args:
        a: Segment start ``(x, y)``.
        b: Segment end ``(x, y)``.

    Returns:
        Sampled points including both ends.
    """
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    steps = max(abs(dx), abs(dy)) // SAMPLE_STEP
    if steps == 0:
        return [a, b]
    points = []
    for k in range(steps + 1):
        points.append((round(a[0] + dx * k / steps), round(a[1] + dy * k / steps)))
    return points


class DisplayManager:
    """Formats the simulator's status information for the command line."""

    # ------------------------------------------------------------------- map
    def render_map(
        self,
        riders: Any = (),
        orders: Any = (),
        route: list[tuple[int, int]] | None = None,
    ) -> str:
        """Render the 16x16 ASCII map (one character per 50 map units).

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street,
        ``.`` empty, ``*`` route line.

        Args:
            riders: Riders to display.
            orders: Orders whose restaurant/customer points should be shown.
            route: Optional list of waypoints; the first element is the start.

        Returns:
            The multi-line map string.
        """
        canvas = [
            [
                "#" if (col * SAMPLE_STEP) % 100 == 0 or (row * SAMPLE_STEP) % 100 == 0 else "."
                for col in range(MAP_SIZE_CELLS)
            ]
            for row in range(MAP_SIZE_CELLS)
        ]

        def mark(point: tuple[int, int], symbol: str) -> None:
            canvas[_cell(point[1])][_cell(point[0])] = symbol

        if route and len(route) > 1:
            for a, b in zip(route, route[1:]):
                for point in _segment_samples(a, b):
                    mark(point, "*")
        for order in orders:
            mark(order.res_pos, "S")
            mark(order.cus_pos, "C")
        for rider in riders:
            mark((rider.x, rider.y), "R")

        lines = []
        for row_index, row in enumerate(canvas):
            label = row_index * SAMPLE_STEP
            lines.append(f"{label:>4} |" + "".join(row))
        lines.append("     +" + "-" * MAP_SIZE_CELLS)
        lines.append("      x: 0 -> 750 (1 char = 50 units)   y: 0 (top) -> 750 (bottom)")
        lines.append("Legend: R=Rider S=Restaurant C=Customer #=Street .=Empty *=Route")
        return "\n".join(lines)

    # ---------------------------------------------------------------- status
    def format_status(self, funds: int, riders: Any, tick: int) -> str:
        """Format the system snapshot.

        Args:
            funds: Current fund balance.
            riders: List of riders.
            tick: Current simulated tick.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            order_text = ", ".join(f"#{o.id}({o.status})" for o in rider.orders) or "-"
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES.get(rider.state, rider.state)} "
                f"active_orders={len(rider.active_orders())} "
                f"orders=[{order_text}]"
            )
        return "\n".join(lines)

    # ---------------------------------------------------------------- orders
    def format_orders(self, orders: Any) -> str:
        """Format a table of all orders.

        Args:
            orders: Iterable of ``Order`` objects.

        Returns:
            Multi-line table text.
        """
        orders = list(orders)
        if not orders:
            return "Orders:\n  (no orders)"
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>5} {'Taken':>6} {'Rider':>6} {'Status':<12}"
        )
        lines = ["Orders:", header, "-" * len(header)]
        for order in orders:
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            taken = str(order.time_taken) if order.time_taken is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>5} {taken:>6} {rider:>6} {order.status:<12}"
            )
        return "\n".join(lines)

    def format_order_summary(
        self,
        order: Any,
        rider: Any,
        new_rider_added: bool,
        eta_ticks: int,
    ) -> str:
        """Format the confirmation shown after a successful ``start`` command.

        Args:
            order: The created order.
            rider: The assigned rider.
            new_rider_added: Whether a rider was recruited for this order.
            eta_ticks: Estimated ticks until delivery.

        Returns:
            Multi-line summary text.
        """
        return "\n".join(
            [
                f"Order #{order.id} accepted at tick {order.start_tick}.",
                f"  Restaurant grid point: {order.res_pos}",
                f"  Customer grid point:   {order.cus_pos}",
                f"  Street distance:       {order.distance} units",
                f"  New rider added:       {'yes' if new_rider_added else 'no'}",
                f"  Assigned rider:        #{rider.rider_id} at ({rider.x}, {rider.y})",
                f"  Rider speed:           {rider.speed} units/tick",
                f"  Estimated time:        {eta_ticks} tick(s)",
            ]
        )

    # ----------------------------------------------------------------- riders
    def format_rider_logs(self, riders: Any) -> str:
        """Format the status-change history of every rider.

        Args:
            riders: List of riders.

        Returns:
            Multi-line log text.
        """
        lines = ["Rider event log:"]
        any_entries = False
        for rider in riders:
            for entry in rider.log:
                any_entries = True
                order_id = entry["order_id"] if entry["order_id"] is not None else "-"
                state = STATE_NAMES.get(entry["state"], entry["state"])
                lines.append(
                    f"  tick {entry['tick']:>4} | Rider #{entry['rider_id']} "
                    f"@({entry['x']}, {entry['y']}) | {entry['event']:<22} "
                    f"| order={order_id} | state={state}"
                )
        if not any_entries:
            lines.append("  (no events)")
        return "\n".join(lines)
