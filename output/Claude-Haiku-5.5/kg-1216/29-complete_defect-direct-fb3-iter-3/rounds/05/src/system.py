"""System initialization, funds, rider recruitment and the simulation clock."""

import json
import logging
import os

import constants as C
import globalvar
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)


def format_event(entry):
    """Return a printable one-line description of a rider log entry."""
    order = ""
    if entry.get("order_id") is not None:
        order = f" order {entry['order_id']}"
    return (f"tick {entry['tick']}: rider {entry['rider_id']} "
            f"{entry['event']}{order} at ({entry['x']}, {entry['y']})")


def init_system():
    """Initialise global state and return a ready SystemManager.

    Resets the global variables, sets the initial funds and recruits the
    first rider(s) if the funds reach the hiring threshold.

    Returns:
        A SystemManager instance.
    """
    globalvar._init()
    globalvar.set_value("funds", C.INITIAL_FUNDS)
    manager = SystemManager()
    manager.check_recruitment()
    return manager


def apply_config(path=C.CONFIG_FILE):
    """Load system parameters from a JSON configuration file.

    Only integer values whose upper-case names already exist in
    ``constants`` are accepted. Unknown keys are ignored with a warning.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        True if a configuration file was read, otherwise False.
    """
    if not os.path.exists(path):
        return False
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("could not read configuration %s: %s", path, exc)
        return False
    if not isinstance(data, dict):
        logger.error("configuration %s must be a JSON object", path)
        return False
    for key, value in data.items():
        name = str(key).upper()
        if not hasattr(C, name):
            logger.warning("unknown configuration key %r ignored", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("configuration key %r must be an integer", key)
            continue
        setattr(C, name, value)
    return True


class SystemManager:
    """Manages funds, riders, orders and the simulated clock."""

    def __init__(self):
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """Current system funds."""
        return globalvar.get_value("funds", 0)

    @property
    def tick(self):
        """Current simulated time."""
        return globalvar.get_value("tick", 0)

    @property
    def riders(self):
        """The live rider list."""
        return globalvar.get_value("riders")

    @property
    def orders(self):
        """All orders created so far."""
        return globalvar.get_value("orders")

    @property
    def pending_orders(self):
        """Orders waiting for a rider."""
        return globalvar.get_value("pending_orders")

    # ------------------------------------------------------------------
    # Rider CRUD and recruitment
    # ------------------------------------------------------------------
    def create_rider(self):
        """Create a new idle rider with an auto-incremented id.

        Returns:
            The new Rider.
        """
        rider_id = globalvar.add_value("rider_id_counter", 1)
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("rider %s recruited", rider_id)
        return rider

    def get_rider(self, rider_id):
        """Return the rider with the given id, or None."""
        return next((r for r in self.riders if r.rider_id == rider_id), None)

    def remove_rider(self, rider_id):
        """Remove an idle rider (one with no assigned orders).

        Raises:
            KeyError: If no such rider exists.
            ValueError: If the rider still has orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise KeyError(f"rider {rider_id} does not exist")
        if rider.orders:
            raise ValueError(f"rider {rider_id} still has active orders")
        self.riders.remove(rider)
        logger.info("rider %s removed", rider_id)
        return True

    def check_recruitment(self):
        """Recruit riders while funds are at or above the hiring threshold.

        Each recruitment costs HIRE_COST funds.

        Returns:
            List of newly created Rider objects (may be empty).
        """
        created = []
        while (self.funds >= C.HIRING_THRESHOLD
               and len(self.riders) < C.MAX_RIDERS):
            created.append(self.create_rider())
            globalvar.add_value("funds", -C.HIRE_COST)
        return created

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def submit_order(self, res_pos, cus_pos):
        """Create and dispatch an order.

        Recruitment is checked first so that a newly recruited rider can
        take the order.

        Args:
            res_pos: (x, y) restaurant position.
            cus_pos: (x, y) customer position.

        Returns:
            dict with keys "order" (Order), "rider" (assigned Rider or None),
            and "new_rider_id" (id of a rider recruited for this order, or
            None).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        recruited = self.check_recruitment()
        rider = self.order_manager.submit(order)
        return {
            "order": order,
            "rider": rider,
            "new_rider_id": recruited[0].rider_id if recruited else None,
        }

    # ------------------------------------------------------------------
    # Simulated time
    # ------------------------------------------------------------------
    def advance_tick(self):
        """Advance the simulation by one tick.

        Steps: increment the clock, move every rider, charge wages, dispatch
        pending orders and recruit if funds allow.

        Returns:
            List of human-readable event strings produced during the tick.
        """
        events = []
        try:
            globalvar.add_value("tick", 1)
            current = self.tick
            for rider in list(self.riders):
                start = len(rider.log)
                rider.move()
                events.extend(format_event(e) for e in rider.log[start:])
            globalvar.add_value(
                "funds", -C.WAGE_PER_RIDER_TICK * len(self.riders))
            for order in self.order_manager.dispatch_pending():
                events.append(f"tick {current}: order {order.id} assigned "
                              f"to rider {order.rider_id}")
            for rider in self.check_recruitment():
                events.append(f"tick {current}: rider {rider.rider_id} "
                              f"recruited (funds {self.funds})")
        except Exception:  # pragma: no cover - defensive recovery path
            logger.exception("error during tick; recovering state")
            self.recover()
            events.append("internal error during tick; state recovered")
        return events

    def advance(self, count):
        """Advance the simulation by count ticks and return all events."""
        events = []
        for _ in range(count):
            events.extend(self.advance_tick())
        return events

    # ------------------------------------------------------------------
    # Consistency and persistence
    # ------------------------------------------------------------------
    def recover(self):
        """Repair global state after an unexpected error.

        Removes non-rider entries and duplicate ids, and resets riders
        without orders to idle with no route.
        """
        seen = set()
        cleaned = []
        for rider in globalvar.get_value("riders", []) or []:
            if not isinstance(rider, Rider) or rider.rider_id in seen:
                continue
            seen.add(rider.rider_id)
            if not rider.orders:
                rider.state = C.STATE_IDLE
            rider.route = []
            rider.route_target = None
            cleaned.append(rider)
        globalvar.set_value("riders", cleaned)
        logger.info("state recovered: %d riders", len(cleaned))

    def snapshot(self):
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "tick": self.tick,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "pending_orders": [o.id for o in self.pending_orders],
            "orders": [o.to_dict() for o in self.orders],
        }

    def save_state(self, path=C.STATE_FILE):
        """Write the current snapshot to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        return path
