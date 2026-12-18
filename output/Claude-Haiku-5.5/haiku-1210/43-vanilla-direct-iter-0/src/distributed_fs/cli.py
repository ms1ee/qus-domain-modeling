"""Command line interface reading commands line by line from stdin."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError, SessionError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls                                 List visible files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all files
  status                             Show system status
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""


class Shell:
    """Dispatches commands for a single client process."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.running = True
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

    # ----- plumbing -------------------------------------------------------------
    def _require_login(self):
        if not self.client.session_id:
            raise SessionError("Please login first.")
        return self.client.session_id

    @staticmethod
    def _usage(text):
        print(f"Usage: {text}")

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return
        if not tokens:
            return
        name, args = tokens[0].lower(), tokens[1:]
        handler = self.commands.get(name)
        if handler is None:
            print(f"Unknown command: {name}. Type 'help' for usage.")
            return
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"System error: {exc}")

    def loop(self):
        while self.running:
            if sys.stdin.isatty():
                print("dfs> ", end="", flush=True)
            line = sys.stdin.readline()
            if not line:
                break
            self.execute(line.rstrip("\r\n"))

    def shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self.client.cleanup()

    # ----- commands -------------------------------------------------------------
    def cmd_login(self, args):
        if len(args) != 2:
            return self._usage("login <username> <password>")
        username, password = args
        if self.client.session_id:
            self.proxy.logout(self.client.session_id)
            self.client.detach()
        session_id = self.proxy.login(username, password)
        self.client.attach(session_id, username)
        print("Login successful.")

    def cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self.proxy.logout(self.client.session_id)
        self.client.cleanup()
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            return self._usage("create <filename> <permission>")
        session_id = self._require_login()
        print(self.proxy.create_file(session_id, args[0], args[1]))

    def cmd_read(self, args):
        if len(args) != 1:
            return self._usage("read <filename>")
        self._require_login()
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            return self._usage('write <filename> "<content>"')
        session_id = self._require_login()
        name = args[0]
        content = " ".join(args[1:])
        print(self.proxy.write_file(session_id, name, content))
        self.client.update_cache(name, content)

    def cmd_delete(self, args):
        if len(args) != 1:
            return self._usage("delete <filename>")
        session_id = self._require_login()
        print(self.proxy.delete_file(session_id, args[0]))
        self.client.invalidate(args[0])

    def cmd_search(self, args):
        if len(args) != 1:
            return self._usage("search <keyword>")
        keyword = args[0]
        lines = []
        for name in self.client.search_cache(keyword):
            lines.append(f"cache ({self.client.cache_dir}): {name}")
        for server, owner, file_id in self.proxy.search_files(keyword):
            lines.append(f"{server}: servers/{server}/{owner}/{file_id}")
        if not lines:
            print("No matching files found.")
            return
        for line in lines:
            print(line)

    def cmd_ls(self, args):
        if args:
            return self._usage("ls")
        session_id = self._require_login()
        files = self.proxy.list_files(session_id)
        if not files:
            print("No files found.")
            return
        print(f"{'OWNER':<12}{'NAME':<24}{'PERMISSION':<12}{'SIZE':>8}  REPLICAS")
        for item in files:
            replicas = ", ".join(f"{s}={v}" for s, v in item["replicas"].items())
            print(
                f"{item['owner']:<12}{item['file_name']:<24}{item['permission']:<12}"
                f"{item['size']:>8}  {replicas}"
            )

    def cmd_clear_cache(self, args):
        if args:
            return self._usage("clear-cache")
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        if args:
            return self._usage("integrity")
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        print("--- Integrity Check ---")
        for item in results:
            replicas = ", ".join(f"{s}={v}" for s, v in item["replicas"].items())
            print(f"{item['file_id']}: {item['status']} [{replicas}]")
        print("Integrity check completed.")

    def cmd_status(self, args):
        if args:
            return self._usage("status")
        status = self.proxy.status()
        sessions = status["active_sessions"]
        print(f"Active Sessions: {len(sessions)} / {status['max_clients']}")
        for session in sessions:
            print(f"  {session['username']} ({session['client_id']})")
        print("Storage Servers:")
        for name, healthy in status["servers"].items():
            print(f"  {name}: {'online' if healthy else 'offline'}")
        print("File Distribution:")
        if not status["files"]:
            print("  (no files)")
        for item in status["files"]:
            replicas = ", ".join(item["replicas"]) or "none"
            print(f"  {item['file_id']} (owner: {item['owner']}): {replicas}")

    def cmd_config(self, args):
        if args:
            return self._usage("config")
        config = self.proxy.system_config
        print("System Configuration:")
        print(
            f"  Storage servers: {len(config['storage_servers'])} "
            f"({', '.join(config['storage_servers'])})"
        )
        print(f"  Max clients: {config['max_clients']}")
        print(f"  Cache capacity limit: {config['cache_size']} files")
        print(f"  Operation timeout: {config['operation_timeout']} seconds")

    def cmd_init(self, args):
        if args:
            return self._usage("init")
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        if args:
            return self._usage("cleanup")
        print(self.proxy.cleanup_system())

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        self.shutdown()
        self.running = False
        print("Goodbye.")


def run():
    shell = Shell()
    try:
        shell.loop()
    except KeyboardInterrupt:
        print()
    finally:
        shell.shutdown()
    return 0
