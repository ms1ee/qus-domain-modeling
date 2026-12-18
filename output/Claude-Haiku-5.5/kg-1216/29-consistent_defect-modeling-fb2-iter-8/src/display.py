"""Display helpers: status, orders, rider logs and ASCII map rendering."""

from typing import Iterable, List

from rider import Rider, STATE_NAMES

MAP_SCALE = 50          # one map character per 50 units
MAP_CELLS = 800 // MAP_SCALE + 1   # 17 characters per side (0..800)


class DisplayManager:
    """Formats simulator state for the command line."""

    def __init__(self) -> None:
        self.map_rows: int = MAP_CELLS
        self.map_cols: int = MAP_CELLS

    @staticmethod
    def _grid_label(point) -> str:
        """Return a 'grid (x, y)' label for a point."""
        return f"({point[0]}, {point[1]})"

    def render_map(self, riders: Iterable[Rider], orders: Iterable) -> str:
        """Render the ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty space. Points on a grid line (x or y a multiple of 100)
        are streets. Coordinates are mapped at 50 units per character.

        Args:
            riders: Riders to mark on the map.
            orders: Orders whose pickup/drop-off points are marked.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = self.map_rows
        grid: List[List[str]] = []
        for row in range(size):
            line = []
            for col in range(size):
                x, y = col * MAP_SCALE, row * MAP_SCALE
                line.append("#" if (x % 100 == 0 or y % 100 == 0) else ".")
            grid.append(line)

        for order in orders:
            if order.status == "completed":
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            grid[ry // MAP_SCALE][rx // MAP_SCALE] = "S"
            grid[cy // MAP_SCALE][cx // MAP_SCALE] = "C"

        for rider in riders:
            grid[rider.y // MAP_SCALE][rider.x // MAP_SCALE] = "R"

        lines = ["".join(row) for row in grid]
        lines.append("Legend: R=Rider S=Restaurant C=Customer "
                     "#=Street .=Empty (1 char = 50 units)")
        return "\n".join(lines)

    def format_status(self, funds: int, riders: Iterable[Rider]) -> str:
        """Return a snapshot of funds and every rider's state."""
        riders = list(riders)
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            order_ids = [str(o.id) for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={rider.state}({rider.state_name()}) "
                f"active_orders={rider.active_order_count()} "
                f"orders=[{', '.join(order_ids)}]"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Iterable) -> str:
        """Return details for every order."""
        orders = list(orders)
        if not orders:
            return "No orders."
        lines = []
        for o in orders:
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            lines.append(
                f"Order #{o.id}: start={o.start_time} "
                f"restaurant={self._grid_label(o.res_pos)} "
                f"customer={self._grid_label(o.cus_pos)} "
                f"distance={o.distance:.1f} time_taken={o.time_taken} "
                f"rider={rider} status={o.status}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Iterable[Rider]) -> str:
        """Return every recorded status change for all riders."""
        lines = []
        for rider in riders:
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"t={entry['time']} rider=#{entry['rider_id']} "
                    f"event={entry['event']} order={order} "
                    f"pos=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines) if lines else "No rider events."
