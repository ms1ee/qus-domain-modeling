"""System-level state: funds, rider recruitment, simulation ticks."""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from config import DEFAULT_CONFIG
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)


def init_system(config: Optional[Dict[str, Any]] = None) -> None:
    """Initialise the global variables used by the system.

    Args:
        config: Optional overrides for ``DEFAULT_CONFIG``.
    """
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update(config)
    cfg["recruit_cost"] = max(1, int(cfg["recruit_cost"]))
    globalvar._init()
    globalvar.set_value("config", cfg)
    globalvar.set_value("funds", int(cfg["initial_funds"]))
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("riders", [])


class SystemManager:
    """Manages funds, riders, recruitment and the simulation loop."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Initialise global state and read the active configuration."""
        init_system(config)
        self.config: Dict[str, Any] = globalvar.get_value("config")

    # ------------------------------------------------------------------ #
    # Funds and state
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    def add_funds(self, amount: int) -> None:
        """Add ``amount`` (may be negative) to the fund balance."""
        globalvar.set_value("funds", self.funds + int(amount))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def current_tick(self) -> int:
        """The current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def stop(self) -> None:
        """Signal the main loop to exit."""
        globalvar.set_value("running", False)

    # ------------------------------------------------------------------ #
    # Riders
    # ------------------------------------------------------------------ #
    def create_rider(self) -> Rider:
        """Create a new idle rider with an auto-incremented ID."""
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        logger.info("rider %d recruited", counter)
        return rider

    def recruit_if_eligible(self) -> List[Rider]:
        """Recruit riders while funds are at or above the threshold.

        Each recruitment consumes ``recruit_cost`` funds so that the rule does
        not create riders indefinitely.

        Returns:
            List of newly created riders (possibly empty).
        """
        new_riders: List[Rider] = []
        while self.funds >= int(self.config["recruit_threshold"]):
            self.add_funds(-int(self.config["recruit_cost"]))
            new_riders.append(self.create_rider())
        return new_riders

    def find_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ------------------------------------------------------------------ #
    # Simulation
    # ------------------------------------------------------------------ #
    def tick(self) -> int:
        """Advance the simulated clock by one tick and return it."""
        new_tick = self.current_tick + 1
        globalvar.set_value("tick", new_tick)
        return new_tick

    def step(self, order_manager: Any) -> List[Any]:
        """Run one simulation tick.

        Order of operations: advance the clock, retry pending assignments,
        move every rider, then book income and recruit riders for completed
        deliveries.

        Args:
            order_manager: The OrderManager that owns the orders.

        Returns:
            Orders completed during this tick.
        """
        self.tick()
        order_manager.retry_pending()
        completed = []
        for rider in list(self.riders):
            done = rider.move()
            if done is not None:
                completed.append(done)
        for order in completed:
            self.add_funds(int(self.config["delivery_fee"]))
            order_manager.record_completion(order)
        if completed:
            self.recruit_if_eligible()
        return completed

    # ------------------------------------------------------------------ #
    # Consistency, recovery and persistence
    # ------------------------------------------------------------------ #
    def check_consistency(self) -> List[str]:
        """Return a list of detected state inconsistencies (empty if fine)."""
        problems: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            for order in rider.orders:
                if order.status == "completed":
                    problems.append(
                        f"rider {rider.rider_id} holds completed order {order.id}"
                    )
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"order {order.id} rider mismatch with rider {rider.rider_id}"
                    )
            if rider.state != STATE_IDLE and not rider.orders:
                problems.append(f"rider {rider.rider_id} busy without orders")
        return problems

    def repair(self) -> int:
        """Fix common inconsistencies and return the number of repairs."""
        repairs = 0
        for rider in self.riders:
            before = len(rider.orders)
            rider.orders = [o for o in rider.orders if o.status != "completed"]
            repairs += before - len(rider.orders)
            if rider.state != STATE_IDLE and not rider.orders:
                rider.state = STATE_IDLE
                repairs += 1
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    order.rider_id = rider.rider_id
                    repairs += 1
        if repairs:
            logger.warning("repaired %d inconsistencies", repairs)
        return repairs

    def snapshot(self) -> Dict[str, Any]:
        """Serialise the system state for persistence."""
        return {
            "funds": self.funds,
            "tick": self.current_tick,
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
            "riders": [r.to_dict() for r in self.riders],
        }
