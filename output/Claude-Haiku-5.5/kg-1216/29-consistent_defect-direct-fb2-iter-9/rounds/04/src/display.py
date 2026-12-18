"""Display helpers: status tables, order/rider reports and ASCII map.

ASCII map legend:
    R  rider             S  restaurant        C  customer
    #  street            .  empty space       *  planned route
The 16 x 16 character map covers the 800 x 800 coordinate system, with one
character representing 50 units (streets fall on even character indices).
"""

from typing import Iterable, List, Optional, Sequence, Tuple

import constants as c

Cell = Tuple[int, int]


class DisplayManager:
    """Formats the simulator state for the command line."""

    ROAD = "#"
    EMPTY = "."
    ROUTE = "*"
    RIDER = "R"
    RESTAURANT = "S"
    CUSTOMER = "C"

    # Map helpers ----------------------------------------------------------
    @staticmethod
    def to_cell(point: Sequence[int]) -> Cell:
        """Map a coordinate to (column, row) on the 16 x 16 character map."""
        limit = c.DISPLAY_SIZE - 1
        col = min(int(point[0] / c.DISPLAY_UNIT + 0.5), limit)
        row = min(int(point[1] / c.DISPLAY_UNIT + 0.5), limit)
        return col, row

    @classmethod
    def _segment_cells(cls, a: Sequence[int], b: Sequence[int]) -> List[Cell]:
        """Return the map cells along the straight line from a to b."""
        ca = cls.to_cell(a)
        cb = cls.to_cell(b)
        steps = max(abs(cb[0] - ca[0]), abs(cb[1] - ca[1]))
        if steps == 0:
            return [ca]
        cells = []
        for i in range(steps + 1):
            col = ca[0] + round((cb[0] - ca[0]) * i / steps)
            row = ca[1] + round((cb[1] - ca[1]) * i / steps)
            cells.append((col, row))
        return cells

    @staticmethod
    def _put(grid: List[List[str]], cell: Cell, symbol: str) -> None:
        """Place ``symbol`` on the grid if the cell is inside it."""
        col, row = cell
        if 0 <= row < len(grid) and 0 <= col < len(grid[0]):
            grid[row][col] = symbol

    @classmethod
    def render_map(
        cls,
        riders: Iterable = (),
        orders: Iterable = (),
        route: Optional[Sequence[Sequence[int]]] = None,
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
            route: Optional polyline of waypoints drawn with '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        n = c.DISPLAY_SIZE
        grid = [[cls.EMPTY] * n for _ in range(n)]
        for row in range(n):
            for col in range(n):
                if col % 2 == 0 or row % 2 == 0:
                    grid[row][col] = cls.ROAD

        if route:
            for a, b in zip(route, route[1:]):
                for cell in cls._segment_cells(a, b):
                    col, row = cell
                    if 0 <= row < n and 0 <= col < n and grid[row][col] in (cls.EMPTY, cls.ROAD):
                        grid[row][col] = cls.ROUTE

        for order in orders:
            cls._put(grid, cls.to_cell(order.res_pos), cls.RESTAURANT)
            cls._put(grid, cls.to_cell(order.cus_pos), cls.CUSTOMER)
        for rider in riders:
            cls._put(grid, cls.to_cell((rider.x, rider.y)), cls.RIDER)

        lines = []
        for row in range(n):
            label = f"{row * c.DISPLAY_UNIT:>4} |"
            lines.append(label + " ".join(grid[row]))
        lines.append("     " + "-" * (2 * n - 1))
        lines.append(f"     x: 0..{c.MAP_SIZE}  (1 char = {c.DISPLAY_UNIT} units)")
        lines.append(
            "Legend: R=rider S=restaurant C=customer #=street "
            ".=empty *=route"
        )
        return "\n".join(lines)

    # Text reports ---------------------------------------------------------
    @staticmethod
    def render_status(funds: int, riders: Sequence) -> str:
        """Render the system snapshot: funds and every rider's state."""
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            active = [o.id for o in rider.active_orders()]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={rider.state_name} active_orders={active} "
                f"total_orders={len(rider.orders)}"
            )
        if not riders:
            lines.append("  (no riders on duty)")
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders: Sequence) -> str:
        """Render a table with every order's details."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Status':<11} {'Start':>6} {'Restaurant':<12} "
            f"{'Customer':<12} {'Distance':>8} {'Time':>6} {'Rider':>6}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            time_taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} {o.status:<11} {o.start_tick:>6} "
                f"{str(o.res_pos):<12} {str(o.cus_pos):<12} "
                f"{o.distance:>8} {time_taken:>6} {rider:>6}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_log(riders: Sequence) -> str:
        """Render every status-change event for all riders."""
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({len(rider.log)} events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  [tick {entry['tick']:>5}] {entry['event']:<22} "
                    f"order={order:<5} pos=({entry['x']}, {entry['y']}) "
                    f"state={c.STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines) if lines else "No riders on duty."

    @staticmethod
    def render_order_details(order, rider, eta_ticks: int, length: int) -> str:
        """Render the key facts of a newly created order."""
        return "\n".join([
            f"Order #{order.id}",
            f"  Restaurant (grid point): {order.res_pos}",
            f"  Customer   (grid point): {order.cus_pos}",
            f"  Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick)",
            f"  Estimated route length: {length} units, about {eta_ticks} ticks",
        ])
