"""System initialization, rider recruitment, simulation ticks and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from config import load_config
from geometry import is_valid_coordinate
from rider import Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Core manager for funds, riders and the simulation clock."""

    def __init__(self, config: Dict[str, Any]) -> None:
        """Create the manager with the given configuration.

        Args:
            config: System parameters dictionary.
        """
        self.config = config

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    def add_funds(self, amount: int) -> None:
        """Add (or subtract, if negative) an amount from system funds."""
        globalvar.set_value("funds", self.funds + int(amount))

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        return globalvar.get_value("riders", [])

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def can_recruit(self) -> bool:
        """Return True if funds and capacity allow recruiting a rider."""
        return (
            len(self.riders) < int(self.config["max_riders"])
            and self.funds >= int(self.config["recruit_cost"])
        )

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider, deducting the recruitment cost.

        Returns:
            The new Rider, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            return None
        new_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        self.add_funds(-int(self.config["recruit_cost"]))
        logger.info("Recruited rider #%s", new_id)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider (no assigned orders) from the system.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        return True

    @property
    def running(self) -> bool:
        """Whether the main loop should continue."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        globalvar.set_value("running", False)

    def tick(self) -> int:
        """Advance the simulation by one tick and move every rider.

        Errors raised by an individual rider are logged and that rider is
        recovered, so one failure does not stop the simulation.

        Returns:
            The new tick value.
        """
        if not self.running:
            return int(globalvar.get_value("tick", 0))
        new_tick = int(globalvar.get_value("tick", 0)) + 1
        globalvar.set_value("tick", new_tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path by design
                logger.exception("Rider #%s failed; recovering", rider.rider_id)
                rider.recover()
        return new_tick

    def check_consistency(self) -> List[str]:
        """Verify internal invariants and return a list of problems found."""
        issues: List[str] = []
        if not isinstance(globalvar.get_value("funds"), int):
            issues.append("funds is not an integer")
        ids = [rider.rider_id for rider in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state not in (Rider.IDLE, Rider.PICKING_UP, Rider.DELIVERING):
                issues.append(f"rider #{rider.rider_id} has invalid state {rider.state}")
            if not (is_valid_coordinate(rider.x) and is_valid_coordinate(rider.y)):
                issues.append(f"rider #{rider.rider_id} is outside the map")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order #{order.id} is listed by rider #{rider.rider_id} "
                        f"but assigned to #{order.rider_id}"
                    )
                if order.status == "completed":
                    issues.append(f"completed order #{order.id} still held by rider")
        return issues

    def save_state(self, path: str) -> None:
        """Export parameters, riders and orders to a JSON file.

        Args:
            path: Destination file path.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": globalvar.get_value("tick", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
        }
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialize global state and return the system manager.

    Sets funds, empty rider list, rider ID counter at 0, running state True,
    tick counter at 0 and loads system parameters.

    Args:
        config_path: Optional JSON configuration file path.

    Returns:
        A configured SystemManager.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("config", config)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_counter", 0)
    logger.info("System initialized with funds=%s", config["initial_funds"])
    return SystemManager(config)
