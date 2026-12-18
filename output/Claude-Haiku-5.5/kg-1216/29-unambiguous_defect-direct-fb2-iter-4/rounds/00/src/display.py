"""Status reports and ASCII map rendering for the command line."""

from typing import Iterable, List, Sequence, Tuple

from order_model import STATUS_COMPLETED
from path_planner import CELL_SIZE, GRID_SIZE

HALF = CELL_SIZE // 2
CANVAS = GRID_SIZE * 2 + 1  # 17 characters per side

SYM_INTERSECTION = "+"
SYM_H_STREET = "-"
SYM_V_STREET = "|"
SYM_EMPTY = " "
SYM_RESTAURANT = "R"
SYM_CUSTOMER = "C"
SYM_ROUTE = "*"

MAP_LEGEND = (
    "Legend: + intersection  - | street  R restaurant  C customer  "
    "* planned route  0-9 rider (id mod 10)"
)


class DisplayManager:
    """Render system status, order tables and the ASCII map."""

    @staticmethod
    def _cell(x: float, y: float) -> Tuple[int, int]:
        """Map a coordinate to (row, column) on the character canvas.

        Args:
            x: X coordinate (0-800).
            y: Y coordinate (0-800).

        Returns:
            tuple[int, int]: Canvas row and column.
        """
        row = min(CANVAS - 1, max(0, int(round(y / HALF))))
        col = min(CANVAS - 1, max(0, int(round(x / HALF))))
        return row, col

    @staticmethod
    def _base_canvas() -> List[List[str]]:
        """Create the empty street grid.

        Returns:
            list[list[str]]: Canvas of symbols.
        """
        canvas: List[List[str]] = []
        for row in range(CANVAS):
            line: List[str] = []
            for col in range(CANVAS):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(SYM_INTERSECTION)
                elif row % 2 == 0:
                    line.append(SYM_H_STREET)
                elif col % 2 == 0:
                    line.append(SYM_V_STREET)
                else:
                    line.append(SYM_EMPTY)
            canvas.append(line)
        return canvas

    @staticmethod
    def _x_axis_header() -> str:
        """Build the x-axis label line (every 100 units).

        Returns:
            str: Header aligned with the map columns.
        """
        labels = [" "] * 40
        for k in range(GRID_SIZE + 1):
            text = str(k * CELL_SIZE)
            index = 4 * k
            for offset, char in enumerate(text):
                labels[index + offset] = char
        return " " * 5 + "".join(labels).rstrip()

    def render_map(
        self,
        riders: Iterable = (),
        orders: Iterable = (),
        route_points: Sequence[Tuple[int, int]] = (),
    ) -> str:
        """Render the 8x8 grid with riders, orders and an optional route.

        Args:
            riders: Riders to draw (digit = rider ID mod 10).
            orders: Active orders to draw as R (restaurant) and C (customer).
            route_points: Points of a planned route to draw as ``*``.

        Returns:
            str: Multi-line ASCII map.
        """
        canvas = self._base_canvas()
        for x, y in route_points:
            row, col = self._cell(x, y)
            canvas[row][col] = SYM_ROUTE
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            row, col = self._cell(*order.res_pos)
            canvas[row][col] = SYM_RESTAURANT
            row, col = self._cell(*order.cus_pos)
            canvas[row][col] = SYM_CUSTOMER
        for rider in riders:
            row, col = self._cell(rider.x, rider.y)
            canvas[row][col] = str(rider.rider_id % 10)
        lines = [self._x_axis_header()]
        for index, line in enumerate(canvas):
            label = f"{index * HALF:>4} " if index % 2 == 0 else " " * 5
            lines.append(label + " ".join(line))
        lines.append(MAP_LEGEND)
        return "\n".join(lines)

    @staticmethod
    def render_status(funds: int, tick: int, riders: Sequence, max_riders: int) -> str:
        """Render the system snapshot.

        Args:
            funds: Current fund balance.
            tick: Current simulated time.
            riders: Rider roster.
            max_riders: Configured rider capacity.

        Returns:
            str: Formatted status report.
        """
        lines = [
            f"=== System status @ tick {tick} ===",
            f"System funds: {funds}",
            f"Riders: {len(riders)} / {max_riders}",
        ]
        if not riders:
            lines.append("No riders on duty.")
            return "\n".join(lines)
        lines.append(
            f"{'ID':<5}{'Position':<14}{'Status':<14}{'Orders':<8}"
            f"{'Order IDs':<18}{'Speed':<6}"
        )
        for rider in riders:
            ids = ",".join(str(order.id) for order in rider.orders) or "-"
            lines.append(
                f"{rider.rider_id:<5}{str(rider.position):<14}{rider.state_name:<14}"
                f"{len(rider.orders):<8}{ids:<18}{rider.speed:<6}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders: Sequence) -> str:
        """Render a table of orders with timing and efficiency data.

        Args:
            orders: Orders to display.

        Returns:
            str: Formatted order table.
        """
        if not orders:
            return "No orders recorded."
        lines = [
            f"{'ID':<5}{'Start':<7}{'Restaurant':<13}{'Customer':<13}"
            f"{'Dist':<6}{'Taken':<7}{'Rider':<7}{'Status':<12}{'Eff':<8}"
        ]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            eff = f"{order.efficiency:.2f}" if order.time_taken else "-"
            lines.append(
                f"{order.id:<5}{order.start_time:<7}{str(order.res_pos):<13}"
                f"{str(order.cus_pos):<13}{order.distance:<6}{taken:<7}"
                f"{rider:<7}{order.status:<12}{eff:<8}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_logs(riders: Sequence) -> str:
        """Render every recorded status change for each rider.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            str: Formatted event log.
        """
        if not riders:
            return "No riders on duty."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"--- Rider {rider.rider_id} (speed {rider.speed}) ---")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | order {order:<5}"
                    f" | pos ({entry['x']}, {entry['y']}) | state {entry['state']}"
                )
        return "\n".join(lines)
