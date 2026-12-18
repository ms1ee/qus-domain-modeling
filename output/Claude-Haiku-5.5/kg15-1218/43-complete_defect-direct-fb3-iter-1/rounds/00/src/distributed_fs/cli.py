"""Command-line interface: reads commands from stdin and prints results."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>          Log in to the system
  logout                               Log out
  create <filename> <permission>       Create a file (full, writable, readonly, private)
  read <filename>                      Read a file
  write <filename> "<content>"         Write content to a file
  delete <filename>                    Delete a file
  search <keyword>                     Search cache and storage servers
  ls [username]                        List files and their distribution
  clear-cache                          Clear the local cache
  integrity                            Check and repair replica integrity
  status                               Show system status
  config                               Show system configuration
  init                                 Initialize the system directories
  cleanup                              Delete user data (keeps config/)
  help                                 Show this help
  exit                                 Exit the system"""


class Shell:
    """Command dispatcher for one client process."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.interactive = False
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
        }

    def run(self, stream):
        self.interactive = bool(getattr(stream, "isatty", lambda: False)())
        while True:
            if self.interactive:
                sys.stdout.write("dfs> ")
                sys.stdout.flush()
            line = stream.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if not self.execute(line):
                break
        self.shutdown()

    def shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass

    def execute(self, line):
        """Run one command. Returns False when the shell should stop."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax: unbalanced quotes.")
            return True
        if not tokens:
            return True
        name, args = tokens[0].lower(), tokens[1:]
        handler = self.commands.get(name)
        if handler is None:
            print(f"Unknown command: {name}. Type 'help' for a list of commands.")
            return True
        try:
            result = handler(args)
        except FSError as exc:
            print(str(exc))
            return True
        except OSError as exc:
            print(f"System error: {exc}")
            return True
        return result is not False

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = args
        self.client.login(username, password)
        print(f"Login successful. Welcome, {username}.")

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
        name, permission = args
        self.proxy.create_file(self.client.session_id, name, permission)
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        sys.stdout.write(content)
        if not content.endswith("\n"):
            sys.stdout.write("\n")

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        name = args[0]
        content = " ".join(args[1:])
        self.proxy.write_file(self.client.session_id, name, content)
        self.client.update_cache(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        name = args[0]
        self.proxy.delete_file(self.client.session_id, name)
        self.client.invalidate(name)
        print("File deleted successfully.")

    def cmd_search(self, args):
        if not args:
            print("Usage: search <keyword>")
            return
        keyword = " ".join(args)
        cached = self.client.search_cache(keyword)
        remote = self.proxy.search_files(self.client.session_id, keyword)
        if not cached and not remote:
            print("No files found.")
            return
        if cached:
            print("Local cache matches:")
            for name in cached:
                print(f"  {name}")
        if remote:
            print("Storage server matches:")
            for item in remote:
                locations = ",".join(item["locations"]) or "none"
                access = "accessible" if item["accessible"] else "no access"
                print(f"  {item['file']} (owner: {item['owner']}, permission: "
                      f"{item['permission']}, {access}, locations: {locations})")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        target = args[0] if args else None
        items = self.proxy.list_files(self.client.session_id, target)
        owner = target or self.client.username or "-"
        if not items:
            print(f"No files found for {owner}.")
            return
        print(f"Files of {owner}:")
        for item in items:
            dist = ", ".join(f"{s}={st}" for s, st in sorted(item["distribution"].items()))
            print(f"  {item['file']}  permission={item['permission']}  "
                  f"size={item['size']}B  distribution: {dist}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        for item in results:
            replicas = ", ".join(f"{s}={st}" for s, st in sorted(item["replicas"].items()))
            print(f"{item['file']}: {item['verdict']}" + (f" ({replicas})" if replicas else ""))
        print("Integrity check completed.")

    def cmd_status(self, args):
        status = self.proxy.system_status()
        active = status["active_clients"]
        print(f"Active clients: {len(active)}/{status['max_clients']}")
        for item in active:
            print(f"  client {item['client_id']} user {item['username']} "
                  f"since {item['login_time']}")
        print("Storage servers:")
        for server, state in sorted(status["servers"].items()):
            print(f"  {server}: {state}")
        print("File distribution:")
        for server, count in sorted(status["files_per_server"].items()):
            print(f"  {server}: {count} replica(s)")
        print(f"Total files: {status['total_files']}")

    def cmd_config(self, args):
        cfg = self.proxy.get_config()
        print("System configuration:")
        print(f"  Storage servers: {cfg['storage_servers']}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout: {cfg['operation_timeout']} seconds")
        print(f"  Maximum file size: {cfg['max_file_size']} bytes")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.cache_queue.clear()
        print("System data cleaned up.")

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        print("Goodbye.")
        return False


def main(argv=None):
    shell = Shell()
    shell.run(sys.stdin)
    return 0
