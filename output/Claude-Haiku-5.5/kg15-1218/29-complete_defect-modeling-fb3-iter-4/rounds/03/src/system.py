"""System initialization, funds management and simulation tick control.

``SystemManager`` owns the funds, the rider list (through ``globalvar``), the
rider ID counter, the running flag and the simulated clock. Each call to
``tick()`` advances the clock by one unit and moves every rider.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from order_model import Order
from rider import Rider, STATE_IDLE, VALID_STATES

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 300,
    "hire_threshold": 300,
    "hire_cost": 300,
    "delivery_fee": 120,
    "rider_speed": 100,
    "load_penalty": 200,
    "state_file": "data/state.json",
}

_INT_KEYS = (
    "initial_funds",
    "hire_threshold",
    "hire_cost",
    "delivery_fee",
    "rider_speed",
    "load_penalty",
)


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON configuration file.

    Missing or malformed files fall back to ``DEFAULT_CONFIG``; an error is
    logged rather than raised so the system can still start.

    Args:
        path: Path to the JSON file. Defaults to ``src/config.json``.

    Returns:
        A dictionary containing every configuration key.
    """
    config = dict(DEFAULT_CONFIG)
    config_path = path or DEFAULT_CONFIG_PATH
    if not os.path.exists(config_path):
        logger.info("config file %s not found, using defaults", config_path)
        return config
    try:
        with open(config_path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("could not read config %s: %s", config_path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("config %s must contain a JSON object", config_path)
        return config
    for key in DEFAULT_CONFIG:
        if key not in data:
            continue
        if key in _INT_KEYS:
            try:
                config[key] = int(data[key])
            except (TypeError, ValueError):
                logger.warning("invalid value for %s, using default", key)
        else:
            config[key] = data[key]
    return config


def init_system(config_path: Optional[str] = None) -> "SystemManager":
    """Initialize global state and return a ready ``SystemManager``.

    Sets the rider list to empty, the rider ID counter to 0, the running
    state to True, the simulated time to 0 and the funds to the configured
    initial value.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialized ``SystemManager``.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("config", config)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("simulated_time", 0)
    globalvar.set_value("riders", [])
    return SystemManager()


class SystemManager:
    """Core manager for funds, riders, the clock and the running state."""

    def __init__(self) -> None:
        """Create the system manager using the state already in ``globalvar``."""
        self.orders = OrderManager()

    @property
    def config(self) -> Dict[str, Any]:
        """Return the active configuration dictionary."""
        return globalvar.get_value("config") or dict(DEFAULT_CONFIG)

    @property
    def funds(self) -> int:
        """Return the current system funds (may be negative)."""
        return int(globalvar.get_value("funds") or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Return the last issued rider identifier."""
        return int(globalvar.get_value("rider_id_counter") or 0)

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Return ``True`` while the main loop should keep running."""
        return bool(globalvar.get_value("is_running"))

    @property
    def simulated_time(self) -> int:
        """Return the number of ticks elapsed since startup."""
        return int(globalvar.get_value("simulated_time") or 0)

    @simulated_time.setter
    def simulated_time(self, value: int) -> None:
        globalvar.set_value("simulated_time", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Return the live rider list stored in ``globalvar``."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def add_funds(self, amount: int) -> None:
        """Add ``amount`` (possibly negative) to the system funds.

        Args:
            amount: Amount to add.
        """
        self.funds = self.funds + int(amount)

    def try_hire_rider(self) -> Optional[Rider]:
        """Hire a new rider when funds reach the hiring threshold.

        Returns:
            The newly created rider, or ``None`` when funds are insufficient.
        """
        threshold = int(self.config["hire_threshold"])
        if self.funds < threshold:
            return None
        self.funds = self.funds - int(self.config["hire_cost"])
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("hired rider %s", rider.rider_id)
        return rider

    def tick(self) -> List[Order]:
        """Advance the simulation by one unit of time.

        Each rider moves once. Completed deliveries add the delivery fee to
        the funds, and the hiring check is performed afterwards. Exceptions
        raised by a single rider are logged and that rider is repaired so the
        rest of the system keeps running.

        Returns:
            Orders delivered during this tick.
        """
        self.simulated_time = self.simulated_time + 1
        completed: List[Order] = []
        fee = int(self.config["delivery_fee"])
        for rider in list(self.riders):
            try:
                done = rider.move()
            except Exception:  # noqa: BLE001 - recover from unexpected errors
                logger.exception("error while moving rider %s", rider.rider_id)
                rider.reset_if_inconsistent()
                continue
            if done is not None:
                completed.append(done)
                self.add_funds(fee)
        self.try_hire_rider()
        return completed

    def check_consistency(self) -> List[str]:
        """Verify internal state and return a list of problems found.

        Returns:
            Human-readable problem descriptions; an empty list means healthy.
        """
        problems: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state not in VALID_STATES:
                problems.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state != STATE_IDLE and not rider.orders:
                problems.append(f"rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.status == "completed":
                    problems.append(f"completed order {order.id} still held by rider {rider.rider_id}")
        return problems

    def stop(self) -> None:
        """Signal the main loop to exit."""
        globalvar.set_value("is_running", False)

    def save_state(self, path: Optional[str] = None) -> str:
        """Persist configuration, riders and order history as JSON.

        Args:
            path: Target file. Relative paths are resolved from the project
                root. Defaults to ``config["state_file"]``.

        Returns:
            The absolute path of the written file.
        """
        target = path or self.config.get("state_file", DEFAULT_CONFIG["state_file"])
        if not os.path.isabs(target):
            target = os.path.join(PROJECT_ROOT, target)
        directory = os.path.dirname(target)
        if directory:
            os.makedirs(directory, exist_ok=True)
        data = {
            "config": self.config,
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_id_counter": self.rider_id_counter,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.orders.order_list],
        }
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("state saved to %s", target)
        return target
