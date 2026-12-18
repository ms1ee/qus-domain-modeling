"""System-level management: funds, rider recruitment, and state persistence.

Business rules:
    * Every accepted order adds ``order_fee`` to system funds.
    * When funds reach ``recruit_threshold`` (default 300), a new rider is
      recruited and ``recruit_cost`` (default 300) is deducted.
    * Each rider costs ``rider_upkeep`` per tick, so funds may go negative.
"""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_fee": 100,
    "rider_upkeep": 1,
    "rider_speed": 10,
    "initial_funds": 0,
}


class SystemManager:
    """Core coordinator for funds, riders, orders, and simulation time."""

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Create the system manager and apply configuration.

        Args:
            config_path: Optional path to a JSON configuration file.
        """
        self.config: Dict[str, int] = dict(DEFAULT_CONFIG)
        if config_path:
            self.load_config(config_path)
        globalvar.set_value("funds", int(self.config["initial_funds"]))
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """List of riders currently managed by the system."""
        return globalvar.get_value("riders")

    @property
    def tick_count(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    # ------------------------------------------------------------------
    # Funds and recruitment
    # ------------------------------------------------------------------
    def add_funds(self, amount: int) -> int:
        """Add (or subtract, if negative) funds.

        Args:
            amount: Signed amount to add.

        Returns:
            The new fund balance.
        """
        new_value = self.funds + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    def create_rider(self) -> Rider:
        """Create a rider with an auto-incremented ID and register it.

        Returns:
            The newly created Rider (state idle).
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        return rider

    def recruit_rider_if_needed(self) -> Optional[Rider]:
        """Recruit a rider automatically when funds reach the threshold.

        Returns:
            The recruited Rider, or None if funds are below the threshold.
        """
        if self.funds >= int(self.config["recruit_threshold"]):
            rider = self.create_rider()
            self.add_funds(-int(self.config["recruit_cost"]))
            logger.info("Recruited rider R%d", rider.rider_id)
            return rider
        return None

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Look up a rider by ID.

        Args:
            rider_id: Rider identifier.

        Returns:
            The matching Rider, or None.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no orders from the system.

        Args:
            rider_id: Rider identifier.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders or rider.state != STATE_IDLE:
            return False
        self.riders.remove(rider)
        return True

    # ------------------------------------------------------------------
    # Orders and simulation
    # ------------------------------------------------------------------
    def place_order(self, res_pos, cus_pos) -> Dict[str, Any]:
        """Accept a new order: collect fee, maybe recruit, and dispatch.

        Args:
            res_pos: Restaurant (x, y) coordinates.
            cus_pos: Customer (x, y) coordinates.

        Returns:
            Dict with keys ``order``, ``new_rider`` (Rider or None), and
            ``rider`` (assigned Rider or None if queued).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        self.add_funds(int(self.config["order_fee"]))
        order = self.order_manager.create_order(res_pos, cus_pos)
        new_rider = self.recruit_rider_if_needed()
        rider = self.order_manager.dispatch(order)
        return {"order": order, "new_rider": new_rider, "rider": rider}

    def tick(self) -> None:
        """Advance the simulation by one tick.

        Moves every rider, charges upkeep, recruits if funds allow, and
        assigns pending orders. Errors in one rider are logged and recovered
        without stopping the simulation.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        occupied = {rider.position for rider in self.riders}
        for rider in list(self.riders):
            try:
                rider.move(occupied)
            except Exception:  # noqa: BLE001 - keep simulation running
                logger.exception("Error moving R%d; resetting its route",
                                 rider.rider_id)
                rider.route = []
        self.add_funds(-int(self.config["rider_upkeep"]) * len(self.riders))
        self.recruit_rider_if_needed()
        self.order_manager.process_pending()

    def run_ticks(self, count: int) -> None:
        """Advance the simulation several ticks.

        Args:
            count: Number of ticks to run (non-negative).
        """
        for _ in range(max(0, int(count))):
            self.tick()

    def check_consistency(self) -> int:
        """Repair inconsistent rider states.

        Returns:
            Number of repairs performed.
        """
        fixes = 0
        for rider in self.riders:
            if rider.state != STATE_IDLE and not rider.orders:
                rider.state = STATE_IDLE
                rider.route = []
                fixes += 1
            elif rider.state == STATE_IDLE and rider.orders:
                rider.on_order_added()
                fixes += 1
        if fixes:
            logger.warning("Consistency check repaired %d rider(s)", fixes)
        return fixes

    def snapshot(self) -> Dict[str, Any]:
        """Return a summary of the current system state.

        Returns:
            Dictionary with tick, funds, rider details, and order counts.
        """
        orders = self.order_manager.all_orders()
        return {
            "tick": self.tick_count,
            "funds": self.funds,
            "rider_count": len(self.riders),
            "riders": [r.to_dict() for r in self.riders],
            "pending_orders": len(self.order_manager.pending_orders()),
            "active_orders": sum(1 for o in orders
                                 if o.status not in ("completed", "pending")),
            "completed_orders": len(self.order_manager.completed_orders()),
        }

    # ------------------------------------------------------------------
    # Configuration and persistence
    # ------------------------------------------------------------------
    def load_config(self, path: str) -> None:
        """Load system parameters from a JSON file.

        The file may contain the parameters directly or under a
        ``"parameters"`` key. Unknown keys are ignored. Missing or malformed
        files fall back to defaults with a log message.

        Args:
            path: Path to the JSON configuration file.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError:
            logger.info("Config file %s not found; using defaults", path)
            return
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read config %s: %s", path, exc)
            return
        params = data.get("parameters", data) if isinstance(data, dict) else {}
        for key in DEFAULT_CONFIG:
            if key not in params:
                continue
            try:
                self.config[key] = int(params[key])
            except (TypeError, ValueError):
                logger.warning("Invalid value for config key %s", key)
        if self.config["rider_speed"] <= 0:
            logger.warning("rider_speed must be positive; using default")
            self.config["rider_speed"] = DEFAULT_CONFIG["rider_speed"]

    def save_state(self, path: str) -> bool:
        """Persist parameters, riders, and order history as JSON.

        Args:
            path: Destination file path.

        Returns:
            True on success, False if the file could not be written.
        """
        data = {
            "config": self.config,
            "snapshot": self.snapshot(),
            "riders": [r.to_dict(include_log=True) for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.all_orders()],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, default=str)
        except OSError as exc:
            logger.error("Failed to save state to %s: %s", path, exc)
            return False
        logger.info("State saved to %s", path)
        return True


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Reset global variables and create a ready-to-use system.

    Initial values: empty rider list, rider ID counter 0, running True,
    funds from configuration (default 0), tick 0.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialized SystemManager.
    """
    globalvar._init()
    return SystemManager(config_path)
