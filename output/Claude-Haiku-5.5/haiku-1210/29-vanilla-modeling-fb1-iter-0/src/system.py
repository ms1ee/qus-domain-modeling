"""System manager: funds, rider recruitment, simulation ticks and dispatch."""

import logging
from typing import List, Optional, Sequence, Tuple

import globalvar
from order import OrderManager
from order_model import ASSIGNED, PENDING, Order
from rider import IDLE, Rider

LOGGER = logging.getLogger(__name__)


def init_system() -> "SystemManager":
    """Initialise global parameters and return the system manager.

    Sets funds to 1000, an empty rider list, rider ID counter to 0, the
    running state to True and the simulated time to 0.

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    LOGGER.info("System initialised")
    return SystemManager()


class SystemManager:
    """Manages funds, riders, orders and the simulation clock."""

    def __init__(self) -> None:
        """Create the manager and its order manager."""
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Return the current system funds."""
        return int(globalvar.get_value("funds", 0))

    @property
    def time(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("simulated_time", 0))

    def riders(self) -> List[Rider]:
        """Return the list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def find_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID or None."""
        return next((r for r in self.riders() if r.rider_id == rider_id), None)

    def idle_riders(self) -> List[Rider]:
        """Return riders that are idle and have no assigned orders."""
        return [r for r in self.riders() if r.is_idle()]

    def is_running(self) -> bool:
        """Return the running state of the main loop."""
        return bool(globalvar.get_value("running_state", True))

    def stop(self) -> None:
        """Request the main loop to stop."""
        globalvar.set_value("running_state", False)

    # ------------------------------------------------------------------
    # Rider recruitment
    # ------------------------------------------------------------------
    def create_rider(self) -> Rider:
        """Recruit a new rider, deduct the recruitment cost and return it.

        The Rider constructor registers the rider in the global list.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        if not any(r is rider for r in self.riders()):
            self.riders().append(rider)
        cost = int(globalvar.get_value("recruit_cost", 300))
        globalvar.set_value("funds", self.funds - cost)
        LOGGER.info("Recruited rider %s (funds now %s)", counter, self.funds)
        return rider

    def recruit_if_needed(self) -> List[Rider]:
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Returns:
            List of newly created riders.
        """
        created: List[Rider] = []
        threshold = int(globalvar.get_value("recruit_threshold", 300))
        while (
            self.funds >= threshold
            and len(self.order_manager.pending_orders()) > len(self.idle_riders())
        ):
            created.append(self.create_rider())
        return created

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def submit_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create an order, recruit if necessary and dispatch it.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Returns:
            The created Order (status ``assigned`` if a rider was found).
        """
        order = self.order_manager.create_order(
            (res_pos[0], res_pos[1]), (cus_pos[0], cus_pos[1])
        )
        self.recruit_if_needed()
        self.order_manager.assign_pending()
        return order

    def dispatch_summary(self) -> Tuple[int, int]:
        """Return ``(pending_count, idle_count)``."""
        return len(self.order_manager.pending_orders()), len(self.idle_riders())

    # ------------------------------------------------------------------
    # Simulation loop
    # ------------------------------------------------------------------
    def tick(self, count: int = 1) -> None:
        """Advance the simulation by ``count`` ticks.

        Each tick advances the clock, moves every rider, dispatches pending
        orders, recruits riders when needed and runs consistency checks.

        Args:
            count: Number of ticks to simulate.
        """
        for _ in range(max(0, int(count))):
            globalvar.set_value("simulated_time", self.time + 1)
            for rider in list(self.riders()):
                try:
                    rider.move()
                except Exception:  # pragma: no cover - defensive recovery
                    LOGGER.exception("Rider %s failed to move", rider.rider_id)
            self.check_consistency()
            self.order_manager.assign_pending()
            self.recruit_if_needed()

    # ------------------------------------------------------------------
    # Consistency and recovery
    # ------------------------------------------------------------------
    def check_consistency(self) -> List[str]:
        """Detect and repair inconsistent rider and order states.

        Repairs performed:
            * Rider not idle but without orders is reset to idle.
            * Assigned order not held by any rider is returned to pending.
            * Completed order still held by a rider is removed from it.

        Returns:
            Human-readable descriptions of the repairs made.
        """
        fixes: List[str] = []
        riders = self.riders()

        for rider in riders:
            if rider.state != IDLE and not rider.orders:
                rider.state = IDLE
                rider.path = []
                rider.target = None
                fixes.append(f"rider {rider.rider_id} reset to idle")
            before = len(rider.orders)
            rider.orders[:] = [o for o in rider.orders if o.status != "completed"]
            if len(rider.orders) != before:
                fixes.append(f"rider {rider.rider_id} dropped completed orders")

        held = {o.id for r in riders for o in r.orders}
        for order in self.order_manager.all_orders():
            if order.status == ASSIGNED and order.id not in held:
                order.status = PENDING
                order.rider_id = None
                fixes.append(f"order {order.id} returned to pending")

        for fix in fixes:
            LOGGER.warning("Consistency repair: %s", fix)
        return fixes
