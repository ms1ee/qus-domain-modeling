"""System-level resource management: funds, riders, simulated time and checks.

``SystemManager`` owns the rules for recruiting riders, charging recruitment
costs, advancing the simulation by one tick and recovering from inconsistent
state.
"""

import logging
import random
from typing import Any, Dict, List, Optional

import config
import globalvar
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

_SETTING_KEYS = (
    "rider_cost",
    "max_riders",
    "order_fee",
    "max_orders_per_rider",
    "load_penalty",
    "min_rider_speed",
    "max_rider_speed",
)


def init_system() -> None:
    """Initialise the global variables to their startup values.

    Sets the system funds, an empty rider list, the rider ID counter to 0,
    the running state to True and the tick to 0.

    Returns:
        None
    """
    globalvar._init()
    logger.debug("System globals initialised.")


class SystemManager:
    """Manage funds, the rider roster and the main simulation loop.

    Attributes:
        settings: Effective configuration parameters.
    """

    def __init__(self, settings: Optional[Dict[str, Any]] = None) -> None:
        """Create the manager and initialise global state.

        Args:
            settings: Optional overrides for the default configuration.
        """
        init_system()
        self.settings: Dict[str, Any] = config.get_default_settings()
        if settings:
            self.settings.update(settings)
        for key in _SETTING_KEYS:
            globalvar.set_value(key, self.settings[key])
        globalvar.set_value("funds", int(self.settings["initial_funds"]))

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """int: Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """list[Rider]: The live rider roster."""
        return globalvar.get_value("riders")

    @property
    def tick(self) -> int:
        """int: Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    @property
    def rider_cost(self) -> int:
        """int: Cost of recruiting one rider."""
        return int(globalvar.get_value("rider_cost", 300))

    @property
    def max_riders(self) -> int:
        """int: Maximum number of riders the system may employ."""
        return int(globalvar.get_value("max_riders", 20))

    def is_running(self) -> bool:
        """Return whether the main loop should keep running.

        Returns:
            bool: The global running flag.
        """
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Request that the main loop terminate.

        Returns:
            None
        """
        globalvar.set_value("running", False)

    def add_funds(self, amount: int) -> int:
        """Add an integer amount to the system funds.

        Args:
            amount: Amount to add (negative values deduct).

        Returns:
            int: The new fund balance.
        """
        new_value = self.funds + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    def idle_riders(self) -> List[Rider]:
        """Return riders that are idle and hold no orders.

        Returns:
            list[Rider]: Available riders.
        """
        return [r for r in self.riders if r.state == STATE_IDLE and not r.orders]

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Look up a rider by identifier.

        Args:
            rider_id: The rider's unique ID.

        Returns:
            Rider or None: The matching rider, if any.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ------------------------------------------------------------------ #
    # Rider lifecycle
    # ------------------------------------------------------------------ #
    def needs_recruit(self) -> bool:
        """Decide whether a new rider should be recruited.

        A recruit happens when there is no idle rider, funds cover the cost
        and the roster has room.

        Returns:
            bool: True if a new rider should be recruited.
        """
        if len(self.riders) >= self.max_riders:
            return False
        if self.funds < self.rider_cost:
            return False
        return not self.idle_riders()

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider, charging the recruitment cost.

        Returns:
            Rider or None: The new rider, or None when funds or capacity
            do not allow recruitment.
        """
        if len(self.riders) >= self.max_riders or self.funds < self.rider_cost:
            return None
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        self.add_funds(-self.rider_cost)
        speed = random.randint(
            int(self.settings["min_rider_speed"]),
            int(self.settings["max_rider_speed"]),
        )
        rider = Rider(counter, speed=speed)
        self.riders.append(rider)
        logger.info("Recruited rider %d (speed %d).", counter, speed)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the roster.

        Args:
            rider_id: The rider's unique ID.

        Returns:
            bool: True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %d.", rider_id)
        return True

    # ------------------------------------------------------------------ #
    # Simulation loop
    # ------------------------------------------------------------------ #
    def advance_tick(self) -> int:
        """Advance simulated time by one tick and move every rider.

        Errors raised by an individual rider are logged and the rider is
        repaired, so one faulty rider does not stop the simulation.

        Returns:
            int: The new tick value.
        """
        globalvar.set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path
                logger.exception("Rider %d failed during tick; repairing.", rider.rider_id)
                rider.repair()
        return self.tick

    def check_consistency(self) -> List[str]:
        """Verify and repair system state.

        Checks funds type, duplicate rider IDs, rider state validity and
        route/order agreement. Returns human-readable descriptions of every
        issue found and repaired.

        Returns:
            list[str]: Issues found; empty when the state is consistent.
        """
        issues: List[str] = []
        if not isinstance(globalvar.get_value("funds"), int):
            issues.append("funds was not an integer; reset to 0")
            globalvar.set_value("funds", 0)
        seen = set()
        max_id = 0
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id} detected")
            seen.add(rider.rider_id)
            max_id = max(max_id, rider.rider_id)
            issues.extend(rider.repair())
        counter = int(globalvar.get_value("rider_id_counter", 0))
        if counter < max_id:
            issues.append("rider ID counter lagged behind existing riders; corrected")
            globalvar.set_value("rider_id_counter", max_id)
        for message in issues:
            logger.warning("Consistency: %s", message)
        return issues

    def snapshot(self) -> Dict[str, Any]:
        """Build a JSON-serialisable snapshot of the whole system.

        Returns:
            dict: Parameters, funds, tick, riders, active and historic orders.
        """
        return {
            "settings": {key: self.settings[key] for key in self.settings},
            "funds": self.funds,
            "tick": self.tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
            "order_history": [
                order.to_dict() for order in globalvar.get_value("order_history", [])
            ],
        }
