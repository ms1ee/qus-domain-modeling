"""System manager: funds, rider recruitment, simulation ticks and persistence."""

import json
import logging
from typing import Any, Dict, List

import globalvar
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)

ALLOWED_CONFIG_KEYS = {
    "start_funds",
    "recruit_cost",
    "recruit_threshold",
    "rider_speed",
    "spawn_x",
    "spawn_y",
    "max_orders_per_rider",
}


class SystemManager:
    """Facade over the global system state.

    Responsible for funds, rider list management, automatic recruitment,
    the simulation tick loop and state persistence.
    """

    def __init__(self) -> None:
        """Create the manager and its order manager."""
        self.orders = OrderManager()

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        """Set the system funds."""
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The live list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("current_tick", 0))

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        """Set the simulated time."""
        globalvar.set_value("current_tick", int(value))

    @property
    def config(self) -> Dict[str, Any]:
        """System parameter dictionary."""
        return globalvar.get_value("config", {})

    def idle_count(self) -> int:
        """Return the number of riders with spare capacity."""
        capacity = max(1, int(self.config.get("max_orders_per_rider", 1)))
        return sum(1 for rider in self.riders if len(rider.orders) < capacity)

    def can_recruit(self) -> bool:
        """Check whether funds allow recruiting a new rider.

        Returns:
            True when funds reach the recruit threshold and cover the cost.
        """
        threshold = int(self.config.get("recruit_threshold", 300))
        cost = int(self.config.get("recruit_cost", 300))
        return self.funds >= threshold and self.funds >= cost

    def create_rider(self) -> Rider:
        """Recruit a new rider and deduct the recruitment cost.

        Returns:
            The newly created Rider.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        self.funds = self.funds - int(self.config.get("recruit_cost", 300))
        logger.info("Recruited rider %d (funds now %d)", counter, self.funds)
        return rider

    def process_pending(self) -> int:
        """Recruit riders when pending orders exceed idle riders, then dispatch.

        Returns:
            Number of riders recruited during this call.
        """
        recruited = 0
        while True:
            pending = self.orders.pending_orders()
            if not pending:
                break
            if len(pending) > self.idle_count() and self.can_recruit():
                self.create_rider()
                recruited += 1
                continue
            if self.orders.dispatch_next() is None:
                break
        return recruited

    def tick(self) -> List[int]:
        """Advance the simulation by one time unit.

        Every rider moves once, then pending orders are processed.

        Returns:
            IDs of orders completed during this tick.
        """
        self.current_tick = self.current_tick + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %d failed to move", rider.rider_id)
        tick = self.current_tick
        completed = [o.id for o in self.orders.all_orders()
                     if o.status == "completed" and o.completion_time == tick]
        self.process_pending()
        return completed

    def shutdown(self) -> None:
        """Stop the main loop."""
        globalvar.set_value("running", False)

    def save_state(self, path: str) -> None:
        """Persist system parameters, riders and order history as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "config": dict(self.config),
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
            "orders": [o.to_dict() for o in self.orders.all_orders()],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON file and apply them.

    Unknown keys are ignored with a warning. Funds are only overwritten by
    ``start_funds`` when the simulation has not started yet.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        The effective configuration dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or a value is invalid.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Configuration root must be a JSON object")

    config = dict(globalvar.get_value("config", {}))
    for key, value in data.items():
        if key not in ALLOWED_CONFIG_KEYS:
            logger.warning("Ignoring unknown config key: %s", key)
            continue
        try:
            config[key] = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Config '{key}' must be an integer") from exc

    if config.get("rider_speed", 10) <= 0:
        raise ValueError("rider_speed must be positive")
    if config.get("max_orders_per_rider", 1) < 1:
        raise ValueError("max_orders_per_rider must be at least 1")
    globalvar.set_value("config", config)

    manager = SystemManager()
    if "start_funds" in data and manager.current_tick == 0 \
            and not manager.riders:
        manager.funds = config["start_funds"]
    return config


def init_system() -> SystemManager:
    """Initialise global state and return the system manager.

    Sets funds to 1000, an empty rider list, rider ID counter 0,
    running state True and simulated time 0.

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    logger.info("System initialised")
    return SystemManager()
