"""Rider model: state machine, movement along streets and event logging.

State transitions:
    Idle (0) -> Picking Up (1) when an order is accepted from the queue.
    Picking Up (1) -> Delivering (2) when the restaurant is reached.
    Delivering (2) -> Idle (0) when the order is delivered to the customer.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import globalvar
from path_planner import Point, PathPlanner, validate_coord

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# A newly created rider starts at the map origin (0, 0) with a speed of
# 10 units/tick.
DEFAULT_SPEED = 10
DEFAULT_X = 0
DEFAULT_Y = 0
DEFAULT_DELIVERY_FEE = 100
MAX_WAIT_TICKS = 3
SPAWN_POINT: Point = (DEFAULT_X, DEFAULT_Y)


class Position(tuple):
    """An ``(x, y)`` pair that also compares equal to an equivalent list."""

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            other = tuple(other)
        return tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


def _config_value(name: str, default: Any) -> Any:
    """Read a system parameter from the global configuration."""
    config = globalvar.get_value("config") or {}
    return config.get(name, default)


class Rider:
    """A delivery rider that moves on the grid and serves orders in FIFO order.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates on the 800x800 map.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the order being served.
        special_case: True while the rider is waiting or detouring.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int, x: Optional[int] = None,
                 y: Optional[int] = None,
                 speed: int = DEFAULT_SPEED) -> None:
        """Create a rider at the default spawn point or at an explicit position.

        Args:
            rider_id: Unique integer identifier.
            x: Optional starting x coordinate (0-800), default 0.
            y: Optional starting y coordinate (0-800), default 0.
            speed: Movement speed in units per tick (positive), default 10.

        Raises:
            TypeError: If ``rider_id`` is not an integer.
            ValueError: If ``speed`` is not positive or coordinates are invalid.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise TypeError("rider_id must be an integer")
        if speed <= 0:
            raise ValueError("speed must be positive")
        start_x = DEFAULT_X if x is None else validate_coord(x)
        start_y = DEFAULT_Y if y is None else validate_coord(y)
        self.rider_id = rider_id
        self.x = start_x
        self.y = start_y
        self.speed = speed
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.route: List[Point] = []
        self.wait_ticks = 0
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Position:
        """Current ``(x, y)`` position as a Position (tuple-compatible)."""
        return Position((self.x, self.y))

    @property
    def pos(self) -> Position:
        """Alias of :attr:`position`."""
        return self.position

    @property
    def location(self) -> Position:
        """Alias of :attr:`position`."""
        return self.position

    @property
    def coordinates(self) -> Position:
        """Alias of :attr:`position`."""
        return self.position

    @property
    def coords(self) -> Position:
        """Alias of :attr:`position`."""
        return self.position

    @property
    def current_position(self) -> Position:
        """Alias of :attr:`position`."""
        return self.position

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None."""
        return self.orders[0] if self.orders else None

    def reset(self) -> None:
        """Return the rider to idle and clear its route (error recovery)."""
        self._set_idle()

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the rider into a JSON-compatible dictionary."""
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
    # Simulation
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Accepts the next queued order when idle, moves towards the current
        target, and handles arrival at the restaurant and at the customer.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("rider %s had no orders; resetting to idle",
                               self.rider_id)
                self._set_idle()
            return
        if self.state == STATE_IDLE:
            self._accept_order(self.orders[0])
        self._advance()
        while self._check_arrival():
            pass

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _now(self) -> int:
        """Return the current simulated time."""
        return globalvar.get_value("sim_time", 0)

    def _record(self, event: str, order_id: Optional[int]) -> Dict[str, Any]:
        """Append an event to the rider log and return the entry."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("rider=%s event=%s order=%s t=%s pos=(%s,%s)",
                    self.rider_id, event, order_id, entry["time"],
                    self.x, self.y)
        return entry

    def _set_idle(self) -> None:
        """Set the rider to idle and clear movement state."""
        self.state = STATE_IDLE
        self.route = []
        self.wait_ticks = 0
        self.special_case = False

    def _target(self) -> Optional[Point]:
        """Return the current destination for the rider's state."""
        order = self.current_order()
        if order is None:
            return None
        if self.state == STATE_PICKING_UP:
            return order.res_pos
        if self.state == STATE_DELIVERING:
            return order.cus_pos
        return None

    def _is_occupied(self, point: Point) -> bool:
        """Return True when another rider is standing on ``point``."""
        for other in globalvar.get_value("riders", []) or []:
            if other is not self and tuple(other.position) == tuple(point):
                return True
        return False

    def _accept_order(self, order: Any) -> None:
        """Transition from idle to picking up for the given order."""
        self.state = STATE_PICKING_UP
        self.route = []
        self.wait_ticks = 0
        self.special_case = False
        order.mark_accepted(self._now())
        self._record("accepted_order", order.id)

    def _advance(self) -> None:
        """Move along the planned route, avoiding conflicts with other riders."""
        target = self._target()
        current = (self.x, self.y)
        if target is None or current == tuple(target):
            return
        if not self.route:
            self.route = self._planner.plan(current, target)
        if not self.route:
            return
        new_pos, remaining = self._planner.advance(
            current, self.route, self.speed)
        if new_pos != current and self._is_occupied(new_pos):
            if self.wait_ticks < MAX_WAIT_TICKS:
                self.wait_ticks += 1
                self.special_case = True
                alt_route = self._planner.plan(
                    current, target, prefer_vertical=True)
                alt_pos, alt_remaining = self._planner.advance(
                    current, alt_route, self.speed)
                if alt_pos == current or self._is_occupied(alt_pos):
                    return  # wait for the street to clear
                self.route = alt_route
                new_pos, remaining = alt_pos, alt_remaining
            else:
                # Deadlock avoidance: force progress after waiting too long.
                logger.info("rider=%s forcing progress to avoid deadlock",
                            self.rider_id)
        self.special_case = False
        self.wait_ticks = 0
        self.x, self.y = new_pos
        self.route = remaining

    def _check_arrival(self) -> bool:
        """Handle arrival at the current target.

        Returns:
            True when the rider changed state, so the caller may re-check.
        """
        if self.state == STATE_IDLE:
            return False
        order = self.current_order()
        if order is None:
            self._set_idle()
            return False
        target = self._target()
        if target is None or (self.x, self.y) != tuple(target):
            return False
        now = self._now()
        if self.state == STATE_PICKING_UP:
            order.mark_picked_up(now)
            self.state = STATE_DELIVERING
            self.route = []
            self.wait_ticks = 0
            self.special_case = False
            self._record("arrived_at_merchant", order.id)
            return True
        self._complete_order(order, now)
        return True

    def _complete_order(self, order: Any, now: int) -> None:
        """Finish the delivery, release the order and pay the delivery fee."""
        order.mark_completed(now)
        self.orders.pop(0)
        self._record("delivered_to_customer", order.id)
        self._set_idle()
        fee = _config_value("delivery_fee", DEFAULT_DELIVERY_FEE)
        globalvar.set_value("funds",
                            (globalvar.get_value("funds", 0) or 0) + fee)
        done = globalvar.get_value("completed_orders")
        if done is not None:
            done.append(order)
