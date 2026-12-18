"""System state management: initialisation, recruitment and simulation clock."""

import json
import logging

import globalvar
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruitment_cost": 200,
    "delivery_fee": 30,
    "max_riders": 20,
    "max_orders_per_rider": 3,
    "load_penalty": 100,
}


def load_config(path):
    """Load recognised system parameters from a JSON configuration file.

    Args:
        path: Path to a JSON file containing a flat object.

    Returns:
        A dict containing only the recognised numeric parameters. An empty
        dict is returned if the file is missing or malformed.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("could not read config %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("config %s is not a JSON object", path)
        return {}
    return {key: int(value) for key, value in data.items()
            if key in DEFAULT_CONFIG and isinstance(value, (int, float))}


def init_system(config_path=None):
    """Initialise global state and return the system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A ``SystemManager`` bound to the freshly initialised global state.
    """
    config = dict(DEFAULT_CONFIG)
    if config_path:
        config.update(load_config(config_path))

    globalvar._init()
    globalvar.set_value("config", config)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("recruitment_cost", int(config["recruitment_cost"]))
    globalvar.set_value("delivery_fee", int(config["delivery_fee"]))
    globalvar.set_value("max_riders", int(config["max_riders"]))
    globalvar.set_value("max_orders_per_rider", int(config["max_orders_per_rider"]))
    globalvar.set_value("load_penalty", int(config["load_penalty"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("current_tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_id_counter", 0)
    logger.info("system initialised with funds=%s", config["initial_funds"])
    return SystemManager()


def recruit_rider():
    """Recruit a new rider if funds and capacity allow.

    Returns:
        The newly created ``Rider``, or None if recruitment was not possible.
    """
    riders = globalvar.get_value("riders")
    if len(riders) >= int(globalvar.get_value("max_riders", 20)):
        logger.info("recruitment skipped: rider capacity reached")
        return None
    cost = int(globalvar.get_value("recruitment_cost", 200))
    funds = int(globalvar.get_value("funds", 0))
    if funds < cost:
        logger.info("recruitment skipped: insufficient funds")
        return None

    counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
    globalvar.set_value("rider_id_counter", counter)
    globalvar.set_value("funds", funds - cost)
    rider = Rider(counter)
    riders.append(rider)
    logger.info("recruited rider %s", counter)
    return rider


class SystemManager:
    """Facade over the global simulation state (funds, riders, clock)."""

    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self):
        """Last issued rider identifier."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @property
    def is_running(self):
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running", True))

    @property
    def current_tick(self):
        """Current simulated time in ticks."""
        return int(globalvar.get_value("current_tick", 0))

    @current_tick.setter
    def current_tick(self, value):
        globalvar.set_value("current_tick", int(value))

    @property
    def recruitment_cost(self):
        """Cost deducted for each recruited rider."""
        return int(globalvar.get_value("recruitment_cost", 200))

    @property
    def riders(self):
        """The live list of riders."""
        return globalvar.get_value("riders")

    def recruit(self):
        """Recruit one rider if possible; returns the Rider or None."""
        return recruit_rider()

    def tick(self, steps=1):
        """Advance the simulation by ``steps`` ticks.

        Each tick increments the clock and moves every rider once. Exceptions
        raised by a single rider are logged and that rider is recovered, so
        the rest of the system keeps running.

        Args:
            steps: Number of ticks to simulate.
        """
        for _ in range(steps):
            if not self.is_running:
                break
            self.current_tick = self.current_tick + 1
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # pylint: disable=broad-except
                    logger.exception("rider %s failed; recovering", rider.rider_id)
                    rider.reset_route()
            self.repair_state()

    def repair_state(self):
        """Detect and repair simple consistency problems.

        Returns:
            A list of human-readable issues that were found (empty if none).
        """
        issues = self.check_consistency()
        for rider in self.riders:
            if any(o.status == "completed" for o in rider.orders):
                rider.orders = [o for o in rider.orders if o.status != "completed"]
                rider.reset_route()
        for issue in issues:
            logger.warning("consistency issue: %s", issue)
        return issues

    def check_consistency(self):
        """Return a list of inconsistencies between riders and orders."""
        issues = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            for order in rider.orders:
                if order.status == "completed":
                    issues.append(
                        f"rider {rider.rider_id} still holds completed order {order.id}")
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} is held by rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}")
        return issues

    def stop(self):
        """Signal the main loop to terminate."""
        globalvar.set_value("is_running", False)

    def snapshot(self):
        """Return the full system state as a JSON-serialisable dict."""
        return {
            "config": globalvar.get_value("config", {}),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
        }

    def save_snapshot(self, path):
        """Write the system snapshot to ``path`` as JSON.

        Args:
            path: Destination file path.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2, default=str)
        logger.info("snapshot saved to %s", path)
