"""Rider entity: state machine, street-based movement and event logging.

Rider states:
    0 idle            - available, no active order
    1 picking up      - driving to the restaurant
    2 delivering      - driving to the customer

Log entries recorded in ``Rider.log`` are dictionaries with at least the
keys ``event`` and ``order_id``. Events:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer"
"""

import logging
import math
from typing import Any, Dict, List, Optional, Sequence

import config
import globalvar
from path_planner import GridMap, PathPlanner, Point, grid_center

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

_PLANNER = PathPlanner(GridMap())


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("current_tick") or 0)


def _default_spawn() -> Point:
    """Return the default spawn point: centre of the map's middle cell."""
    half = config.MAP_SIZE // 2
    return grid_center(half, half)


class Rider:
    """A delivery rider that moves on the street grid.

    An order is assigned to a rider by appending it to ``rider.orders``;
    the state transitions happen inside :meth:`move`.
    """

    def __init__(
        self,
        rider_id: int,
        x: Optional[int] = None,
        y: Optional[int] = None,
        speed: Optional[int] = None,
    ) -> None:
        """Create a rider in the idle state.

        By default the rider spawns at the centre of the map's middle grid
        cell, with the configured speed.

        Args:
            rider_id: Unique identifier of the rider.
            x: Optional initial x coordinate override.
            y: Optional initial y coordinate override.
            speed: Optional speed override (units per tick).
        """
        self.rider_id = rider_id
        default_x, default_y = _default_spawn()
        self.x = int(default_x if x is None else x)
        self.y = int(default_y if y is None else y)
        self.speed = int(config.SETTINGS["rider_speed"] if speed is None else speed)
        if self.speed <= 0:
            raise ValueError("rider speed must be positive")
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.route: List[Point] = []
        self.current_order: Optional[Any] = None
        self.odometer = 0
        self._record(EVENT_SPAWN, None)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    def move(self) -> None:
        """Advance the rider by one tick.

        An idle rider with an assigned order accepts it (idle → picking up)
        and starts moving in the same tick. The picking-up → delivering
        transition happens on arrival at the restaurant, and the
        delivering → idle transition on delivery to the customer.
        """
        if self.state == STATE_IDLE:
            self._accept_next_order()
            if self.state == STATE_PICKING_UP:
                self._progress_pickup()
        elif self.state == STATE_PICKING_UP:
            self._progress_pickup()
        elif self.state == STATE_DELIVERING:
            self._progress_delivery()
        else:
            raise RuntimeError(
                f"rider {self.rider_id} has invalid state {self.state}"
            )

    def preview_route(self, order: Any) -> List[Point]:
        """Return the planned pickup-then-delivery route for ``order``.

        Args:
            order: An :class:`order_model.Order`.

        Returns:
            Waypoints from the current position through the restaurant to
            the customer.
        """
        return _PLANNER.plan_multi(
            [self.position, order.res_center, order.cus_center]
        )

    def estimated_ticks(self, route: Sequence[Point]) -> int:
        """Estimate how many ticks ``route`` takes at this rider's speed."""
        length = PathPlanner.path_length(self.position, route)
        return math.ceil(length / self.speed)

    def recover(self) -> None:
        """Reset the rider to a consistent idle state after an error.

        Orders remain assigned; they will be restarted on later ticks.
        """
        logger.warning("Recovering rider %s to idle state.", self.rider_id)
        self.state = STATE_IDLE
        self.route = []
        self.current_order = None
        self.special_case = False
        for order in self.orders:
            if order.status in ("picking_up", "delivering"):
                order.status = "assigned"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _accept_next_order(self) -> None:
        """Idle → picking up when an order has been assigned."""
        if not self.orders:
            return
        order = self.orders[0]
        self.current_order = order
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self.route = _PLANNER.plan(self.position, order.res_center)
        self.special_case = PathPlanner.is_special_case(
            self.position, order.res_center
        )
        self._record(EVENT_ACCEPTED, order.id)

    def _progress_pickup(self) -> None:
        """Drive towards the restaurant and switch to delivering on arrival."""
        self._travel()
        if self.route:
            return
        order = self.current_order
        if order is None:
            self.recover()
            return
        self.state = STATE_DELIVERING
        order.status = "delivering"
        self._record(EVENT_ARRIVED, order.id)
        self.route = _PLANNER.plan(self.position, order.cus_center)
        self.special_case = PathPlanner.is_special_case(
            self.position, order.cus_center
        )

    def _progress_delivery(self) -> None:
        """Drive towards the customer and complete the order on arrival."""
        self._travel()
        if self.route:
            return
        self._complete_current_order()

    def _complete_current_order(self) -> None:
        """Delivering → idle: finish the order and release resources."""
        order = self.current_order
        if order is None:
            self.recover()
            return
        order.complete(_current_tick())
        self._record(EVENT_DELIVERED, order.id)
        self.orders = [o for o in self.orders if o is not order]
        funds = int(globalvar.get_value("funds") or 0)
        globalvar.set_value("funds", funds + int(config.SETTINGS["delivery_fee"]))
        self.state = STATE_IDLE
        self.current_order = None
        self.special_case = False
        logger.info("Rider %s delivered order %s", self.rider_id, order.id)

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _travel(self) -> None:
        """Move along the current route and credit distance to the order."""
        moved = self._advance()
        self.odometer += moved
        if self.current_order is not None and moved:
            self.current_order.add_distance(moved)

    def _advance(self) -> int:
        """Spend up to ``speed`` units of movement along the route.

        Movement is axis-aligned: the rider first closes the x difference to
        the next waypoint, then the y difference, then pops the waypoint.

        Returns:
            Number of units actually moved this tick.
        """
        budget = self.speed
        moved = 0
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            if self.x != tx:
                step = min(budget, abs(tx - self.x))
                self.x += step if tx > self.x else -step
            elif self.y != ty:
                step = min(budget, abs(ty - self.y))
                self.y += step if ty > self.y else -step
            else:
                self.route.pop(0)
                continue
            budget -= step
            moved += step
        return moved

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> Dict[str, Any]:
        """Append a status-change record to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "time": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s event=%s order=%s", self.rider_id, event, order_id)
        return entry
