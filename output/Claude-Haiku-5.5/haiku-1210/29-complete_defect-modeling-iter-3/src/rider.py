"""Rider model: state machine, movement and order execution.

A rider moves on the 8x8 cell-centre lattice. Each tick it advances by
``speed`` map units along the planned route. Orders are executed as:

    Idle (0) -> Picking up (1) -> Delivering (2) -> Idle (0)
"""

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Tuple

import globalvar
from path_planner import CellIndex, Point, PathPlanner, to_grid_index

if TYPE_CHECKING:  # pragma: no cover
    from order_model import Order

logger = logging.getLogger(__name__)

_PLANNER = PathPlanner()


def current_time() -> int:
    """Return the current simulated tick stored in the global variables."""
    return int(globalvar.get_value("simulated_time") or 0)


class Rider:
    """A delivery rider.

    Attributes:
        rider_id: Unique identifier.
        x / y: Current map coordinates.
        speed: Movement speed in map units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while the rider is directly above/below/beside
            its current target (straight-line movement).
        log: Chronological list of event dictionaries with keys
            ``event``, ``order_id``, ``time``, ``x``, ``y`` and ``state``.
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}
    MAX_WAIT_TICKS = 2
    DEADLOCK_WAIT_TICKS = 6
    DEFAULT_SPEED = 100

    def __init__(
        self,
        rider_id: int,
        x: int = 50,
        y: int = 50,
        speed: int = DEFAULT_SPEED,
    ) -> None:
        """Create a rider and record its spawn event.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (defaults to the centre of cell (0, 0)).
            y: Initial y coordinate.
            speed: Movement speed in units per tick (must be positive).

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("Rider speed must be a positive integer.")
        self.rider_id: int = int(rider_id)
        self.x: int = int(x)
        self.y: int = int(y)
        self.speed: int = int(speed)
        self.state: int = self.IDLE
        self.orders: List["Order"] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._path: List[Point] = []
        self._target: Optional[Point] = None
        self._wait_ticks: int = 0
        self._travelled: float = 0.0
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def move(self) -> List["Order"]:
        """Advance the rider by one tick.

        State transitions and their log entries happen here. Returns the
        orders delivered during this tick.

        Returns:
            List of orders completed during this tick (usually empty).
        """
        completed: List["Order"] = []
        if self.state == self.IDLE and self.orders:
            self._begin_pickup()
        if self.state == self.IDLE:
            return completed

        if self._path:
            moved = self._advance()
            if moved == 0:
                self._wait_ticks += 1
                if self._wait_ticks == self.MAX_WAIT_TICKS:
                    self._replan()
                elif self._wait_ticks >= self.DEADLOCK_WAIT_TICKS:
                    logger.warning(
                        "Rider %d deadlock resolved by forced movement", self.rider_id
                    )
                    self._advance(force=True)
                    self._wait_ticks = 0
            else:
                self._wait_ticks = 0

        while not self._path and self.state != self.IDLE:
            finished = self._on_arrival()
            if finished is not None:
                completed.append(finished)
        return completed

    def recover(self) -> None:
        """Reset movement state after an unexpected error."""
        logger.warning("Rider %d recovering from error", self.rider_id)
        self.state = self.IDLE
        self._path = []
        self._target = None
        self._wait_ticks = 0
        self.special_case = False
        self._record("recovered", None)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.order_id for order in self.orders],
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={self.state}, orders={len(self.orders)})"
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a log entry describing a status change."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": current_time(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info(
            "Rider %d event=%s order=%s pos=(%d,%d)",
            self.rider_id,
            event,
            order_id,
            self.x,
            self.y,
        )

    def _moving_positions(self) -> Set[Point]:
        """Return positions of other riders that are currently moving."""
        riders = globalvar.get_value("riders") or []
        return {
            (rider.x, rider.y)
            for rider in riders
            if rider is not self and rider.state != self.IDLE
        }

    def _occupied_cells(self) -> Set[CellIndex]:
        """Return grid cells occupied by other moving riders."""
        return {
            (to_grid_index(x), to_grid_index(y))
            for x, y in self._moving_positions()
        }

    def _plan_to(self, target_x: int, target_y: int, reset_wait: bool = True) -> None:
        """Compute a fresh route to the given target."""
        self._target = (target_x, target_y)
        self._path = _PLANNER.plan(
            (self.x, self.y), (target_x, target_y), self._occupied_cells()
        )
        self.special_case = self.x == target_x or self.y == target_y
        if reset_wait:
            self._wait_ticks = 0

    def _replan(self) -> None:
        """Re-plan the current leg to avoid congested cells."""
        if self._target is None:
            return
        logger.info("Rider %d replanning around congestion", self.rider_id)
        self._plan_to(self._target[0], self._target[1], reset_wait=False)

    def _begin_pickup(self) -> None:
        """Transition from idle to picking up the first assigned order."""
        order = self.orders[0]
        self.state = self.PICKING_UP
        self._travelled = 0.0
        order.status = "picking_up"
        self._record("accepted_order", order.order_id)
        self._plan_to(order.restaurant_x, order.restaurant_y)

    def _on_arrival(self) -> Optional["Order"]:
        """Handle reaching the current destination.

        Returns:
            The completed order when a delivery finishes, otherwise None.
        """
        if not self.orders:
            self.state = self.IDLE
            self._path = []
            self._target = None
            return None
        order = self.orders[0]
        if self.state == self.PICKING_UP:
            self._record("arrived_at_merchant", order.order_id)
            self.state = self.DELIVERING
            order.status = "delivering"
            self._plan_to(order.customer_x, order.customer_y)
            return None
        if self.state == self.DELIVERING:
            self.orders.pop(0)
            order.complete(current_time(), self._travelled)
            self._record("delivered_to_customer", order.order_id)
            self.state = self.IDLE
            self._path = []
            self._target = None
            self._travelled = 0.0
            self.special_case = False
            self._wait_ticks = 0
            return order
        return None

    def _advance(self, force: bool = False) -> int:
        """Move along the planned path using up to ``speed`` units.

        Args:
            force: When True, other riders are ignored (deadlock breaking).

        Returns:
            Number of map units actually moved.
        """
        blockers: Set[Point] = set() if force else self._moving_positions()
        budget = self.speed
        moved_total = 0
        while budget > 0 and self._path:
            target_x, target_y = self._path[0]
            delta_x = target_x - self.x
            delta_y = target_y - self.y
            if delta_x == 0 and delta_y == 0:
                self._path.pop(0)
                continue
            if (target_x, target_y) in blockers:
                break
            distance = abs(delta_x) + abs(delta_y)
            step = min(budget, distance)
            move_x = min(step, abs(delta_x))
            move_y = step - move_x
            self.x += move_x if delta_x > 0 else -move_x
            self.y += move_y if delta_y > 0 else -move_y
            budget -= step
            moved_total += step
            if self.x == target_x and self.y == target_y:
                self._path.pop(0)
        self._travelled += moved_total
        return moved_total
