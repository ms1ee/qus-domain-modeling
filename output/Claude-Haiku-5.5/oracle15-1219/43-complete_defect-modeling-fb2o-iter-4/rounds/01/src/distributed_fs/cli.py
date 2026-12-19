"""Command-line interface: reads commands line by line and prints results."""
import shlex
import sys

from distributed_fs import config
from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: full | writable | readonly | private
  read <filename>
  write <filename> "<content>"
  delete <filename>
  search <keyword>
  ls [username]
  clear-cache
  integrity
  status
  config
  init
  cleanup
  help
  exit"""


class CommandProcessor:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.commands = {
            "login": self._cmd_login,
            "logout": self._cmd_logout,
            "create": self._cmd_create,
            "read": self._cmd_read,
            "write": self._cmd_write,
            "delete": self._cmd_delete,
            "search": self._cmd_search,
            "ls": self._cmd_ls,
            "clear-cache": self._cmd_clear_cache,
            "clear_cache": self._cmd_clear_cache,
            "integrity": self._cmd_integrity,
            "status": self._cmd_status,
            "config": self._cmd_config,
            "init": self._cmd_init,
            "cleanup": self._cmd_cleanup,
            "help": self._cmd_help,
        }

    # ------------------------------------------------------------ main loop
    def run(self, lines):
        for raw in lines:
            line = raw.strip()
            if not line:
                continue
            if not self.execute(line):
                break
        self.shutdown()

    def shutdown(self):
        if self.client.session_id is not None:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
        self.client.detach_session()

    def execute(self, line):
        """Execute one command line. Returns False when the system should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax. Check quotes.")
            return True
        command = tokens[0].lower()
        args = tokens[1:]
        if command == "exit":
            return False
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return True
        try:
            handler(args)
        except FSError as exc:
            print(exc)
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    def _require_session(self):
        if self.client.session_id is None:
            raise FSError("Not logged in. Use: login <username> <password>")

    # ------------------------------------------------------------- commands
    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Use logout first.")
            return
        session_id = self.proxy.login(args[0], args[1], self.client.client_id)
        self.client.attach_session(session_id, args[0])
        print("Login successful.")

    def _cmd_logout(self, args):
        self._require_session()
        self.proxy.logout(self.client.session_id)
        self.client.detach_session()
        print("Logged out successfully.")

    def _cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_session()
        self.proxy.create_file(self.client.session_id, args[0], args[1].lower())
        self.client.invalidate(args[0])
        print("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_session()
        content = self.client.read_file(args[0])
        print(content)

    def _cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._require_session()
        content = " ".join(args[1:])
        self.proxy.write_file(self.client.session_id, args[0], content)
        self.client.update_cache(args[0], content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_session()
        self.proxy.delete_file(self.client.session_id, args[0])
        self.client.invalidate(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_session()
        results = self.proxy.search(self.client.session_id, args[0])
        cached = self.client.cached_matches(args[0])
        if not results and not cached:
            print("No files found.")
            return
        print(f"Search results for '{args[0]}':")
        for name in cached:
            print(f"  [local cache] {name}")
        for item in results:
            servers = ", ".join(item["servers"]) or "none"
            print(f"  [storage] {item['file_id']} ({item['level']}) on: {servers}")

    def _cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_session()
        target = args[0] if args else self.client.username
        rows = self.proxy.list_files(self.client.session_id, target)
        if not rows:
            print(f"No files found for user {target}.")
            return
        print(f"Files of {target}:")
        for row in rows:
            servers = ", ".join(row["servers"]) or "none"
            print(f"  {row['name']:<20} permission={row['level']:<9} "
                  f"size={row['size']:<7} replicas={servers}")

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        self._require_session()
        report = self.proxy.integrity_check(self.client.session_id)
        if not report:
            print("No files to check.")
            return
        consistent = 0
        for item in report:
            replicas = ", ".join(f"{sid}={status}" for sid, status in item["replicas"].items())
            line = f"{item['file_id']}: {replicas} -> {item['consistency']}"
            if item["recovered_on"]:
                line += f" (recovered on {', '.join(item['recovered_on'])})"
            print(line)
            if item["consistency"] in ("CONSISTENT", "RECOVERED"):
                consistent += 1
        print(f"Integrity check complete: {consistent}/{len(report)} files consistent.")

    def _cmd_status(self, args):
        status = self.proxy.status()
        max_clients = self.proxy.system_config["max_clients"]
        clients = status["active_clients"]
        print(f"Active clients: {len(clients)}/{max_clients}")
        for entry in clients:
            print(f"  {entry['client_id']} user={entry['username']} "
                  f"status={entry['login_status']}")
        print("Storage servers:")
        for server_id, healthy in status["servers"].items():
            print(f"  {server_id}: {'online' if healthy else 'unavailable'}")
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for item in status["files"]:
            servers = ", ".join(item["servers"]) or "none"
            print(f"  {item['file_id']} [{item['level']}, {item['size']} bytes]: {servers}")
        print(f"Cache hit rate (this client): {self.client.hit_rate():.1f}%")

    def _cmd_config(self, args):
        cfg = self.proxy.system_config
        servers = cfg["storage_servers"]
        print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout: {cfg['operation_timeout']} seconds")

    def _cmd_init(self, args):
        config.ensure_layout()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up.")

    def _cmd_help(self, args):
        print(HELP_TEXT)


def main():
    processor = CommandProcessor()
    processor.run(sys.stdin)
    return 0
