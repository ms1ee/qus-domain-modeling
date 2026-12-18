"""System-level management: funds, rider recruitment, tick loop and checks."""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from order_model import MAP_SIZE
from rider import IDLE, PICKING_UP, Rider

logger = logging.getLogger(__name__)

DEFAULT_PARAMS: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_threshold": 300,
    "rider_speed": 10,
    "rider_spawn": [435, 385],
    "max_ticks": 10000,
    "history_length": 100,
}


def init_system() -> None:
    """Initialise the global state with the PRD defaults.

    Sets funds=1000, empty rider list, rider ID counter=0, running=True and
    simulated time=0.
    """
    globalvar._init()
    logger.info("System state initialised")


class SystemManager:
    """Coordinates funds, riders, orders and the main simulation loop."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Initialise global state and the order manager.

        Args:
            config: Optional overrides for DEFAULT_PARAMS.
        """
        self.config: Dict[str, Any] = {**DEFAULT_PARAMS, **(config or {})}
        init_system()
        globalvar.set_value("funds", int(self.config["initial_funds"]))
        self.orders = OrderManager()

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """Current system funds."""
        return globalvar.get_value("funds", 0)

    def _add_funds(self, delta: int) -> None:
        """Adjust system funds by ``delta`` (may be negative)."""
        globalvar.set_value("funds", self.funds + delta)

    @property
    def time(self) -> int:
        """Current simulated tick."""
        return globalvar.get_value("time", 0)

    def riders(self) -> List[Rider]:
        """Return the rider list held in the global store."""
        return globalvar.get_value("riders", [])

    def idle_riders(self) -> List[Rider]:
        """Return riders in the idle state."""
        return [r for r in self.riders() if r.state == IDLE]

    def find_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        return next((r for r in self.riders() if r.rider_id == rider_id), None)

    # ------------------------------------------------------------------ #
    # Recruitment and dispatch
    # ------------------------------------------------------------------ #
    def create_rider(self) -> Rider:
        """Create a new idle rider at the spawn point with a unique ID.

        Returns:
            The newly created Rider (funds are not changed here).
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        spawn_x, spawn_y = self.config["rider_spawn"]
        rider = Rider(counter, speed=int(self.config["rider_speed"]),
                      x=int(spawn_x), y=int(spawn_y))
        self.riders().append(rider)
        logger.info("Rider %d recruited", counter)
        return rider

    def should_recruit(self) -> bool:
        """Return True if a new rider should be recruited.

        Condition: funds >= threshold and pending orders > idle riders.
        """
        pending = len(self.orders.pending_orders())
        return (
            self.funds >= self.config["recruit_threshold"]
            and pending > len(self.idle_riders())
        )

    def dispatch(self) -> List[Rider]:
        """Recruit riders while needed, then assign pending orders.

        Returns:
            Riders recruited during this call.
        """
        new_riders: List[Rider] = []
        while self.should_recruit():
            rider = self.create_rider()
            self._add_funds(-int(self.config["recruit_cost"]))
            new_riders.append(rider)
        self.orders.assign_pending()
        return new_riders

    # ------------------------------------------------------------------ #
    # Simulation loop
    # ------------------------------------------------------------------ #
    def tick(self) -> None:
        """Advance the simulation by one unit of time."""
        globalvar.set_value("time", self.time + 1)
        for rider in list(self.riders()):
            rider.move()
        self.orders.prune_completed()
        self.dispatch()

    def run_until_completed(self, order: Any, max_ticks: int) -> int:
        """Run ticks until ``order`` is completed.

        Args:
            order: The order to watch.
            max_ticks: Safety limit on the number of ticks.

        Returns:
            Number of ticks executed.

        Raises:
            RuntimeError: If the order is not completed within ``max_ticks``.
        """
        ticks = 0
        while order.status != "completed" and ticks < max_ticks:
            self.tick()
            ticks += 1
        if order.status != "completed":
            raise RuntimeError(
                f"order {order.id} not completed after {max_ticks} ticks"
            )
        return ticks

    # ------------------------------------------------------------------ #
    # Consistency checks and recovery
    # ------------------------------------------------------------------ #
    def check_consistency(self) -> List[str]:
        """Check the system state and return a list of problems found."""
        issues: List[str] = []
        if not isinstance(self.funds, int):
            issues.append("system funds is not an integer")
        seen = set()
        for rider in self.riders():
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state == IDLE and rider.orders:
                issues.append(f"rider {rider.rider_id} is idle but has orders")
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} listed by rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}"
                    )
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(f"rider {rider.rider_id} is outside the map")
        return issues

    def recover(self) -> List[str]:
        """Repair inconsistent state and return a description of each fix."""
        fixes: List[str] = []
        for rider in self.riders():
            cleaned = []
            for order in rider.orders:
                if order.status == "completed" or order.rider_id != rider.rider_id:
                    fixes.append(f"removed order {order.id} from rider {rider.rider_id}")
                    continue
                cleaned.append(order)
            rider.orders = cleaned
            if rider.state == IDLE and rider.orders:
                rider.state = PICKING_UP
                fixes.append(f"rider {rider.rider_id} set to picking up")
            if rider.state != IDLE and not rider.orders:
                rider.state = IDLE
                fixes.append(f"rider {rider.rider_id} set to idle")
            rider.x = min(max(rider.x, 0), MAP_SIZE)
            rider.y = min(max(rider.y, 0), MAP_SIZE)
            rider.sync_order_status()
        return fixes
