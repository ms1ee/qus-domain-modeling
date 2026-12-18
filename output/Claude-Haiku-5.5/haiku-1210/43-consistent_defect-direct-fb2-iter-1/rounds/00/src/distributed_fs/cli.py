"""Command-line shell reading commands from stdin."""

import sys

from distributed_fs.client import Client
from distributed_fs.locking import LockBusyError
from distributed_fs.proxy import BUSY_MESSAGE, Proxy, ProxyError

HELP_TEXT = """Commands:
  login <username> <password>     Log in
  logout                          Log out
  create <filename> <permission>  Create file (writable | readonly | private | shared)
  read <filename>                 Read file
  write <filename> "<content>"    Write file
  delete <filename>               Delete file
  search <keyword>                Search files (local cache and storage servers)
  ls [username]                   List files and their distribution
  clear-cache                     Clear local cache
  integrity                       Check data integrity of all files
  status                          Show system status
  config                          Show system configuration
  init                            Initialize system directories
  cleanup                         Delete all user data (config is kept)
  exit                            Exit the system"""


def _unquote(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    return text


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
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

    # ------------------------------------------------------------- loop

    def run(self, lines):
        print("Distributed file system ready. Type 'help' for a list of commands.")
        for raw in lines:
            line = raw.strip()
            if not line:
                continue
            if self.execute(line) is False:
                break
        self.shutdown()

    def execute(self, line):
        parts = line.split(None, 1)
        command = parts[0].lower()
        args = parts[1].strip() if len(parts) > 1 else ""
        handler = self.handlers.get(command)
        if handler is None:
            print("Unknown command: %s. Type 'help' for a list of commands." % command)
            return True
        try:
            return handler(args)
        except ProxyError as exc:
            print(str(exc))
        except LockBusyError:
            print(BUSY_MESSAGE)
        except OSError as exc:
            print("System error: %s" % exc)
        return True

    def shutdown(self):
        if self.client.session_id:
            self._logout()
        self.client.cleanup()

    def _logout(self):
        self.proxy.logout(self.client.session_id)
        self.client.set_session(None, None)
        self.client.cleanup()

    def _require_login(self):
        if not self.client.session_id:
            raise ProxyError("Not logged in. Please use the login command first.")

    # ---------------------------------------------------------- commands

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        parts = args.split(None, 1)
        if len(parts) < 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print("Already logged in as %s. Please logout first." % self.client.username)
            return
        username, password = parts[0], parts[1].strip()
        session_id = self.proxy.login(username, password)
        self.client.set_session(session_id, username)
        print("Login successful.")

    def cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self._logout()
        print("Logged out.")

    def cmd_exit(self, args):
        print("Goodbye.")
        return False

    def cmd_create(self, args):
        parts = args.split()
        if len(parts) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        self.client.create_file(parts[0], parts[1])
        print("File created successfully.")

    def cmd_read(self, args):
        name = args.strip()
        if not name or len(name.split()) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        content = self.client.read_file(name)
        print("--- Content of %s ---" % name)
        print(content)

    def cmd_write(self, args):
        parts = args.split(None, 1)
        if not parts or len(parts) < 2:
            print('Usage: write <filename> "<content>"')
            return
        name, raw = parts[0], parts[1]
        content = _unquote(raw)
        self._require_login()
        self.client.write_file(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        name = args.strip()
        if not name or len(name.split()) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.client.delete_file(name)
        print("File deleted successfully.")

    def cmd_search(self, args):
        keyword = args.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        self._require_login()
        local = self.client.search_cache(keyword)
        print("Local cache matches: %s" % (", ".join(local) if local else "none"))
        results = self.proxy.search_files(self.client.session_id, keyword)
        if not results:
            print("Storage matches: none")
            return
        print("Storage matches:")
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            print("  %s (owner=%s) on: %s" % (item["file"], item["owner"], locations))

    def cmd_ls(self, args):
        owner = args.strip() or None
        self._require_login()
        items = self.proxy.list_files(self.client.session_id, owner)
        print("Files of %s:" % (owner or self.client.username))
        if not items:
            print("  (no files)")
            return
        for item in items:
            distribution = ", ".join(item["locations"]) or "none"
            print("  %s  owner=%s  permission=%s  size=%d  distribution=%s" % (
                item["file"], item["owner"], item["permission"], item["size"], distribution))

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        self._require_login()
        results = self.proxy.integrity_check(self.client.session_id)
        if not results:
            print("No files to check.")
            return
        for item in results:
            if item.get("busy"):
                print("%s: BUSY (file is being written by another process)" % item["file"])
                continue
            status = "CONSISTENT" if item["consistent"] else "INCONSISTENT"
            print("%s: %s" % (item["file"], status))
            for server, state in item["replicas"].items():
                print("  %s: %s" % (server, state))
            if item["repaired"]:
                print("  repaired: %s" % ", ".join(item["repaired"]))

    def cmd_status(self, args):
        status = self.proxy.system_status()
        print("Active Sessions: %d / %d" % (status["active_sessions"], status["max_clients"]))
        print("Storage Servers:")
        for server, state in status["servers"].items():
            print("  %s: %s" % (server, state))
        print("File Distribution:")
        if not status["distribution"]:
            print("  (no files)")
        for identifier, locations in status["distribution"].items():
            print("  %s: %s" % (identifier, ", ".join(locations) or "none"))

    def cmd_config(self, args):
        cfg = self.proxy.get_config()
        print("Storage servers: %d" % cfg["storage_servers"])
        print("Maximum clients: %d" % cfg["max_clients"])
        print("Cache capacity: %d files per client" % cfg["cache_size"])
        print("Operation timeout: %s seconds" % cfg["operation_timeout"])

    def cmd_init(self, args):
        self.proxy.initialize()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.cache_queue.clear()
        print("System cleanup completed.")


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0
