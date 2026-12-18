"""System initialisation and the SystemManager facade.

SystemManager owns the fund balance, rider CRUD operations, automatic rider
recruitment, the simulation tick and consistency checks.
"""

import logging

import globalvar
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_RECRUIT_THRESHOLD = 300
DEFAULT_RECRUIT_COST = 300
DEFAULT_INITIAL_FUNDS = 300


def init_system() -> None:
    """Initialise the global state used by the simulator.

    Resets riders, funds, the rider ID counter, the running flag and the
    simulated time. The loaded configuration is preserved.
    """
    config = globalvar.get_value("config") or {}
    globalvar._init()
    globalvar.set_value("config", config)
    globalvar.set_value("riders", [])
    globalvar.set_value("funds", int(globalvar.get_config("initial_funds",
                                                          DEFAULT_INITIAL_FUNDS)))
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("time", 0)
    logger.info("System initialised with funds=%s", globalvar.get_value("funds"))


class SystemManager:
    """Manages funds, riders and the global simulation state."""

    def __init__(self) -> None:
        """Read recruitment parameters from the configuration."""
        self.recruit_threshold = int(globalvar.get_config(
            "recruit_threshold", DEFAULT_RECRUIT_THRESHOLD))
        self.recruit_cost = int(globalvar.get_config(
            "recruit_cost", DEFAULT_RECRUIT_COST))

    @property
    def riders(self) -> list:
        """Return the live rider list."""
        return globalvar.get_value("riders")

    @property
    def funds(self) -> int:
        """Return the current system fund balance."""
        return int(globalvar.get_value("funds", 0))

    @property
    def time(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("time", 0))

    def set_funds(self, amount: int) -> None:
        """Set the fund balance (may be negative).

        Args:
            amount: New balance.
        """
        globalvar.set_value("funds", int(amount))

    def add_funds(self, amount: int) -> int:
        """Add an amount to the fund balance.

        Args:
            amount: Amount to add (negative values subtract).

        Returns:
            The new balance.
        """
        self.set_funds(self.funds + int(amount))
        return self.funds

    def add_rider(self) -> Rider:
        """Create a new idle rider with the next unique ID.

        Returns:
            The created Rider.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Rider %s recruited", counter)
        return rider

    def get_rider(self, rider_id: int):
        """Return the rider with ``rider_id`` or None.

        Args:
            rider_id: Identifier to look up.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the system.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if removed, False if not found or still busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("Rider %s removed", rider_id)
        return True

    def recruit_if_eligible(self):
        """Recruit one rider when funds reach the recruitment threshold.

        Recruitment costs ``recruit_cost`` from the funds (default 300).

        Returns:
            The new Rider, or None if funds are below the threshold.
        """
        if self.funds >= self.recruit_threshold:
            self.set_funds(self.funds - self.recruit_cost)
            return self.add_rider()
        return None

    def tick(self) -> int:
        """Advance the simulation by one tick and move every rider.

        Returns:
            Number of riders that were updated.
        """
        globalvar.set_value("time", self.time + 1)
        riders = list(self.riders)
        for rider in riders:
            rider.move()
        return len(riders)

    def check_consistency(self, repair: bool = False) -> list:
        """Check the system state for inconsistencies.

        Args:
            repair: When True, fix the problems that can be fixed safely.

        Returns:
            List of human-readable issue descriptions.
        """
        issues = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state not in (IDLE, 1, 2):
                issues.append(f"rider {rider.rider_id} has invalid state {rider.state}")
                if repair:
                    rider.state = IDLE
            if not rider.orders and rider.state != IDLE:
                issues.append(f"rider {rider.rider_id} is busy without orders")
                if repair:
                    rider.state = IDLE
                    rider.route = []
            for order in list(rider.orders):
                if order.status == "completed":
                    issues.append(f"rider {rider.rider_id} holds completed order {order.id}")
                    if repair:
                        rider.orders.remove(order)
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} rider mismatch with rider {rider.rider_id}")
                    if repair:
                        order.rider_id = rider.rider_id
        max_id = max((r.rider_id for r in self.riders), default=0)
        if int(globalvar.get_value("rider_id_counter", 0)) < max_id:
            issues.append("rider ID counter is behind existing rider IDs")
            if repair:
                globalvar.set_value("rider_id_counter", max_id)
        if not isinstance(globalvar.get_value("funds"), int):
            issues.append("funds is not an integer")
            if repair:
                globalvar.set_value("funds", 0)
        for issue in issues:
            logger.warning("Consistency issue: %s", issue)
        return issues
