"""System-level state management: funds, rider roster, recruitment and persistence.

``init_system`` resets the global store and loads configuration. The
``SystemManager`` class offers an object-oriented view over that state.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import globalvar
from order_model import Order, sync_order_id_counter
from rider import DEFAULT_SPEED, IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: dict[str, Any] = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "rider_cost": 300,
    "rider_speed": DEFAULT_SPEED,
    "max_ticks_per_order": 10000,
    "default_save_file": "dispatch_state.json",
}


def load_config_file(path: Any) -> dict[str, Any]:
    """Load system parameter overrides from a JSON file.

    Only keys already present in ``DEFAULT_CONFIG`` are accepted. Any failure
    (missing file, bad JSON, wrong type) is logged and yields no overrides.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of valid overrides (empty on any failure).
    """
    try:
        with open(os.fspath(path), "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception as exc:  # any read/parse/type problem must not crash startup
        logger.warning("Could not read configuration %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object", path)
        return {}
    return {key: value for key, value in data.items() if key in DEFAULT_CONFIG}


def _merge_overrides(config: dict[str, Any], overrides: Any) -> None:
    """Merge overrides (dict or config file path) into ``config`` in place."""
    if overrides is None:
        return
    if isinstance(overrides, dict):
        config.update({k: v for k, v in overrides.items() if k in DEFAULT_CONFIG})
    else:
        config.update(load_config_file(overrides))


def init_system(config_path: Any = None) -> "SystemManager":
    """Initialise all core parameters on system startup.

    Sets the rider list to empty, the rider ID counter to 0, the running
    state to True, the tick to 0 and loads optional configuration.

    Args:
        config_path: Optional configuration. May be ``None``, a path to a
            JSON file, or a dictionary of parameter overrides.

    Returns:
        A ``SystemManager`` bound to the freshly initialised state.
    """
    globalvar._init()
    config = dict(DEFAULT_CONFIG)
    _merge_overrides(config, config_path)
    globalvar.set_value("config", config)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    logger.info("System initialised with funds %s", config["initial_funds"])
    return SystemManager()


class SystemManager:
    """Manages funds, riders and the running state of the simulation."""

    # ------------------------------------------------------------------
    # Configuration and simple state
    # ------------------------------------------------------------------
    @property
    def config(self) -> dict[str, Any]:
        """Active configuration dictionary."""
        config = globalvar.get_value("config")
        return config if config else dict(DEFAULT_CONFIG)

    def config_value(self, key: str) -> Any:
        """Return one configuration value, falling back to the default."""
        return self.config.get(key, DEFAULT_CONFIG.get(key))

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds") or 0)

    def add_funds(self, amount: int) -> int:
        """Add ``amount`` (may be negative) to the fund balance.

        Returns:
            The new balance.
        """
        new_balance = self.funds + int(amount)
        globalvar.set_value("funds", new_balance)
        return new_balance

    @property
    def current_tick(self) -> int:
        """Current simulated time unit."""
        return int(globalvar.get_value("tick") or 0)

    def advance_tick(self) -> int:
        """Increase the simulated time by one tick and return it."""
        new_tick = self.current_tick + 1
        globalvar.set_value("tick", new_tick)
        return new_tick

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running"))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    # ------------------------------------------------------------------
    # Rider roster (CRUD)
    # ------------------------------------------------------------------
    @property
    def riders(self) -> list[Rider]:
        """The dynamic rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def rider_count(self) -> int:
        """Number of riders currently in the roster."""
        return len(self.riders)

    def get_rider(self, rider_id: int) -> Rider | None:
        """Look up a rider by ID.

        Returns:
            The matching rider, or ``None``.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def next_rider_id(self) -> int:
        """Increment and return the rider ID counter."""
        counter = int(globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    # ------------------------------------------------------------------
    # Recruitment
    # ------------------------------------------------------------------
    def can_recruit(self) -> bool:
        """Return True when funds reach the recruitment threshold."""
        return self.funds >= int(self.config_value("recruit_threshold"))

    def recruit_rider(self) -> Rider:
        """Create a new idle rider and charge the recruitment cost.

        Returns:
            The newly created rider (state 0, idle).
        """
        cost = int(self.config_value("rider_cost"))
        self.add_funds(-cost)
        rider = Rider(
            self.next_rider_id(),
            speed=int(self.config_value("rider_speed")),
        )
        self.riders.append(rider)
        logger.info("Recruited rider %s (cost %s)", rider.rider_id, cost)
        return rider

    def recruit_if_eligible(self) -> Rider | None:
        """Recruit one rider if the funds threshold has been reached.

        Returns:
            The new rider, or ``None`` if no recruitment happened.
        """
        if self.can_recruit():
            return self.recruit_rider()
        return None

    # ------------------------------------------------------------------
    # Consistency
    # ------------------------------------------------------------------
    def validate_state(self) -> list[str]:
        """Check basic invariants of the system state.

        Returns:
            List of human readable problems found (empty when consistent).
        """
        problems: list[str] = []
        if not isinstance(globalvar.get_value("funds"), int):
            problems.append("funds is not an integer")
        ids = [rider.rider_id for rider in self.riders]
        if len(ids) != len(set(ids)):
            problems.append("duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state not in (0, 1, 2):
                problems.append(f"rider {rider.rider_id} has invalid state {rider.state}")
        return problems

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: str | None = None) -> str:
        """Write configuration, funds, riders and order history as JSON.

        Args:
            path: Destination file; defaults to the configured save file.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        target = path or str(self.config_value("default_save_file"))
        riders = self.riders
        data = {
            "config": self.config,
            "funds": self.funds,
            "rider_id_counter": int(globalvar.get_value("rider_id_counter") or 0),
            "tick": self.current_tick,
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "special_case": rider.special_case,
                    "order_ids": [order.id for order in rider.orders],
                }
                for rider in riders
            ],
            "orders": [order.to_dict() for order in globalvar.get_value("orders") or []],
            "pending_order_ids": [
                order.id for order in globalvar.get_value("pending_orders") or []
            ],
        }
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", target)
        return target

    def load_state(self, path: str | None = None) -> str:
        """Restore state previously written by ``save_state``.

        Args:
            path: Source file; defaults to the configured save file.

        Returns:
            The path that was read.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the content is malformed.
        """
        source = path or str(self.config_value("default_save_file"))
        try:
            with open(source, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {source}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"{source} does not contain a JSON object")

        orders = [Order.from_dict(item) for item in data.get("orders", [])]
        orders_by_id = {order.id: order for order in orders}
        riders: list[Rider] = []
        for item in data.get("riders", []):
            rider = Rider(
                int(item["rider_id"]),
                speed=int(item.get("speed", DEFAULT_SPEED)),
                x=int(item.get("x", 0)),
                y=int(item.get("y", 0)),
            )
            rider.orders = [
                orders_by_id[oid] for oid in item.get("order_ids", []) if oid in orders_by_id
            ]
            rider.state = int(item.get("state", IDLE))
            rider.special_case = bool(item.get("special_case", False))
            rider.resume_path()
            riders.append(rider)

        pending = [
            orders_by_id[oid]
            for oid in data.get("pending_order_ids", [])
            if oid in orders_by_id
        ]
        config = dict(DEFAULT_CONFIG)
        config.update({k: v for k, v in data.get("config", {}).items() if k in DEFAULT_CONFIG})
        max_rider_id = max((rider.rider_id for rider in riders), default=0)
        counter = max(int(data.get("rider_id_counter", 0)), max_rider_id)

        globalvar.set_value("config", config)
        globalvar.set_value("funds", int(data.get("funds", 0)))
        globalvar.set_value("tick", int(data.get("tick", 0)))
        globalvar.set_value("rider_id_counter", counter)
        globalvar.set_value("riders", riders)
        globalvar.set_value("orders", orders)
        globalvar.set_value("pending_orders", pending)
        sync_order_id_counter(max(orders_by_id, default=0))
        logger.info("State loaded from %s", source)
        return source
