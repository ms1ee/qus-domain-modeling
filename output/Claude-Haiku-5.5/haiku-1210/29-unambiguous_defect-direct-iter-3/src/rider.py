"""Rider model: state machine, grid movement, and per-rider event log."""

import logging
import random

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider moving along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current intersection coordinates.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first entry is the active order.
        special_case: True when the rider is waiting or detouring.
        wait_ticks: Consecutive ticks spent blocked.
        log: List of event dicts with keys "event", "order_id", "tick",
            "x", "y" and "state".
    """

    def __init__(self, rider_id):
        """Create a rider on a free street intersection.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.speed = random.choice(config.SPEED_OPTIONS)
        self.state = config.STATE_IDLE
        self.orders = []
        self.special_case = False
        self.wait_ticks = 0
        self.log = []
        self.x, self.y = self._choose_spawn_point()
        self._record("spawn", None)

    @property
    def position(self):
        """Current position as an (x, y) tuple."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human-readable state label."""
        return config.STATE_NAMES.get(self.state, "Unknown")

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state_name}, orders={len(self.orders)})")

    def _other_riders(self):
        """Return all registered riders except this one."""
        riders = globalvar.get_value("riders") or []
        return [r for r in riders if r is not self]

    def _choose_spawn_point(self):
        """Pick a random street intersection not occupied by another rider."""
        occupied = {r.position for r in self._other_riders()}
        nodes = _PLANNER.all_nodes()
        free = [node for node in nodes if node not in occupied]
        return random.choice(free or nodes)

    @staticmethod
    def _current_tick():
        """Return the global simulated time."""
        return globalvar.get_value("tick") or 0

    def _record(self, event, order_id):
        """Append a status-change entry to the rider's log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": self._current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state_name,
        })

    def _activate_next_order(self):
        """Start picking up the order at the head of the order list."""
        order = self.orders[0]
        self.state = config.STATE_PICKING_UP
        self.wait_ticks = 0
        self._record("accepted_order", order.id)

    def _choose_next_node(self, target):
        """Choose the next intersection toward ``target``.

        Riders avoid intersections occupied by other riders. If a rider has
        been blocked for ``STALL_LIMIT`` ticks, it ignores congestion for one
        step to break potential deadlocks and marks ``special_case``.

        Returns:
            tuple | None: The next intersection, or None to wait.
        """
        occupied = {r.position for r in self._other_riders()}
        nxt = _PLANNER.next_step(self.position, target, blocked=occupied)
        if nxt is not None:
            return nxt
        if self.wait_ticks >= config.STALL_LIMIT:
            logger.warning("Rider %s breaking possible deadlock at %s",
                           self.rider_id, self.position)
            nxt = _PLANNER.next_step(self.position, target)
            if nxt is not None:
                self.special_case = True
            return nxt
        return None

    def move(self):
        """Advance the rider by one tick.

        The rider spends its speed budget walking along streets. State
        transitions happen when the active target is reached:

        * Idle with orders -> Picking up ("accepted_order").
        * Picking up at restaurant -> Delivering ("arrived_at_merchant").
        * Delivering at customer -> next order or Idle
          ("delivered_to_customer").
        """
        self.special_case = False
        if self.state == config.STATE_IDLE and self.orders:
            self._activate_next_order()
        if not self.orders:
            self.state = config.STATE_IDLE
            self.wait_ticks = 0
            return

        budget = self.speed
        guard = 0
        while self.orders and guard < 100:
            guard += 1
            order = self.orders[0]
            if self.state == config.STATE_PICKING_UP:
                target = order.res_pos
            else:
                target = order.cus_pos

            if self.position == target:
                if self.state == config.STATE_PICKING_UP:
                    self.state = config.STATE_DELIVERING
                    order.mark_picked_up(self._current_tick())
                    self._record("arrived_at_merchant", order.id)
                else:
                    self._record("delivered_to_customer", order.id)
                    order.complete(self._current_tick())
                    self.orders.pop(0)
                    self.wait_ticks = 0
                    if self.orders:
                        self._activate_next_order()
                    else:
                        self.state = config.STATE_IDLE
                continue

            if budget < config.CELL_SIZE:
                break
            nxt = self._choose_next_node(target)
            if nxt is None:
                self.special_case = True
                self.wait_ticks += 1
                break
            self.x, self.y = nxt
            budget -= config.CELL_SIZE
            self.wait_ticks = 0

        if not self.orders:
            self.state = config.STATE_IDLE
