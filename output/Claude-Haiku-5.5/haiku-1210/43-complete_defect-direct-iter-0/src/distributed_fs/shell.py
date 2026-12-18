"""Interactive command shell: reads commands from stdin and prints results."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out the current user
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and all storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica integrity
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete all user data (config/ is preserved)
  help                               Show this help
  exit                               Log out and exit"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.session_id = None
        self.username = None
        self.running = True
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

    def execute(self, line):
        line = line.strip()
        if not line or line.startswith("#"):
            return
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return
        command, args = tokens[0].lower(), tokens[1:]
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return
        try:
            handler(args)
        except DFSError as exc:
            print(exc)
        except OSError as exc:
            print(f"Error: {exc}")

    def _require_login(self):
        if not self.session_id:
            raise DFSError("Please login first.")

    def _clear_session(self):
        self.session_id = None
        self.username = None
        self.client.detach()

    def shutdown(self):
        if self.session_id:
            try:
                self.proxy.logout(self.session_id)
            except DFSError:
                pass
            self._clear_session()

    # ------------------------------------------------------------ commands

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if self.session_id:
            print(f"Already logged in as {self.username}. Logout first.")
            return
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        username, password = args
        self.session_id = self.proxy.login(username, password)
        self.username = username
        self.client.attach(self.session_id, username)
        print(f"Login successful. Welcome, {username}.")

    def cmd_logout(self, args):
        if not self.session_id:
            print("Not logged in.")
            return
        try:
            self.proxy.logout(self.session_id)
        except DFSError:
            pass
        self._clear_session()
        print("Logged out.")

    def cmd_create(self, args):
        self._require_login()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        print(self.client.create_file(args[0], args[1]))

    def cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        print(self.client.read_file(args[0]))

    def cmd_write(self, args):
        self._require_login()
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        print(self.client.write_file(args[0], content))

    def cmd_delete(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        print(self.client.delete_file(args[0]))

    def cmd_search(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        keyword = args[0]
        results = self.proxy.search_files(self.session_id, keyword)
        print(f"Search results for '{keyword}':")
        if not results:
            print("  No matching files on storage servers.")
        for item in results:
            print(f"  {item['file_id']} (owner: {item['owner']}, servers: {', '.join(item['servers'])})")
        cached = self.client.search_cache(keyword)
        print("Local cache matches:")
        if not cached:
            print("  none")
        for name in cached:
            print(f"  {name}")

    def cmd_ls(self, args):
        self._require_login()
        owner = args[0] if args else self.username
        rows = self.proxy.list_files(self.session_id, owner)
        if not rows:
            print(f"No files found for {owner}.")
            return
        for row in rows:
            dist = ", ".join(f"{sid}={st}" for sid, st in sorted(row["distribution"].items()))
            print(f"{row['name']:<20} owner={row['owner']:<8} permission={row['permission']:<9} "
                  f"size={row['size']}B  [{dist}]")

    def cmd_clear_cache(self, args):
        print(self.client.clear_cache())

    def cmd_integrity(self, args):
        self._require_login()
        report = self.proxy.integrity_check(self.session_id)
        if not report:
            print("No files to check.")
            return
        for entry in report:
            verdict = "CONSISTENT" if entry["consistent"] else "INCONSISTENT"
            replicas = " ".join(f"{sid}={st}" for sid, st in sorted(entry["replicas"].items()))
            line = f"{entry['file_id']}: {verdict} {replicas}".rstrip()
            if entry.get("note"):
                line += f" ({entry['note']})"
            print(line)
        print(f"Checked {len(report)} file(s).")

    def cmd_status(self, args):
        info = self.proxy.status()
        print("Active clients:")
        if not info["active_clients"]:
            print("  none")
        for client in info["active_clients"]:
            print(f"  client_id={client['client_id']} user={client['username']} "
                  f"session={client['session_id']} login={client['login_time']}")
        print("Storage servers:")
        for sid, state in sorted(info["storage_servers"].items()):
            print(f"  {sid}: {state}")
        print("File distribution (replicas per server):")
        for sid, count in sorted(info["file_distribution"].items()):
            print(f"  {sid}: {count} file(s)")
        print(f"Total files: {info['file_count']}")

    def cmd_config(self, args):
        info = self.proxy.config_info()
        print("System configuration:")
        print(f"  Storage server count: {info['storage_server_count']}")
        print(f"  Maximum clients: {info['max_clients']}")
        print(f"  Cache capacity (files): {info['cache_size']}")
        print(f"  Operation timeout (seconds): {info['operation_timeout']}")
        print(f"  Maximum file size (bytes): {info['max_file_size']}")

    def cmd_init(self, args):
        print(self.proxy.init())

    def cmd_cleanup(self, args):
        print(self.proxy.cleanup())
        self.client.clear_cache()

    def cmd_exit(self, args):
        if self.session_id:
            self.cmd_logout([])
        print("Goodbye.")
        self.running = False


def run():
    shell = Shell()
    interactive = sys.stdin.isatty()
    try:
        while shell.running:
            if interactive:
                sys.stdout.write("dfs> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if not line:
                break
            shell.execute(line)
    except KeyboardInterrupt:
        print()
    finally:
        shell.shutdown()
    return 0
