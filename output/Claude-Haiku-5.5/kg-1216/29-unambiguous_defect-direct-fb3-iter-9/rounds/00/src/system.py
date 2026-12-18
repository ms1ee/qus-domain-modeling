"""System manager: funds, rider recruitment, simulation clock and persistence."""

import json
import logging
import os
from typing import Optional, Tuple

import globalvar
from order import OrderManager, find_best_rider_for_order
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG = {
    "initial_funds": 10000,
    "rider_cost": 500,
    "operating_cost_per_tick": 1,
    "max_riders": 12,
    "initial_riders": 2,
}


def load_config(path: Optional[str]) -> dict:
    """Load system parameters from a JSON file.

    Unknown keys are ignored. Missing or malformed files yield an empty
    dict so that defaults are used.

    Args:
        path: Path to the JSON configuration file, or None.

    Returns:
        Mapping of recognised parameter names to integer values.
    """
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read config %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.error("Config %s must contain a JSON object", path)
        return {}
    config = {}
    for key in DEFAULT_CONFIG:
        if key in data:
            try:
                config[key] = int(data[key])
            except (TypeError, ValueError):
                logger.error("Invalid value for config key %s", key)
    return config


def init_system(config_path: Optional[str] = None) -> "SystemManager":
    """Initialise global state and return the system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A configured :class:`SystemManager`.
    """
    globalvar._init()
    config = dict(DEFAULT_CONFIG)
    config.update(load_config(config_path))
    return SystemManager(config)


class SystemManager:
    """Manages system funds, rider resources and the simulation clock.

    Attributes:
        config: Active system parameters.
        order_manager: Shared :class:`order.OrderManager`.
    """

    def __init__(self, config: dict) -> None:
        """Set up funds, rider list and clock from ``config``.

        Args:
            config: System parameters (see ``DEFAULT_CONFIG``).
        """
        self.config = dict(config)
        self.order_manager = OrderManager()
        globalvar.set_value("config", self.config)
        globalvar.set_value("funds", int(self.config["initial_funds"]))
        globalvar.set_value("riders", [])
        globalvar.set_value("rider_id_counter", 0)
        globalvar.set_value("running", True)
        globalvar.set_value("tick", 0)
        for _ in range(int(self.config["initial_riders"])):
            self.recruit_rider()

    @property
    def riders(self) -> list:
        """The live list of riders."""
        return globalvar.get_value("riders")

    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return globalvar.get_value("funds", 0)

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return globalvar.get_value("tick", 0)

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return globalvar.get_value("running", False)

    def shutdown(self) -> None:
        """Stop the main loop."""
        globalvar.set_value("running", False)

    def _adjust_funds(self, delta: int) -> None:
        """Add ``delta`` (may be negative) to the fund balance."""
        globalvar.set_value("funds", self.funds + delta)

    def idle_riders(self) -> list:
        """Return riders that have no assigned orders."""
        return [r for r in self.riders if not r.orders]

    def needs_recruit(self) -> bool:
        """Return True when no rider is idle and recruitment is affordable."""
        return (not self.idle_riders()
                and len(self.riders) < int(self.config["max_riders"])
                and self.funds >= int(self.config["rider_cost"]))

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider if capacity and funds allow.

        Returns:
            The new :class:`rider.Rider`, or None if recruitment is not
            possible.
        """
        if len(self.riders) >= int(self.config["max_riders"]):
            return None
        cost = int(self.config["rider_cost"])
        if self.funds < cost:
            return None
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self._adjust_funds(-cost)
        self.riders.append(rider)
        logger.info("Recruited rider %s (cost %s)", rider_id, cost)
        return rider

    def dispatch_order(self, order) -> Tuple[Rider, bool]:
        """Assign ``order`` to the best rider, recruiting one if needed.

        Args:
            order: Order to dispatch.

        Returns:
            Tuple ``(rider, new_rider_added)``.

        Raises:
            RuntimeError: If no rider has capacity and none can be recruited.
        """
        new_rider = False
        if self.needs_recruit():
            new_rider = self.recruit_rider() is not None
        best = find_best_rider_for_order(order)
        if best is None:
            best = self.recruit_rider()
            if best is None:
                raise RuntimeError("no rider capacity or insufficient funds")
            new_rider = True
        self.order_manager.assign(order, best)
        return best, new_rider

    def tick(self) -> None:
        """Advance the simulation by one tick.

        Increments the clock, moves every rider, and charges operating costs
        for riders currently on duty. Errors in one rider are logged and the
        rider is recovered without stopping the simulation.
        """
        if not self.running:
            return
        globalvar.set_value("tick", self.tick + 1)
        on_duty = 0
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep simulation alive
                logger.exception("Rider %s failed during tick", rider.rider_id)
                rider.recover()
            if rider.orders:
                on_duty += 1
        self._adjust_funds(-int(self.config["operating_cost_per_tick"])
                           * on_duty)

    def advance(self, ticks: int) -> None:
        """Run :meth:`tick` ``ticks`` times.

        Args:
            ticks: Number of ticks to simulate.
        """
        for _ in range(ticks):
            self.tick()

    def snapshot(self) -> dict:
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [{
                "rider_id": r.rider_id,
                "x": r.x,
                "y": r.y,
                "speed": r.speed,
                "state": r.state,
                "special_case": r.special_case,
                "order_ids": [o.id for o in r.orders],
                "total_distance": r.total_distance,
            } for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.all_orders()],
        }

    def save_state(self, path: str) -> str:
        """Write the system snapshot to a JSON file atomically.

        Args:
            path: Destination file path.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        data = self.snapshot()
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        logger.info("State saved to %s", path)
        return path


__all__ = ["SystemManager", "init_system", "load_config", "DEFAULT_CONFIG",
           "STATE_IDLE"]
