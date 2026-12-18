"""Command-line interface: reads commands line by line from stdin."""

import shlex
import sys

from distributed_fs.proxy import Proxy
from distributed_fs.client import Client
from distributed_fs.errors import FSError

HELP_TEXT = """Commands:
  login <username> <password>        log in as a user
  logout                             log out of the current session
  create <filename> <permission>     permission: full, writable, readonly, private
  read <filename>                    read a file (local cache first)
  write <filename> "<content>"       write text content to a file
  delete <filename>                  delete a file
  search <keyword>                   search local cache and storage servers
  ls [username]                      list files and their distribution
  clear-cache                        clear the local cache
  integrity                          check integrity and replica consistency
  status                             show clients, storage servers and file distribution
  config                             show system configuration
  init                               initialize the system directories
  cleanup                            delete user data (configuration is kept)
  logout                             log out
  help                               show this help
  exit                               exit the system"""


class CommandLineInterface:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self.commands = {
            "help": self._cmd_help,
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
            "exit": self._cmd_exit,
            "quit": self._cmd_exit,
        }

    # ----- main loop ---------------------------------------------------
    def run(self):
        print("Distributed file system ready. Type 'help' for commands.")
        sys.stdout.flush()
        try:
            while self.running:
                line = sys.stdin.readline()
                if line == "":
                    break
                line = line.strip()
                if line:
                    self.execute(line)
                sys.stdout.flush()
        finally:
            self._shutdown()
        return 0

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command syntax: {exc}")
            return
        if not tokens:
            return
        command = tokens[0].lower()
        args = tokens[1:]
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for available commands.")
            return
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"System error: {exc}")

    def _shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self.client.detach_session()
        self.client.shutdown()

    def _require_login(self):
        if not self.client.session_id:
            print("Please login first.")
            return None
        return self.client.session_id

    # ----- commands ----------------------------------------------------
    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        self.client.attach_session(session_id, username)
        print(f"Login successful. Welcome, {username}!")

    def _cmd_logout(self, args):
        session_id = self.client.session_id
        if not session_id:
            print("You are not logged in.")
            return
        try:
            self.proxy.logout(session_id)
        finally:
            self.client.clear_cache()
            self.client.detach_session()
        print("Logged out successfully.")

    def _cmd_create(self, args):
        session_id = self._require_login()
        if session_id is None:
            return
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.proxy.create_file(session_id, args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, args):
        session_id = self._require_login()
        if session_id is None:
            return
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        name = args[0]
        content = self.client.read_file(name)
        print(f"--- {name} [source: {self.client.last_source}] ---")
        print(content)
        print("--- end of file ---")

    def _cmd_write(self, args):
        session_id = self._require_login()
        if session_id is None:
            return
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        name = args[0]
        content = " ".join(args[1:])
        self.proxy.write_file(session_id, name, content)
        self.client.write_through(name, content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        session_id = self._require_login()
        if session_id is None:
            return
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.proxy.delete_file(session_id, args[0])
        self.client.invalidate(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        session_id = self._require_login()
        if session_id is None:
            return
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        keyword = args[0]
        results = self.proxy.search_files(session_id, keyword)
        cached = self.client.search_cache(keyword)
        if not results and not cached:
            print("No files found.")
            return
        if results:
            print("Storage server matches:")
            for item in results:
                accessible = "yes" if item["accessible"] else "no"
                print(f"  {item['file_name']:<20} owner={item['owner']} "
                      f"permission={item['permission']} accessible={accessible} "
                      f"locations={','.join(item['locations'])}")
        if cached:
            print("Local cache matches:")
            for name in cached:
                print(f"  {name}")

    def _cmd_ls(self, args):
        session_id = self._require_login()
        if session_id is None:
            return
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        owner = args[0] if args else None
        rows = self.proxy.list_files(session_id, owner)
        if not rows:
            print("No files found.")
            return
        print(f"{'File':<20} {'Owner':<10} {'Size':>8} {'Permission':<10} "
              f"{'Replicas':<20} Status")
        for row in rows:
            replicas = ",".join(row["replicas"]) or "-"
            print(f"{row['file_name']:<20} {row['owner']:<10} {row['size']:>8} "
                  f"{row['permission']:<10} {replicas:<20} {row['status']}")

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        session_id = self._require_login()
        if session_id is None:
            return
        results = self.proxy.integrity_check(session_id)
        if not results:
            print("No files to check.")
            return
        for item in results:
            replicas = ", ".join(f"{s}={st}" for s, st in sorted(item["replicas"].items()))
            print(f"{item['file_name']} (owner {item['owner']}): {item['status']}; replicas: {replicas}")
        consistent = sum(1 for item in results if item["status"] in ("consistent", "recovered"))
        print(f"Integrity check finished: {consistent}/{len(results)} file(s) consistent.")

    def _cmd_status(self, args):
        st = self.proxy.status()
        print(f"Active clients ({len(st['active_clients'])}/{st['max_clients']}):")
        if not st["active_clients"]:
            print("  none")
        for client in st["active_clients"]:
            print(f"  {client['client_id']}  user={client['username']}  pid={client['pid']}  "
                  f"status={client['login_status']}  since={client['login_time']}")
        print("Storage servers:")
        for name, info in st["storage_servers"].items():
            print(f"  {name}: {info['health']} ({info['path']})")
        print("File distribution:")
        for name, count in st["file_distribution"].items():
            print(f"  {name}: {count} replica(s)")
        print(f"Total files: {st['total_files']}")
        print(f"Local cache: {len(self.client.cache_queue)}/{self.client.cache_size} files, "
              f"hit rate {self.client.hit_rate():.0%}")

    def _cmd_config(self, args):
        cfg = self.proxy.system_config
        servers = cfg["storage_servers"]
        print(f"Storage server count: {len(servers)} ({', '.join(servers)})")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout: {cfg['operation_timeout']} seconds")
        print(f"Maximum file size: {cfg['max_file_size']} bytes")

    def _cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up. User data removed; configuration preserved.")

    def _cmd_exit(self, args):
        self.running = False
        print("Goodbye.")
