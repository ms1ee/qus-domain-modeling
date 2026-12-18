"""System state and simulation control.

``SystemManager`` owns the funds, the rider list, the rider ID counter, the
running flag and the simulated clock. The values live in ``globalvar`` so
that every module sees the same state.
"""

import logging

import globalvar
from order import OrderManager
from rider import STATE_IDLE, STATE_PICKING_UP, Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RIDER_RECRUIT_COST = 300
RECRUIT_FUNDS_THRESHOLD = 300
MAX_TICKS_PER_ORDER = 2000


class SystemManager:
    """Core coordinator for riders, orders, funds and simulated time.

    Attributes:
        order_manager: The ``OrderManager`` that processes orders.
    """

    def __init__(self, order_manager: OrderManager = None) -> None:
        """Create a manager bound to the global state.

        Args:
            order_manager: Optional order manager; a new one is created when
                omitted.
        """
        self.order_manager = order_manager if order_manager is not None else OrderManager()

    # ----- global state accessors -------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def simulated_time(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("simulated_time", 0))

    @simulated_time.setter
    def simulated_time(self, value: int) -> None:
        globalvar.set_value("simulated_time", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    @running.setter
    def running(self, value: bool) -> None:
        globalvar.set_value("running", bool(value))

    @property
    def riders(self) -> list:
        """The shared rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    # ----- rider management -------------------------------------------
    def idle_rider_count(self) -> int:
        """Return the number of riders with no assigned orders."""
        return sum(1 for r in self.riders if r.state == STATE_IDLE and not r.orders)

    def find_rider(self, rider_id):
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented ID and add it to the list.

        Returns:
            The newly created ``Rider``.
        """
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %s", rider.rider_id)
        return rider

    def _should_recruit(self) -> bool:
        """Return True when a new rider should be recruited."""
        pending = len(self.order_manager.pending_orders())
        return self.funds >= RECRUIT_FUNDS_THRESHOLD and pending > self.idle_rider_count()

    def _recruit_if_needed(self) -> int:
        """Recruit riders while pending orders exceed idle riders and funds allow.

        Returns:
            Number of riders recruited.
        """
        recruited = 0
        while self._should_recruit():
            self.funds = self.funds - RIDER_RECRUIT_COST
            self.create_rider()
            recruited += 1
        return recruited

    # ----- orders ------------------------------------------------------
    def submit_order(self, res_pos, cus_pos):
        """Create an order, recruit riders if needed and try to assign it.

        Args:
            res_pos: Restaurant position ``(x, y)``.
            cus_pos: Customer position ``(x, y)``.

        Returns:
            Tuple ``(order, recruited_count)``.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        recruited = self._recruit_if_needed()
        self.order_manager.assign_pending_orders()
        return order, recruited

    def run_until_order_complete(self, order, max_ticks: int = MAX_TICKS_PER_ORDER) -> list:
        """Advance the simulation until the given order is delivered.

        Args:
            order: The order to follow.
            max_ticks: Safety limit on the number of ticks.

        Returns:
            List of ``(x, y)`` positions of the assigned rider, starting with
            its position before the first tick. Empty if the order has no
            rider.
        """
        if order.rider_id is None:
            return []
        rider = self.find_rider(order.rider_id)
        if rider is None:
            return []
        route = [(rider.x, rider.y)]
        ticks = 0
        while order.status != "completed" and ticks < max_ticks:
            self.tick()
            ticks += 1
            route.append((rider.x, rider.y))
        return route

    # ----- simulation loop --------------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Increments the clock, moves every rider, recruits riders when needed
        and assigns any pending orders. Errors in a single rider are logged
        and the rider is brought back to a consistent state.
        """
        self.simulated_time = self.simulated_time + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error moving rider %s; recovering", rider.rider_id)
                rider.state = STATE_PICKING_UP if rider.orders else STATE_IDLE
                rider.special_case = False
        self._recruit_if_needed()
        self.order_manager.assign_pending_orders()

    # ----- consistency -------------------------------------------------
    def check_consistency(self) -> list:
        """Check the internal state for inconsistencies.

        Returns:
            List of human-readable problem descriptions (empty when healthy).
        """
        issues = []
        if not isinstance(self.funds, int):
            issues.append("funds is not an integer")
        ids = [r.rider_id for r in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider IDs found")
        if ids and self.rider_id_counter < max(ids):
            issues.append("rider ID counter is behind existing riders")
        for rider in self.riders:
            if rider.state not in (0, 1, 2):
                issues.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} is held by rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}"
                    )
        return issues


def init_system() -> SystemManager:
    """Initialise global parameters and return a ready-to-use manager.

    Sets funds to 1000, the rider list to empty, the rider ID counter to 0,
    the running flag to True and the simulated time to 0.

    Returns:
        The initialised ``SystemManager``.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("simulated_time", 0)
    manager = SystemManager()
    globalvar.set_value("system", manager)
    return manager
