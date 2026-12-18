"""Display helpers: ASCII map, status, order and rider log rendering."""

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from grid import GridMap, Point


class DisplayManager:
    """Renders the simulation state as text for the command line."""

    SYMBOLS: Dict[str, str] = {
        "rider": "R",
        "restaurant": "S",
        "customer": "C",
        "empty": ".",
        "street": "#",
    }
    _PRIORITY = {"empty": 0, "street": 1, "customer": 2,
                 "restaurant": 3, "rider": 4}

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create a display manager.

        Args:
            grid_map: Map used for cell lookups; defaults to 8x8 map.
        """
        self.grid_map = grid_map or GridMap()
        self.map_symbols: Dict[str, str] = dict(self.SYMBOLS)

    def render_map(
        self,
        riders: Iterable = (),
        orders: Iterable = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the 8x8 ASCII map.

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street
        (cells traversed by a route), ``.`` empty.

        Args:
            riders: Riders to mark on the map.
            orders: Orders whose restaurant and customer points are marked.
                Completed orders are skipped.
            route: Optional route points drawn as streets.

        Returns:
            Multi-line string containing the map.
        """
        cols, rows = self.grid_map.width, self.grid_map.height
        cells = [[self.map_symbols["empty"]] * cols for _ in range(rows)]
        kinds = [["empty"] * cols for _ in range(rows)]

        def place(x: int, y: int, kind: str) -> None:
            col, row = self.grid_map.cell_index(x, y)
            if self._PRIORITY[kind] >= self._PRIORITY[kinds[row][col]]:
                kinds[row][col] = kind
                cells[row][col] = self.map_symbols[kind]

        for point in route or []:
            place(point[0], point[1], "street")
        for order in orders:
            if getattr(order, "status", "") == "completed":
                continue
            place(order.restaurant_x, order.restaurant_y, "restaurant")
            place(order.customer_x, order.customer_y, "customer")
        for rider in riders:
            place(rider.x, rider.y, "rider")

        cs = self.grid_map.cell_size
        lines = ["Map (rows: y centre, columns: x cell index)"]
        lines.append("       " + " ".join(str(c) for c in range(cols)))
        for row in reversed(range(rows)):
            label = row * cs + cs // 2
            body = " ".join(cells[row])
            lines.append(f"{label:>5}  {body}")
        lines.append("Legend: R=Rider S=Restaurant C=Customer "
                     "#=Street .=Empty")
        return "\n".join(lines)

    def render_status(
        self,
        funds: int,
        tick: int,
        riders: Sequence,
        pending_count: int,
    ) -> str:
        """Render a snapshot of funds, riders and their orders."""
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            lines.append(
                f"  Rider #{rider.rider_id} at ({rider.x}, {rider.y}) | "
                f"state: {rider.state_name} | speed: {rider.speed} | "
                f"orders: {len(rider.orders)}"
            )
            for order in rider.orders:
                lines.append(
                    f"      - order #{order.id} [{order.status}] pickup "
                    f"{order.restaurant_pos} -> deliver {order.customer_pos}"
                )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render a table with details for all orders."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Distance':>9} {'Taken':>6} "
                  f"{'Rider':>6} {'Status':>10}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{str(o.restaurant_pos):>12} {str(o.customer_pos):>12} "
                f"{o.distance:>9.1f} {taken:>6} {rider:>6} {o.status:>10}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence) -> str:
        """Render every recorded status change of all riders."""
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order_text = ("-" if entry["order_id"] is None
                              else f"#{entry['order_id']}")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | "
                    f"order {order_text:>4} | pos ({entry['x']}, "
                    f"{entry['y']}) | state {entry['state']}"
                )
        return "\n".join(lines)
