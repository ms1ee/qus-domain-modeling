"""Rider entity: state machine, street-grid movement and event log.

A rider's state machine is:

* ``IDLE`` (0) -> ``PICKING_UP`` (1) when an order is assigned.
* ``PICKING_UP`` (1) -> ``DELIVERING`` (2) on arrival at the restaurant.
* ``DELIVERING`` (2) -> ``IDLE`` (0) on delivery to the customer.

Orders are assigned by appending them to :attr:`Rider.orders`; the rider then
picks them up in the next call to :meth:`Rider.move`.
"""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

import globalvar
from pathplanner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

TRAIL_LIMIT = 1000

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current horizontal position.
        y: Current vertical position.
        speed: Movement speed in units per tick.
        state: Current status (0=idle, 1=picking up, 2=delivering).
        orders: Assigned orders; the first element is the active order.
        special_case: True while the rider is directly above or below its
            current target.
        waypoints: Remaining route points for the current leg.
        trail: Recent positions visited, one per tick.
        log: Status change records (dicts with "event" and "order_id" keys).
    """

    def __init__(self, rider_id: int, x: Optional[int] = None,
                 y: Optional[int] = None, speed: Optional[int] = None) -> None:
        """Create a rider and log its spawn event.

        Args:
            rider_id: Unique rider identifier.
            x: Initial horizontal position (defaults to configured start).
            y: Initial vertical position (defaults to configured start).
            speed: Movement speed (defaults to configured rider speed).

        Raises:
            ValueError: If the speed is not positive.
        """
        self.rider_id = int(rider_id)
        self.x = int(x) if x is not None else globalvar.config_value("rider_start_x")
        self.y = int(y) if y is not None else globalvar.config_value("rider_start_y")
        self.speed = int(speed) if speed is not None else globalvar.config_value("rider_speed")
        if self.speed <= 0:
            raise ValueError("rider speed must be positive")
        self.state: int = IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.waypoints: List[Tuple[int, int]] = []
        self.trail: List[Tuple[int, int]] = [(self.x, self.y)]
        self.log: List[Dict[str, Any]] = []
        self._log("spawn", None)
        logger.info("rider %s spawned at (%s,%s)", self.rider_id, self.x, self.y)

    @property
    def position(self) -> Tuple[int, int]:
        """Current (x, y) position."""
        return (self.x, self.y)

    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def _log(self, event: str, order_id: Optional[int]) -> None:
        """Append a status change record, trimming the log to its limit."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": globalvar.get_value("current_tick", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        limit = globalvar.config_value("log_limit")
        if len(self.log) > limit:
            del self.log[: len(self.log) - limit]

    def _set_route(self, target: Tuple[int, int],
                   occupied: Optional[Set[Tuple[int, int]]]) -> None:
        """Plan the route from the current position to ``target``."""
        route = _PLANNER.plan(self.position, target, occupied=occupied,
                              speed=self.speed)
        self.waypoints = list(route.waypoints)

    def _reset_idle(self) -> None:
        """Return the rider to the idle state with no route."""
        self.state = IDLE
        self.waypoints = []
        self.special_case = False

    def _begin_order(self, tick: int,
                     occupied: Optional[Set[Tuple[int, int]]]) -> None:
        """Start the pickup phase for the first assigned order."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = "picking_up"
        self._set_route(order.restaurant_pos(), occupied)
        self._log("accepted_order", order.id)
        logger.info("rider %s accepted order %s at tick %s",
                    self.rider_id, order.id, tick)

    def _handle_arrival(self, tick: int,
                        occupied: Optional[Set[Tuple[int, int]]]) -> None:
        """Process arrival at the current target (restaurant or customer)."""
        order = self.orders[0]
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.mark_picked_up(tick)
            self._log("arrived_at_merchant", order.id)
            self._set_route(order.customer_pos(), occupied)
        elif self.state == DELIVERING:
            self.orders.pop(0)
            order.complete(tick)
            globalvar.set_value(
                "funds",
                int(globalvar.get_value("funds", 0))
                + globalvar.config_value("order_fee"),
            )
            self._log("delivered_to_customer", order.id)
            logger.info("rider %s delivered order %s at tick %s",
                        self.rider_id, order.id, tick)
            if self.orders:
                self._begin_order(tick, occupied)
            else:
                self._reset_idle()

    def _step(self) -> None:
        """Advance one tick along the current leg of the route.

        Movement is restricted to one axis per tick, so the rider always
        travels along a street.
        """
        while self.waypoints and self.position == self.waypoints[0]:
            self.waypoints.pop(0)
        if not self.waypoints:
            self.special_case = False
            return
        tx, ty = self.waypoints[0]
        budget = self.speed
        if self.x != tx:
            delta = min(budget, abs(tx - self.x))
            self.x += delta if tx > self.x else -delta
        elif self.y != ty:
            delta = min(budget, abs(ty - self.y))
            self.y += delta if ty > self.y else -delta
        final_x, final_y = self.waypoints[-1]
        self.special_case = self.x == final_x and self.y != final_y
        if self.position == (tx, ty):
            self.waypoints.pop(0)

    def resync(self, occupied: Optional[Set[Tuple[int, int]]] = None) -> bool:
        """Repair an inconsistent state between ``state`` and ``orders``.

        Returns:
            True if the state was changed.
        """
        tick = globalvar.get_value("current_tick", 0)
        if not self.orders:
            if self.state == IDLE and not self.waypoints:
                return False
            self._reset_idle()
            return True
        if self.state == IDLE:
            self._begin_order(tick, occupied)
            return True
        return False

    def move(self, occupied: Optional[Set[Tuple[int, int]]] = None) -> None:
        """Advance the rider by one tick.

        Handles state transitions (accepting an order, arriving at the
        restaurant, delivering to the customer) and records the associated
        log entries.

        Args:
            occupied: Positions of other riders, used to avoid path conflicts.
        """
        tick = globalvar.get_value("current_tick", 0)
        if not self.orders:
            if self.state != IDLE:
                self.resync(occupied)
            self._record_trail()
            return

        if self.state == IDLE:
            self._begin_order(tick, occupied)

        self._step()
        while self.state != IDLE and not self.waypoints:
            if not self.orders:
                self._reset_idle()
                break
            self._handle_arrival(tick, occupied)
        self._record_trail()

    def _record_trail(self) -> None:
        """Append the current position to the bounded trail."""
        self.trail.append(self.position)
        if len(self.trail) > TRAIL_LIMIT:
            del self.trail[: len(self.trail) - TRAIL_LIMIT]

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state_name()}, orders={len(self.orders)})")
