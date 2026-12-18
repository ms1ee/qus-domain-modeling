"""System initialization, funds management, rider recruitment and persistence."""

import json
import logging

import globalvar
from order_model import Order
from path_planner import PathPlanner
from rider import Rider, STATE_IDLE

logger = logging.getLogger("dispatch.system")
_planner = PathPlanner()


def get_config(key):
    """Return a configured system parameter by name."""
    return globalvar.get_value("config")[key]


def load_config(path):
    """Load system parameters from a JSON configuration file.

    Args:
        path: Path to a JSON object mapping parameter names to integers.

    Returns:
        A copy of the updated configuration dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the content is malformed or a value is invalid.
    """
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config = globalvar.get_value("config")
    for key, value in data.items():
        if key not in config:
            logger.warning("unknown configuration key ignored: %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"configuration value for '{key}' must be a non-negative integer")
        config[key] = value
    return dict(config)


def init_system(config_path=None):
    """Initialize global state, optional configuration and return the manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A SystemManager bound to the freshly initialized globals.
    """
    globalvar._init()
    if config_path:
        load_config(config_path)
    globalvar.set_value("funds", get_config("initial_funds"))
    globalvar.set_value("riders", [])
    logger.info("system initialized with funds=%s", globalvar.get_value("funds"))
    return SystemManager()


def recruit_rider():
    """Recruit a new rider if riders are insufficient and funds allow.

    Returns:
        The new Rider, or None when the rider limit is reached or funds
        are below the recruitment cost.
    """
    riders = globalvar.get_value("riders")
    if len(riders) >= get_config("max_riders"):
        return None
    cost = get_config("recruit_cost")
    funds = globalvar.get_value("funds")
    if funds < cost:
        return None
    counter = globalvar.get_value("rider_id_counter") + 1
    globalvar.set_value("rider_id_counter", counter)
    globalvar.set_value("funds", funds - cost)
    rider = Rider(counter)
    riders.append(rider)
    logger.info("recruited rider %s at (%s, %s)", rider.rider_id, rider.x, rider.y)
    return rider


class SystemManager:
    """Core manager for funds, riders, simulated time and system state."""

    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds")

    @property
    def riders(self):
        """The dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def running(self):
        """Whether the main loop should keep running."""
        return globalvar.get_value("running")

    @property
    def tick_count(self):
        """Number of simulated ticks elapsed."""
        return globalvar.get_value("tick", 0)

    def add_funds(self, amount):
        """Add ``amount`` to the system funds."""
        globalvar.set_value("funds", self.funds + int(amount))

    def charge(self, amount):
        """Deduct ``amount`` from funds if available.

        Returns:
            True when the charge succeeded, False when funds are insufficient.
        """
        if self.funds < amount:
            return False
        globalvar.set_value("funds", self.funds - int(amount))
        return True

    def tick(self):
        """Advance simulated time by one unit and move every rider.

        Errors raised by an individual rider are logged and the rider is
        recovered, so one faulty rider cannot stop the whole simulation.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery boundary
                logger.exception("error moving rider %s; recovering", rider.rider_id)
                try:
                    rider.recover()
                except Exception:  # noqa: BLE001
                    logger.exception("recovery failed for rider %s", rider.rider_id)

    def stop(self):
        """Stop the main loop."""
        globalvar.set_value("running", False)

    def check_consistency(self, repair=False):
        """Verify internal consistency of riders and orders.

        Args:
            repair: When True, off-road riders are moved to the nearest road
                and inconsistent rider/order links are reset.

        Returns:
            List of human readable issue descriptions (empty when consistent).
        """
        issues = []
        if not isinstance(self.funds, int):
            issues.append("funds is not an integer")
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider ids detected")
        for rider in self.riders:
            if not PathPlanner.is_on_road(rider.x, rider.y):
                issues.append(f"rider {rider.rider_id} is off the road at ({rider.x}, {rider.y})")
                if repair:
                    rider.x, rider.y = _planner.nearest_road_point(rider.x, rider.y)
            for order in rider.orders:
                if order.status == "completed":
                    issues.append(f"rider {rider.rider_id} still holds completed order {order.id}")
                    if repair:
                        rider.orders.remove(order)
            if rider.state != STATE_IDLE and rider.current_order is None:
                issues.append(f"rider {rider.rider_id} is busy without an active order")
                if repair:
                    rider.recover()
        return issues

    def save_state(self, path):
        """Persist configuration, funds, riders and order history as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": globalvar.get_value("config"),
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "order_id_counter": globalvar.get_value("order_id_counter"),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders")],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        logger.info("state saved to %s", path)

    def load_state(self, path):
        """Restore state from a JSON file written by ``save_state``.

        On any failure the previous in-memory state is kept.

        Args:
            path: Source file path.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the file content is invalid.
        """
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or "riders" not in data:
            raise ValueError("invalid state file")
        snapshot = {key: globalvar.get_value(key) for key in (
            "config", "funds", "tick", "rider_id_counter",
            "order_id_counter", "riders", "orders")}
        try:
            config = globalvar.get_value("config")
            for key, value in (data.get("config") or {}).items():
                if key in config and isinstance(value, int):
                    config[key] = value
            globalvar.set_value("funds", int(data.get("funds", 0)))
            globalvar.set_value("tick", int(data.get("tick", 0)))
            globalvar.set_value("rider_id_counter", int(data.get("rider_id_counter", 0)))
            orders = [Order.from_dict(d) for d in data.get("orders", [])]
            globalvar.set_value("orders", orders)
            globalvar.set_value(
                "order_id_counter",
                max([o.id for o in orders], default=int(data.get("order_id_counter", 0))))
            by_id = {o.id: o for o in orders}
            globalvar.set_value("riders", [])
            for rd in data.get("riders", []):
                globalvar.get_value("riders").append(Rider.from_dict(rd, by_id))
        except Exception:
            for key, value in snapshot.items():
                globalvar.set_value(key, value)
            raise
        logger.info("state loaded from %s", path)
