"""Status display and ASCII map rendering.

The map is drawn as a 17x17 character canvas: intersections (locations) sit
on even rows and columns, streets connect them, and every 50 units of map
space corresponds to one character.

Symbol mapping is stored in ``DisplayManager.symbol_map``:
    empty      '+'  location without an active order
    street_h   '-'  horizontal street segment
    street_v   '|'  vertical street segment
    blank      ' '  block interior
    restaurant 'R'  restaurant of an active order
    customer   'C'  customer of an active order
    route      '*'  planned route
    rider      '0'-'9'  rider id modulo 10
"""

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from order_model import COMPLETED, UNASSIGNED, Order
from path_planner import CELL_SIZE, GRID_SIZE
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]

_UNITS_PER_CHAR = CELL_SIZE // 2
_POINTS = GRID_SIZE // CELL_SIZE + 1
_CANVAS = 2 * (_POINTS - 1) + 1


class DisplayManager:
    """Renders the map, rider status, order tables and rider logs.

    Attributes:
        symbol_map: Mapping from element names to display characters.
    """

    def __init__(self) -> None:
        """Create a display manager with the default symbol mapping."""
        self.symbol_map: Dict[str, str] = {
            "empty": "+",
            "street_h": "-",
            "street_v": "|",
            "blank": " ",
            "restaurant": "R",
            "customer": "C",
            "route": "*",
        }

    @staticmethod
    def _cell(point: Point) -> Tuple[int, int]:
        """Convert a map point to canvas ``(row, col)`` indices."""
        col = min(max((point[0] + _UNITS_PER_CHAR // 2) // _UNITS_PER_CHAR, 0),
                  _CANVAS - 1)
        row = min(max((point[1] + _UNITS_PER_CHAR // 2) // _UNITS_PER_CHAR, 0),
                  _CANVAS - 1)
        return row, col

    def rider_symbol(self, rider_id: int) -> str:
        """Return the map character used for a rider."""
        return str(int(rider_id) % 10)

    def render_map(self, riders: Iterable[Rider],
                   orders: Optional[Iterable[Order]] = None,
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the 8x8 grid map with riders, orders and an optional route.

        Args:
            riders: Riders to draw at their current positions.
            orders: Orders whose restaurant and customer points are marked.
            route: Optional sequence of points drawn as a connected path.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas: List[List[str]] = []
        for row in range(_CANVAS):
            line = []
            for col in range(_CANVAS):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(self.symbol_map["empty"])
                elif row % 2 == 0:
                    line.append(self.symbol_map["street_h"])
                elif col % 2 == 0:
                    line.append(self.symbol_map["street_v"])
                else:
                    line.append(self.symbol_map["blank"])
            canvas.append(line)

        for order in orders or []:
            if order.status in (COMPLETED, UNASSIGNED):
                continue
            r, c = self._cell(order.res_pos)
            canvas[r][c] = self.symbol_map["restaurant"]
            r, c = self._cell(order.cus_pos)
            canvas[r][c] = self.symbol_map["customer"]

        for point in route or []:
            r, c = self._cell(point)
            if canvas[r][c] not in (self.symbol_map["restaurant"],
                                    self.symbol_map["customer"]):
                canvas[r][c] = self.symbol_map["route"]

        for rider in riders:
            r, c = self._cell(rider.position)
            canvas[r][c] = self.rider_symbol(rider.rider_id)

        lines = ["".join(row) for row in canvas]
        legend = ("Legend: + location  - | street  R restaurant  "
                  "C customer  * route  0-9 rider id (mod 10)")
        return "\n".join(lines) + "\n" + legend

    def render_status(self, funds: int, tick: int,
                      riders: Sequence[Rider]) -> str:
        """Render funds, tick and a table of all riders.

        Args:
            funds: Current system funds.
            tick: Current simulated tick.
            riders: Riders to list.

        Returns:
            Formatted multi-line status text.
        """
        lines = [f"Funds: {funds} | Tick: {tick} | Riders: {len(riders)}"]
        if not riders:
            lines.append("No riders recruited yet.")
            return "\n".join(lines)
        lines.append(f"{'ID':<4}{'Position':<14}{'Speed':<7}"
                     f"{'State':<14}{'Orders':<8}Order IDs")
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "-"
            lines.append(
                f"{rider.rider_id:<4}{str(rider.position):<14}"
                f"{rider.speed:<7}{STATE_NAMES.get(rider.state, '?'):<14}"
                f"{len(rider.orders):<8}{order_ids}")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render a table with details for every order.

        Args:
            orders: Orders to display.

        Returns:
            Formatted multi-line order table.
        """
        if not orders:
            return "No orders have been created yet."
        header = (f"{'ID':<5}{'Start':<7}{'Restaurant':<13}{'Customer':<13}"
                  f"{'Distance':<10}{'Time':<7}{'Rider':<7}Status")
        lines = [header]
        for o in orders:
            time_text = "-" if o.time_taken is None else str(o.time_taken)
            rider_text = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:<5}{o.start_time:<7}{str(o.res_pos):<13}"
                f"{str(o.cus_pos):<13}{o.distance:<10}{time_text:<7}"
                f"{rider_text:<7}{o.status}")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Formatted multi-line log text.
        """
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = ("-" if entry["order_id"] is None
                              else f"#{entry['order_id']}")
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<20} | "
                    f"order {order_text:<5} | ({entry['x']}, {entry['y']}) | "
                    f"state {STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)
