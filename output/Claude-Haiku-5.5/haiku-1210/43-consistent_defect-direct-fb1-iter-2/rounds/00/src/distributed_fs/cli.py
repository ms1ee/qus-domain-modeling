"""Command line interface: reads commands line by line from stdin."""
import re
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>      Log in
  logout                           Log out
  create <filename> <permission>   Create file (writable, readonly, private, shared)
  read <filename>                  Read file
  write <filename> "<content>"     Write file
  delete <filename>                Delete file
  search <keyword>                 Search cache and storage servers
  ls [username]                    List files and replica distribution
  clear-cache                      Clear local cache
  integrity                        Check data integrity of all files
  status                           Show system status
  config                           Show system configuration
  init                             Initialize system directories
  cleanup                          Delete user data (keeps config)
  help                             Show this help
  exit                             Exit the program"""


class Shell:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client = Client(proxy)

    # --------------------------------------------------------------- parsing
    @staticmethod
    def _parse_write(line):
        match = re.match(r"^\s*write\s+(\S+)(?:\s+(.*))?$", line, re.DOTALL)
        if not match:
            return ["write"]
        name = match.group(1)
        content = match.group(2) or ""
        if len(content) >= 2 and content[0] == content[-1] and content[0] in ("\"", "'"):
            content = content[1:-1]
        return ["write", name, content]

    def execute(self, line):
        """Run one command line. Returns False when the program should exit."""
        line = line.strip()
        if not line:
            return True
        if line.split(None, 1)[0].lower() == "write":
            parts = self._parse_write(line)
        else:
            try:
                parts = shlex.split(line)
            except ValueError:
                parts = line.split()
        command, args = parts[0].lower(), parts[1:]
        handler = getattr(self, "cmd_" + command.replace("-", "_"), None)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        result = None
        try:
            result = handler(args)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"System error: {exc}")
        return result is not False

    # --------------------------------------------------------------- helpers
    def _session(self):
        if not self.client.session_id:
            raise FSError("Please login first.")
        return self.client.session_id

    def _logout(self, announce):
        session_id = self.client.session_id
        if not session_id:
            return False
        try:
            self.proxy.logout(session_id)
        finally:
            self.client.destroy()
        if announce:
            print("Logged out.")
        return True

    def shutdown(self):
        if self.client.session_id:
            try:
                self._logout(announce=False)
            except FSError:
                pass

    # -------------------------------------------------------------- commands
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = args
        try:
            session_id = self.proxy.login(username, password)
        except FSError as exc:
            print(str(exc))
            return
        self.client.attach(session_id, username)
        print("Login successful.")

    def cmd_logout(self, args):
        self._session()
        self._logout(announce=True)

    def cmd_exit(self, args):
        self._logout(announce=False)
        print("Goodbye.")
        return False

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        session_id = self._session()
        name, permission = args
        self.proxy.create_file(session_id, name, permission)
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._session()
        name = args[0]
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        print(content)

    def cmd_write(self, args):
        if len(args) != 2:
            print('Usage: write <filename> "<content>"')
            return
        self._session()
        name, content = args
        self.client.write_file(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        session_id = self._session()
        name = args[0]
        self.proxy.delete_file(session_id, name)
        self.client.invalidate(name)
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        session_id = self._session()
        keyword = args[0]
        cached = self.client.search_cache(keyword)
        results = self.proxy.search(session_id, keyword)
        if not cached and not results:
            print("No files found.")
            return
        if cached:
            print("Local cache matches:")
            for name in cached:
                print(f"  {name}")
        if results:
            print("Storage matches:")
            for item in results:
                locations = ", ".join(item["locations"]) or "none"
                print(f"  {item['identifier']} | owner={item['owner']} | "
                      f"permission={item['permission']} | locations: {locations}")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        session_id = self._session()
        target = args[0] if args else None
        items = self.proxy.list_files(session_id, target)
        owner = target or self.client.username
        if not items:
            print("No files found.")
            return
        print(f"Files of {owner}:")
        cached = set(self.client.cached_files())
        for item in items:
            replicas = ", ".join(f"{s}={st}" for s, st in item["replicas"].items())
            marker = " [cached]" if owner == self.client.username and item["name"] in cached else ""
            print(f"  {item['name']} | owner={item['owner']} | permission={item['permission']} | "
                  f"size={item['size']} bytes | replicas: {replicas}{marker}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        session_id = self._session()
        report = self.proxy.integrity_check(session_id)
        if not report:
            print("No files to check.")
            return
        for item in report:
            replicas = ", ".join(f"{s}={st}" for s, st in item["replicas"].items())
            print(f"{item['identifier']}: {item['status']} | replicas: {replicas} | "
                  f"consistency: {item['consistency']}")
            if item["recovered"]:
                print(f"  recovered replicas on: {', '.join(item['recovered'])}")
        print(f"Checked {len(report)} file(s).")

    def cmd_status(self, args):
        info = self.proxy.system_status()
        print(f"Active Sessions: {info['active_sessions']} / {info['max_clients']}")
        print("Storage Servers:")
        for name, state in info["servers"].items():
            print(f"  {name}: {state}")
        print("File Distribution:")
        for name, count in info["distribution"].items():
            print(f"  {name}: {count} replica(s)")
        print(f"Total files: {info['files']}")

    def cmd_config(self, args):
        info = self.proxy.config_info()
        print(f"Storage servers: {info['storage_servers']}")
        print(f"Maximum clients: {info['max_clients']}")
        print(f"Cache capacity: {info['cache_size']} files")
        print(f"Operation timeout: {info['operation_timeout']} seconds")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")


def run():
    proxy = Proxy()
    shell = Shell(proxy)
    stream = sys.stdin
    try:
        interactive = stream.isatty()
    except (AttributeError, ValueError):
        interactive = False
    try:
        while True:
            if interactive:
                print("> ", end="", flush=True)
            line = stream.readline()
            if line == "":
                break
            if not shell.execute(line):
                break
    except KeyboardInterrupt:
        pass
    finally:
        shell.shutdown()
    return 0
