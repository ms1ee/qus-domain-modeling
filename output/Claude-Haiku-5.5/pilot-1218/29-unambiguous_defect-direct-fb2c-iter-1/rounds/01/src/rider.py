"""Rider model: state machine, street-based movement and event logging."""

import logging
import random
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import CELL_SIZE, COORD_STEP, MAP_SIZE, MAX_SPEED, MIN_SPEED
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

Point = Tuple[int, int]


def random_road_point() -> Point:
    """Return a random point on a street that is not a restaurant/customer location.

    A road point has exactly one coordinate on a grid line (a multiple of
    COORD_STEP) and the other coordinate at a mid-block position, so it is
    never one of the integer-hundred location points.

    Returns:
        An (x, y) road point within the map bounds.
    """
    cells = MAP_SIZE // COORD_STEP
    fixed = random.randint(0, cells) * COORD_STEP
    along = random.randint(0, cells - 1) * COORD_STEP + CELL_SIZE // 2
    if random.random() < 0.5:
        return (fixed, along)
    return (along, fixed)


class Rider:
    """A delivery rider that picks up and delivers orders along streets.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Distance covered per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True when the current leg is a straight (same row/column) move.
        path: Remaining waypoints of the current leg.
        log: Event dictionaries with keys event, order_id, tick, x, y, state.
    """

    def __init__(self, rider_id: int, position: Optional[Point] = None,
                 speed: Optional[int] = None) -> None:
        """Create a rider.

        Args:
            rider_id: Unique rider identifier.
            position: Starting road point; a random road point if omitted.
            speed: Units per tick; random within the configured range if omitted.
        """
        self.rider_id: int = int(rider_id)
        if position is None:
            position = random_road_point()
        self.x: int = int(position[0])
        self.y: int = int(position[1])
        self.speed: int = (int(speed) if speed is not None
                           else random.randint(MIN_SPEED, MAX_SPEED))
        self.state: int = IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.path: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------ props
    @property
    def position(self) -> Point:
        """Current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    # ---------------------------------------------------------------- helpers
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the rider's event log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order identifier or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": globalvar.get_value("tick", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %d %s order=%s", self.rider_id, event, order_id)

    def _occupied_positions(self) -> set:
        """Return the positions of all other riders (for conflict avoidance)."""
        return {r.position for r in globalvar.get_value("riders", [])
                if r is not self}

    def _plan_to(self, goal: Point) -> None:
        """Plan the route from the current position to ``goal``."""
        self.path = self._planner.plan(self.position, goal, self._occupied_positions())
        self.special_case = PathPlanner.is_straight(self.position, goal)

    def _start_pickup(self) -> None:
        """Transition Idle -> Picking Up for the first queued order."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.mark_picking_up()
        self._plan_to(order.res_pos)
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self) -> None:
        """Transition Picking Up -> Delivering when the restaurant is reached."""
        order = self.orders[0]
        self.state = DELIVERING
        order.mark_delivering(globalvar.get_value("tick", 0))
        self._record("arrived_at_merchant", order.id)
        self._plan_to(order.cus_pos)

    def _deliver_order(self) -> None:
        """Transition Delivering -> Idle when the customer is reached."""
        order = self.orders.pop(0)
        self.state = IDLE
        self.path = []
        self.special_case = False
        order.complete(globalvar.get_value("tick", 0))
        self._record("delivered_to_customer", order.id)

    def _settle(self) -> None:
        """Apply state transitions while the rider has reached its current goal."""
        while not self.path:
            if self.state == IDLE:
                if not self.orders:
                    break
                self._start_pickup()
            elif self.state == PICKING_UP:
                self._arrive_at_merchant()
            elif self.state == DELIVERING:
                self._deliver_order()
            else:
                break

    def _travel(self) -> None:
        """Advance along the current route by up to ``speed`` units."""
        if not self.path:
            return
        (self.x, self.y), self.path = self._planner.advance(
            self.position, self.path, self.speed)

    # ------------------------------------------------------------------- API
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles state transitions (accepting an order, arriving at the
        restaurant, delivering to the customer), movement along streets,
        and the corresponding log entries.
        """
        self._settle()
        self._travel()
        self._settle()

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the rider to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the rider and its event log.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "log": [dict(entry) for entry in self.log],
        }

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state_name}, orders={len(self.orders)})")
