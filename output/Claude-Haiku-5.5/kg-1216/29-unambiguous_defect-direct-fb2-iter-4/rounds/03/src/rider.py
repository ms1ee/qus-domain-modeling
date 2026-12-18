"""Rider model: state machine, movement along the grid and event logging.

Rider states: 0 idle, 1 picking up (heading to the restaurant), 2 delivering
(heading to the customer). Orders are assigned by appending them to
``rider.orders``; the rider accepts them during ``move()``.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import CELL_SIZE, MAP_SIZE, PathPlanner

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
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

# Deterministic defaults. The centre of grid cell (4, 4) per the PRD formula
# center = (grid // 100) * 100 + 50, i.e. the middle of the map.
DEFAULT_START_POSITION = (450, 450)
DEFAULT_SPEED = 10
_MAX_ARRIVAL_CHAIN = 4


class Rider:
    """A delivery rider moving along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active one.
        special_case: True when the target is directly above/below/beside.
        route: Remaining waypoints to the current target.
        log: Dict entries describing every status change.
    """

    def __init__(
        self,
        rider_id: int,
        x: Optional[int] = None,
        y: Optional[int] = None,
        speed: Optional[int] = None,
    ) -> None:
        """Create a rider at a starting point on the map.

        Args:
            rider_id: Unique identifier.
            x: Optional starting x (0-800); default 450.
            y: Optional starting y (0-800); default 450.
            speed: Optional speed in units/tick; default 10.

        Raises:
            ValueError: If the position is outside the map or speed is invalid.
        """
        if x is None or y is None:
            x, y = DEFAULT_START_POSITION
        x, y = int(x), int(y)
        if not PathPlanner.in_bounds(x, y):
            raise ValueError(f"Rider start position ({x}, {y}) is outside the map.")
        if speed is None:
            speed = DEFAULT_SPEED
        if int(speed) <= 0:
            raise ValueError("Rider speed must be positive.")
        self._planner = PathPlanner()
        self.rider_id = int(rider_id)
        self.x = x
        self.y = y
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.route: List[Tuple[int, int]] = []
        self.log: List[Dict[str, Any]] = []
        self._accepted_ids = set()
        self._record(EVENT_SPAWN, None)

    # ------------------------------------------------------------------ #
    # Properties and helpers
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> Tuple[int, int]:
        """tuple[int, int]: Current (x, y) position."""
        return self.x, self.y

    @property
    def state_name(self) -> str:
        """str: Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served.

        Returns:
            Order or None: ``orders[0]`` if any order is assigned.
        """
        return self.orders[0] if self.orders else None

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the rider for JSON snapshots.

        Returns:
            dict: Rider attributes and log entries.
        """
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

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log.

        Args:
            event: Event name (see module constants).
            order_id: Related order ID, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": int(globalvar.get_value("tick", 0) or 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    def _set_idle(self) -> None:
        """Return the rider to the idle state and clear its route."""
        self.state = STATE_IDLE
        self.route = []
        self.special_case = False

    def _is_blocked(self, nx: int, ny: int) -> bool:
        """Check whether a lower-ID active rider occupies the next point.

        Lower-ID riders have priority, so the lowest active rider never waits
        and the system cannot deadlock.

        Args:
            nx: Candidate x.
            ny: Candidate y.

        Returns:
            bool: True if movement must wait this tick.
        """
        for other in globalvar.get_value("riders", []) or []:
            if other is self:
                continue
            if (
                other.rider_id < self.rider_id
                and other.state != STATE_IDLE
                and (other.x, other.y) == (nx, ny)
            ):
                return True
        return False

    # ------------------------------------------------------------------ #
    # Order handling
    # ------------------------------------------------------------------ #
    def _register_new_orders(self) -> None:
        """Log an ``accepted_order`` event for each newly assigned order."""
        for order in self.orders:
            if order.id not in self._accepted_ids:
                self._accepted_ids.add(order.id)
                self._record(EVENT_ACCEPTED, order.id)

    def _start_next_order(self, tick: int) -> None:
        """Start picking up ``orders[0]``, or go idle if there is none.

        Args:
            tick: Current simulated time.
        """
        if not self.orders:
            self._set_idle()
            return
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.mark_picking_up(tick)
        self.route = self._planner.build_route(self.position, order.res_pos)
        self.special_case = PathPlanner.is_aligned(self.position, order.res_pos)

    def _arrive_at_merchant(self, order: Any, tick: int) -> None:
        """Handle arrival at the restaurant and head to the customer.

        Args:
            order: The order being picked up.
            tick: Current simulated time.
        """
        self._record(EVENT_ARRIVED_MERCHANT, order.id)
        self.state = STATE_DELIVERING
        order.mark_delivering(tick)
        self.route = self._planner.build_route(self.position, order.cus_pos)
        self.special_case = PathPlanner.is_aligned(self.position, order.cus_pos)

    def _deliver(self, order: Any, tick: int) -> None:
        """Complete delivery, release the order and credit system funds.

        Args:
            order: The order delivered to the customer.
            tick: Current simulated time.
        """
        order.complete(tick)
        self._record(EVENT_DELIVERED, order.id)
        self.orders.remove(order)
        self._accepted_ids.discard(order.id)
        funds = int(globalvar.get_value("funds", 0) or 0)
        globalvar.set_value("funds", funds + int(order.fee))
        active = globalvar.get_value("orders")
        if isinstance(active, list) and order in active:
            active.remove(order)
        history = globalvar.get_value("order_history")
        if isinstance(history, list):
            history.append(order)
        self._start_next_order(tick)

    def _handle_arrivals(self, tick: int) -> None:
        """Process arrivals at the current target, possibly chaining stops.

        Args:
            tick: Current simulated time.
        """
        chain = 0
        while (
            not self.route
            and self.state in (STATE_PICKING_UP, STATE_DELIVERING)
            and chain < _MAX_ARRIVAL_CHAIN
        ):
            chain += 1
            order = self.current_order()
            if order is None:
                self._set_idle()
                break
            if self.state == STATE_PICKING_UP:
                self._arrive_at_merchant(order, tick)
            else:
                self._deliver(order, tick)

    # ------------------------------------------------------------------ #
    # Movement
    # ------------------------------------------------------------------ #
    def _advance(self) -> None:
        """Spend this tick's speed budget moving along the route."""
        budget = self.speed
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            if self.x != tx and self.y != ty:
                # Defensive: insert a street-aligned corner.
                corner = (tx, self.y) if self.y % CELL_SIZE == 0 else (self.x, ty)
                self.route.insert(0, corner)
                continue
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)
                continue
            if self.x != tx:
                step = min(budget, abs(tx - self.x))
                direction = 1 if tx > self.x else -1
                nx, ny = self.x + direction * step, self.y
            else:
                step = min(budget, abs(ty - self.y))
                direction = 1 if ty > self.y else -1
                nx, ny = self.x, self.y + direction * step
            if self._is_blocked(nx, ny):
                break
            self.x, self.y = nx, ny
            budget -= step
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)

    def move(self) -> None:
        """Advance this rider by one tick.

        Accepts newly assigned orders (logging ``accepted_order`` and moving
        from idle to picking up), moves along the grid, and handles arrival
        at the restaurant and at the customer.

        Returns:
            None
        """
        tick = int(globalvar.get_value("tick", 0) or 0)
        self._register_new_orders()
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._start_next_order(tick)
        if self.state == STATE_IDLE:
            return
        self._advance()
        self._handle_arrivals(tick)

    # ------------------------------------------------------------------ #
    # Recovery
    # ------------------------------------------------------------------ #
    def repair(self) -> List[str]:
        """Bring the rider's state back into a consistent configuration.

        Idle riders may rest anywhere on the map. A busy rider with no
        remaining route that is off every street is snapped back onto the
        nearest street.

        Returns:
            list[str]: Descriptions of repairs performed (empty if none).
        """
        issues: List[str] = []
        tick = int(globalvar.get_value("tick", 0) or 0)
        if self.state not in (STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING):
            issues.append(f"rider {self.rider_id} had invalid state {self.state}")
            self._set_idle()
        if not PathPlanner.in_bounds(self.x, self.y):
            issues.append(f"rider {self.rider_id} was outside the map")
            self.x = max(0, min(MAP_SIZE, self.x))
            self.y = max(0, min(MAP_SIZE, self.y))
        if (
            self.state != STATE_IDLE
            and not self.route
            and not PathPlanner.is_road(self.x, self.y)
        ):
            issues.append(f"rider {self.rider_id} was off-road at ({self.x}, {self.y})")
            self.x = PathPlanner.snap_coordinate(self.x)
            if not PathPlanner.is_road(self.x, self.y):
                self.y = PathPlanner.snap_coordinate(self.y)
        if self.state == STATE_IDLE and self.orders:
            issues.append(f"rider {self.rider_id} was idle with orders; restarting")
            self._start_next_order(tick)
        elif self.state != STATE_IDLE and not self.orders:
            issues.append(f"rider {self.rider_id} was busy without orders; idled")
            self._set_idle()
        elif self.state != STATE_IDLE and not self.route:
            target = (
                self.current_order().res_pos
                if self.state == STATE_PICKING_UP
                else self.current_order().cus_pos
            )
            issues.append(f"rider {self.rider_id} had no route; rebuilt")
            self.route = self._planner.build_route(self.position, target)
        return issues
