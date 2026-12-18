"""Interactive command front end. Each running process is one client."""

import re
import sys

from .client import Client
from .errors import FSError
from .paths import PERMISSION_LEVELS
from .proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>          log in (default: user1/password123, user2/password234, user3/password345)
  logout                               log out and release local cache
  create <filename> <permission>       permission: full | writable | readonly | private
  read <filename>                      show file content and details
  write <filename> "<content>"         write text ("\\n" = newline, "\\"" = quote)
  delete <filename>                    delete a file
  search <keyword>                     search cache and storage servers
  ls [username]                        list a user's files and their distribution
  clear-cache                          clear the local cache
  config                               show system configuration
  status                               show clients, storage servers and file distribution
  integrity                            verify and repair replicas
  init                                 initialize directory structure
  cleanup                              delete all user data (config is kept)
  logout / exit                        leave the system
  help                                 show this help"""


def _parse_content(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        raw = raw[1:-1]
    return raw.replace('\\"', '"').replace("\\n", "\n")


class Shell:
    def __init__(self, proxy, client, interactive=False):
        self.proxy = proxy
        self.client = client
        self.interactive = interactive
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
            "config": self._cmd_config,
            "status": self._cmd_status,
            "integrity": self._cmd_integrity,
            "init": self._cmd_init,
            "cleanup": self._cmd_cleanup,
            "exit": self._cmd_exit,
            "quit": self._cmd_exit,
            "help": self._cmd_help,
        }

    # ----- loop -----
    def run(self):
        while self.running:
            if self.interactive:
                sys.stdout.write("fs> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if line == "":
                break
            self.execute(line)

    def execute(self, line):
        line = line.strip()
        if not line:
            return
        parts = line.split(None, 1)
        command = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return
        try:
            handler(rest)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"Error: {exc}")
        sys.stdout.flush()

    def shutdown(self):
        if self.client.session_id:
            self._logout_current()
        self.client.release()

    # ----- helpers -----
    def _session(self):
        if not self.client.session_id:
            print("Please login first.")
            return None
        return self.client.session_id

    def _logout_current(self):
        try:
            self.proxy.logout(self.client.session_id)
        except FSError:
            pass
        self.client.release()

    # ----- handlers -----
    def _cmd_help(self, rest):
        print(HELP_TEXT)

    def _cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        self.client.set_session(session_id, username)
        print(f"Login successful. Welcome, {username}.")

    def _cmd_logout(self, rest):
        if not self.client.session_id:
            print("You are not logged in.")
            return
        self._logout_current()
        print("Logged out successfully.")

    def _cmd_create(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: create <filename> <permission>  (" + "|".join(PERMISSION_LEVELS) + ")")
            return
        sid = self._session()
        if sid is None:
            return
        self.proxy.create_file(sid, args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, rest):
        name = rest.strip()
        if not name or len(name.split()) != 1:
            print("Usage: read <filename>")
            return
        sid = self._session()
        if sid is None:
            return
        info = self.proxy.check_access(sid, name, "read")
        if self.client.is_cached(name) and self.client.cached_version(name) != info["modified"]:
            self.client.invalidate(name)
        source = "local cache" if self.client.is_cached(name) else "storage server"
        content = self.client.read_file(name)
        self.client.remember_version(name, info["modified"])
        print(content)
        print(f"[file={info['file_id']} owner={info['owner']} permission={info['permission']} "
              f"size={info['size']} bytes source={source}]")

    def _cmd_write(self, rest):
        match = re.match(r"^(\S+)\s+(.*)$", rest.strip(), re.S)
        if not match:
            print('Usage: write <filename> "<content>"')
            return
        name, raw = match.group(1), match.group(2)
        content = _parse_content(raw)
        sid = self._session()
        if sid is None:
            return
        version = self.proxy.write_file(sid, name, content)
        self.client.write_cache(name, content, version)
        print("File written successfully.")

    def _cmd_delete(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        sid = self._session()
        if sid is None:
            return
        self.proxy.delete_file(sid, args[0])
        self.client.invalidate(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        sid = self._session()
        if sid is None:
            return
        results = self.proxy.search(sid, keyword)
        cached = [n for n in self.client.cached_names() if keyword.lower() in n.lower()]
        if not results and not cached:
            print("No matching files found.")
            return
        print("Matching files:")
        seen = set()
        for r in results:
            seen.add(r["name"])
            where = ", ".join(r["locations"]) or "no replica"
            cache_tag = " [cached locally]" if self.client.is_cached(r["name"]) else ""
            print(f"  {r['name']} (owner={r['owner']}, permission={r['permission']}) at {where}{cache_tag}")
        for name in cached:
            if name not in seen:
                print(f"  {name} (local cache only)")

    def _cmd_ls(self, rest):
        sid = self._session()
        if sid is None:
            return
        target = rest.strip() or None
        rows = self.proxy.list_files(sid, target)
        if not rows:
            print("No files found.")
            return
        print(f"{'NAME':<24}{'OWNER':<12}{'PERMISSION':<12}{'SIZE':<10}DISTRIBUTION")
        for r in rows:
            dist = " ".join(f"{s}={v}" for s, v in sorted(r["distribution"].items()))
            print(f"{r['name']:<24}{r['owner']:<12}{r['permission']:<12}{str(r['size']) + 'B':<10}{dist}")

    def _cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_config(self, rest):
        cfg = self.proxy.config_info()
        print("System configuration:")
        print(f"  Storage servers: {cfg['storage_servers']}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout: {cfg['operation_timeout']} seconds")

    def _cmd_status(self, rest):
        st = self.proxy.status()
        print(f"Active clients ({len(st['clients'])}/{st['max_clients']}):")
        if not st["clients"]:
            print("  (none)")
        for c in st["clients"]:
            print(f"  client_{c.get('client_id')}  user={c.get('username')}  "
                  f"session={str(c.get('session_id', ''))[:8]}  since={c.get('login_time')}")
        print("Storage servers:")
        for server, state in st["servers"].items():
            print(f"  {server}: {state}")
        print(f"Files: {st['file_count']}")
        print("File distribution:")
        for server, count in st["distribution"].items():
            print(f"  {server}: {count} replica(s)")

    def _cmd_integrity(self, rest):
        reports = self.proxy.integrity_check()
        if not reports:
            print("No files to check.")
            return
        for r in reports:
            replicas = " ".join(f"{s}={v}" for s, v in sorted(r["replicas"].items()))
            print(f"{r['file_id']}: {r['result']} | {replicas} | size_ok={r['size_ok']}")
        print(f"Integrity check completed: {len(reports)} file(s).")

    def _cmd_init(self, rest):
        self.proxy.init_system()
        print("System initialized.")

    def _cmd_cleanup(self, rest):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def _cmd_exit(self, rest):
        if self.client.session_id:
            self._logout_current()
        self.running = False
        print("Goodbye.")


def main():
    proxy = Proxy()
    client = Client(proxy)
    shell = Shell(proxy, client, interactive=sys.stdin.isatty())
    try:
        shell.run()
    except KeyboardInterrupt:
        pass
    finally:
        shell.shutdown()
    return 0
