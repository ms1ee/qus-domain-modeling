"""Interactive command shell reading commands line by line from stdin."""
import re
import sys

from distributed_fs.access import PERMISSION_LEVELS
from distributed_fs.client import Client
from distributed_fs.config import cleanup_user_data, ensure_layout
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

_ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text to a file (\\n and \\t escapes allowed)
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and all storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check data integrity and replica consistency
  status                             Show active clients, storage servers, file distribution
  config                             Show system configuration
  init                               Create the system directory structure
  cleanup                            Delete all user data (configuration is kept)
  help                               Show this help
  logout / exit                      Log out / exit the system"""


def _unescape(text):
    return re.sub(r"\\(.)", lambda m: _ESCAPES.get(m.group(1), "\\" + m.group(1)), text, flags=re.S)


class Shell:
    def __init__(self, proxy=None, interactive=None):
        self.proxy = proxy or Proxy()
        self.client = Client(self.proxy)
        self.interactive = sys.stdin.isatty() if interactive is None else interactive
        self.commands = {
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
            "exit": self.cmd_exit,
            "quit": self.cmd_exit,
        }

    def run(self):
        try:
            while True:
                try:
                    line = input("fs> " if self.interactive else "")
                except EOFError:
                    break
                if not self.execute(line):
                    break
        except KeyboardInterrupt:
            print()
        finally:
            if self.client.session_id is not None:
                try:
                    self.client.logout()
                except (FSError, OSError):
                    pass
        return 0

    def execute(self, line):
        """Run one command line. Returns False when the shell should exit."""
        line = line.strip()
        if not line:
            return True
        parts = line.split(None, 1)
        command = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return True
        try:
            result = handler(rest)
        except FSError as exc:
            print(exc.message)
            return True
        except OSError as exc:
            print(f"System error: {exc}")
            return True
        return result is not False

    # ---------------------------------------------------------------- commands

    def cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        client_id = self.client.login(args[0], args[1])
        print(f"Login successful. Client ID: {client_id}")

    def cmd_logout(self, rest):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out successfully.")

    def cmd_create(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        name, permission = args
        if permission not in PERMISSION_LEVELS:
            print("Invalid permission. Use one of: full, writable, readonly, private.")
            return
        self.client.create_file(name, permission)
        print("File created successfully.")

    def cmd_read(self, rest):
        name = rest.strip()
        if not name or len(name.split()) != 1:
            print("Usage: read <filename>")
            return
        print(self.client.read_file(name))

    def cmd_write(self, rest):
        match = re.match(r"^\s*(\S+)(?:\s+(.*))?$", rest, re.S)
        if not match:
            print('Usage: write <filename> "<content>"')
            return
        name = match.group(1)
        raw = (match.group(2) or "").strip()
        if not raw:
            print('Usage: write <filename> "<content>"')
            return
        if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
            content = _unescape(raw[1:-1])
        else:
            content = raw
        self.client.write_file(name, content)
        print("File written successfully.")

    def cmd_delete(self, rest):
        name = rest.strip()
        if not name or len(name.split()) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(name)
        print("File deleted successfully.")

    def cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        results = self.proxy.search_files(self.client.session_id, keyword)
        listed = set()
        if not results and not self.client.cached_matches(keyword):
            print("No files found.")
            return
        print(f"Search results for '{keyword}':")
        for entry in results:
            listed.add(entry["name"])
            locations = ", ".join(entry["locations"]) or "none"
            print(f"  {entry['name']}  owner={entry['owner']}  "
                  f"permission={entry['permission']}  locations={locations}")
        for name in self.client.cached_matches(keyword):
            if name not in listed:
                print(f"  {name}  (local cache)")

    def cmd_ls(self, rest):
        owner = rest.strip() or None
        items = self.proxy.list_files(self.client.session_id, owner)
        if not items:
            print("No files found.")
            return
        print(f"{'NAME':<24}{'OWNER':<12}{'PERMISSION':<12}{'SIZE':>8}  REPLICAS")
        for item in items:
            replicas = ", ".join(f"{s}:{st}" for s, st in item["replicas"].items())
            print(f"{item['name']:<24}{item['owner']:<12}{item['permission']:<12}"
                  f"{item['size']:>8}  {replicas}")

    def cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        reports = self.proxy.integrity_check(self.client.session_id)
        if not reports:
            print("No files to check.")
            return
        for report in reports:
            print(f"{report['file_id']}: {report['state']}")
            for server, state in report["replicas"].items():
                print(f"    {server}: {state}")
        print(f"Integrity check completed: {len(reports)} file(s) checked.")

    def cmd_status(self, rest):
        status = self.proxy.status()
        print(f"Active clients ({len(status['active_clients'])}/{status['max_clients']}):")
        if not status["active_clients"]:
            print("  none")
        for client in status["active_clients"]:
            print(f"  client {client['client_id']}: {client['username']} (pid {client['pid']})")
        print("Storage servers:")
        for server, state in status["storage_servers"].items():
            print(f"  {server}: {state}")
        print("File distribution:")
        if not status["file_distribution"]:
            print("  no files")
        for file_id, locations in status["file_distribution"].items():
            print(f"  {file_id}: {', '.join(locations) or 'none'}")
        hits, misses = self.client.cache_hits, self.client.cache_misses
        print(f"Local cache: entries={len(self.client.cache_queue)} hits={hits} "
              f"misses={misses} hit_rate={self.client.hit_rate():.0%}")

    def cmd_config(self, rest):
        config = self.proxy.system_config
        print(f"Storage servers: {len(config['storage_servers'])} "
              f"({', '.join(config['storage_servers'])})")
        print(f"Maximum clients: {config['max_clients']}")
        print(f"Cache capacity limit: {config['cache_size']} files")
        print(f"Operation timeout: {config['operation_timeout']} seconds")
        print(f"Maximum file size: {config['max_file_size'] // 1024}KB")

    def cmd_init(self, rest):
        ensure_layout()
        print("System initialized.")

    def cmd_cleanup(self, rest):
        cleanup_user_data()
        self.client.clear_cache()
        print("System cleaned up. Configuration files were preserved.")

    def cmd_help(self, rest):
        print(HELP_TEXT)

    def cmd_exit(self, rest):
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except FSError:
                pass
        print("Goodbye.")
        return False


def main():
    shell = Shell()
    return shell.run()
