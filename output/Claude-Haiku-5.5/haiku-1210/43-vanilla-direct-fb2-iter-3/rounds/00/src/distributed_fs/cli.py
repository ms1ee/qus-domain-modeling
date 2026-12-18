"""Command-line interface: reads commands line by line from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files of a user (default: current user)
  clear-cache                        Clear the local cache
  integrity                          Check data integrity and repair replicas
  status                             Show system status
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete user data (configuration is kept)
  help                               Show this help
  exit                               Log out (if needed) and exit"""


class Shell:
    """Dispatches parsed commands to the proxy and client."""

    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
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

    # ------------------------------------------------------------ utilities
    def _require_login(self):
        if not self.client.logged_in:
            raise FSError("Not logged in. Please login first.")

    def _sid(self):
        self._require_login()
        return self.client.session_id

    def shutdown(self):
        if self.client.logged_in:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
        self.client.detach()

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax. Check quotes.")
            return True
        if not tokens:
            return True
        name, args = tokens[0].lower(), tokens[1:]
        handler = self.commands.get(name)
        if handler is None:
            print(f"Unknown command '{name}'. Type 'help' for usage.")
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

    def run(self, stream=None):
        stream = stream if stream is not None else sys.stdin
        interactive = bool(getattr(stream, "isatty", lambda: False)())
        try:
            while True:
                if interactive:
                    print("dfs> ", end="", flush=True)
                line = stream.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        except KeyboardInterrupt:
            print()
        finally:
            self.shutdown()
            sys.stdout.flush()

    # ------------------------------------------------------------- commands
    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.logged_in:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        session_id, client_id = self.proxy.login(args[0], args[1])
        self.client.attach(session_id, args[0], client_id)
        print("Login successful.")

    def cmd_logout(self, args):
        self._require_login()
        try:
            self.proxy.logout(self.client.session_id)
        finally:
            self.client.detach()
        print("Logout successful.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.proxy.create_file(self._sid(), args[0], args[1].lower())
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        self.client.write_file(args[0], " ".join(args[1:]))
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        sid = self._sid()
        keyword = args[0]
        local = self.client.search_local(keyword)
        remote = self.proxy.search(sid, keyword)
        if not local and not remote:
            print("No files found.")
            return
        print(f"Search results for '{keyword}':")
        for name in local:
            print(f"  [cache] {name}")
        for item in remote:
            where = ", ".join(item["servers"]) or "no replicas"
            print(f"  [{where}] {item['owner']}/{item['name']}")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        sid = self._sid()
        target = args[0] if args else self.client.username
        rows = self.proxy.list_files(sid, target)
        if not rows:
            print(f"No files found for {target}.")
            return
        print(f"Files of {target}:")
        for row in rows:
            dist = " ".join(f"{s}={'OK' if ok else 'MISSING'}" for s, ok in row["servers"].items())
            print(f"  {row['name']}  permission={row['permission']}  size={row['size']}  {dist}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity()
        if not results:
            print("No files to check.")
            return
        for result in results:
            detail = " ".join(f"{s}={st}" for s, st in result["after"].items())
            print(f"{result['file_id']}: {result['status']} ({detail})")
            if result["repaired"]:
                print(f"  repaired replicas: {', '.join(result['repaired'])}")
        print(f"Integrity check finished: {len(results)} file(s) checked.")

    def cmd_status(self, args):
        st = self.proxy.status()
        active = st["active_sessions"]
        print(f"Active Sessions: {len(active)} / {st['max_clients']}")
        for session in active:
            print(f"  client {session['client_id']}: {session['username']} (pid {session['pid']})")
        print("Storage Servers:")
        for name, ok in st["servers"].items():
            print(f"  {name}: {'ONLINE' if ok else 'OFFLINE'}")
        print("File Distribution:")
        if not st["distribution"]:
            print("  (no files)")
        for file_id, servers in st["distribution"].items():
            print(f"  {file_id}: {', '.join(servers) or 'none'}")

    def cmd_config(self, args):
        cfg = self.proxy.config()
        servers = cfg.get("storage_servers", [])
        print("System Configuration:")
        print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout: {cfg['operation_timeout']} seconds")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        print("System cleanup completed. Configuration preserved.")

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        self.shutdown()
        print("Goodbye.")
        return False


def main():
    shell = Shell()
    shell.run()
    return 0
