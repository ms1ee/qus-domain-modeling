"""System-level resource management: funds, rider pool and simulation tick."""

import logging

import config
import globalvar
from order_model import ORDER_ASSIGNED, ORDER_PENDING, find_rider
from rider import STATE_IDLE, STATE_PICKING_UP, Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise all global system parameters to their defaults.

    Sets funds to 1000, an empty rider list, rider ID counter 0,
    running state True and tick 0.
    """
    globalvar._init()
    globalvar.set_value("system_running", True)
    logger.info("System initialised with funds %s", config.INITIAL_FUNDS)


class SystemManager:
    """Core manager for funds, the rider pool, system state and the tick loop."""

    def __init__(self):
        """Create a manager; initialises globals if they were never set up."""
        if globalvar.get_value("riders") is None:
            init_system()

    # ------------------------------------------------------------------
    # Funds and state
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("system_funds")

    def add_funds(self, amount):
        """Add ``amount`` (may be negative) to the system funds."""
        globalvar.set_value("system_funds", self.funds + int(amount))

    @property
    def tick_count(self):
        """Current simulation tick."""
        return globalvar.get_value("tick") or 0

    @property
    def running(self):
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("system_running"))

    def shutdown(self):
        """Mark the system as stopped."""
        globalvar.set_value("system_running", False)
        logger.info("System shutdown requested")

    # ------------------------------------------------------------------
    # Rider pool
    # ------------------------------------------------------------------
    @property
    def riders(self):
        """The dynamic list of riders."""
        return globalvar.get_value("riders")

    def idle_riders(self):
        """Return riders whose state is idle."""
        return [rider for rider in self.riders if rider.state == STATE_IDLE]

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        return find_rider(rider_id)

    def recruit_rider(self):
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            Rider: The newly created rider.
        """
        counter = (globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        self.add_funds(-config.RECRUIT_COST)
        logger.info("Recruited rider #%d (cost %d)", counter, config.RECRUIT_COST)
        return rider

    def maybe_recruit(self, pending_count):
        """Recruit a rider if funds allow and pending orders exceed idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            Rider | None: The new rider, or None if no recruitment happened.
        """
        idle = len(self.idle_riders())
        if self.funds >= config.RECRUIT_FUND_THRESHOLD and pending_count > idle:
            return self.recruit_rider()
        return None

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self):
        """Advance the simulation by one unit of time.

        Every rider moves once. Each rider sees the positions of other busy
        riders so it can yield at shared points.

        Returns:
            int: The new tick value.
        """
        new_tick = self.tick_count + 1
        globalvar.set_value("tick", new_tick)
        riders = self.riders
        for rider in riders:
            occupied = [
                other.position
                for other in riders
                if other is not rider and other.state != STATE_IDLE
            ]
            rider.move(occupied)
        return new_tick

    def check_consistency(self, repair=True):
        """Check system state invariants and optionally repair them.

        Args:
            repair: When True, fix inconsistencies in place.

        Returns:
            list[str]: Human-readable descriptions of problems found.
        """
        problems = []

        if not isinstance(self.funds, int):
            problems.append("system funds is not an integer")
            if repair:
                globalvar.set_value("system_funds", int(self.funds or 0))

        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                problems.append(f"duplicate rider id #{rider.rider_id}")
            seen_ids.add(rider.rider_id)

            active = rider.active_order()
            if rider.state != STATE_IDLE and active is None:
                problems.append(f"rider #{rider.rider_id} busy without active order")
                if repair:
                    rider.state = STATE_IDLE
            elif rider.state == STATE_IDLE and active is not None:
                problems.append(f"rider #{rider.rider_id} idle with active order")
                if repair:
                    rider.state = STATE_PICKING_UP

        for order in globalvar.get_value("orders") or []:
            if order.status == ORDER_ASSIGNED and find_rider(order.rider_id) is None:
                problems.append(f"order #{order.id} assigned to missing rider")
                if repair:
                    order.status = ORDER_PENDING
                    order.rider_id = None

        for problem in problems:
            logger.warning("Consistency check: %s", problem)
        return problems
