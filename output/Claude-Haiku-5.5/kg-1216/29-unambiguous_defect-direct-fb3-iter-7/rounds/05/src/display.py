"""Status displays and ASCII map visualisation."""

from typing import Iterable, List, Optional, Sequence

from path_planner import MAP_SIZE, STEP, Point, is_cell_center
from rider import STATE_NAMES, Rider


def rider_symbol(rider_id: int) -> str:
    """Return the map letter used for a rider (A-Z, cycling)."""
    return chr(ord("A") + (int(rider_id) - 1) % 26)


class DisplayManager:
    """Renders status tables, order and rider logs, and the ASCII map.

    The map has one character per 50-unit lattice point, so the 8x8 cell
    grid is drawn as a 17x17 canvas with streets between cell centres.
    """

    LEGEND = ("Legend: + intersection  - | street  . cell centre  "
              "R restaurant  C customer  * route  A-Z riders")

    @staticmethod
    def _base_symbol(x: int, y: int) -> str:
        """Return the background symbol for a lattice point."""
        if is_cell_center((x, y)):
            return "."
        if x % 100 == 0 and y % 100 == 0:
            return "+"
        if y % 100 == 0:
            return "-"
        return "|"

    def render_map(self, riders: Iterable[Rider] = (), orders: Iterable = (),
                   route: Sequence[Point] = ()) -> str:
        """Render the ASCII city map.

        Args:
            riders: Riders to mark with letters.
            orders: Orders whose restaurant (R) and customer (C) points are
                marked; completed orders are skipped.
            route: Points to highlight with ``*``.

        Returns:
            Multi-line string containing the map and the legend.
        """
        n = MAP_SIZE // STEP + 1
        canvas = [[self._base_symbol(col * STEP, row * STEP)
                   for col in range(n)] for row in range(n)]
        for x, y in route:
            canvas[y // STEP][x // STEP] = "*"
        for order in orders:
            if order.status == "completed":
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[ry // STEP][rx // STEP] = "R"
            canvas[cy // STEP][cx // STEP] = "C"
        for rider in riders:
            canvas[rider.y // STEP][rider.x // STEP] = rider_symbol(rider.rider_id)

        header_cells = [str((c * STEP) // 100) if (c * STEP) % 100 == 0 else " "
                        for c in range(n)]
        lines = ["      " + " ".join(header_cells) + "   <- x (hundreds)"]
        for row in range(n):
            label = f"{row * STEP:>4} "
            lines.append(label + " ".join(canvas[row]))
        lines.append(self.LEGEND)
        return "\n".join(lines)

    def render_riders(self, riders: Sequence[Rider]) -> str:
        """Render a detailed table of every rider's location and status."""
        if not riders:
            return "No riders on duty."
        lines = [f"{'ID':>3} {'Pos':>11} {'Speed':>5} {'State':<11} "
                 f"{'Orders':>6} {'Special':>7}  Order IDs"]
        for rider in riders:
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"{rider.rider_id:>3} {str((rider.x, rider.y)):>11} "
                f"{rider.speed:>5} {STATE_NAMES.get(rider.state, '?'):<11} "
                f"{len(rider.orders):>6} {str(rider.special_case):>7}  {order_ids}")
        return "\n".join(lines)

    def render_status(self, funds: int, time: int, riders: Sequence[Rider],
                      issues: Optional[List[str]] = None) -> str:
        """Render the system snapshot shown by the ``status`` command."""
        parts = [f"Simulated time : {time} tick(s)",
                 f"System funds   : {funds}",
                 f"Rider count    : {len(riders)}",
                 "", self.render_riders(riders)]
        if issues:
            parts.append("")
            parts.append("Consistency issues:")
            parts.extend(f"  - {issue}" for issue in issues)
        else:
            parts.append("")
            parts.append("Consistency check: OK")
        return "\n".join(parts)

    def render_orders(self, orders: Sequence) -> str:
        """Render details of all orders."""
        if not orders:
            return "No orders yet."
        lines = [f"{'ID':>4} {'Status':<11} {'Start':>5} {'Restaurant':>13} "
                 f"{'Customer':>13} {'Dist':>6} {'Taken':>6} {'Rider':>6} "
                 f"{'Eff':>6}"]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.status:<11} {order.start_time:>5} "
                f"{str(order.raw_res_pos):>13} {str(order.raw_cus_pos):>13} "
                f"{order.distance:>6} {taken:>6} {rider:>6} "
                f"{order.efficiency:>6}")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Render the status-change history of every rider."""
        if not riders:
            return "No riders on duty."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} ({len(rider.log)} events):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} order {order:<6} "
                    f"at ({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)

    def render_route_summary(self, order, rider: Rider, route_length: int,
                             ticks: int, new_rider: bool, funds: int) -> str:
        """Render the summary printed after a successful ``start`` command."""
        return "\n".join([
            f"Order #{order.id} created.",
            f"  Restaurant input {order.raw_res_pos} -> grid centre {order.res_pos}",
            f"  Customer input   {order.raw_cus_pos} -> grid centre {order.cus_pos}",
            f"  Assigned rider   : {rider.rider_id} (new rider recruited: "
            f"{'yes' if new_rider else 'no'})",
            f"  Rider position   : {rider.position}, speed {rider.speed} units/tick",
            f"  Planned route    : {route_length} units, "
            f"estimated {ticks} tick(s) for all queued stops",
            f"  System funds     : {funds}",
        ])
