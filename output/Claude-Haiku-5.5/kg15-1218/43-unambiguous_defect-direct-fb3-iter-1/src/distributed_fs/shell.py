"""Interactive command interpreter."""

import os
import shlex

from distributed_fs.errors import FSError

HELP_TEXT = """Commands:
  login <username> <password>      Log in to the system
  logout                           Log out of the current session
  create <filename> <permission>   Create a file (full, writable, readonly, private)
  read <filename>                  Read a file
  write <filename> "<content>"     Write text content to a file
  delete <filename>                Delete a file
  search <keyword>                 Search cache and storage servers
  ls [username]                    List a user's files and their distribution
  clear-cache                      Clear the local cache
  integrity                        Check replica integrity of all files
  status                           Show clients, storage servers and file distribution
  config                           Show system configuration
  init                             Initialize system directories
  cleanup                          Delete all user data (configuration is kept)
  help                             Show this help
  exit                             Exit the system"""


def _is_tty(stream):
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


class Shell:
    def __init__(self, proxy, client):
        self.proxy = proxy
        self.client = client
        self.handlers = {
            "help": self.cmd_help,
            "login": self.cmd_login,
            "logout": self.cmd_logout,
            "create": self.cmd_create,
            "read": self.cmd_read,
            "write": self.cmd_write,
            "delete": self.cmd_delete,
            "search": self.cmd_search,
            "ls": self.cmd_ls,
            "clear-cache": self.cmd_clear_cache,
            "integrity": self.cmd_integrity,
            "status": self.cmd_status,
            "config": self.cmd_config,
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
        }

    # ------------------------------------------------------------ loop
    def run(self, stdin):
        interactive = _is_tty(stdin)
        try:
            while True:
                if interactive:
                    print("dfs> ", end="", flush=True)
                line = stdin.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            if self.client.session_id is not None:
                self._logout_silently()
        return 0

    def execute(self, line):
        """Run one command. Returns False when the shell should exit."""
        try:
            parts = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command syntax: {exc}")
            return True
        if not parts:
            return True
        command = parts[0].lower()
        args = parts[1:]
        if command == "exit":
            print("Goodbye.")
            return False
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return True
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")
        return True

    # --------------------------------------------------------- helpers
    def _require_login(self):
        if self.client.session_id is None:
            raise FSError("Please login first: login <username> <password>")

    def _logout_silently(self):
        try:
            self.proxy.logout(self.client.session_id)
        except FSError:
            pass
        self.client.detach()

    # -------------------------------------------------------- commands
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            raise FSError("Usage: login <username> <password>")
        if self.client.session_id is not None:
            raise FSError(f"Already logged in as {self.client.username}. Please logout first.")
        result = self.proxy.login(args[0], args[1], pid=os.getpid())
        self.client.attach(result["session_id"], result["username"], result["client_id"])
        print(f"Login successful. Welcome, {result['username']}! Your client ID is {result['client_id']}.")

    def cmd_logout(self, args):
        self._require_login()
        self.proxy.logout(self.client.session_id)
        self.client.detach()
        print("Logged out successfully.")

    def cmd_create(self, args):
        if len(args) != 2:
            raise FSError("Usage: create <filename> <permission>")
        self._require_login()
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            raise FSError("Usage: read <filename>")
        self._require_login()
        content = self.client.read_file(args[0])
        label = "local cache" if self.client.last_read_source == "cache" else "storage server"
        print(f"--- {args[0]} [served from {label}] ---")
        print(content)
        print("--- end of file ---")

    def cmd_write(self, args):
        if len(args) < 2:
            raise FSError('Usage: write <filename> "<content>"')
        self._require_login()
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            raise FSError("Usage: delete <filename>")
        self._require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            raise FSError("Usage: search <keyword>")
        self._require_login()
        results = self.client.search(args[0])
        if not results:
            print(f"No files match '{args[0]}'.")
            return
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            cache = "yes" if item.get("cached") else "no"
            print(f"{item['name']}  owner={item['owner']}  permission={item['permission']}  "
                  f"storage={locations}  cached={cache}")

    def cmd_ls(self, args):
        if len(args) > 1:
            raise FSError("Usage: ls [username]")
        self._require_login()
        owner = args[0] if args else self.client.username
        files = self.client.list_files(owner)
        if not files:
            print(f"No files found for {owner}.")
            return
        print(f"Files of {owner}:")
        for item in files:
            locations = ", ".join(item["locations"]) or "no replicas available"
            print(f"  {item['name']:<20} permission={item['permission']:<9} "
                  f"size={item['size']:<7} distribution={locations}")

    def cmd_clear_cache(self, args):
        self._require_login()
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        report = self.proxy.integrity()
        if not report:
            print("No files to check.")
            return
        for item in report:
            if not item["exists"]:
                state = "MISSING (no intact replica)"
            elif item["consistent"]:
                state = "CONSISTENT"
            else:
                state = "INCONSISTENT"
            replicas = ", ".join(f"{s}={st}" for s, st in sorted(item["replicas"].items()))
            line = f"{item['name']} (owner={item['owner']}): {state} [{replicas}]"
            if item["repaired"]:
                line += f" recovered={','.join(item['repaired'])}"
            print(line)

    def cmd_status(self, args):
        status = self.proxy.status()
        print("Active clients:")
        clients = status["active_clients"]
        if not clients:
            print("  (none)")
        else:
            print(f"  {'ID':<4}{'USER':<12}{'LOGIN TIME':<22}PID")
            for item in clients:
                print(f"  {item['client_id']:<4}{item['username']:<12}"
                      f"{item.get('login_time', '-'):<22}{item.get('pid')}")
        print("Storage servers:")
        for server_id, state in status["servers"].items():
            print(f"  {server_id}: {state}")
        print("File distribution:")
        files = status["files"]
        if not files:
            print("  (no files)")
        for file_id, info in files.items():
            locations = ", ".join(info["locations"]) or "none"
            print(f"  {file_id}: {locations}")
        print(f"Disk usage: {status['disk_usage']} bytes")

    def cmd_config(self, args):
        cfg = self.proxy.config()
        print("System configuration:")
        print(f"  Storage servers:          {len(cfg['storage_servers'])} "
              f"({', '.join(cfg['storage_servers'])})")
        print(f"  Maximum clients:          {cfg['max_clients']}")
        print(f"  Cache capacity (files):   {cfg['cache_size']}")
        print(f"  Operation timeout (s):    {cfg['operation_timeout']}")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up. Configuration preserved.")
