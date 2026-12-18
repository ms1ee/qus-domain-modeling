"""System-level resource management: funds, riders, simulated time, persistence."""

import json
import logging

import globalvar
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 5000
RECRUIT_COST = 300
MAX_RIDERS = 12

CONFIG_KEYS = {
    "initial_funds": int,
    "recruit_cost": int,
    "max_riders": int,
}


class SystemManager:
    """Owns system funds, the rider roster, and the simulation clock."""

    def __init__(self, initial_funds=INITIAL_FUNDS, recruit_cost=RECRUIT_COST,
                 max_riders=MAX_RIDERS):
        """Create the manager and register the rider list globally.

        Args:
            initial_funds: Starting funds.
            recruit_cost: Funds deducted per rider recruited.
            max_riders: Maximum number of riders that may be employed.
        """
        self.funds = int(initial_funds)
        self.recruit_cost = int(recruit_cost)
        self.max_riders = int(max_riders)
        self.rider_id_counter = 0
        self.running_state = True
        self.simulated_time = 0
        self.riders = globalvar.get_value("riders")
        if self.riders is None:
            self.riders = []
            globalvar.set_value("riders", self.riders)
        globalvar.set_value("simulated_time", self.simulated_time)

    def can_recruit(self):
        """Return True when funds allow and the rider cap is not reached."""
        return (
            self.running_state
            and self.funds >= self.recruit_cost
            and len(self.riders) < self.max_riders
        )

    def has_idle_rider(self):
        """Return True when at least one rider is idle."""
        return any(rider.is_idle() for rider in self.riders)

    def recruit_rider(self):
        """Hire a new rider, deducting the recruitment cost.

        Returns:
            The new :class:`Rider`, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            logger.info("Recruitment not possible (funds=%d, riders=%d)",
                        self.funds, len(self.riders))
            return None
        self.rider_id_counter += 1
        self.funds -= self.recruit_cost
        new_rider = Rider(self.rider_id_counter)
        self.riders.append(new_rider)
        logger.info("Recruited rider #%d; funds now %d", new_rider.rider_id, self.funds)
        return new_rider

    def tick(self):
        """Advance the simulation by one time unit and move every rider."""
        self.simulated_time += 1
        globalvar.set_value("simulated_time", self.simulated_time)
        for rider in list(self.riders):
            rider.move()

    def stop(self):
        """Mark the system as no longer running."""
        self.running_state = False

    def check_consistency(self):
        """Verify internal invariants.

        Returns:
            List of human-readable problem descriptions (empty when healthy).
        """
        issues = []
        if self.funds < 0:
            issues.append(f"System funds are negative ({self.funds})")
        if len(self.riders) > self.max_riders:
            issues.append("Rider count exceeds the configured maximum")
        ids = [rider.rider_id for rider in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("Duplicate rider ids detected")
        for rider in self.riders:
            if rider.rider_id > self.rider_id_counter:
                issues.append(f"Rider #{rider.rider_id} exceeds the id counter")
            if rider.state == STATE_IDLE and rider.orders:
                issues.append(
                    f"Rider #{rider.rider_id} is idle but has queued orders"
                )
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"Order #{order.id} is held by rider #{rider.rider_id} "
                        f"but assigned to #{order.rider_id}"
                    )
                if order.status == "completed":
                    issues.append(
                        f"Completed order #{order.id} still in rider #{rider.rider_id}'s list"
                    )
        return issues

    def to_dict(self, orders=()):
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "config": {
                "initial_funds": self.funds,
                "recruit_cost": self.recruit_cost,
                "max_riders": self.max_riders,
            },
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "simulated_time": self.simulated_time,
            "riders": [rider.to_dict(include_log=True) for rider in self.riders],
            "orders": [order.to_dict() for order in orders],
        }

    def save_state(self, path, orders=()):
        """Write the system snapshot to ``path`` as JSON.

        Args:
            path: Destination file path.
            orders: Iterable of :class:`Order` objects to include.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(orders), handle, indent=2)
        logger.info("System state saved to %s", path)


def load_config(path):
    """Load system parameter overrides from a JSON configuration file.

    Missing or invalid files produce a warning and an empty dictionary so the
    system falls back to its defaults.

    Args:
        path: Path to the JSON file.

    Returns:
        Dictionary of valid overrides for :class:`SystemManager`.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object", path)
        return {}
    result = {}
    for key, cast in CONFIG_KEYS.items():
        if key in data:
            try:
                result[key] = cast(data[key])
            except (TypeError, ValueError):
                logger.warning("Ignoring invalid configuration value for %s", key)
    return result


def init_system(config_path=None):
    """Initialise global storage and create the system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised :class:`SystemManager`.
    """
    globalvar._init()
    overrides = load_config(config_path) if config_path else {}
    manager = SystemManager(**overrides)
    globalvar.set_value("system", manager)
    logger.info("System initialised with funds=%d", manager.funds)
    return manager
