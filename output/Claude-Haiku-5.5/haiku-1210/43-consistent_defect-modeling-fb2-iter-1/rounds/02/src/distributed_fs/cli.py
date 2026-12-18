"""Command line interface: reads commands from stdin and prints results."""

import shlex

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = (
    "Commands:\n"
    "  login <username> <password>\n"
    "  logout\n"
    "  create <filename> <permission>     permission: writable | readonly | private\n"
    "  read <filename>\n"
    "  write <filename> \"<content>\"\n"
    "  delete <filename>\n"
    "  search <keyword>\n"
    "  ls [username]\n"
    "  clear-cache\n"
    "  integrity\n"
    "  status\n"
    "  config\n"
    "  init\n"
    "  cleanup\n"
    "  help\n"
    "  exit"
)


class CommandLineInterface:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self._commands = {
            "login": self._cmd_login,
            "logout": self._cmd_logout,
            "create": self._cmd_create,
            "read": self._cmd_read,
            "write": self._cmd_write,
            "delete": self._cmd_delete,
            "search": self._cmd_search,
            "ls": self._cmd_ls,
            "clear-cache": self._cmd_clear_cache,
            "integrity": self._cmd_integrity,
            "status": self._cmd_status,
            "config": self._cmd_config,
            "init": self._cmd_init,
            "cleanup": self._cmd_cleanup,
            "help": self._cmd_help,
        }

    def run(self, stream):
        try:
            for raw_line in stream:
                line = raw_line.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            self.shutdown()
        return 0

    def execute(self, line):
        """Execute one command line. Returns False when the program should stop."""
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command syntax: {exc}")
            return True
        if not tokens:
            return True

        name = tokens[0].lower()
        args = tokens[1:]
        if name in ("exit", "quit"):
            return False

        handler = self._commands.get(name)
        if handler is None:
            print(f"Unknown command: {tokens[0]}. Type 'help' for available commands.")
            return True

        try:
            handler(args)
        except FSError as exc:
            print(exc)
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    def shutdown(self):
        try:
            self.client.close()
        except (FSError, OSError):
            pass

    # ------------------------------------------------------------------ handlers

    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def _cmd_logout(self, args):
        if not self.client.is_logged_in():
            print("Not logged in.")
            return
        self.client.logout()
        print("Logout successful.")

    def _cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content, end="" if content.endswith("\n") else "\n")

    def _cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        result = self.client.search(args[0])
        cache_hits = result["cache"]
        server_hits = result["servers"]
        if not cache_hits and not server_hits:
            print("No matching files found.")
            return
        print("Search results:")
        for name in cache_hits:
            print(f"  {name} [local cache]")
        for item in server_hits:
            locations = ", ".join(item["locations"]) or "none"
            print(
                f"  {item['name']} (owner: {item['owner']}, permission: {item['permission']}) "
                f"[storage: {locations}]"
            )

    def _cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        target = args[0] if args else None
        items = self.client.list_files(target)
        owner = target or self.client.username
        if not items:
            print(f"No files found for {owner}.")
            return
        print(f"Files of {owner}:")
        for item in items:
            distribution = ", ".join(f"{s}={st}" for s, st in item["distribution"].items())
            print(
                f"  {item['name']}  permission={item['permission']}  size={item['size']}  "
                f"distribution: {distribution}"
            )

    def _cmd_clear_cache(self, args):
        print(self.client.clear_cache())

    def _cmd_integrity(self, args):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.")
            return
        print("Integrity check:")
        for item in report:
            replicas = ", ".join(f"{s}={st}" for s, st in item["replicas"].items())
            status = "CONSISTENT" if item["consistent"] else "INCONSISTENT"
            print(f"  {item['file']}: {replicas} -> {status}")
        consistent = sum(1 for item in report if item["consistent"])
        print(f"Summary: {consistent}/{len(report)} files consistent.")

    def _cmd_status(self, args):
        st = self.proxy.status()
        print(f"Active Sessions: {st['active_sessions']} / {st['max_clients']}")
        print("Storage Servers:")
        for server_id, health in st["servers"].items():
            print(f"  {server_id}: {health} (replicas stored: {st['replica_counts'][server_id]})")
        print(f"Files: {st['file_count']}")

    def _cmd_config(self, args):
        cfg = self.proxy.get_config()
        servers = cfg["storage_servers"]
        print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']}")
        print(f"Operation timeout: {cfg['operation_timeout']} seconds")

    def _cmd_init(self, args):
        print(self.proxy.init())

    def _cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.forget_session()
        print("System cleaned up.")

    def _cmd_help(self, args):
        print(HELP_TEXT)
