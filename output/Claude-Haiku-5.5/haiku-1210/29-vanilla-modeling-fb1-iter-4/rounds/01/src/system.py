"""System management: funds, rider recruitment, time ticks and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from globalvar import get_value, set_value
from order import OrderManager
from order_model import Order, reset_order_ids
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

GRID_LIMIT = 800


def init_system() -> None:
    """Initialize all global state to its startup defaults.

    Sets funds to 1000, an empty rider list, rider ID counter 0, running
    state True, time 0, and resets order numbering.
    """
    globalvar._init()
    reset_order_ids()
    logger.info("System initialized with funds=%s", get_value("funds"))


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time."""

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Initialize the system and optionally load a JSON configuration.

        Args:
            config_path: Optional path to a JSON configuration file.
        """
        init_system()
        self.order_manager = OrderManager()
        self.path_planner = PathPlanner()
        if config_path:
            self.load_config(config_path)

    # ----- global state accessors -------------------------------------------
    @property
    def funds(self) -> int:
        """System fund balance."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last assigned rider ID."""
        return int(get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Main loop control flag."""
        return bool(get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        set_value("is_running", bool(value))

    @property
    def current_time(self) -> int:
        """Simulated time in ticks."""
        return int(get_value("current_time", 0))

    @current_time.setter
    def current_time(self, value: int) -> None:
        set_value("current_time", int(value))

    @property
    def rider_list(self) -> List[Rider]:
        """All riders (live list)."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    @property
    def config(self) -> Dict[str, Any]:
        """System configuration dictionary (live)."""
        return get_value("config")

    @property
    def all_orders(self) -> List[Order]:
        """Every order created in this session."""
        return self.order_manager.all_orders

    @property
    def pending_orders(self) -> List[Order]:
        """Orders waiting for a rider."""
        return self.order_manager.pending_orders

    def active_orders(self) -> List[Order]:
        """Orders that are not yet completed."""
        return [o for o in self.all_orders if o.status != "completed"]

    def get_rider(self, rider_id: Optional[int]) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.rider_list:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ----- rider management --------------------------------------------------
    def idle_rider_count(self) -> int:
        """Number of riders with state idle and no assigned orders."""
        return sum(1 for r in self.rider_list if r.state == 0 and not r.orders)

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider if funds allow.

        Recruitment requires funds >= recruit_threshold and deducts
        recruit_cost from the funds.

        Returns:
            The new rider, or None if funds are insufficient.
        """
        threshold = int(self.config.get("recruit_threshold", 300))
        cost = int(self.config.get("recruit_cost", 300))
        if self.funds < threshold:
            logger.info("Recruitment skipped: funds %d below %d", self.funds, threshold)
            return None
        self.funds = self.funds - cost
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.rider_list.append(rider)
        logger.info("Recruited rider #%d (funds now %d)", rider.rider_id, self.funds)
        return rider

    def ensure_capacity(self) -> List[Rider]:
        """Recruit riders while pending orders exceed idle riders and funds allow.

        Returns:
            Riders recruited during this call.
        """
        recruited: List[Rider] = []
        while len(self.pending_orders) > self.idle_rider_count():
            rider = self.recruit_rider()
            if rider is None:
                break
            recruited.append(rider)
        return recruited

    # ----- order flow --------------------------------------------------------
    def submit_order(
        self, restaurant_pos: Tuple[int, int], customer_pos: Tuple[int, int]
    ) -> Dict[str, Any]:
        """Create an order, recruit if needed, and assign it.

        Args:
            restaurant_pos: Restaurant ``(x, y)``.
            customer_pos: Customer ``(x, y)``.

        Returns:
            Dict with keys "order", "rider" (assigned rider or None) and
            "new_rider" (recruited rider or None).

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        recruited = self.ensure_capacity()
        self.order_manager.assign_pending_orders()
        rider = self.get_rider(order.rider_id) if order.rider_id is not None else None
        return {
            "order": order,
            "rider": rider,
            "new_rider": recruited[0] if recruited else None,
        }

    # ----- time --------------------------------------------------------------
    def tick(self, steps: int = 1) -> None:
        """Advance simulated time and move every rider.

        Args:
            steps: Number of ticks to advance.
        """
        for _ in range(max(0, int(steps))):
            self.current_time = self.current_time + 1
            riders = self.rider_list
            positions = [(r.x, r.y) for r in riders]
            for index, rider in enumerate(riders):
                occupied = {p for j, p in enumerate(positions) if j != index}
                rider.move(occupied)
                positions[index] = (rider.x, rider.y)
            self.order_manager.assign_pending_orders()

    # ----- consistency -------------------------------------------------------
    def check_consistency(self) -> List[str]:
        """Return a list of detected state inconsistencies."""
        issues: List[str] = []
        riders = self.rider_list
        ids = [r.rider_id for r in riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        for rider in riders:
            if rider.rider_id > self.rider_id_counter:
                issues.append(f"rider #{rider.rider_id} exceeds the ID counter")
            if rider.state not in (0, 1, 2):
                issues.append(f"rider #{rider.rider_id} has invalid state {rider.state}")
            if rider.state != 0 and not rider.orders:
                issues.append(
                    f"rider #{rider.rider_id} is {rider.status_name} without orders"
                )
            if not (0 <= rider.x <= GRID_LIMIT and 0 <= rider.y <= GRID_LIMIT):
                issues.append(f"rider #{rider.rider_id} is outside the map")
        return issues

    def repair_state(self) -> List[str]:
        """Repair detected inconsistencies and return descriptions of the fixes."""
        fixes: List[str] = []
        for rider in self.rider_list:
            if rider.state != 0 and not rider.orders:
                rider.state = 0
                rider.path = []
                rider.special_case = False
                fixes.append(f"reset rider #{rider.rider_id} to idle")
            rider.x = min(max(rider.x, 0), GRID_LIMIT)
            rider.y = min(max(rider.y, 0), GRID_LIMIT)
        return fixes

    # ----- persistence -------------------------------------------------------
    def save_state(self, path: str) -> bool:
        """Write system parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            True on success, False if the file could not be written.
        """
        data = {
            "current_time": self.current_time,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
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
                for r in self.rider_list
            ],
            "orders": [o.to_dict() for o in self.all_orders],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as exc:
            logger.error("Could not save state to %s: %s", path, exc)
            return False
        logger.info("State saved to %s", path)
        return True

    def load_config(self, path: str) -> bool:
        """Load system parameters from a JSON configuration file.

        Recognized keys: initial_funds, recruit_threshold, recruit_cost,
        rider_speed, max_wait_ticks, start_position.

        Args:
            path: Path to the JSON file.

        Returns:
            True if the file was loaded, False otherwise (defaults are kept).
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                raise ValueError("configuration root must be an object")
            config = self.config
            for key in ("recruit_threshold", "recruit_cost", "rider_speed", "max_wait_ticks"):
                if key in data:
                    config[key] = int(data[key])
            if "start_position" in data:
                start = data["start_position"]
                config["start_position"] = [int(start[0]), int(start[1])]
            if "initial_funds" in data:
                self.funds = int(data["initial_funds"])
        except (OSError, json.JSONDecodeError, ValueError, TypeError, IndexError) as exc:
            logger.warning("Could not load configuration %s: %s", path, exc)
            return False
        logger.info("Configuration loaded from %s", path)
        return True
