"""Command-line interface: reads commands from stdin line by line."""
import re
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

WRITE_PATTERN = re.compile(r'^write\s+(\S+)\s+"(.*)"\s*$', re.DOTALL)

HELP_TEXT = """Commands:
  login <username> <password>         Log in
  logout                              Log out and clean up cache
  create <filename> <permission>      Create file (writable, readonly, private, shared)
  read <filename>                     Read a file
  write <filename> "<content>"        Write a file
  delete <filename>                   Delete a file
  search <keyword>                    Search local cache and storage servers
  ls [username]                       List files and distribution status
  clear-cache                         Clear the local cache
  integrity                           Check replica integrity of all files
  status                              Show active sessions, servers and distribution
  config                              Show system configuration
  init                                Create system directory structure
  cleanup                             Delete user data (configuration is kept)
  help                                Show this help
  exit                                Exit the program"""


def _usage(text):
    return FSError("Usage: {}".format(text))


def _print_listing(rows, owner):
    if not rows:
        print("No files found for {}.".format(owner))
        return
    print("Files of {}:".format(owner))
    for row in rows:
        dist = " ".join("{}={}".format(srv, state) for srv, state in row["distribution"].items())
        cached = " [cached]" if row.get("cached") else ""
        print("  {} | permission={} | size={} bytes | {}{}".format(
            row["name"], row["permission"], row["size"], dist, cached))


def _print_search(results, cached):
    if not results and not cached:
        print("No matching files found.")
        return
    for row in results:
        locations = ", ".join(row["locations"]) or "none"
        print("  {}/{} | permission={} | locations={}".format(
            row["owner"], row["name"], row["permission"], locations))
    for name in cached:
        print("  [cache] {}".format(name))


def _print_integrity(rows):
    if not rows:
        print("No files to check.")
        return
    for row in rows:
        replicas = ", ".join("{}={}".format(srv, state)
                             for srv, state in row.get("replicas", {}).items())
        print("{}: {} ({})".format(row["file_id"], row["status"], replicas))


def _print_status(status):
    print("Active Sessions: {} / {}".format(status["active_sessions"], status["max_clients"]))
    print("Storage servers:")
    for srv, state in status["servers"].items():
        print("  {}: {}".format(srv, state))
    print("File distribution:")
    for srv, count in status["distribution"].items():
        print("  {}: {} file(s)".format(srv, count))
    print("Total files: {}".format(status["total_files"]))


def _print_config(proxy):
    cfg = proxy.system_config
    print("Storage servers: {}".format(len(cfg["storage_servers"])))
    print("Maximum clients: {}".format(cfg["max_clients"]))
    print("Cache capacity: {} files".format(cfg["cache_size"]))
    print("Operation timeout: {} seconds".format(cfg["operation_timeout"]))


def execute(line, proxy, client):
    """Execute one command line. Returns False when the program should exit."""
    text = line.strip()
    if not text:
        return True

    if text.split()[0].lower() == "write":
        match = WRITE_PATTERN.match(text)
        if not match:
            raise _usage('write <filename> "<content>"')
        client.write_file(match.group(1), match.group(2))
        print("File written successfully.")
        return True

    try:
        parts = shlex.split(text)
    except ValueError:
        raise FSError("Invalid command syntax.")
    cmd = parts[0].lower()
    args = parts[1:]

    if cmd == "login":
        if len(args) != 2:
            raise _usage("login <username> <password>")
        client.login(args[0], args[1])
        print("Login successful.")
    elif cmd == "logout":
        client.logout()
        print("Logout successful.")
    elif cmd == "create":
        if len(args) not in (1, 2):
            raise _usage("create <filename> <permission>")
        permission = args[1] if len(args) == 2 else "full"
        client.create_file(args[0], permission)
        print("File created successfully.")
    elif cmd == "read":
        if len(args) != 1:
            raise _usage("read <filename>")
        content = client.read_file(args[0])
        print("--- Content of {} ---".format(args[0]))
        print(content)
    elif cmd == "delete":
        if len(args) != 1:
            raise _usage("delete <filename>")
        client.delete_file(args[0])
        print("File deleted successfully.")
    elif cmd == "search":
        if len(args) != 1:
            raise _usage("search <keyword>")
        results, cached = client.search_files(args[0])
        _print_search(results, cached)
    elif cmd == "ls":
        if len(args) > 1:
            raise _usage("ls [username]")
        owner = args[0] if args else client.username
        rows = client.list_files(owner if args else None)
        _print_listing(rows, owner)
    elif cmd == "clear-cache":
        client.clear_cache()
        print("Cache cleared.")
    elif cmd == "integrity":
        _print_integrity(client.check_integrity())
    elif cmd == "status":
        _print_status(proxy.status())
    elif cmd == "config":
        _print_config(proxy)
    elif cmd == "init":
        proxy.init()
        print("System initialized.")
    elif cmd == "cleanup":
        proxy.cleanup()
        client.clear_cache()
        print("System cleaned up.")
    elif cmd == "help":
        print(HELP_TEXT)
    elif cmd == "exit":
        return False
    else:
        raise FSError("Unknown command: {}. Type 'help' for usage.".format(cmd))
    return True


def main():
    proxy = Proxy()
    client = Client(proxy)
    keep_running = True
    try:
        while keep_running:
            line = sys.stdin.readline()
            if not line:
                break
            try:
                keep_running = execute(line, proxy, client)
            except FSError as exc:
                print(exc.message)
            except Exception as exc:  # keep the REPL alive on unexpected errors
                print("Error: {}".format(exc))
            sys.stdout.flush()
    except KeyboardInterrupt:
        pass
    finally:
        if client.session_id:
            try:
                client.logout()
            except Exception:
                pass
        sys.stdout.flush()
    return 0
