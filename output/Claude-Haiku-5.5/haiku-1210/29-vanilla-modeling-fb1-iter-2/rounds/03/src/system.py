"""System-level coordination: funds, rider recruitment, and simulation ticks."""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager, find_best_rider_for_order
from rider import IDLE, Rider

LOG = logging.getLogger("dispatch.system")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_threshold": 300,
    "rider_speed": 10,
    "max_simulation_ticks": 10000,
}


def load_config_file(path: str) -> Dict[str, Any]:
    """Load recognized system parameters from a JSON file.

    Unknown keys are ignored. If the file cannot be read or parsed, a
    warning is logged and an empty dictionary is returned so the simulator
    falls back to defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of recognized configuration values.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOG.warning("Could not load configuration %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        LOG.warning("Configuration %s must contain a JSON object.", path)
        return {}
    if isinstance(data.get("config"), dict):
        data = data["config"]
    return {key: value for key, value in data.items() if key in DEFAULT_CONFIG}


class SystemManager:
    """Core manager for funds, riders, orders, and the simulation clock.

    Attributes:
        config: Active system parameters.
        funds: Current system funds (may become negative).
        riders: All active riders.
        rider_id_counter: Last issued rider ID.
        running: Main loop control flag.
        current_tick: Number of simulated ticks elapsed.
        order_manager: Order creation and assignment handler.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create the system with default or overridden parameters.

        Args:
            config: Optional parameter overrides.
        """
        self.config: Dict[str, Any] = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.funds = int(self.config["initial_funds"])
        self.riders: List[Rider] = []
        self.rider_id_counter = 0
        self.running = True
        self.current_tick = 0
        self.order_manager = OrderManager()
        self._sync_globals()

    def _sync_globals(self) -> None:
        """Publish the system state to the global variable store."""
        globalvar.set_value("funds", self.funds)
        globalvar.set_value("riders", self.riders)
        globalvar.set_value("rider_id_counter", self.rider_id_counter)
        globalvar.set_value("running", self.running)
        globalvar.set_value("current_tick", self.current_tick)

    def idle_rider_count(self) -> int:
        """Return the number of riders that are idle and unassigned."""
        return sum(
            1 for rider in self.riders if rider.state == IDLE and not rider.orders
        )

    def should_recruit(self, pending: int) -> bool:
        """Decide whether a new rider should be recruited.

        Recruit when funds are at least the threshold and the number of
        pending orders exceeds the number of idle riders.

        Args:
            pending: Number of orders waiting for a rider.
        """
        threshold = int(self.config["recruit_threshold"])
        return self.funds >= threshold and pending > self.idle_rider_count()

    def recruit_rider(self) -> Rider:
        """Create a new rider and deduct the recruitment cost.

        Returns:
            The newly recruited Rider.

        Raises:
            RuntimeError: If funds are insufficient.
        """
        cost = int(self.config["recruit_cost"])
        if self.funds < cost:
            raise RuntimeError("Insufficient funds to recruit a rider.")
        self.funds -= cost
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        rider.speed = int(self.config["rider_speed"])
        self.riders.append(rider)
        self._sync_globals()
        LOG.info("Recruited rider %d", rider.rider_id)
        return rider

    def advance_tick(self) -> None:
        """Advance the simulation by one tick and move every rider.

        A failure in one rider is logged and that rider is reset, so the
        rest of the simulation keeps running.
        """
        self.current_tick += 1
        globalvar.set_value("current_tick", self.current_tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                LOG.exception("Rider %d failed; resetting it.", rider.rider_id)
                rider.reset()

    def submit_order(self, restaurant_pos: Any, customer_pos: Any) -> Dict[str, Any]:
        """Create an order, assign it, and simulate it until delivery.

        Args:
            restaurant_pos: ``(x, y)`` restaurant coordinates.
            customer_pos: ``(x, y)`` customer coordinates.

        Returns:
            Dictionary with keys "order", "rider" (or None), "new_rider_id"
            (or None), and "completed" (bool).
        """
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        pending = len(self.order_manager.pending_orders())
        new_rider_id = None
        if self.should_recruit(pending):
            new_rider_id = self.recruit_rider().rider_id
        result: Dict[str, Any] = {
            "order": order,
            "rider": None,
            "new_rider_id": new_rider_id,
            "completed": False,
        }
        rider = find_best_rider_for_order(order)
        if rider is None:
            LOG.warning("Order %d remains pending: no riders available.", order.id)
            return result
        self.order_manager.assign(order, rider)
        max_ticks = int(self.config["max_simulation_ticks"])
        ticks = 0
        while order.status != "completed" and ticks < max_ticks:
            self.advance_tick()
            ticks += 1
        result["rider"] = rider
        result["completed"] = order.status == "completed"
        return result

    def save_state(self, path: str) -> None:
        """Persist parameters, riders, and order history as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)

    def load_config(self, path: str) -> None:
        """Apply configuration parameters from a JSON file.

        Args:
            path: Path to the configuration file.
        """
        self.config.update(load_config_file(path))
        self.funds = int(self.config["initial_funds"])
        self._sync_globals()


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Reset global state and create a new system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialized SystemManager.
    """
    globalvar._init()
    config = load_config_file(config_path) if config_path else None
    return SystemManager(config)
