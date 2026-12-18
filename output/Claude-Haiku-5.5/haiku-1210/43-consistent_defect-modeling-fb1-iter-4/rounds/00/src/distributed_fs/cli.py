"""Command line interface: reads commands from stdin line by line."""
import shlex
import sys

from distributed_fs import paths, settings
from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in
  logout                             Log out and clean up local resources
  create <filename> <permission>     Create a file (writable, readonly, private, full)
  read <filename>                    Read a file (local cache is checked first)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica consistency
  status                             Show sessions, storage servers and distribution
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete user data (configuration is kept)
  help                               Show this help
  exit                               Exit the system
"""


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
            "exit": self.cmd_exit,
        }

    # ------------------------------------------------------------ loop
    def run(self, stream):
        while True:
            raw = stream.readline()
            if raw == "":
                break
            line = raw.strip()
            if line:
                keep_running = self.dispatch(line)
                sys.stdout.flush()
                if not keep_running:
                    break
        self.shutdown()

    def dispatch(self, line):
        try:
            parts = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return True
        if not parts:
            return True
        command = parts[0].lower()
        args = parts[1:]
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            return handler(args) is not False
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")
        return True

    def shutdown(self):
        if self.client.session_id:
            self._logout()
        self.client.cleanup()

    # --------------------------------------------------------- helpers
    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Not logged in. Please login first.")

    def _logout(self):
        try:
            self.proxy.logout(self.client.session_id)
        except FSError:
            pass
        self.client.detach()

    # -------------------------------------------------------- commands
    def cmd_help(self, args):
        print(HELP_TEXT, end="")

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        self.client.attach(session_id, username)
        print("Login successful.")

    def cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self._logout()
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        self.proxy.create_file(self.client.session_id, args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        name = args[0]
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        sys.stdout.write(content)
        if not content.endswith("\n"):
            sys.stdout.write("\n")

    def cmd_write(self, args):
        if not args:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        name = args[0]
        content = " ".join(args[1:])
        self.proxy.write_file(self.client.session_id, name, content)
        self.client.update_cache(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.proxy.delete_file(self.client.session_id, args[0])
        self.client.remove_from_cache(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        keyword = args[0]
        results = self.proxy.search_files(self.client.session_id, keyword)
        cached = self.client.search_cache(keyword)
        if not results and not cached:
            print("No matching files found.")
            return
        seen = set()
        for item in results:
            name = item["file_name"]
            seen.add(name)
            locations = ", ".join(item["locations"]) or "none"
            print(f"{name} | owner: {item['owner']} | locations: {locations} | "
                  f"cached: {'yes' if name in cached else 'no'}")
        for name in cached:
            if name not in seen:
                print(f"{name} | cache only | cached: yes")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        target = args[0] if args else self.client.username
        results = self.proxy.list_files(self.client.session_id, target)
        if not results:
            print(f"No files found for {target}.")
            return
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            cached = "yes" if item["file_name"] in self.client.cache_queue else "no"
            print(f"{item['file_name']} | owner: {item['owner']} | permission: {item['permission']} | "
                  f"size: {item['size']} bytes | locations: {locations} | cached: {cached}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.")
            return
        consistent = 0
        for item in report:
            if item["error"]:
                print(f"{item['file_id']}: ERROR ({item['error']})")
                continue
            states = ", ".join(f"{s}={state}" for s, state in item["after"].items())
            verdict = "CONSISTENT" if item["consistent"] else "INCONSISTENT"
            repaired = " (repaired)" if item["before"] != item["after"] else ""
            print(f"{item['file_id']}: {states} -> {verdict}{repaired}")
            if item["consistent"]:
                consistent += 1
        print(f"Integrity check completed: {len(report)} file(s), {consistent} consistent.")

    def cmd_status(self, args):
        status = self.proxy.system_status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        for session in status["sessions"]:
            print(f"  - {session['username']} ({session['client_id']})")
        print("Storage Servers:")
        for server in status["servers"]:
            print(f"  {server['name']}: {server['status']} ({server['files']} replica(s))")
        print(f"Total files: {status['file_count']}")
        print("File distribution:")
        for fid, locations in status["distribution"].items():
            print(f"  {fid}: {', '.join(locations) if locations else 'none'}")

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        servers = cfg["storage_servers"]
        print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout: {cfg['operation_timeout']} seconds")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_data()
        print("Cleanup completed. Configuration preserved.")

    def cmd_exit(self, args):
        return False


def run():
    proxy = Proxy()
    client = Client(proxy)
    Shell(proxy, client).run(sys.stdin)
    return 0
