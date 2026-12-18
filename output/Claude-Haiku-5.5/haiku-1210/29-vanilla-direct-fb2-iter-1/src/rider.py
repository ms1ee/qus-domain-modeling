"""Rider model: state machine, movement and event logging."""

from __future__ import annotations

import logging
from typing import Any

from constants import (
    MAP_SIZE,
    MAX_RIDER_LOG_ENTRIES,
    ORDER_DELIVERING,
    ORDER_PICKING_UP,
    RIDER_START_X,
    RIDER_START_Y,
    RIDER_SPEED,
    STATE_DELIVERING,
    STATE_IDLE,
    STATE_NAMES,
    STATE_PICKING_UP,
)
from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")


def _now() -> int:
    """Return the current simulated tick from the global store."""
    return int(get_value("time", 0) or 0)


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider that travels right-angle routes and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: True while the rider is off the street grid.
        log: Chronological list of event dictionaries with keys ``event``,
            ``order_id``, ``rider_id``, ``time``, ``x``, ``y`` and ``state``.
        distance_traveled: Total units moved over the rider's lifetime.
        completed_orders: Number of orders delivered.

    Note:
        The spawn location (435, 385) is used as specified. Movement is
        horizontal first, then vertical, toward each target; a rider directly
        above or below its target moves straight along that column.
    """

    def __init__(self, rider_id: int, speed: int = RIDER_SPEED) -> None:
        """Create a rider at the spawn location in the idle state.

        Args:
            rider_id: Unique rider identifier.
            speed: Movement speed in units per tick.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("rider speed must be positive")
        self.rider_id: int = int(rider_id)
        self.x: int = RIDER_START_X
        self.y: int = RIDER_START_Y
        self.speed: int = int(speed)
        self.state: int = STATE_IDLE
        self.orders: list[Any] = []
        self.special_case: bool = PathPlanner.is_special_location(self.x, self.y)
        self.log: list[dict[str, Any]] = []
        self.distance_traveled: int = 0
        self.completed_orders: int = 0
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Read-only helpers
    # ------------------------------------------------------------------
    @property
    def location(self) -> tuple[int, int]:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def is_idle(self) -> bool:
        """Return True if the rider is idle and has no assigned orders."""
        return self.state == STATE_IDLE and not self.orders

    def current_target(self) -> tuple[int, int] | None:
        """Return the current movement target, or None if no orders exist.

        While picking up, the target is the restaurant; while delivering,
        the target is the customer.
        """
        if not self.orders:
            return None
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            return order.restaurant_pos
        return order.customer_pos

    def remaining_stops(self) -> list[tuple[int, int]]:
        """Return the ordered list of stops still to be visited.

        Returns:
            Restaurant and customer positions for each assigned order, except
            that the restaurant stop of the current order is omitted once the
            rider is delivering.
        """
        stops: list[tuple[int, int]] = []
        for index, order in enumerate(self.orders):
            if index == 0 and self.state == STATE_DELIVERING:
                stops.append(order.customer_pos)
            else:
                stops.append(order.restaurant_pos)
                stops.append(order.customer_pos)
        return stops

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def move(self) -> list[dict[str, Any]]:
        """Advance the rider by one tick.

        Handles the idle → picking up transition when an order is present,
        moves up to ``speed`` units toward the current target (horizontal
        first, then vertical), and performs the picking up → delivering and
        delivering → idle (or next order) transitions on arrival. Leftover
        movement carries over into the next leg of the same tick.

        Returns:
            Log entries generated during this tick.
        """
        events: list[dict[str, Any]] = []
        if not self.orders:
            self.state = STATE_IDLE
            return events

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self.orders[0].set_status(ORDER_PICKING_UP)
            events.append(self._record("accepted_order", self.orders[0].id))

        budget = self.speed
        while self.orders:
            target = self.current_target()
            if target is None:  # pragma: no cover - guarded by the check above
                break
            if (self.x, self.y) != target:
                if budget <= 0:
                    break
                budget = self._step_toward(target, budget)
                self.special_case = PathPlanner.is_special_location(self.x, self.y)
                if (self.x, self.y) != target:
                    break
            events.extend(self._handle_arrival())
        return events

    def _step_toward(self, target: tuple[int, int], budget: int) -> int:
        """Move up to ``budget`` units toward ``target``, horizontal first.

        Args:
            target: Destination position.
            budget: Remaining movement units this tick.

        Returns:
            The budget left after moving.
        """
        tx, ty = target
        while budget > 0 and (self.x, self.y) != (tx, ty):
            if self.x != tx:
                self.x += _sign(tx - self.x)
            else:
                self.y += _sign(ty - self.y)
            budget -= 1
            self.distance_traveled += 1
        return budget

    def _handle_arrival(self) -> list[dict[str, Any]]:
        """Process arrival at the current target and return new log entries."""
        events: list[dict[str, Any]] = []
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.set_status(ORDER_DELIVERING)
            events.append(self._record("arrived_at_merchant", order.id))
            return events

        # Delivery complete
        self.orders.pop(0)
        order.complete(_now(), self.rider_id)
        self.completed_orders += 1
        events.append(self._record("delivered_to_customer", order.id))
        logger.info("Rider #%d delivered order #%d", self.rider_id, order.id)

        if self.orders:
            self.state = STATE_PICKING_UP
            self.orders[0].set_status(ORDER_PICKING_UP)
            events.append(self._record("accepted_order", self.orders[0].id))
        else:
            self.state = STATE_IDLE
            self.special_case = PathPlanner.is_special_location(self.x, self.y)
        return events

    def recover(self) -> None:
        """Restore a consistent state after an unexpected error.

        Clamps the position into the map, resets an orderless rider to idle,
        and ensures a rider with orders is not idle.
        """
        self.x = min(max(int(self.x), 0), MAP_SIZE)
        self.y = min(max(int(self.y), 0), MAP_SIZE)
        if not self.orders:
            self.state = STATE_IDLE
        elif self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
        self.special_case = PathPlanner.is_special_location(self.x, self.y)
        logger.warning("Rider #%d state recovered", self.rider_id)

    def _record(self, event: str, order_id: int | None) -> dict[str, Any]:
        """Append a status-change entry to the rider's log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID or None.

        Returns:
            The created log entry.
        """
        entry: dict[str, Any] = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "time": _now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > MAX_RIDER_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_RIDER_LOG_ENTRIES]
        logger.debug("Rider #%d event %s order=%s", self.rider_id, event, order_id)
        return entry
