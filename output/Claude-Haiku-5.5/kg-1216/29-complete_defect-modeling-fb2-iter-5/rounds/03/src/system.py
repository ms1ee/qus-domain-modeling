"""System initialization and the core SystemManager."""

import logging

import globalvar
from config import DEFAULT_CONFIG
from order import OrderManager
from rider import Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Manages funds, riders, the simulation clock and order flow.

    Funds, rider list, tick counter and running flag are stored in the global
    variable store so every module sees the same state.
    """

    def __init__(
        self,
        initial_funds: int = 0,
        recruit_threshold: int = 300,
        recruit_cost: int = 300,
        delivery_fee: int = 100,
        rider_speed: int = 50,
    ):
        """Create the manager and set initial parameters.

        Args:
            initial_funds: Starting system funds (may be negative).
            recruit_threshold: Funds level at which a rider is recruited.
            recruit_cost: Amount deducted from funds per recruited rider.
            delivery_fee: Income credited per completed delivery.
            rider_speed: Speed assigned to newly recruited riders.

        Raises:
            ValueError: If recruit_cost or rider_speed is not positive.
        """
        if recruit_cost <= 0:
            raise ValueError("recruit_cost must be positive")
        if rider_speed <= 0:
            raise ValueError("rider_speed must be positive")
        if globalvar.get_value("riders") is None:
            globalvar.set_value("riders", [])
        globalvar.set_value("funds", int(initial_funds))
        globalvar.set_value("rider_id_counter", 0)
        globalvar.set_value("is_running", True)
        globalvar.set_value("current_tick", 0)
        self.recruit_threshold = int(recruit_threshold)
        self.recruit_cost = int(recruit_cost)
        self.delivery_fee = int(delivery_fee)
        self.rider_speed = int(rider_speed)
        self.order_manager = OrderManager()

    # ---------------------------------------------------------- state access
    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> list:
        """List of all riders currently managed by the system."""
        return globalvar.get_value("riders")

    @property
    def current_tick(self) -> int:
        """Current simulated tick."""
        return globalvar.get_value("current_tick", 0)

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return globalvar.get_value("is_running", True)

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    # ----------------------------------------------------------- operations
    def add_funds(self, amount: int) -> None:
        """Add (or subtract, when negative) an integer amount to the funds."""
        self.funds = self.funds + int(amount)

    def create_rider(self) -> Rider:
        """Create a new idle rider with a unique auto-incremented id."""
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=self.rider_speed)
        self.riders.append(rider)
        logger.info("Rider %s recruited", rider.rider_id)
        return rider

    def try_recruit(self) -> list:
        """Recruit riders while funds are at or above the threshold.

        Each recruit costs `recruit_cost` from the funds.

        Returns:
            The list of riders created in this call (may be empty).
        """
        created = []
        while self.funds >= self.recruit_threshold:
            self.funds = self.funds - self.recruit_cost
            created.append(self.create_rider())
        return created

    def find_rider(self, rider_id: int):
        """Return the rider with rider_id, or None if not found."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def submit_order(self, res_pos, cus_pos):
        """Create an order, recruit riders if funded, and assign it.

        Args:
            res_pos: [x, y] restaurant coordinates.
            cus_pos: [x, y] customer coordinates.

        Returns:
            Tuple (order, rider, new_riders): the Order, the rider it was
            assigned to (None if still pending), and the list of riders
            recruited during this call.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        new_riders = self.try_recruit()
        self.order_manager.assign_pending()
        rider = None
        if order.rider_id is not None:
            rider = self.find_rider(order.rider_id)
        return order, rider, new_riders

    def tick(self) -> list:
        """Advance the simulation by one tick.

        Every rider moves once; completed deliveries credit the delivery fee;
        pending orders are assigned; new riders are recruited if funded.

        Returns:
            List of Orders completed during this tick.
        """
        globalvar.set_value("current_tick", self.current_tick + 1)
        completed = []
        for rider in list(self.riders):
            done = rider.move()
            if done is not None:
                self.add_funds(self.delivery_fee)
                completed.append(done)
        self.order_manager.assign_pending()
        self.try_recruit()
        return completed

    def check_consistency(self) -> list:
        """Verify internal state consistency.

        Returns:
            A list of human-readable problem descriptions (empty when healthy).
        """
        problems = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state not in (0, 1, 2):
                problems.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state == 0 and rider.orders:
                problems.append(f"rider {rider.rider_id} is idle but has queued orders")
            if rider.state != 0 and not rider.orders:
                problems.append(f"rider {rider.rider_id} is active without orders")
        for order in globalvar.get_value("orders") or []:
            if order.status == "completed":
                continue
            if order.rider_id is None:
                if order not in (globalvar.get_value("pending_orders") or []):
                    problems.append(f"order {order.id} unassigned and not pending")
                continue
            rider = self.find_rider(order.rider_id)
            if rider is None or order not in rider.orders:
                problems.append(f"order {order.id} not found on rider {order.rider_id}")
        return problems

    def snapshot(self) -> dict:
        """Return a JSON-serializable snapshot of the whole system state."""
        return {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in globalvar.get_value("orders") or []],
        }


def init_system(settings=None) -> SystemManager:
    """Initialize global state and the system manager.

    Resets the global variable store, applies configuration parameters and
    performs the automatic initial rider recruitment.

    Args:
        settings: Optional dict overriding DEFAULT_CONFIG keys.

    Returns:
        The initialized SystemManager.
    """
    globalvar._init()
    cfg = dict(DEFAULT_CONFIG)
    if settings:
        cfg.update(settings)
    manager = SystemManager(
        initial_funds=cfg["initial_funds"],
        recruit_threshold=cfg["recruit_threshold"],
        recruit_cost=cfg["recruit_cost"],
        delivery_fee=cfg["delivery_fee"],
        rider_speed=cfg["rider_speed"],
    )
    manager.try_recruit()
    logger.info("System initialized with %d rider(s)", len(manager.riders))
    return manager
