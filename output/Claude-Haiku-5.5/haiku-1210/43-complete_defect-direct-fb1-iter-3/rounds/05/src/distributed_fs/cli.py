"""Command-line interface: reads commands line by line from stdin."""
import shlex
import sys

from .client import Client
from .config import FSError
from .proxy import Proxy

PROMPT = "dfs> "

HELP_TEXT = """Commands:
  login <username> <password>          Log in to the system
  logout                               Log out of the current session
  create <filename> <permission>       Create a file (full|writable|readonly|private)
  read <filename>                      Read a file
  write <filename> "<content>"         Write text content to a file
  delete <filename>                    Delete a file
  search <keyword>                     Search local cache and storage servers
  ls [username]                        List files of a user and their distribution
  clear-cache                          Clear the local cache
  integrity                            Check replica integrity and repair
  status                               Show clients, storage servers and file distribution
  config                               Show core system configuration
  init                                 Create the system directory structure
  cleanup                              Delete all user data (keeps config/)
  help                                 Show this help
  exit                                 Exit the system"""


def _format_replicas(states):
    return ", ".join(f"{s}={st}" for s, st in sorted(states.items()))


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.session_id = None
        self.username = None
        self.client_id = None
        self._commands = {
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

    # ----- helpers -----
    def _require_login(self):
        if not self.session_id:
            print("Please login first.")
            return False
        return True

    @staticmethod
    def _usage(text):
        print(f"Usage: {text}")

    def _set_session(self, session_id, info):
        self.session_id = session_id
        self.username = info["username"]
        self.client_id = info["client_id"]
        self.client.session_id = session_id
        self.client.username = self.username
        self.client.client_id = self.client_id

    def _clear_session(self):
        self.session_id = None
        self.username = None
        self.client_id = None
        self.client.session_id = None
        self.client.username = None
        self.client.client_id = None

    def _status_data(self):
        """System status; works with or without a logged-in session."""
        if self.session_id:
            return self.proxy.system_status(self.session_id)
        metas = self.proxy.storage.load_metadata()
        files = []
        distribution = {s: [] for s in self.proxy.storage.server_names}
        for fid in sorted(metas):
            m = metas[fid]
            states = self.proxy.storage.replica_states(m)
            files.append({"file_id": fid, "owner": m["owner"],
                          "name": m["name"], "replicas": states})
            for server, st in states.items():
                if st == "OK":
                    distribution.setdefault(server, []).append(fid)
        return {
            "active_clients": self.proxy.sessions.active(),
            "storage_servers": self.proxy.storage.server_status(),
            "files": files,
            "distribution": distribution,
        }

    # ----- dispatch -----
    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Error: invalid command syntax.")
            return True
        if not tokens:
            return True
        cmd, args = tokens[0].lower(), tokens[1:]
        if cmd in ("exit", "quit"):
            return False
        handler = self._commands.get(cmd)
        if handler is None:
            print(f"Unknown command: {cmd}. Type 'help' for a list of commands.")
            return True
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")
        return True

    def run(self, stream=None):
        stream = stream if stream is not None else sys.stdin
        interactive = hasattr(stream, "isatty") and stream.isatty()
        while True:
            if interactive:
                print(PROMPT, end="", flush=True)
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
        if self.session_id:
            try:
                self.proxy.logout(self.session_id)
            except Exception:
                pass
            self._clear_session()

    # ----- commands -----
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            return self._usage("login <username> <password>")
        if self.session_id:
            print(f"Already logged in as {self.username}. Use logout first.")
            return
        try:
            session_id = self.proxy.login(args[0], args[1])
        except FSError as exc:
            print(str(exc))
            return
        info = self.proxy.get_session(session_id)
        self._set_session(session_id, info)
        print(f"Login successful. Welcome, {self.username} "
              f"(client {self.client_id}).")

    def cmd_logout(self, args):
        if not self.session_id:
            print("Not logged in.")
            return
        self.proxy.logout(self.session_id)
        self._clear_session()
        print("Logged out.")

    def cmd_create(self, args):
        if not self._require_login():
            return
        if len(args) != 2:
            return self._usage("create <filename> <permission>")
        print(self.proxy.create_file(self.session_id, args[0], args[1]))

    def cmd_read(self, args):
        if not self._require_login():
            return
        if len(args) != 1:
            return self._usage("read <filename>")
        name = args[0]
        info = self.proxy.authorize(self.session_id, name, "read")
        self.client.validate_cache(name, info["checksum"])
        print(self.client.read_file(name))

    def cmd_write(self, args):
        if not self._require_login():
            return
        if len(args) < 2:
            return self._usage('write <filename> "<content>"')
        name = args[0]
        content = " ".join(args[1:])
        print(self.client.write_file(name, content))

    def cmd_delete(self, args):
        if not self._require_login():
            return
        if len(args) != 1:
            return self._usage("delete <filename>")
        name = args[0]
        print(self.proxy.delete_file(self.session_id, name))
        self.client.invalidate(name)

    def cmd_search(self, args):
        if not self._require_login():
            return
        if len(args) != 1:
            return self._usage("search <keyword>")
        keyword = args[0]
        local = self.client.search_cache(keyword)
        remote = self.proxy.search_files(self.session_id, keyword)
        print("Local cache:")
        if not local:
            print("  (no matches)")
        for name in local:
            print(f"  {name}")
        print("Storage servers:")
        if not remote:
            print("  (no matches)")
        for item in remote:
            print(f"  {item['owner']}/{item['name']} | "
                  f"permission={item['permission']} | "
                  f"replicas: {_format_replicas(item['locations'])}")

    def cmd_ls(self, args):
        if not self._require_login():
            return
        if len(args) > 1:
            return self._usage("ls [username]")
        owner = args[0] if args else self.username
        items = self.proxy.list_files(self.session_id, owner)
        if not items:
            print(f"No files found for user {owner}.")
            return
        print(f"Files of {owner}:")
        for item in items:
            print(f"  {item['name']} | owner={item['owner']} | "
                  f"permission={item['permission']} | size={item['size']} bytes | "
                  f"replicas: {_format_replicas(item['replicas'])}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        if not self._require_login():
            return
        report = self.proxy.integrity_check(self.session_id)
        if not report:
            print("No files to check.")
            return
        counts = {}
        for entry in report:
            counts[entry["status"]] = counts.get(entry["status"], 0) + 1
            print(f"{entry['owner']}/{entry['name']}: {entry['status']} | "
                  f"replicas: {_format_replicas(entry['replicas'])}")
        summary = ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
        print(f"Summary: {summary}")

    def cmd_status(self, args):
        st = self._status_data()
        print("Active clients:")
        if not st["active_clients"]:
            print("  (none)")
        for c in st["active_clients"]:
            print(f"  client {c['client_id']}: user={c['username']} "
                  f"status={c['status']} pid={c['pid']}")
        print("Storage servers:")
        for name, info in st["storage_servers"].items():
            print(f"  {name}: {info['status']} ({info['path']})")
        print("File distribution:")
        for name, fids in st["distribution"].items():
            listed = ", ".join(fids) if fids else "(none)"
            print(f"  {name}: {len(fids)} file(s): {listed}")
        print(f"Total files: {len(st['files'])}")

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        print(f"Storage server count: {len(cfg['storage_servers'])}")
        print(f"Maximum client count: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout threshold: {cfg['operation_timeout']} seconds")

    def cmd_init(self, args):
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        print(self.proxy.cleanup())


def main():
    shell = Shell()
    try:
        shell.run(sys.stdin)
    except KeyboardInterrupt:
        shell.shutdown()
    return 0
