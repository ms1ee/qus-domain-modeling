"""Command-line interface: reads commands from stdin and drives the client and proxy."""

import os
import re
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError, SessionError
from distributed_fs.proxy import Proxy

WRITE_PATTERN = re.compile(r'^(\S+)\s+"(.*)"$', re.DOTALL)
ESCAPE_PATTERN = re.compile(r'\\([n"\\t])')
ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}

HELP_TEXT = """Commands:
  login <username> <password>          log in to the system
  logout                               log out of the current session
  create <filename> <permission>       permission: full | writable | readonly | private
  read <filename>                      display file content
  write <filename> "<content>"         write text content (use \\n for a new line)
  delete <filename>                    delete a file
  search <keyword>                     search local cache and storage servers
  ls [username]                        list files of a user and their distribution
  clear-cache                          clear the local cache
  integrity                            check replica consistency (recovers missing replicas)
  status                               show active clients, storage servers and file distribution
  config                               show system configuration
  init                                 create the directory structure
  cleanup                              delete user data (configuration is kept)
  help                                 show this help
  exit                                 exit the system"""


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self.commands = {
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

    # ------------------------------------------------------------------
    # dispatch
    # ------------------------------------------------------------------
    def dispatch(self, line):
        line = line.strip()
        if not line or line.startswith("#"):
            return
        parts = line.split(None, 1)
        command = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for available commands.")
            return
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the interactive session alive
            print(f"Error: {exc}")

    def shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self.client.unbind()
        self.client.shutdown()

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _require_login(self):
        if not self.client.session_id:
            raise SessionError("Please login first. Usage: login <username> <password>")
        return self.client.session_id

    @staticmethod
    def _single_arg(args, usage):
        parts = args.split()
        if len(parts) != 1:
            print(f"Usage: {usage}")
            return None
        return parts[0]

    # ------------------------------------------------------------------
    # commands
    # ------------------------------------------------------------------
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        parts = args.split()
        if len(parts) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = parts
        session_id = self.proxy.login(
            username,
            password,
            client_id=self.client.client_id,
            cache_dir=self.client.cache_dir,
            pid=os.getpid(),
        )
        self.client.bind_session(session_id, username)
        print(f"Login successful. Welcome, {username}!")

    def cmd_logout(self, args):
        session_id = self._require_login()
        self.proxy.logout(session_id)
        self.client.unbind()
        self.client.clear_cache()
        print("Logged out successfully.")

    def cmd_create(self, args):
        parts = args.split()
        if len(parts) != 2:
            print("Usage: create <filename> <permission>  (permission: full, writable, readonly, private)")
            return
        session_id = self._require_login()
        name, permission = parts
        print(self.proxy.create_file(session_id, name, permission))

    def cmd_read(self, args):
        name = self._single_arg(args, "read <filename>")
        if name is None:
            return
        session_id = self._require_login()
        self.proxy.check_access(session_id, name, "read")
        print(self.client.read_file(name))

    def cmd_write(self, args):
        match = WRITE_PATTERN.match(args.strip())
        if not match:
            print('Usage: write <filename> "<content>"')
            return
        name = match.group(1)
        content = ESCAPE_PATTERN.sub(lambda m: ESCAPES[m.group(1)], match.group(2))
        session_id = self._require_login()
        message = self.proxy.write_file(session_id, name, content)
        self.client.update_cache(name, content)
        print(message)

    def cmd_delete(self, args):
        name = self._single_arg(args, "delete <filename>")
        if name is None:
            return
        session_id = self._require_login()
        message = self.proxy.delete_file(session_id, name)
        self.client.invalidate(name)
        print(message)

    def cmd_search(self, args):
        keyword = args.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        session_id = self._require_login()
        results = self.proxy.search_files(session_id, keyword)
        if not results:
            print("No matching files found.")
            return
        print(f"{'NAME':<24} {'OWNER':<10} {'PERMISSION':<11} LOCATION")
        for item in results:
            note = "" if item.get("accessible", True) else "  (no access)"
            print(f"{item['name']:<24} {item['owner']:<10} {item['permission']:<11} {item['location']}{note}")

    def cmd_ls(self, args):
        parts = args.split()
        owner = parts[0] if parts else None
        session_id = self._require_login()
        rows = self.proxy.list_files(session_id, owner)
        if not rows:
            print("No files found.")
            return
        print(f"{'NAME':<24} {'OWNER':<10} {'PERMISSION':<11} {'SIZE':>8}  DISTRIBUTION")
        for row in rows:
            distribution = ", ".join(row["servers"])
            print(
                f"{row['name']:<24} {row['owner']:<10} {row['permission']:<11} "
                f"{row['size']:>8}  {distribution} ({row['replication']} replicas)"
            )

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        rows = self.proxy.integrity_check()
        if not rows:
            print("No files to check.")
            return
        for row in rows:
            replicas = ", ".join(f"{sid}={state}" for sid, state in row["replicas"].items())
            line = f"{row['identifier']}: {row['consistency']} [{replicas}]"
            if row["recovered"]:
                line += f" recovered on {', '.join(row['recovered'])}"
            print(line)
        consistent = sum(1 for row in rows if row["consistency"] == "consistent")
        print(f"Integrity check finished: {consistent}/{len(rows)} files consistent.")

    def cmd_status(self, args):
        info = self.proxy.status()
        clients = info["clients"]
        print(f"Active clients: {len(clients)}/{info['max_clients']}")
        if not clients:
            print("  (none)")
        for client in clients:
            print(
                f"  {client['client_id']:<14} user={client['username']:<10} "
                f"status={client['login_status']:<7} since={client['login_time']}"
            )
        print("Storage servers:")
        for sid, state in info["servers"].items():
            print(f"  {sid}: {state}")
        print("File distribution:")
        if not info["files"]:
            print("  (no files)")
        for row in info["files"]:
            print(f"  {row['identifier']}: {', '.join(row['servers'])} ({row['replication']} replicas)")

    def cmd_config(self, args):
        cfg = self.proxy.config()
        print("System configuration:")
        print(f"  Storage server count: {cfg['storage_server_count']}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout: {cfg['operation_timeout']} seconds")

    def cmd_init(self, args):
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        print(self.proxy.cleanup())

    def cmd_exit(self, args):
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
            if line == "":
                break
            shell.dispatch(line.rstrip("\r\n"))
    except KeyboardInterrupt:
        print()
    finally:
        shell.shutdown()
    return 0
