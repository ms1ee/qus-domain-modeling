"""Command-line interface reading commands from stdin."""
import shlex
import sys

from distributed_fs import config
from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (full | writable | readonly | private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity of all files
  status                             Show system status
  config                             Show system configuration
  init                               Create system directory structure
  cleanup                            Delete all user data (configuration is kept)
  help                               Show this help
  exit                               Log out (if needed) and exit"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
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
            "help": self.cmd_help,
        }

    def run(self, stream):
        try:
            for raw in stream:
                line = raw.strip()
                if not line:
                    continue
                if self.execute(line) is False:
                    break
        finally:
            self.shutdown()

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            parts = shlex.split(line)
        except ValueError:
            print("Invalid command syntax. Check your quotes.")
            return True
        if not parts:
            return True
        command = parts[0].lower()
        args = parts[1:]
        if command in ("exit", "quit"):
            print("Goodbye.")
            return False
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    def shutdown(self):
        if self.client.session_id:
            self.client.logout()

    # ---- handlers ---------------------------------------------------------

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Use logout first.")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out successfully.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        sys.stdout.write(content)
        if content and not content.endswith("\n"):
            sys.stdout.write("\n")
        sys.stdout.flush()

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        results = self.client.search(args[0])
        if not results["cache"] and not results["storage"]:
            print("No matching files found.")
            return
        for name in results["cache"]:
            print(f"[cache] {name}")
        for item in results["storage"]:
            locations = ", ".join(item["locations"]) or "no replicas"
            print(f"[storage] {item['file_name']} (owner: {item['owner']}, "
                  f"permission: {item['permission']}) -> {locations}")

    def cmd_ls(self, args):
        self.client.require_session()
        owner = args[0] if args else self.client.username
        rows = self.client.list_files(owner)
        if not rows:
            print(f"No files found for user {owner}.")
            return
        print(f"{'File':<24} {'Owner':<10} {'Permission':<11} {'Size':>8}  Replicas")
        for row in rows:
            replicas = ", ".join(f"{s}={st}" for s, st in row["replicas"].items())
            print(f"{row['file_name']:<24} {row['owner']:<10} {row['permission']:<11} "
                  f"{row['size']:>8}  {replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        reports = self.proxy.integrity_check()
        if not reports:
            print("No files to check.")
            return
        issues = 0
        for report in reports:
            replicas = ", ".join(f"{s}={st}" for s, st in report["replicas"].items())
            if report["status"] != "CONSISTENT":
                issues += 1
            print(f"{report['file']}: {report['status']} | {replicas}")
        print(f"Checked {len(reports)} file(s), {issues} with issues.")

    def cmd_status(self, args):
        info = self.proxy.status()
        sessions = info["active_sessions"]
        print(f"Active Sessions: {len(sessions)} / {info['max_clients']}")
        for session in sessions:
            print(f"  - {session['username']} ({session['client_id']}, pid {session['pid']}, "
                  f"{session['status']})")
        print("Storage Servers:")
        for name, state in info["servers"].items():
            status = "online" if state["available"] else "offline"
            print(f"  {name}: {status}, files stored: {state['files']}")
        print("File Distribution:")
        if not info["files"]:
            print("  (no files)")
        for key, servers in info["files"].items():
            print(f"  {key}: {', '.join(servers) or 'none'}")
        if self.client.session_id:
            cache_size = self.client.cache_size
            print(f"Local Cache: {len(self.client.cache_queue)} / {cache_size} files, "
                  f"hit rate {self.client.hit_rate():.1f}%")
            print(f"  {', '.join(self.client.cached_files()) or '(empty)'}")

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        servers = cfg.get("storage_servers", [])
        print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"Maximum clients: {cfg.get('max_clients')}")
        print(f"Cache capacity limit: {cfg.get('cache_size')} files")
        print(f"Operation timeout: {cfg.get('operation_timeout')} seconds")

    def cmd_init(self, args):
        config.ensure_directories()
        config.ensure_default_configs()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up. Configuration files were preserved.")

    def cmd_help(self, args):
        print(HELP_TEXT)


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0
