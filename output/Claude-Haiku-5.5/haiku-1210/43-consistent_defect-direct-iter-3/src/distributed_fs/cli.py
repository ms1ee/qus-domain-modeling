"""Command-line shell: reads commands line by line and dispatches them."""

import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>    permission: writable | readonly | private (full/shared also accepted)
  read <filename>
  write <filename> "<content>"
  delete <filename>
  search <keyword>
  ls [username]
  clear-cache
  integrity
  status
  config
  init
  cleanup
  help
  exit"""

AUTH_COMMANDS = {"logout", "create", "read", "write", "delete", "search",
                 "ls", "clear-cache", "integrity"}


class Shell:
    def __init__(self, proxy=None, out=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.out = out if out is not None else sys.stdout
        self._handlers = {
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
        }

    # ----- helpers -----------------------------------------------------
    def say(self, text=""):
        print(text, file=self.out, flush=True)

    def is_logged_in(self):
        return self.client.session_id is not None

    def _sid(self):
        return self.client.session_id

    def _username(self):
        return self.client.username

    def _end_session(self):
        if not self.is_logged_in():
            return False
        try:
            self.proxy.logout(self.client.session_id)
        except FSError:
            pass
        self.client.cleanup()
        self.client.session_id = None
        self.client.username = None
        return True

    def shutdown(self):
        self._end_session()

    # ----- main loop ---------------------------------------------------
    def run(self, stream):
        try:
            for raw in stream:
                line = raw.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            self.shutdown()

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        parts = line.split(None, 1)
        command = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""

        if command in ("exit", "quit"):
            self.shutdown()
            self.say("Goodbye.")
            return False

        handler = self._handlers.get(command)
        if handler is None:
            self.say(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        if command in AUTH_COMMANDS and not self.is_logged_in():
            self.say("Not logged in. Please login first.")
            return True
        try:
            handler(rest)
        except FSError as e:
            self.say(str(e))
        except Exception as e:  # keep the shell alive on unexpected errors
            self.say(f"Error: {e}")
        return True

    # ----- commands ----------------------------------------------------
    def cmd_login(self, rest):
        tokens = rest.split()
        if len(tokens) != 2:
            self.say("Usage: login <username> <password>")
            return
        if self.is_logged_in():
            self.say("Already logged in. Please logout first.")
            return
        username, password = tokens
        session_id = self.proxy.login(username, password)
        self.client.session_id = session_id
        self.client.username = username
        self.say("Login successful.")

    def cmd_logout(self, rest):
        self._end_session()
        self.say("Logged out.")

    def cmd_create(self, rest):
        tokens = rest.split()
        if len(tokens) not in (1, 2):
            self.say("Usage: create <filename> <permission>")
            return
        name = tokens[0]
        permission = tokens[1] if len(tokens) == 2 else "private"
        self.proxy.create_file(self._sid(), name, permission)
        self.client.invalidate(name)
        self.say("File created successfully.")

    def cmd_read(self, rest):
        tokens = rest.split()
        if len(tokens) != 1:
            self.say("Usage: read <filename>")
            return
        name = tokens[0]
        self.proxy.authorize(self._sid(), name, "read")
        content = self.client.read_file(name)
        self.say(f"--- Content of {name} ---")
        self.say(content)

    def cmd_write(self, rest):
        parts = rest.split(None, 1)
        if len(parts) < 2:
            self.say('Usage: write <filename> "<content>"')
            return
        name = parts[0]
        raw = parts[1].strip()
        if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
            content = raw[1:-1]
        else:
            content = raw
        owner = self.proxy.write_file(self._sid(), name, content)
        if owner == self._username():
            self.client.update_cache(name, content)
        else:
            self.client.invalidate(name)
        self.say("File written successfully.")

    def cmd_delete(self, rest):
        tokens = rest.split()
        if len(tokens) != 1:
            self.say("Usage: delete <filename>")
            return
        name = tokens[0]
        self.proxy.delete_file(self._sid(), name)
        self.client.invalidate(name)
        self.say("File deleted successfully.")

    def cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword or len(keyword.split()) != 1:
            self.say("Usage: search <keyword>")
            return
        results = self.proxy.search_files(self._sid(), keyword)
        kw = keyword.lower()
        cached = [n for n in self.client.cache_queue if kw in n.lower()]
        if not results and not cached:
            self.say(f"No files found matching '{keyword}'.")
            return
        found_names = set()
        for r in results:
            found_names.add(r["name"])
            mark = " [cached]" if r["name"] in self.client.cache_queue else ""
            self.say(f"{r['name']}  owner={r['owner']}  permission={r['permission']}  "
                     f"locations={', '.join(r['servers'])}{mark}")
        for name in cached:
            if name not in found_names:
                self.say(f"{name}  [local cache only]")

    def cmd_ls(self, rest):
        tokens = rest.split()
        if len(tokens) > 1:
            self.say("Usage: ls [username]")
            return
        target = tokens[0] if tokens else self._username()
        results = self.proxy.list_files(self._sid(), target)
        if not results:
            self.say(f"No files found for user {target}.")
            return
        self.say(f"Files of user {target}:")
        for r in results:
            self.say(f"  {r['name']}  permission={r['permission']}  size={r['size']}B  "
                     f"replicas={r['replicas']} ({', '.join(r['servers'])})  "
                     f"status={r['health']}")

    def cmd_clear_cache(self, rest):
        self.client.clear_cache()
        self.say("Cache cleared.")

    def cmd_integrity(self, rest):
        reports = self.proxy.integrity_check(self._sid())
        if not reports:
            self.say("No files to check.")
            return
        self.say("Integrity check report:")
        for r in reports:
            replicas = ", ".join(f"{s}: {st}" for s, st in sorted(r["replicas"].items()))
            self.say(f"  {r['file_id']} -> {replicas} | consistency: {r['consistency']}")
        self.say(f"Checked {len(reports)} file(s).")

    def cmd_status(self, rest):
        st = self.proxy.system_status()
        sessions = st["active_sessions"]
        self.say(f"Active Sessions: {len(sessions)} / {st['max_clients']}")
        for s in sessions:
            self.say(f"  {s['username']} ({s['client_id']}, session {s['session_id'][:8]})")
        self.say("Storage Servers:")
        for srv in st["servers"]:
            self.say(f"  {srv['name']}: {srv['status']} ({srv['files']} replica(s))")
        self.say("File Distribution:")
        if not st["files"]:
            self.say("  (no files)")
        for f in st["files"]:
            self.say(f"  {f['file_id']}: {', '.join(f['servers'])}")

    def cmd_config(self, rest):
        cfg = self.proxy.system_config
        self.say("System Configuration:")
        self.say(f"  Storage server count: {len(cfg['servers'])}")
        self.say(f"  Maximum clients: {cfg['max_clients']}")
        self.say(f"  Cache capacity limit: {cfg['cache_size']} files")
        self.say(f"  Operation timeout threshold: {cfg['operation_timeout']} seconds")

    def cmd_init(self, rest):
        self.proxy.init_system()
        self.say("System initialized.")

    def cmd_cleanup(self, rest):
        self.client.clear_cache()
        self.proxy.cleanup_system()
        self.say("System cleaned up.")

    def cmd_help(self, rest):
        self.say(HELP_TEXT)
