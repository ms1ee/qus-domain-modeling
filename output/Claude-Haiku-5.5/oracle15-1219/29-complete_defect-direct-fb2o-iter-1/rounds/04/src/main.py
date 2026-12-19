"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [config.json]
Set DISPATCH_DEBUG=1 to enable debug logging.
"""

import logging
import math
import os
import sys

import globalvar
from display import DisplayManager
from input_manager import COMMANDS, CommandError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import init_system

logger = logging.getLogger("dispatch")

BANNER = (
    "=== Food Delivery Dispatch Simulator ===\n"
    "Type 'help' for commands. Shortcuts: s, st, o, r, m, t, h, q."
)


class Application:
    """Owns the subsystems and runs the interactive command loop."""

    def __init__(self, config_path=None):
        """Initialize the system and all managers.

        Args:
            config_path: Optional configuration file path.
        """
        self.system = init_system(config_path)
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.input = InputManager()
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self):
        """Run the main interactive loop until quit or end of input."""
        print(BANNER)
        print(f"Initial riders: {len(self.system.riders)}, funds: {self.system.funds}")
        while globalvar.get_value("running", True):
            try:
                line = self.input.read_line()
                if not line:
                    continue
                command, args = self.input.parse(line)
                self.handlers[command](args)
            except CommandError as exc:
                print(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except Exception:  # noqa: BLE001 - top-level recovery boundary
                logger.exception("Unexpected failure while handling command")
                print("Unexpected internal error. Verifying system state...")
                for issue in self.system.verify_and_repair():
                    print(f"  repaired: {issue}")
        print("Goodbye.")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Create an order, dispatch it and simulate until delivery."""
        if args:
            tokens = args
        else:
            tokens = input(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        coords = InputManager.parse_coordinates(tokens)

        order = self.orders.create_order(coords)
        hired = self.system.recruit_if_needed()
        rider = self.orders.dispatch(order)
        if rider is None:
            self.orders.cancel(order)
            raise CommandError("No rider is available to take this order.")

        if hired:
            ids = ", ".join(f"#{r.rider_id}" for r in hired)
            print(f"New rider(s) recruited: {ids}")
        else:
            print("No new rider added (funds below recruitment threshold).")
        print(f"Order #{order.id} accepted at tick {order.start_time}.")
        print(f"Restaurant grid center: {order.res_pos}")
        print(f"Customer grid center: {order.cus_pos}")
        print(
            f"Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
            f"speed {rider.speed} units/tick"
        )

        route = PathPlanner.route((rider.x, rider.y), [order.res_pos, order.cus_pos])
        length = PathPlanner.route_length(route)
        estimate = math.ceil(length / rider.speed)
        print(
            f"Planned route length: {length} units, estimated time: {estimate} ticks "
            "(single-order estimate)"
        )
        print(
            self.display.render_map(
                riders=[rider],
                route=route,
                restaurants=[order.res_pos],
                customers=[order.cus_pos],
            )
        )

        max_ticks = int(self.system.config["max_ticks_per_order"])
        done = self.system.run_until(lambda: order.status == "completed", max_ticks)
        if done:
            print(
                f"Order #{order.id} delivered at tick {order.complete_time} "
                f"(time taken {order.time_taken} ticks, distance {order.distance}, "
                f"efficiency {order.efficiency})."
            )
        else:
            print(
                f"Order #{order.id} is still in progress after {max_ticks} ticks. "
                "Use 'tick' to continue the simulation."
            )

    def cmd_status(self, args):
        """Show funds, rider count and per-rider details, then verify state."""
        print(
            self.display.format_status(
                self.system.funds, self.system.current_tick, self.system.riders
            )
        )
        issues = self.system.verify_and_repair()
        if issues:
            for issue in issues:
                print(f"  repaired: {issue}")
        else:
            print("Consistency check: OK")

    def cmd_orders(self, args):
        """List all orders with timing and assignment details."""
        print(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, args):
        """Show the full status change log of every rider."""
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Show the ASCII map with riders and active orders."""
        active = self.orders.active_orders()
        print(
            self.display.render_map(
                riders=self.system.riders,
                restaurants=[o.res_pos for o in active],
                customers=[o.cus_pos for o in active],
            )
        )

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = InputManager.parse_tick_count(args)
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}")

    def cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else self.system.config["save_file"]
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise CommandError(f"Could not save to '{path}': {exc}") from None
        print(f"State saved to {path}")

    def cmd_history(self, args):
        """Print previously entered commands."""
        if not self.input.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.input.history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args):
        """Print the command list."""
        print("Commands:")
        for description in COMMANDS.values():
            print(f"  {description}")
        print("History: '!!' repeats the last command, '!n' repeats entry n.")

    def cmd_quit(self, args):
        """Stop the main loop."""
        globalvar.set_value("running", False)


def main(argv=None):
    """Program entry point.

    Args:
        argv: Argument list; argv[1] may be a config file path.

    Returns:
        Process exit code.
    """
    argv = sys.argv if argv is None else argv
    level = logging.DEBUG if os.environ.get("DISPATCH_DEBUG") == "1" else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config_path = argv[1] if len(argv) > 1 else None
    app = Application(config_path)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
