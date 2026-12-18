"""Command-line entry point for the food delivery dispatch simulator."""

import argparse
import logging
import math
import sys

import config
import system
from display import DisplayManager
from input_manager import CommandError, InputManager
from order import OrderManager
from order_model import ORDER_COMPLETED
from path_planner import PathPlanner
from rider import STATE_IDLE  # noqa: F401  (kept for documentation)

logger = logging.getLogger("dispatch")


class Application:
    """Interactive command loop tying all modules together."""

    def __init__(self, input_func=None, output=print):
        """Create the application.

        Args:
            input_func (callable | None): Line reader, injectable for tests.
            output (callable): Output function, defaults to ``print``.
        """
        system.get_manager()
        self.system = system.get_manager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager(input_func)
        self.out = output
        self._handlers = {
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
        """Run the main command loop until quit/exit or end of input."""
        self.out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running():
            try:
                line = self.inputs.read_line("dispatch> ")
                name, args = InputManager.parse_command(line)
                if name is None:
                    continue
                self._handlers[name](args)
            except EOFError:
                self.out("")
                break
            except KeyboardInterrupt:
                self.out("\nInterrupted. Type 'quit' to exit.")
            except (CommandError, ValueError, RuntimeError, KeyError) as exc:
                self.out(f"Error: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the session alive
                logger.exception("Unexpected error")
                self.out(f"Unexpected error: {exc}")

    def cmd_start(self, args):
        """Accept an order, assign a rider and run the delivery to completion."""
        if args:
            coords = args
        else:
            raw = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            )
            coords = raw.split()
        res_pos, cus_pos = InputManager.parse_coordinates(coords)

        hired = self.system.recruit_if_needed()
        order = self.orders.create_order(res_pos, cus_pos)
        rider = self.orders.assign_order(order)
        if rider is None:
            self.orders.cancel_order(order)
            raise RuntimeError("No rider is available to accept the order.")

        if hired is not None:
            self.out(f"New rider #{hired.rider_id} was recruited (funds >= threshold).")
        else:
            self.out("No new rider was added.")

        points = [rider.position, order.res_pos, order.cus_pos]
        route = PathPlanner.full_route(points)
        distance = PathPlanner.path_length(points)
        eta = math.ceil(distance / rider.speed) if rider.speed > 0 else None
        self.out(self.display.render_route_summary(rider, order, distance, eta))
        self.out(
            self.display.render_map(
                self.system.riders(), self.orders.active_orders(), route
            )
        )

        ticks = 0
        while not order.is_completed and ticks < config.MAX_AUTO_TICKS:
            self.system.tick()
            ticks += 1

        if order.status == ORDER_COMPLETED:
            self.out(
                f"Order #{order.id} delivered at tick {order.complete_tick} "
                f"(time taken: {order.time_taken} ticks, distance: {order.distance} units)."
            )
        else:
            self.out(
                f"Order #{order.id} is still in progress after {ticks} ticks. "
                "Use 'status' or 'tick' to continue."
            )

    def cmd_status(self, args):
        """Show funds, time, riders and active orders."""
        self.out(
            self.display.render_status(
                self.system.funds,
                self.system.tick_count,
                self.system.riders(),
                self.orders.active_orders(),
            )
        )

    def cmd_orders(self, args):
        """Show all orders with timing and assignment details."""
        self.out(self.display.render_orders(self.orders.all_orders()))

    def cmd_riders(self, args):
        """Show the recorded status change log for every rider."""
        self.out(self.display.render_rider_logs(self.system.riders()))

    def cmd_map(self, args):
        """Show the ASCII map with riders and active order endpoints."""
        self.out(
            self.display.render_map(self.system.riders(), self.orders.active_orders())
        )

    def cmd_tick(self, args):
        """Advance simulated time by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise CommandError(f"'{args[0]}' is not an integer.") from None
        if not 1 <= count <= config.MAX_AUTO_TICKS:
            raise CommandError(f"Tick count must be between 1 and {config.MAX_AUTO_TICKS}.")
        for _ in range(count):
            self.system.tick()
        self.out(f"Advanced {count} tick(s). Current tick: {self.system.tick_count}.")

    def cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else config.DEFAULT_STATE_FILE
        self.system.save_state(path)
        self.out(f"State saved to {path}.")

    def cmd_history(self, args):
        """Show the command history."""
        self.out(self.inputs.format_history())

    def cmd_help(self, args):
        """Show the list of available commands."""
        self.out(
            "\n".join(
                [
                    "Commands:",
                    "  start [rx ry cx cy]  Place an order (restaurant then customer, 0-800)",
                    "  status (st)          Funds, tick, riders and active orders",
                    "  orders (o)           All orders with timing and assignment",
                    "  riders (r)           Status change log for all riders",
                    "  map (m)              ASCII map of riders and order endpoints",
                    "  tick [n] (t)         Advance simulated time",
                    "  save [path] (w)      Save state to JSON",
                    "  history              Show command history",
                    "  !! / !n              Repeat last / n-th command",
                    "  help (h, ?)          Show this help",
                    "  quit / exit (q)      Leave the program",
                ]
            )
        )

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()
        self.out("Goodbye.")


def main(argv=None):
    """Program entry point.

    Args:
        argv (list[str] | None): Command-line arguments.

    Returns:
        int: Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="Path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.config:
        try:
            config.load_parameters(args.config)
        except (OSError, ValueError) as exc:
            print(f"Failed to load configuration: {exc}", file=sys.stderr)
            return 1

    system.init_system()
    app = Application()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
