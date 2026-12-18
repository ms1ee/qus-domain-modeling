"""Command-line interface: reads commands line by line from stdin."""
import re
import shlex
import sys

from .client import Client
from .errors import FSError
from .proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: full, writable, readonly, private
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

_WRITE_RE = re.compile(r'\s*(\S+)\s+(["\'])(.*)\2\s*', re.DOTALL)


def _split(rest):
    try:
        return shlex.split(rest)
    except ValueError:
        raise FSError("Invalid arguments: unbalanced quotes.")


def _usage(text):
    raise FSError(f"Usage: {text}")


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")

    def execute(self, line):
        parts = line.split(None, 1)
        cmd = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        client = self.client
        proxy = self.proxy

        if cmd == "login":
            args = _split(rest)
            if len(args) != 2:
                _usage("login <username> <password>")
            print(client.login(args[0], args[1]))
        elif cmd == "logout":
            self._require_login()
            print(client.logout())
        elif cmd == "create":
            self._require_login()
            args = _split(rest)
            if len(args) != 2:
                _usage("create <filename> <permission>")
            print(client.create_file(args[0], args[1]))
        elif cmd == "read":
            self._require_login()
            args = _split(rest)
            if len(args) != 1:
                _usage("read <filename>")
            print(client.read_file(args[0]))
        elif cmd == "write":
            self._require_login()
            match = _WRITE_RE.fullmatch(rest)
            if match:
                name, content = match.group(1), match.group(3)
            else:
                pieces = rest.split(None, 1)
                if len(pieces) != 2:
                    _usage('write <filename> "<content>"')
                name, content = pieces
            print(client.write_file(name, content))
        elif cmd == "delete":
            self._require_login()
            args = _split(rest)
            if len(args) != 1:
                _usage("delete <filename>")
            print(client.delete_file(args[0]))
        elif cmd == "search":
            self._require_login()
            keyword = rest.strip()
            if not keyword:
                _usage("search <keyword>")
            results = client.search(keyword)
            if not results:
                print("No matching files found.")
            for line_text in results:
                print(line_text)
        elif cmd == "ls":
            self._require_login()
            args = _split(rest)
            if len(args) > 1:
                _usage("ls [username]")
            lines = client.list_files(args[0] if args else None)
            if not lines:
                print("No files found.")
            for line_text in lines:
                print(line_text)
        elif cmd == "clear-cache":
            print(client.clear_cache())
        elif cmd == "integrity":
            for line_text in proxy.integrity_check():
                print(line_text)
        elif cmd == "status":
            for line_text in proxy.status():
                print(line_text)
        elif cmd == "config":
            for line_text in proxy.config_lines():
                print(line_text)
        elif cmd == "init":
            print(proxy.init_system())
        elif cmd == "cleanup":
            print(proxy.cleanup_system())
        elif cmd == "help":
            print(HELP_TEXT)
        else:
            raise FSError(f"Unknown command: {cmd}. Type 'help' for available commands.")

    def shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass


def main(stream=None):
    stream = stream or sys.stdin
    interactive = bool(getattr(stream, "isatty", lambda: False)())
    shell = Shell()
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
            if line.lower() in ("exit", "quit"):
                print("Exiting system.")
                break
            try:
                shell.execute(line)
            except FSError as exc:
                print(exc.message)
            except Exception as exc:  # keep the session alive on unexpected errors
                print(f"Error: {exc}")
            sys.stdout.flush()
    finally:
        shell.shutdown()
    return 0
