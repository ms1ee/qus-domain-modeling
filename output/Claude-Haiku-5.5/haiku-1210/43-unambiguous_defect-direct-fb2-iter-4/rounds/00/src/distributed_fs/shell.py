"""Command-line shell reading commands from stdin."""

import shlex
import sys

from distributed_fs.config import PERMISSION_LEVELS, ensure_layout
from distributed_fs.errors import FSError

HELP_TEXT = """Commands:
  login <username> <password>          Log in (default users: user1/password123, user2/password234, user3/password345)
  logout                               Log out
  create <filename> <permission>       Create a file (permission: full, writable, readonly, private)
  read <filename>                      Read a file (cache first, then storage)
  write <filename> "<content>"         Write text content to a file
  delete <filename>                    Delete a file
  search <keyword>                     Search local cache and all storage locations
  ls [username]                        List files of a user and their distribution
  clear-cache                          Clear the local cache
  integrity                            Check replica consistency of all files
  status                               Show active clients, storage servers and file distribution
  config                               Show system configuration
  init                                 Create the system directory structure
  cleanup                              Delete all user data (keeps config/)
  help                                 Show this help
  exit                                 Exit the system"""


class Shell:
    def __init__(self, proxy, client, stream=None):
        self.proxy = proxy
        self.client = client
        self.stream = stream or sys.stdin
        self.running = True
        self.handlers = {
            "login": self._cmd_login,
            "logout": self._cmd_logout,
            "create": self._cmd_create,
            "read": self._cmd_read,
            "write": self._cmd_write,
            "delete": self._cmd_delete,
            "search": self._cmd_search,
            "ls": self._cmd_ls,
            "clear-cache": self._cmd_clear_cache,
            "integrity": self._cmd_integrity,
            "status": self._cmd_status,
            "config": self._cmd_config,
            "init": self._cmd_init,
            "cleanup": self._cmd_cleanup,
            "help": self._cmd_help,
            "exit": self._cmd_exit,
            "quit": self._cmd_exit,
        }

    @staticmethod
    def out(message=""):
        print(message, flush=True)

    def run(self):
        self.out("Distributed File System ready. Type 'help' for commands.")
        while self.running:
            if self.stream is sys.stdin and sys.stdin.isatty():
                print("fs> ", end="", flush=True)
            line = self.stream.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            self.execute(line)

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError:
            self.out("Invalid command syntax: unmatched quotes.")
            return
        if not tokens:
            return
        command = tokens[0].lower()
        args = tokens[1:]
        handler = self.handlers.get(command)
        if handler is None:
            self.out(f"Unknown command: {command}. Type 'help' for commands.")
            return
        try:
            handler(args)
        except FSError as exc:
            self.out(str(exc))
        except OSError as exc:
            self.out(f"Error: {exc}")

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Not logged in. Use: login <username> <password>")

    # ----- handlers -----
    def _cmd_login(self, args):
        if len(args) != 2:
            self.out("Usage: login <username> <password>")
            return
        if self.client.session_id:
            self.out(f"Already logged in as {self.client.username}. Use logout first.")
            return
        self.client.login(args[0], args[1])
        self.out(f"Login successful. Welcome, {args[0]}.")

    def _cmd_logout(self, args):
        if not self.client.session_id:
            self.out("Not logged in.")
            return
        self.client.logout()
        self.out("Logged out successfully.")

    def _cmd_create(self, args):
        if len(args) not in (1, 2):
            self.out("Usage: create <filename> <permission>")
            return
        self._require_login()
        permission = args[1].lower() if len(args) == 2 else "private"
        self.client.create_file(args[0], permission)
        self.out("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            self.out("Usage: read <filename>")
            return
        self._require_login()
        name = args[0]
        content = self.client.read_file(name)
        info = self.proxy.file_details(self.client.session_id, name)
        source = "local cache hit" if self.client.last_read_source == "cache" else "storage"
        self.out(f"--- {name} | owner: {info['owner']} | permission: {info['permission']} | "
                 f"size: {info['size']} bytes | source: {source} | "
                 f"replicas: {', '.join(info['replicas']) or 'none'} ---")
        self.out(content)
        self.out("---")

    def _cmd_write(self, args):
        if len(args) < 2:
            self.out('Usage: write <filename> "<content>"')
            return
        self._require_login()
        name = args[0]
        content = " ".join(args[1:])
        self.client.write_file(name, content)
        self.out("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            self.out("Usage: delete <filename>")
            return
        self._require_login()
        self.client.delete_file(args[0])
        self.out("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            self.out("Usage: search <keyword>")
            return
        self._require_login()
        keyword = args[0]
        cached = self.client.search_cache(keyword)
        self.out(f"Local cache matches ({len(cached)}):")
        for name in cached:
            self.out(f"  {name}")
        matches = self.proxy.search_files(self.client.session_id, keyword)
        self.out(f"Storage matches ({len(matches)}):")
        for row in matches:
            replicas = ", ".join(row["replicas"]) or "none"
            self.out(f"  {row['owner']}/{row['file_name']}  permission={row['permission']}  "
                     f"size={row['size']}B  replicas={replicas}")

    def _cmd_ls(self, args):
        if len(args) > 1:
            self.out("Usage: ls [username]")
            return
        target = args[0] if args else None
        if target is None:
            self._require_login()
            target = self.client.username
        rows = self.proxy.list_files(self.client.session_id, target)
        if not rows:
            self.out(f"No files found for {target}.")
            return
        self.out(f"Files of {target}:")
        self.out(f"  {'FILE':<24}{'PERMISSION':<12}{'SIZE':>8}  DISTRIBUTION")
        for row in rows:
            replicas = row["replicas"]
            dist = ", ".join(replicas) if replicas else "none"
            health = "replicated" if len(replicas) >= 2 else ("degraded" if replicas else "lost")
            self.out(f"  {row['file_name']:<24}{row['permission']:<12}{row['size']:>7}B  "
                     f"{dist} ({len(replicas)}/{len(self.proxy.storage.server_names)}, {health})")

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        self.out("Cache cleared.")

    def _cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            self.out("No files to check.")
            return
        for item in results:
            replica_text = " ".join(f"{s}={v}" for s, v in item["replicas"].items())
            line = f"{item['identifier']}: {item['status']} | {replica_text}"
            if item["repaired"]:
                line += f" | repaired: {', '.join(item['repaired'])}"
            if item["error"]:
                line += f" | error: {item['error']}"
            self.out(line)
        self.out(f"Checked {len(results)} file(s).")

    def _cmd_status(self, args):
        status = self.proxy.system_status()
        clients = status["clients"]
        self.out(f"Active clients ({len(clients)}/{status['max_clients']}):")
        if not clients:
            self.out("  none")
        for info in clients:
            self.out(f"  {info.get('client_id')}  user={info.get('username')}  "
                     f"since={info.get('login_time')}  session={info.get('session_id', '')[:8]}")
        self.out("Storage servers:")
        for name, info in status["servers"].items():
            state = "online" if info["available"] else "offline"
            self.out(f"  {name}: {state}, {info['files']} file(s)")
        self.out("File distribution:")
        if not status["files"]:
            self.out("  none")
        for item in status["files"]:
            replicas = ", ".join(item["replicas"]) or "none"
            self.out(f"  {item['identifier']} (owner: {item['owner']}): {replicas}")

    def _cmd_config(self, args):
        cfg = self.proxy.system_config
        self.out("System configuration:")
        self.out(f"  Storage servers: {len(cfg['storage_servers'])} ({', '.join(cfg['storage_servers'])})")
        self.out(f"  Maximum clients: {cfg['max_clients']}")
        self.out(f"  Cache capacity limit: {cfg['cache_size']} files")
        self.out(f"  Operation timeout: {cfg['operation_timeout']} seconds")

    def _cmd_init(self, args):
        ensure_layout()
        self.out("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        self.out("System data cleaned up. Configuration files preserved.")

    def _cmd_help(self, args):
        self.out(HELP_TEXT)
        self.out(f"Permission levels: {', '.join(PERMISSION_LEVELS)}")

    def _cmd_exit(self, args):
        self.running = False
        self.out("Goodbye.")
