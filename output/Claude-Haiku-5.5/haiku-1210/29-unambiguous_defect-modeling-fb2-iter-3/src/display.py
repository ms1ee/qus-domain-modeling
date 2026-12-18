"""Status displays, order tables, rider logs and ASCII map rendering."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from path_planner import CELL_SIZE, MAP_SIZE

MAP_STEP = 50
MAP_DIM = MAP_SIZE // MAP_STEP + 1


class DisplayManager:
    """Formats simulation state for the command line.

    Attributes:
        map_symbols: Symbol mapping used by the ASCII map.
    """

    def __init__(self) -> None:
        """Create the display manager with the default symbol mapping."""
        self.map_symbols = {
            "empty": " ",
            "street_horizontal": "-",
            "street_vertical": "|",
            "intersection": "+",
            "restaurant": "R",
            "customer": "C",
            "route": "*",
            "rider": "0-9 (rider id modulo 10)",
        }

    @staticmethod
    def _base_symbol(col: int, row: int) -> str:
        """Return the street/empty symbol for a map index."""
        x = col * MAP_STEP
        y = row * MAP_STEP
        on_x = x % CELL_SIZE == 0
        on_y = y % CELL_SIZE == 0
        if on_x and on_y:
            return "+"
        if on_x:
            return "|"
        if on_y:
            return "-"
        return " "

    def render_map(
        self,
        riders: Iterable[Any],
        route: Optional[Sequence[Tuple[int, int]]] = None,
        orders: Optional[Iterable[Any]] = None,
    ) -> str:
        """Render the 8x8 cell map as ASCII text.

        The map uses a 50-unit resolution so cell centres and street
        intersections are both visible. Riders are drawn as digits, open
        restaurants as ``R``, open customers as ``C`` and a route as ``*``.

        Args:
            riders: Riders to draw at their current positions.
            route: Optional list of points drawn as a connected route.
            orders: Optional orders whose open restaurant/customer points
                are marked.

        Returns:
            Multi-line string with the rendered map.
        """
        grid = [
            [self._base_symbol(c, r) for c in range(MAP_DIM)]
            for r in range(MAP_DIM)
        ]
        if route:
            for x, y in route:
                grid[y // MAP_STEP][x // MAP_STEP] = self.map_symbols["route"]
        for order in orders or []:
            if order.status == "completed":
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            grid[ry // MAP_STEP][rx // MAP_STEP] = self.map_symbols["restaurant"]
            grid[cy // MAP_STEP][cx // MAP_STEP] = self.map_symbols["customer"]
        for rider in riders:
            grid[rider.y // MAP_STEP][rider.x // MAP_STEP] = str(rider.rider_id % 10)

        lines = [
            "Legend: + intersection  | -  street  R restaurant  "
            "C customer  * route  0-9 rider",
        ]
        for row in reversed(range(MAP_DIM)):
            y = row * MAP_STEP
            label = f"{y:>4} " if y % CELL_SIZE == 0 else "     "
            lines.append(label + " ".join(grid[row]))
        lines.append("     x: 0 (left) .. 800 (right), 1 column = 50 units")
        return "\n".join(lines)

    def format_status(self, system: Any) -> str:
        """Return a snapshot of funds, riders and consistency checks.

        Args:
            system: The SystemManager instance.

        Returns:
            Multi-line status text.
        """
        riders = system.riders
        lines = [
            f"=== System Status (tick {system.current_tick}) ===",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)}/{system.max_riders} "
            f"(recruitment cost {system.recruitment_cost})",
        ]
        for rider in riders:
            order_text = ", ".join(
                f"#{o.id}({o.status})" for o in rider.orders
            ) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {rider.status_name}, speed {rider.speed}, "
                f"orders {len(rider.orders)} [{order_text}]"
            )
        issues = system.check_consistency()
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Any]) -> str:
        """Return a table of all orders.

        Args:
            orders: Order objects in creation order.

        Returns:
            Formatted table text.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>5} {'Taken':>6} {'Rider':>6} {'Status':>11}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            restaurant = f"({o.res_pos[0]},{o.res_pos[1]})"
            customer = f"({o.cus_pos[0]},{o.cus_pos[1]})"
            distance = str(o.distance) if o.status == "completed" else "-"
            taken = str(o.time_taken) if o.time_taken is not None else "-"
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {restaurant:>12} {customer:>12} "
                f"{distance:>5} {taken:>6} {rider:>6} {o.status:>11}"
            )
        return "\n".join(lines)

    def format_riders_log(self, riders: Sequence[Any]) -> str:
        """Return the recorded status-change history of every rider.

        Args:
            riders: Riders whose logs should be printed.

        Returns:
            Multi-line text grouped by rider.
        """
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_id = entry["order_id"]
                order_text = f"order #{order_id}" if order_id is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<20} | "
                    f"{order_text:<10} | at ({entry['x']}, {entry['y']})"
                )
        return "\n".join(lines)

    def format_assignment(
        self,
        result: dict,
        riders: Sequence[Any],
        orders: Sequence[Any],
    ) -> str:
        """Return the summary and route map for a newly accepted order.

        Args:
            result: The dict returned by ``OrderManager.submit``.
            riders: All riders, drawn on the map.
            orders: All orders, used to mark open locations.

        Returns:
            Multi-line text.
        """
        rider = result["rider"]
        rx, ry = result["restaurant"]
        cx, cy = result["customer"]
        recruited = (
            f"yes (rider #{rider.rider_id})" if result["new_rider"] else "no"
        )
        lines = [
            f"Order #{result['order'].id} accepted.",
            f"Restaurant grid position: ({rx}, {ry})",
            f"Customer grid position: ({cx}, {cy})",
            f"New rider recruited: {recruited}",
            f"Assigned to rider #{rider.rider_id} at ({rider.x}, {rider.y}), "
            f"speed {rider.speed} units/tick, queued orders ahead: "
            f"{result['queued_ahead']}",
            f"Route length: {result['distance']} units, "
            f"ETA: {result['eta']} tick(s)",
            "Route map:",
            self.render_map(riders, route=result["route"], orders=orders),
        ]
        return "\n".join(lines)
