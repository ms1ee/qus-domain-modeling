"""Command-line entry point.

Run as a script from the task root:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs import settings  # noqa: E402
from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import AuthError, FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in as a user
  logout                             Log out the current user
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers
  ls [username]                      List files of a user (default: yourself)
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity of all files
  status                             Show clients, storage servers and distribution
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete user data (keeps config/)
  help                               Show this help
  exit                               Log out and exit
"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.session = None

    # ----- main loop ----------------------------------------------------
    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        while True:
            if interactive:
                prompt = self.session["username"] if self.session else "guest"
                sys.stdout.write(f"{prompt}> ")
                sys.stdout.flush()
            raw = stream.readline()
            if raw == "":
                break
            line = raw.strip()
            if not line:
                continue
            keep_running = True
            try:
                keep_running = self.execute(line)
            except FSError as exc:
                print(exc)
            except Exception as exc:  # keep the shell alive on unexpected errors
                print(f"Error: {exc}")
            sys.stdout.flush()
            if keep_running is False:
                break
        self.shutdown()

    def shutdown(self):
        if self.session is not None:
            try:
                self._end_session()
            except FSError:
                pass

    def execute(self, line):
        parts = line.split(None, 1)
        command = parts[0].lower()
        argument = parts[1].strip() if len(parts) > 1 else ""
        args = argument.split() if argument else []

        if command == "help":
            print(HELP_TEXT, end="")
        elif command == "login":
            self.cmd_login(args)
        elif command == "logout":
            self.cmd_logout()
        elif command == "create":
            self.cmd_create(args)
        elif command == "read":
            self.cmd_read(args)
        elif command == "write":
            self.cmd_write(argument)
        elif command == "delete":
            self.cmd_delete(args)
        elif command == "search":
            self.cmd_search(args)
        elif command == "ls":
            self.cmd_ls(args)
        elif command == "clear-cache":
            self.cmd_clear_cache()
        elif command == "integrity":
            self.cmd_integrity()
        elif command == "status":
            self.cmd_status()
        elif command == "config":
            self.cmd_config()
        elif command == "init":
            self.proxy.init_system()
            print("System initialized.")
        elif command == "cleanup":
            self.cmd_cleanup()
        elif command == "exit":
            self.shutdown()
            print("Goodbye.")
            return False
        else:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
        return True

    # ----- helpers ------------------------------------------------------
    def _require_login(self):
        if self.session is None:
            raise AuthError("Please login first.")

    def _end_session(self):
        session_id = self.session["session_id"]
        try:
            self.proxy.logout(session_id)
        finally:
            self.client.clear_cache()
            self.client.session_id = None
            self.client.username = None
            self.session = None

    # ----- commands -----------------------------------------------------
    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.session is not None:
            print(f"Already logged in as {self.session['username']}. Please logout first.")
            return
        username, password = args
        session = self.proxy.login(username, password)
        self.session = session
        self.client.clear_cache()
        self.client.session_id = session["session_id"]
        self.client.username = session["username"]
        print(f"Login successful. Welcome, {username}. Client ID: {session['client_id']}.")

    def cmd_logout(self):
        self._require_login()
        self._end_session()
        print("Logged out.")

    def cmd_create(self, args):
        self._require_login()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        print(self.client.read_file(args[0]))

    def cmd_write(self, argument):
        self._require_login()
        parts = argument.split(None, 1)
        if len(parts) < 2:
            print('Usage: write <filename> "<content>"')
            return
        name, raw = parts[0], parts[1].strip()
        if len(raw) < 2 or not (raw.startswith('"') and raw.endswith('"')):
            print('Usage: write <filename> "<content>"')
            return
        content = raw[1:-1].replace('\\"', '"').replace("\\n", "\n")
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
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        keyword = args[0]
        cached = self.client.search_cache(keyword)
        results = self.proxy.search(self.session["session_id"], keyword)
        if not cached and not results:
            print("No matching files found.")
            return
        for name in cached:
            print(f"[cache] {name}")
        for item in results:
            servers = ",".join(item["servers"]) or "-"
            access = "yes" if item["accessible"] else "no"
            print(
                f"[storage] {item['identifier']} owner={item['owner']} "
                f"permission={item['permission']} accessible={access} servers={servers}"
            )

    def cmd_ls(self, args):
        self._require_login()
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        owner = args[0] if args else None
        items = self.proxy.list_files(self.session["session_id"], owner)
        if not items:
            print("No files found.")
            return
        for item in items:
            replicas = " ".join(f"{s}={st}" for s, st in item["distribution"].items())
            print(
                f"{item['name']} owner={item['owner']} permission={item['permission']} "
                f"size={item['size']}B modified={item['modified']} replicas: {replicas}"
            )

    def cmd_clear_cache(self):
        self._require_login()
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.")
            return
        print(f"Integrity check for {len(report)} file(s):")
        for item in report:
            statuses = " ".join(f"{s}={st}" for s, st in item["statuses"].items())
            if item["consistent"]:
                verdict = "CONSISTENT"
            elif item["unrecoverable"]:
                verdict = "UNRECOVERABLE"
            else:
                verdict = "INCONSISTENT"
            line = f"  {item['identifier']}: {statuses} -> {verdict}"
            if item["recovered"]:
                line += f" (recovered: {', '.join(item['recovered'])})"
            print(line)

    def cmd_status(self):
        status = self.proxy.status()
        print("Active clients:")
        if not status["active_clients"]:
            print("  (none)")
        for client in status["active_clients"]:
            print(f"  client {client['client_id']}: {client['username']} (session {client['session_id']})")
        print(f"Client limit: {status['max_clients']}")
        print("Storage servers:")
        for name, state in status["servers"].items():
            print(f"  {name}: {state}")
        print("File distribution:")
        for name, count in status["distribution"].items():
            print(f"  {name}: {count} replica(s)")
        print(f"Total files: {status['file_count']}")

    def cmd_config(self):
        config = self.proxy.config()
        servers = config.get("storage_servers", [])
        print("System configuration:")
        print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"  Maximum clients: {config.get('max_clients')}")
        print(f"  Cache capacity limit: {config.get('cache_size')} files")
        print(f"  Operation timeout: {config.get('operation_timeout')} seconds")
        print(f"  Maximum file size: {config.get('max_file_size')} bytes")

    def cmd_cleanup(self):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")


def main():
    settings.ensure_dirs()
    try:
        shell = Shell()
        shell.run(sys.stdin)
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
