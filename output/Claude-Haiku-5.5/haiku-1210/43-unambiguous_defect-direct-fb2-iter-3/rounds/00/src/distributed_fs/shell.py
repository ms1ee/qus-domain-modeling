"""Command interpreter reading commands from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        log in as a user
  logout                             log out
  create <filename> <permission>     create a file (full|writable|readonly|private)
  read <filename>                    read a file
  write <filename> "<content>"       write text content to a file ("\\n" becomes a newline)
  delete <filename>                  delete a file
  search <keyword>                   search files by name (cache and storage servers)
  ls [username]                      list files of a user and their replica status
  clear-cache                        clear the local cache
  integrity                          check and repair replica consistency
  status                             show clients, storage servers and file distribution
  config                             show core system configuration
  init                               initialize system directories
  cleanup                            delete user data (keeps config/)
  help                               show this help
  exit                               log out (if needed) and exit"""


class Shell:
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
            "quit": self.cmd_exit,
        }

    # ------------------------------------------------------------ main loop
    def run(self, stream=None):
        stream = stream or sys.stdin
        interactive = hasattr(stream, "isatty") and stream.isatty()
        while self.running:
            if interactive:
                print("dfs> ", end="", flush=True)
            line = stream.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            self.execute(line)
        self._shutdown()

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Error: unbalanced quotes in command.")
            return
        if not tokens:
            return
        command, args = tokens[0].lower(), tokens[1:]
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return
        try:
            handler(args)
        except FSError as e:
            print(e.message)
        except Exception as e:  # keep the shell alive on unexpected errors
            print(f"Error: {e}")

    def _logged_in(self):
        return self.client.session_id is not None

    def _require_login(self):
        if not self._logged_in():
            raise FSError("Not logged in. Please login first.")

    def _shutdown(self):
        if self._logged_in():
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
        self.client.clear_cache()
        self.client.session_id = None
        self.client.username = None

    # ------------------------------------------------------------- commands
    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self._logged_in():
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        self.client.session_id = session_id
        self.client.username = username
        print(f"Login successful. Welcome, {username}!")

    def cmd_logout(self, args):
        self._require_login()
        self.proxy.logout(self.client.session_id)
        self.client.clear_cache()
        self.client.session_id = None
        self.client.username = None
        print("Logged out successfully.")

    def cmd_create(self, args):
        self._require_login()
        if len(args) not in (1, 2):
            print("Usage: create <filename> <permission>")
            return
        permission = args[1] if len(args) == 2 else "private"
        self.proxy.create_file(self.client.session_id, args[0], permission)
        print("File created successfully.")

    def cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        name = args[0]
        self.proxy.check_access(self.client.session_id, name, "read")
        content = self.client.read_file(name)
        print(content)
        if self.client.last_cache_hit:
            print("[cache hit: served from local cache]")
        else:
            print("[cache miss: loaded from storage server]")

    def cmd_write(self, args):
        self._require_login()
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        name = args[0]
        content = " ".join(args[1:]).replace("\\n", "\n")
        self.client.write_file(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        self._require_login()
        if not args:
            print("Usage: search <keyword>")
            return
        keyword = " ".join(args)
        results = self.proxy.search(self.client.session_id, keyword)
        cached = [n for n in self.client.cached_names() if keyword.lower() in n.lower()]
        if not results and not cached:
            print("No matching files found.")
            return
        for r in results:
            locations = ", ".join(r["locations"]) or "none"
            print(f"{r['name']} (owner: {r['owner']}) storage: {locations}")
        for name in cached:
            print(f"{name} [local cache]")

    def cmd_ls(self, args):
        self._require_login()
        owner = args[0] if args else None
        files = self.proxy.list_files(self.client.session_id, owner)
        if not files:
            print("No files found.")
            return
        for f in files:
            replicas = " ".join(f"{s}={v}" for s, v in f["replicas"].items())
            print(
                f"{f['name']} owner={f['owner']} permission={f['permission']} "
                f"size={f['size']} replicas: {replicas}"
            )

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check(self.client.session_id)
        if not results:
            print("No files to check.")
            return
        for r in results:
            replicas = " ".join(f"{s}={v}" for s, v in r["replicas"].items())
            print(f"{r['file_id']}: {r['status']} | {replicas}")
            if r["restored"]:
                print(f"  recovered replicas on: {', '.join(r['restored'])}")
        print(f"Integrity check complete: {len(results)} file(s) checked.")

    def cmd_status(self, args):
        st = self.proxy.status(self.client.session_id)
        clients = st["clients"]
        print(f"Active clients ({len(clients)}/{st['max_clients']}):")
        if not clients:
            print("  none")
        for c in clients:
            print(
                f"  {c['client_id']} user={c['username']} pid={c['pid']} since={c['login_time']}"
            )
        print("Storage servers:")
        for name, info in st["servers"].items():
            state = "online" if info["healthy"] else "offline"
            print(f"  {name}: {state}, files={info['files']}")
        print("File distribution:")
        if not st["files"]:
            print("  none")
        for fid, info in st["files"].items():
            locations = ", ".join(info["replicas"]) or "none"
            print(f"  {fid} (owner: {info['owner']}) -> {locations}")

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        servers = cfg.get("storage_servers", [])
        print("System configuration:")
        print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"  Maximum clients: {cfg.get('max_clients')}")
        print(f"  Cache capacity limit: {cfg.get('cache_size')} files")
        print(f"  Operation timeout: {cfg.get('operation_timeout')} seconds")

    def cmd_init(self, args):
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleanup completed.")

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        self._shutdown()
        self.running = False
        print("Goodbye.")


def main():
    shell = Shell()
    try:
        shell.run(sys.stdin)
    except KeyboardInterrupt:
        shell._shutdown()
    return 0
