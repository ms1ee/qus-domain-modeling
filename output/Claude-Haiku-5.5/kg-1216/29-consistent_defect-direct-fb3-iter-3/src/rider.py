"""Rider model: movement along streets, state transitions and event logging.

Rider states:
    0 -- idle (no active orders)
    1 -- picking up (heading to the restaurant of the current order)
    2 -- delivering (heading to the customer of the current order)

Log events recorded by a rider:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer"
"""

import logging
from typing import Any, Dict, List, Mapping, Optional, Tuple

import globalvar
from order_model import ORDER_ASSIGNED, ORDER_COMPLETED, ORDER_PENDING, ORDER_PICKED_UP
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# PRD 2.1: initial rider attributes use speed 10 units/tick.
DEFAULT_SPEED = 10
# PRD 2.1: initial rider location (400, 400).
START_X = 400
START_Y = 400


class _Position(tuple):
    """An (x, y) pair that also compares equal to an equivalent list."""

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            return list(self) == other
        return tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position.
        speed: Units moved per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Every order ever assigned, including completed history.
        special_case: True while the rider is aligned with its target.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int, x: int = START_X, y: int = START_Y,
                 speed: int = DEFAULT_SPEED) -> None:
        """Create a rider at its initial location, register it and log its spawn.

        The rider is appended to the global ``"riders"`` list so that the
        assignment logic can find it.

        Args:
            rider_id: Unique rider identifier.
            x: Initial x coordinate.
            y: Initial y coordinate.
            speed: Units moved per tick.
        """
        self.rider_id: int = rider_id
        self.x: int = x
        self.y: int = y
        self.speed: int = speed
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._accepted_ids: set = set()
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        riders.append(self)
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # PRD attribute aliases
    # ------------------------------------------------------------------
    @property
    def position(self) -> Tuple[int, int]:
        """Current (x, y) position."""
        return _Position((self.x, self.y))

    @property
    def location(self) -> Tuple[int, int]:
        """Current (x, y) location (alias of :attr:`position`)."""
        return _Position((self.x, self.y))

    @property
    def pos(self) -> Tuple[int, int]:
        """Current (x, y) position (short alias)."""
        return _Position((self.x, self.y))

    @property
    def coordinates(self) -> Tuple[int, int]:
        """Current (x, y) position (alias of :attr:`position`)."""
        return _Position((self.x, self.y))

    @property
    def status(self) -> int:
        """Status code: 0 idle, 1 picking up, 2 delivering (alias of state)."""
        return self.state

    # ------------------------------------------------------------------
    # Order helpers
    # ------------------------------------------------------------------
    def active_orders(self) -> List[Any]:
        """Return orders that are not yet completed, in assignment order."""
        return [o for o in self.orders if o.status != ORDER_COMPLETED]

    def current_order(self) -> Optional[Any]:
        """Return the order the rider is currently working on, if any."""
        for order in self.orders:
            if order.status != ORDER_COMPLETED:
                return order
        return None

    def target_for(self, order: Any) -> tuple:
        """Return the point the rider must reach for ``order`` right now."""
        if order.status == ORDER_PICKED_UP:
            return tuple(order.cus_pos)
        return tuple(order.res_pos)

    # ------------------------------------------------------------------
    # Simulation tick
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles new order acceptance, one step of movement along the street
        network, arrival at the restaurant (pickup) and arrival at the
        customer (delivery), including all state transitions and log entries.
        """
        self._register_new_orders()
        self.resync_state()

        current = self.current_order()
        if current is None:
            self.special_case = False
            return

        target = self.target_for(current)
        if (self.x, self.y) != target:
            self._advance_towards(target)
        if (self.x, self.y) == target:
            self._handle_arrival(current)

    def resync_state(self) -> None:
        """Derive the rider state from the status of its current order."""
        current = self.current_order()
        if current is None:
            self.state = STATE_IDLE
        elif current.status == ORDER_PICKED_UP:
            self.state = STATE_DELIVERING
        else:
            self.state = STATE_PICKING_UP

    def _register_new_orders(self) -> None:
        """Accept newly appended orders and log an "accepted_order" entry.

        An order appended to ``orders`` without an explicit assignment is
        treated as assigned to this rider.
        """
        for order in self.active_orders():
            if order.status == ORDER_PENDING:
                order.assign_to(self.rider_id)
            if order.id not in self._accepted_ids:
                self._accepted_ids.add(order.id)
                self.resync_state()
                self._record("accepted_order", order.id)

    def _handle_arrival(self, order: Any) -> None:
        """Process a rider reaching the restaurant or the customer."""
        if order.status == ORDER_ASSIGNED:
            order.mark_picked_up(self._current_tick())
            self._record("arrived_at_merchant", order.id)
        elif order.status == ORDER_PICKED_UP:
            order.mark_completed(self._current_tick())
            self._record("delivered_to_customer", order.id)
        self.resync_state()

    def _advance_towards(self, target: tuple) -> None:
        """Move one step toward ``target`` along the street network.

        Riders may share a point; no waiting is applied, so movement is
        deterministic and always progresses toward the target.
        """
        next_x, next_y = PathPlanner.next_position(
            self.x, self.y, target[0], target[1], self.speed
        )
        self.special_case = (next_x == target[0] or next_y == target[1])
        self.x, self.y = next_x, next_y

    def _current_tick(self) -> int:
        """Return the global simulation tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "time": self._current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("rider %s %s order=%s", self.rider_id, event, order_id)

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        """Serialise the rider to a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "log": self.log,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], orders_by_id: Mapping[int, Any]) -> "Rider":
        """Rebuild a rider from :meth:`to_dict` output.

        Args:
            data: Serialised rider data.
            orders_by_id: Mapping from order ID to Order object.
        """
        rider = cls(int(data["rider_id"]), int(data["x"]), int(data["y"]),
                    int(data.get("speed", DEFAULT_SPEED)))
        rider.orders = [orders_by_id[i] for i in data.get("order_ids", [])
                        if i in orders_by_id]
        rider._accepted_ids = {o.id for o in rider.orders}
        rider.log = list(data.get("log", []))
        rider.special_case = bool(data.get("special_case", False))
        rider.resync_state()
        return rider
