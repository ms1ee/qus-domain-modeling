"""System initialisation, fund management, rider recruitment and the clock."""

import json
import logging

import config
import globalvar
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)


def _tunable_names():
    """Return the names of numeric parameters defined in :mod:`config`."""
    return sorted(
        name
        for name, value in vars(config).items()
        if name.isupper()
        and isinstance(value, (int, float))
        and not isinstance(value, bool)
    )


def load_parameters(path):
    """Load parameter overrides from a JSON file and apply them to config.

    The file may contain a flat object or an object with a ``parameters``
    key. Unknown keys are ignored with a warning. Nothing is applied unless
    the whole file validates.

    Args:
        path: Path of the JSON configuration file.

    Returns:
        Dictionary of the applied overrides.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON structure or a value is invalid.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    params = data.get("parameters", data)
    if not isinstance(params, dict):
        raise ValueError("'parameters' must be a JSON object")

    allowed = set(_tunable_names())
    updates = {}
    for key, value in params.items():
        if key not in allowed:
            logger.warning("ignoring unknown parameter %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"parameter {key} must be a number")
        updates[key] = value
    for key, value in updates.items():
        setattr(config, key, value)
    logger.info("applied %d configuration overrides", len(updates))
    return updates


def init_system(config_path=None):
    """Initialise the global state of the simulator.

    Sets system funds, an empty rider list, the rider id counter, the
    running flag, the simulated clock and the order list.

    Args:
        config_path: Optional JSON file with parameter overrides.

    Raises:
        OSError, ValueError: If *config_path* is given and invalid.
    """
    if config_path:
        load_parameters(config_path)
    globalvar._init()
    globalvar.set_value("funds", config.INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("time", 0)
    globalvar.set_value("orders", [])
    logger.info("system initialised with funds %s", config.INITIAL_FUNDS)


class SystemManager:
    """Manage funds, riders, the simulation clock and state persistence."""

    @property
    def funds(self):
        """Current system fund balance."""
        return globalvar.get_value("funds", 0)

    @property
    def time(self):
        """Current simulated tick."""
        return globalvar.get_value("time", 0)

    def add_funds(self, amount):
        """Change the fund balance by *amount* (may be negative)."""
        globalvar.set_value("funds", self.funds + amount)

    def riders(self):
        """Return the live list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def get_rider(self, rider_id):
        """Return the rider with *rider_id*, or None."""
        for rider in self.riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def is_running(self):
        """Return the main loop control flag."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def has_idle_rider(self):
        """Return True when some rider has no assigned orders."""
        return any(not rider.orders for rider in self.riders())

    def recruit_rider(self):
        """Create a new rider if funds and the rider cap allow it.

        Returns:
            The new Rider, or None if recruitment was not possible.
        """
        riders = self.riders()
        if len(riders) >= config.MAX_RIDERS:
            logger.warning("rider cap %d reached", config.MAX_RIDERS)
            return None
        if self.funds < config.RIDER_RECRUIT_COST:
            logger.warning("insufficient funds to recruit a rider")
            return None
        new_id = (globalvar.get_value("rider_id_counter", 0) or 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        self.add_funds(-config.RIDER_RECRUIT_COST)
        rider = Rider(new_id)
        riders.append(rider)
        logger.info("recruited rider %d", new_id)
        return rider

    def ensure_capacity(self):
        """Recruit a rider when no rider is currently free.

        Returns:
            True if a new rider was added, otherwise False.
        """
        if self.has_idle_rider():
            return False
        return self.recruit_rider() is not None

    def tick(self):
        """Advance the simulation by one tick.

        Every rider moves once, operating costs are charged, and the
        consistency checks run with automatic repair.

        Returns:
            The new simulated time.
        """
        now = self.time + 1
        globalvar.set_value("time", now)
        riders = self.riders()
        for rider in riders:
            try:
                rider.move()
            except Exception:  # error recovery: reset route and continue
                logger.exception("rider %s failed at tick %s", rider.rider_id, now)
                rider.path = []
                rider.special_case = False
        self.add_funds(-config.OPERATING_COST_PER_RIDER_TICK * len(riders))
        for issue in self.check_consistency(repair=True):
            logger.warning(issue)
        return now

    def check_consistency(self, repair=True):
        """Check rider and order state for consistency.

        Args:
            repair: When True, fix the problems that can be repaired safely.

        Returns:
            List of human readable descriptions of the problems found.
        """
        issues = []
        for rider in self.riders():
            label = f"rider {rider.rider_id}"
            if rider.state not in (STATE_IDLE, 1, 2):
                issues.append(f"{label} has invalid state {rider.state}")
                if repair:
                    rider.state = STATE_IDLE
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"{label} is busy without orders")
                if repair:
                    rider.state = STATE_IDLE
                    rider.path = []
                    rider.special_case = False
            if rider.state == STATE_IDLE and rider.path:
                issues.append(f"{label} is idle but has a pending route")
                if repair:
                    rider.path = []
            for order in list(rider.orders):
                if order.status == "completed":
                    issues.append(f"{label} still holds completed order {order.id}")
                    if repair:
                        rider.orders.remove(order)
                elif order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} rider mismatch")
            if not (0 <= rider.x <= config.MAP_SIZE and 0 <= rider.y <= config.MAP_SIZE):
                issues.append(f"{label} is outside the map")
                if repair:
                    rider.x = min(max(rider.x, 0), config.MAP_SIZE)
                    rider.y = min(max(rider.y, 0), config.MAP_SIZE)
        return issues

    def save_state(self, path):
        """Write parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "time": self.time,
            "funds": self.funds,
            "parameters": {name: getattr(config, name) for name in _tunable_names()},
            "riders": [rider.to_dict() for rider in self.riders()],
            "orders": [
                order.to_dict()
                for order in (globalvar.get_value("orders", []) or [])
            ],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("state saved to %s", path)
