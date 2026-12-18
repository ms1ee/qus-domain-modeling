"""Command-line interface reading commands from stdin."""
import re
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>            log in
  logout                                 log out
  create <filename> <permission>         permission: full | writable | readonly | private
  read <filename>                        read a file
  write <filename> "<content>"           write a file
  delete <filename>                      delete a file
  search <keyword>                       search local cache and storage servers
  ls [username]                          list files of a user and their distribution
  clear-cache                            clear local cache
  integrity                              check data integrity and recover replicas
  status                                 show system status
  config                                 show system configuration
  init                                   initialize system directories
  cleanup                                delete user data (configuration is kept)
  exit                                   exit the system
  help                                   show this help"""

_WRITE_ARGS = re.compile(r"(\S+)\s*(.*)", re.DOTALL)


def _format_replicas(states):
    return ", ".join(f"{sid}={state}" for sid, state in sorted(states.items()))


def _unescape(text):
    return text.replace('\\n', '\n').replace('\\"', '"')


def _parse_write_args(rest):
    match = _WRITE_ARGS.fullmatch(rest.strip())
    if not match:
        raise FSError('Usage: write <filename> "<content>"')
    name, body = match.group(1), match.group(2)
    if body == "":
        raise FSError('Usage: write <filename> "<content>"')
    if len(body) >= 2 and body[0] == '"' and body[-1] == '"':
        content = _unescape(body[1:-1])
    else:
        content = _unescape(body)
    return name, content


def _single_arg(rest, usage):
    parts = rest.split()
    if len(parts) != 1:
        raise FSError(usage)
    return parts[0]


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.running = True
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
            "exit": self.cmd_exit,
            "help": self.cmd_help,
        }

    def _require_login(self):
        if self.client.session_id is None:
            raise FSError("Please login first: login <username> <password>")

    def execute(self, line):
        stripped = line.strip()
        if not stripped:
            return
        parts = stripped.split(None, 1)
        command = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for available commands.")
            return
        try:
            handler(rest)
        except FSError as exc:
            print(str(exc))

    def run(self):
        interactive = sys.stdin.isatty()
        while self.running:
            if interactive:
                sys.stdout.write("dfs> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if line == "":
                break
            try:
                self.execute(line)
            except Exception as exc:  # keep the shell alive on unexpected errors
                print(f"Error: {exc}")
            sys.stdout.flush()
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except Exception:
                pass

    # ----- commands ------------------------------------------------------
    def cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            raise FSError("Usage: login <username> <password>")
        if self.client.session_id is not None:
            raise FSError(f"Already logged in as {self.client.username}. Use logout first.")
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}.")

    def cmd_logout(self, rest):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def cmd_create(self, rest):
        self._require_login()
        parts = rest.split()
        if len(parts) != 2:
            raise FSError("Usage: create <filename> <full|writable|readonly|private>")
        print(self.client.create_file(parts[0], parts[1]))

    def cmd_read(self, rest):
        self._require_login()
        name = _single_arg(rest, "Usage: read <filename>")
        content = self.client.read_file(name)
        source = "local cache" if self.client.last_read_source == "cache" else "storage server"
        print(content)
        print(f"--- {name} ({len(content.encode('utf-8'))} bytes) served from {source} ---")

    def cmd_write(self, rest):
        self._require_login()
        name, content = _parse_write_args(rest)
        print(self.client.write_file(name, content))

    def cmd_delete(self, rest):
        self._require_login()
        name = _single_arg(rest, "Usage: delete <filename>")
        print(self.client.delete_file(name))

    def cmd_search(self, rest):
        self._require_login()
        keyword = rest.strip()
        if not keyword or len(keyword.split()) != 1:
            raise FSError("Usage: search <keyword>")
        cached, remote = self.client.search(keyword)
        print("Local cache matches:")
        if not cached:
            print("  (none)")
        for name in cached:
            print(f"  {name}")
        print("Storage server matches:")
        if not remote:
            print("  (none)")
        for item in remote:
            print(f"  {item['name']}  owner={item['owner']}  permission={item['permission']}  "
                  f"size={item['size']}B  replicas: {_format_replicas(item['replicas'])}")

    def cmd_ls(self, rest):
        self._require_login()
        owner = rest.strip() or None
        records = self.proxy.list_files(self.client.session_id, owner)
        if not records:
            print("No files found.")
            return
        print(f"{'NAME':<24}{'OWNER':<12}{'PERMISSION':<12}{'SIZE':>8}  {'CACHED':<7}  DISTRIBUTION")
        for item in records:
            cached = "yes" if item["name"] in self.client.cache_queue else "no"
            print(f"{item['name']:<24}{item['owner']:<12}{item['permission']:<12}"
                  f"{item['size']:>8}  {cached:<7}  {_format_replicas(item['replicas'])}")

    def cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        for item in results:
            print(f"{item['identifier']}: {_format_replicas(item['replicas'])} -> {item['status']}")
        consistent = sum(1 for r in results if r["status"] == "CONSISTENT")
        recovered = sum(1 for r in results if r["status"] == "RECOVERED")
        failed = len(results) - consistent - recovered
        print(f"Checked {len(results)} file(s): consistent={consistent}, "
              f"recovered={recovered}, not fully consistent={failed}")

    def cmd_status(self, rest):
        status = self.proxy.status()
        clients = status["active_clients"]
        print(f"Active clients ({len(clients)}/{status['max_clients']}):")
        if not clients:
            print("  (none)")
        for client in clients:
            print(f"  {client['clientId']}  user={client['username']}  "
                  f"login={client['loginTime']}  pid={client['pid']}")
        print("Storage servers:")
        for sid, health in status["storage_servers"].items():
            print(f"  {sid}: {health}")
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for item in status["files"]:
            print(f"  {item['identifier']}: {_format_replicas(item['replicas'])}")

    def cmd_config(self, rest):
        for key, value in self.proxy.config().items():
            print(f"{key}: {value}")

    def cmd_init(self, rest):
        print(self.proxy.init_system())

    def cmd_cleanup(self, rest):
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except FSError:
                pass
        print(self.proxy.cleanup())

    def cmd_exit(self, rest):
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except FSError:
                pass
        self.running = False
        print("Goodbye.")

    def cmd_help(self, rest):
        print(HELP_TEXT)


def main():
    shell = Shell()
    print("Simplified Distributed File System. Type 'help' for commands.")
    shell.run()
    return 0
