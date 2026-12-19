"""Rider model: state machine, street-based movement and delivery log."""

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from order_model import Order
from path_planner import PathPlanner

# Rider state enumeration (PRD 2.1 / 3.2): 0 = idle, 1 = picking up, 2 = delivering.
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPEED = 10  # PRD 2.1 initial rider attribute (units/tick)
# Initial location: the grid-cell centre of the (400, 400) cell (PRD 3.4 rule
# center = (grid // 100) * 100 + 50).
START_POSITION = (450, 450)
MAX_WAIT_TICKS = 2

_DEFAULT_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position on the map.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Currently assigned, unfinished orders.
        completed_orders: Delivery history of finished orders.
        special_case: True when the rider is aligned with its target
            (directly above/below or beside it).
        log: Event entries with keys ``event``, ``order_id``, ``tick``,
            ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id: int, created_tick: int = 0,
                 speed: int = DEFAULT_SPEED, planner: Optional[PathPlanner] = None) -> None:
        """Create a rider at the start position.

        Args:
            rider_id: Unique identifier.
            created_tick: Tick at which the rider was recruited.
            speed: Movement speed in units per tick.
            planner: Optional path planner (a shared default is used if None).
        """
        self.rider_id: int = rider_id
        self.x: int = START_POSITION[0]
        self.y: int = START_POSITION[1]
        self.speed: int = int(speed)
        self.state: int = STATE_IDLE
        self.orders: List[Order] = []
        self.completed_orders: List[Order] = []
        self.special_case: bool = False
        self.path: List[Tuple[int, int]] = []
        self.current_order: Optional[Order] = None
        self.wait_ticks: int = 0
        self.log: List[Dict[str, Any]] = []
        self._planner: PathPlanner = planner or _DEFAULT_PLANNER
        self._record("spawn", None, created_tick)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @property
    def position(self) -> Tuple[int, int]:
        """Current position ``(x, y)``."""
        return self.x, self.y

    @property
    def location(self) -> Tuple[int, int]:
        """Current location ``(x, y)`` (alias of :attr:`position`)."""
        return self.x, self.y

    def active_orders(self) -> List[Order]:
        """Return assigned orders that are not yet completed."""
        return [o for o in self.orders if o.status != "completed"]

    def is_idle(self) -> bool:
        """Return True when the rider is idle and has no active orders."""
        return self.state == STATE_IDLE and not self.active_orders()

    def state_name(self) -> str:
        """Return a human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def move(self, tick: int = 0,
             occupied: Optional[Iterable[Sequence[int]]] = None) -> None:
        """Advance the rider by one tick.

        State transitions and their log entries happen here:
        idle -> picking up (``accepted_order``), picking up -> delivering
        (``arrived_at_merchant``) and delivering -> picking up / idle
        (``delivered_to_customer``).

        Conflict avoidance: if the destination of this tick is occupied by
        another rider, the rider waits, up to ``MAX_WAIT_TICKS`` ticks, after
        which it proceeds anyway to prevent deadlock.

        Args:
            tick: Current simulated time.
            occupied: Positions currently occupied by other riders.
        """
        if self.current_order is None:
            pending = self.active_orders()
            if not pending:
                self.state = STATE_IDLE
                return
            self._start_order(pending[0], tick)

        target = self._target()
        pos = (self.x, self.y)
        if pos == target:
            self._arrive(tick)
            return

        if not self.path or self.path[-1] != target:
            self.path = self._planner.build_path(pos, target)

        new_pos, remaining = self._planner.advance(pos, self.path, self.speed)
        occupied_set = {(int(p[0]), int(p[1])) for p in occupied} if occupied else set()
        if (new_pos != target and new_pos in occupied_set
                and self.wait_ticks < MAX_WAIT_TICKS):
            self.wait_ticks += 1
            return

        self.wait_ticks = 0
        self.x, self.y = new_pos
        self.path = remaining
        self.special_case = self.x == target[0] or self.y == target[1]
        if (self.x, self.y) == target:
            self._arrive(tick)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _target(self) -> Tuple[int, int]:
        """Return the current destination (restaurant or customer)."""
        if self.state == STATE_PICKING_UP:
            return self.current_order.res_pos
        return self.current_order.cus_pos

    def _start_order(self, order: Order, tick: int) -> None:
        """Begin working on ``order`` (idle/delivering -> picking up)."""
        self.current_order = order
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self.path = []
        self._record("accepted_order", order.id, tick)

    def _arrive(self, tick: int) -> None:
        """Handle arrival at the current destination."""
        order = self.current_order
        self.path = []
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id, tick)
        elif self.state == STATE_DELIVERING:
            order.complete(tick)
            self._record("delivered_to_customer", order.id, tick)
            # Move the finished order from the active list into delivery history.
            if order in self.orders:
                self.orders.remove(order)
            self.completed_orders.append(order)
            self.current_order = None
            self.special_case = False
            pending = self.active_orders()
            if pending:
                self._start_order(pending[0], tick)
            else:
                self.state = STATE_IDLE

    def _record(self, event: str, order_id: Optional[int], tick: int) -> None:
        """Append an event to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": tick,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
            "completed_orders": [o.id for o in self.completed_orders],
            "log": self.log,
        }
