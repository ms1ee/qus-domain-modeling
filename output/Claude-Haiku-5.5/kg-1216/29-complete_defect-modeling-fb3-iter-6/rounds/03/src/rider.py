"""Rider model: state machine, street-following movement and event log."""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

from globalvar import get_config, get_value
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
DEFAULT_SPEED = 10

_PLANNER = PathPlanner()


def _now() -> int:
    """Return the current simulated tick."""
    return int(get_value("current_tick", 0))


class Rider:
    """A delivery rider that moves across the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current map coordinates.
        speed: Movement budget in map units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; the first entry is the one being served.
        special_case: True while the rider is on the same street line
            (directly above/below or beside) its current target.
        route: Remaining waypoint coordinates for the current leg.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the configured spawn position.

        Args:
            rider_id: Unique identifier assigned by the system manager.
        """
        self.rider_id = int(rider_id)
        self.x = int(get_config("spawn_x", 0))
        self.y = int(get_config("spawn_y", 0))
        self.speed = int(get_config("rider_speed", DEFAULT_SPEED))
        if self.speed <= 0:
            raise ValueError("Rider speed must be positive")
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.route: List[Tuple[int, int]] = []
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current map coordinate ``(x, y)`` of the rider."""
        return self.x, self.y

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance this rider by one simulation tick.

        Handles the idle -> picking up transition when an order has been
        appended to ``orders``, moves along the planned route, and performs
        the picking up -> delivering and delivering -> idle transitions on
        arrival.
        """
        if self.state != IDLE and not self.orders:
            logger.warning("Rider %s had no orders while busy; resetting",
                           self.rider_id)
            self._reset_to_idle()
        if self.state == IDLE:
            if not self.orders:
                return
            self._accept_order(self.orders[0])
        self._advance()
        if not self.route:
            self._on_target_reached()

    def is_available(self, max_orders: int) -> bool:
        """Return True when the rider can accept another order."""
        return len(self.orders) < max_orders

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES.get(self.state, "unknown"),
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": _now(),
                "rider_id": self.rider_id,
                "state": self.state,
                "x": self.x,
                "y": self.y,
            }
        )

    def _reset_to_idle(self) -> None:
        """Force the rider back to the idle state and clear its route."""
        self.state = IDLE
        self.route = []

    def _accept_order(self, order: Any) -> None:
        """Transition idle -> picking up for the given order."""
        self.state = PICKING_UP
        order.start_pickup()
        self.route = self._plan_to(order.restaurant_pos)
        self._record("accepted_order", order.id)

    def _on_target_reached(self) -> None:
        """Handle arrival at the current route target."""
        if not self.orders:
            self._reset_to_idle()
            return
        order = self.orders[0]
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.picked_up(_now())
            self.route = self._plan_to(order.customer_pos)
            self._record("arrived_at_merchant", order.id)
        elif self.state == DELIVERING:
            order.complete(_now())
            self.orders.pop(0)
            self.state = IDLE
            self.route = []
            self._record("delivered_to_customer", order.id)

    def _plan_to(self, target: Tuple[int, int]) -> List[Tuple[int, int]]:
        """Plan a street-preferring route from the current position.

        Sets ``special_case`` when the target lies on the same row or column,
        i.e. the rider moves in a straight line toward it.
        """
        self.special_case = target[0] == self.x or target[1] == self.y
        return _PLANNER.route_points((self.x, self.y), target,
                                     self._occupied_cells())

    def _occupied_cells(self) -> Set[Tuple[int, int]]:
        """Return grid cells currently occupied by other riders."""
        cells: Set[Tuple[int, int]] = set()
        for other in get_value("riders", []) or []:
            if other is self:
                continue
            cell = _PLANNER.grid.cell_at(other.x, other.y)
            cells.add((cell.grid_x, cell.grid_y))
        return cells

    def _advance(self) -> None:
        """Spend up to ``speed`` units moving along the remaining route.

        Waypoints are adjacent cell centers, so each leg is axis-aligned and
        movement is purely horizontal or vertical.
        """
        budget = self.speed
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            dx, dy = tx - self.x, ty - self.y
            distance = abs(dx) + abs(dy)
            if distance == 0:
                self.route.pop(0)
                continue
            if distance <= budget:
                self.x, self.y = tx, ty
                self.route.pop(0)
                budget -= distance
            else:
                if dx:
                    self.x += budget if dx > 0 else -budget
                else:
                    self.y += budget if dy > 0 else -budget
                budget = 0
