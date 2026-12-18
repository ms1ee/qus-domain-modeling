"""System management: funds, rider recruitment, simulation clock, configuration
and persistence.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from rider import Rider, STATE_IDLE, STATE_PICKING_UP

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "config.json")

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
}


def load_config(path: str) -> Dict[str, int]:
    """Load system parameters from a JSON file.

    Missing or invalid files fall back to the defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of system parameters.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s; using defaults", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s is not a JSON object; using defaults", path)
        return config
    for key in DEFAULT_CONFIG:
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            config[key] = value
    return config


class SystemManager:
    """Manages system funds, riders, the simulation clock and state checks.

    Attributes:
        funds: System funds (integer, may become negative).
        rider_id_counter: Last issued rider ID.
        running_state: True while the main loop should keep running.
        recruit_threshold: Minimum funds required to recruit.
        recruit_cost: Funds deducted per recruited rider.
        config: Parameters in effect.
    """

    def __init__(self, config: Optional[Dict[str, int]] = None) -> None:
        """Create the system manager.

        Args:
            config: Optional parameter overrides (see DEFAULT_CONFIG).
        """
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config: Dict[str, int] = cfg
        self.funds: int = int(cfg["initial_funds"])
        self.rider_id_counter: int = 0
        self.running_state: bool = True
        self.recruit_threshold: int = int(cfg["recruit_threshold"])
        self.recruit_cost: int = int(cfg["recruit_cost"])

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders stored in the global store."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def idle_rider_count(self) -> int:
        """Return the number of riders in the idle state."""
        return sum(1 for r in self.riders if r.state == STATE_IDLE)

    def should_recruit(self, pending_orders: int) -> bool:
        """Return True if a new rider should be recruited.

        Trigger: funds >= recruit threshold and pending orders exceed idle riders.

        Args:
            pending_orders: Number of orders waiting for assignment.
        """
        return self.funds >= self.recruit_threshold and pending_orders > self.idle_rider_count()

    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            The newly created Rider (registered in the global rider list).
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.funds -= self.recruit_cost
        riders = self.riders
        if not any(r is rider for r in riders):
            riders.append(rider)
        logger.info("Recruited rider %s; funds now %s", rider.rider_id, self.funds)
        return rider

    def maybe_recruit(self, pending_orders: int) -> Optional[Rider]:
        """Recruit a rider if the trigger condition holds.

        Args:
            pending_orders: Number of orders waiting for assignment.

        Returns:
            The new Rider, or None if no rider was recruited.
        """
        if self.should_recruit(pending_orders):
            return self.recruit_rider()
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no active orders from the system.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.active_load() > 0:
                    return False
                self.riders.remove(rider)
                return True
        return False

    def tick(self) -> int:
        """Advance the simulation by one tick and move every rider.

        An error in one rider is logged and does not stop the others.

        Returns:
            The new simulation time.
        """
        now = globalvar.get_value("time", 0) + 1
        globalvar.set_value("time", now)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - isolate faults per rider
                logger.exception("Rider %s failed during tick %s", rider.rider_id, now)
        return now

    def check_consistency(self) -> List[str]:
        """Check the internal state for inconsistencies.

        Returns:
            List of human-readable issue descriptions (empty when consistent).
        """
        issues: List[str] = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.rider_id > self.rider_id_counter:
                issues.append(f"rider {rider.rider_id} exceeds id counter")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} listed under rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}"
                    )
            busy = rider.active_load() > 0
            if busy and rider.state == STATE_IDLE:
                issues.append(f"rider {rider.rider_id} is idle with active orders")
            if not busy and rider.state != STATE_IDLE:
                issues.append(f"rider {rider.rider_id} is busy without active orders")
        return issues

    def repair_state(self) -> int:
        """Repair rider states that disagree with their order lists.

        Returns:
            Number of riders whose state was corrected.
        """
        fixed = 0
        for rider in self.riders:
            busy = rider.active_load() > 0
            if busy and rider.state == STATE_IDLE:
                rider.state = STATE_PICKING_UP
                fixed += 1
            elif not busy and rider.state != STATE_IDLE:
                rider.state = STATE_IDLE
                rider.special_case = False
                fixed += 1
        if fixed:
            logger.warning("Repaired state of %s rider(s)", fixed)
        return fixed

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        self.running_state = False

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the system state."""
        return {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "running_state": self.running_state,
            "config": self.config,
        }


def init_system(config_path: str = DEFAULT_CONFIG_PATH) -> None:
    """Initialise the global store and the core system objects.

    Sets up the system funds (1000 by default), the empty rider list, the
    rider ID counter (0), the running state (True) and the simulation clock.

    Args:
        config_path: JSON configuration file; defaults are used if missing.
    """
    globalvar._init()
    config = load_config(config_path)
    system_manager = SystemManager(config)
    order_manager = OrderManager()
    globalvar.set_value("system", system_manager)
    globalvar.set_value("order_manager", order_manager)
    logger.info("System initialised with funds %s", system_manager.funds)


def get_system_manager() -> SystemManager:
    """Return the SystemManager created by init_system()."""
    return globalvar.get_value("system")


def get_order_manager() -> OrderManager:
    """Return the OrderManager created by init_system()."""
    return globalvar.get_value("order_manager")


def save_state(system_manager: SystemManager, order_manager: OrderManager, path: str) -> None:
    """Persist system parameters, riders and order history as JSON.

    Args:
        system_manager: The system manager to save.
        order_manager: The order manager whose orders are saved.
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    data = {
        "time": globalvar.get_value("time", 0),
        "system": system_manager.to_dict(),
        "riders": [r.to_dict() for r in system_manager.riders],
        "orders": [o.to_dict() for o in order_manager.order_list],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)
