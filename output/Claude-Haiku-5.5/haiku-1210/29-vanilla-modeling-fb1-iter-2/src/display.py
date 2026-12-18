"""Status display and ASCII map rendering for the dispatch simulator.

Map symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty cell,
'#' street cell, '*' route trail.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, Optional, Tuple

from rider import STATE_NAMES


class DisplayManager:
    """Renders status summaries, order tables, logs, and the ASCII map.

    Attributes:
        grid_size: Number of cells per axis (8).
        cell_size: Size of each cell in map units (100).
        map_symbols: Mapping from entity kind to its map character.
    """

    def __init__(self, grid_size: int = 8, cell_size: int = 100) -> None:
        """Create a display manager.

        Args:
            grid_size: Number of cells per axis.
            cell_size: Cell size in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_symbols: Dict[str, str] = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "trail": "*",
        }

    def cell_of(self, x: int, y: int) -> Tuple[int, int]:
        """Return the (column, row) grid index containing point (x, y)."""
        gx = min(max(x // self.cell_size, 0), self.grid_size - 1)
        gy = min(max(y // self.cell_size, 0), self.grid_size - 1)
        return gx, gy

    @staticmethod
    def is_street_cell(gx: int, gy: int) -> bool:
        """Return True if the grid cell lies on a street.

        Cells whose column or row index is odd form the street network;
        cells with both indices even are city blocks.
        """
        return gx % 2 == 1 or gy % 2 == 1

    def render_map(
        self,
        riders: Optional[Iterable[Any]] = None,
        orders: Optional[Iterable[Any]] = None,
        trail: Optional[Iterable[Tuple[int, int]]] = None,
    ) -> str:
        """Render the 8x8 ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') cells
                are marked.
            trail: Route points to mark with '*'.

        Returns:
            Multi-line string of the map with legend.
        """
        gs, cs = self.grid_size, self.cell_size
        sym = self.map_symbols
        grid = [
            [
                sym["street"] if self.is_street_cell(gx, gy) else sym["empty"]
                for gx in range(gs)
            ]
            for gy in range(gs)
        ]
        for x, y in trail or []:
            gx, gy = self.cell_of(x, y)
            grid[gy][gx] = sym["trail"]
        for order in orders or []:
            gx, gy = self.cell_of(*order.res_pos)
            grid[gy][gx] = sym["restaurant"]
            gx, gy = self.cell_of(*order.cus_pos)
            grid[gy][gx] = sym["customer"]
        for rider in riders or []:
            gx, gy = self.cell_of(rider.x, rider.y)
            grid[gy][gx] = sym["rider"]

        lines = ["       " + " ".join(str(gx) for gx in range(gs))]
        for gy in reversed(range(gs)):
            row = " ".join(grid[gy][gx] for gx in range(gs))
            lines.append(f"y={gy * cs:>3} | {row}")
        lines.append(
            "Legend: R rider  S restaurant  C customer  # street  "
            "* route  . empty"
        )
        return "\n".join(lines)

    def render_status(self, system: Any) -> str:
        """Render the system snapshot: funds, riders, and their orders.

        Args:
            system: SystemManager instance.
        """
        lines = [
            f"System funds : {system.funds}",
            f"Current tick : {system.current_tick}",
            f"Rider count  : {len(system.riders)}",
        ]
        if not system.riders:
            lines.append("No riders recruited yet.")
        for rider in system.riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: location=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES.get(rider.state, rider.state)} "
                f"orders={len(order_ids)} {order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Any]) -> str:
        """Render a table of order details.

        Args:
            orders: Orders to display.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            taken = "-" if order.time_taken is None else f"{order.time_taken} ticks"
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"Order #{order.id}: start_tick={order.start_time} "
                f"restaurant={order.res_pos} customer={order.cus_pos} "
                f"distance={order.distance:.1f} time_taken={taken} "
                f"rider={rider} status={order.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Iterable[Any]) -> str:
        """Render every recorded status change for all riders.

        Uses each rider's ``details`` list, which includes tick and location.

        Args:
            riders: Riders whose logs should be shown.
        """
        lines = []
        for rider in riders:
            for entry in getattr(rider, "details", []):
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], entry["state"])
                lines.append(
                    f"[tick {entry['tick']:>4}] Rider #{rider.rider_id} "
                    f"{entry['event']:<22} order={order} "
                    f"location=({entry['x']}, {entry['y']}) state={state}"
                )
        return "\n".join(lines) if lines else "No rider events recorded."
