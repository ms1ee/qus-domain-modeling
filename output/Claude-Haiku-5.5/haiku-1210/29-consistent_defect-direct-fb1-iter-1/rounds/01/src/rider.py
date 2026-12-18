"""Rider entity: state machine, street-following movement and event log.

Rider states:
    0 (IDLE)        available for new orders
    1 (PICKING_UP)  en route to the restaurant
    2 (DELIVERING)  en route to the customer

Transitions:
    IDLE -> PICKING_UP      when an order is assigned (accepted)
    PICKING_UP -> DELIVERING on arrival at the restaurant
    DELIVERING -> PICKING_UP when a delivery completes and more orders wait
    DELIVERING -> IDLE       when a delivery completes and no orders wait

An order is assigned to a rider by appending it to ``rider.orders``. The rider
detects newly appended orders on its next ``move()`` (or immediately when
``accept_order()`` is used) and logs an "accepted_order" event for each.
"""

import logging
from typing import Any, Dict, List, Optional, Set

import globalvar
from path_planner import PathPlanner, manhattan

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_SPEED = 20
DEFAULT_MAX_WAIT_TICKS = 3
_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves on the street grid and serves orders."""

    def __init__(self, rider_id: int, x: int = 400, y: int = 400,
                 speed: int = DEFAULT_SPEED) -> None:
        """Create a rider and record its spawn event.

        Args:
            rider_id: Unique rider identifier.
            x: Initial x coordinate (default 400, a road intersection).
            y: Initial y coordinate (default 400, a road intersection).
            speed: Movement speed in units per tick.
        """
        self.rider_id = rider_id
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = IDLE
        self.orders: List[Any] = []
        self.current_order: Optional[Any] = None
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled = 0
        self._wait_ticks = 0
        self._accepted_ids: Set[int] = set()
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Properties and helpers
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> tuple:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def active_orders(self) -> List[Any]:
        """Return orders that are assigned but not yet completed."""
        return [o for o in self.orders if o.status != "completed"]

    @property
    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "time": globalvar.get_tick(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s: %s order=%s at (%s,%s)",
                     self.rider_id, event, order_id, self.x, self.y)

    @staticmethod
    def _max_wait_ticks() -> int:
        """Return how many blocked ticks are allowed before deadlock breaking."""
        cfg = globalvar.get_value("config") or {}
        value = cfg.get("max_wait_ticks", DEFAULT_MAX_WAIT_TICKS)
        return value if isinstance(value, int) and value >= 0 else DEFAULT_MAX_WAIT_TICKS

    def _occupied_by_others(self) -> set:
        """Return positions of other busy riders (used for conflict avoidance)."""
        riders = globalvar.get_value("riders") or []
        return {(r.x, r.y) for r in riders if r is not self and r.state != IDLE}

    def _move_to(self, nx: int, ny: int) -> None:
        """Set a new position and accumulate travelled distance."""
        self.distance_travelled += abs(nx - self.x) + abs(ny - self.y)
        self.x, self.y = nx, ny

    # ------------------------------------------------------------------ #
    # Order handling and state transitions
    # ------------------------------------------------------------------ #
    def _sync_orders(self) -> None:
        """Detect orders appended to ``self.orders`` and accept them.

        Each newly seen order is marked assigned (if it is still "created"),
        an "accepted_order" event is logged once, and an idle rider starts
        serving it.
        """
        for order in self.orders:
            if order.id in self._accepted_ids:
                continue
            self._accepted_ids.add(order.id)
            if order.status == "created":
                order.assign_to(self.rider_id)
            self._record("accepted_order", order.id)
        if self.current_order is None:
            self._start_next_order()

    def accept_order(self, order: Any) -> None:
        """Assign an order to this rider.

        The order is appended to ``self.orders``; the acceptance is logged and
        an idle rider immediately starts picking up the order.

        Args:
            order: An order_model.Order instance.
        """
        if order in self.orders:
            return
        self.orders.append(order)
        self._sync_orders()

    def _start_next_order(self) -> None:
        """Select the next assigned order (nearest restaurant first) and set state.

        Multi-destination optimisation: among waiting orders the rider serves
        the one whose restaurant is closest to its current position.
        """
        candidates = [o for o in self.orders
                      if o.status in ("created", "assigned")]
        if not candidates:
            self.current_order = None
            self.state = IDLE
            self.special_case = False
            return
        chosen = min(candidates, key=lambda o: manhattan(self.position, o.res_pos))
        self.current_order = chosen
        self.state = PICKING_UP
        chosen.mark_picking_up()
        logger.debug("rider %s starts order %s", self.rider_id, chosen.id)

    def _check_arrival(self) -> None:
        """Process pickup and delivery arrivals at the current position."""
        order = self.current_order
        if order is None:
            return
        if self.state in (IDLE, PICKING_UP) and self.position == order.res_pos:
            self.state = DELIVERING
            order.mark_picked_up(globalvar.get_tick())
            self._record("arrived_at_merchant", order.id)
        elif self.state == DELIVERING and self.position == order.cus_pos:
            order.mark_completed(globalvar.get_tick())
            self._record("delivered_to_customer", order.id)
            self.current_order = None
            self._start_next_order()

    # ------------------------------------------------------------------ #
    # Movement
    # ------------------------------------------------------------------ #
    def move(self) -> None:
        """Advance the rider by one tick.

        Accepts newly appended orders, handles pickup/delivery transitions,
        moves along streets toward the current target, and avoids conflicts
        with other busy riders. A rider blocked for too long forces a move
        (deadlock breaking) and sets ``special_case``.
        """
        self._sync_orders()
        if self.current_order is None:
            self.special_case = False
            return
        if self.state == IDLE:
            self.state = PICKING_UP
        self._check_arrival()
        if self.current_order is None:
            return
        target = (self.current_order.cus_pos if self.state == DELIVERING
                  else self.current_order.res_pos)
        if self.position != target:
            self._advance(target)
        self._check_arrival()

    def _advance(self, target: tuple) -> None:
        """Move one step toward target, avoiding occupied positions."""
        tx, ty = target
        occupied = self._occupied_by_others()
        moves = _PLANNER.candidate_moves(self.x, self.y, tx, ty, self.speed)
        if not moves:
            return
        for nx, ny in moves:
            if (nx, ny) not in occupied:
                self._move_to(nx, ny)
                self._wait_ticks = 0
                self.special_case = False
                return
        self._wait_ticks += 1
        if self._wait_ticks >= self._max_wait_ticks():
            logger.warning("rider %s breaking possible deadlock at (%s,%s)",
                           self.rider_id, self.x, self.y)
            self.special_case = True
            nx, ny = moves[0]
            self._move_to(nx, ny)
            self._wait_ticks = 0

    # ------------------------------------------------------------------ #
    # Recovery and serialisation
    # ------------------------------------------------------------------ #
    def repair_state(self) -> None:
        """Restore a consistent state after an unexpected error."""
        if self.current_order is not None and self.current_order.status == "completed":
            self.current_order = None
        if self.current_order is None:
            self._start_next_order()
        elif self.state == IDLE:
            self.state = PICKING_UP
        self._wait_ticks = 0

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
