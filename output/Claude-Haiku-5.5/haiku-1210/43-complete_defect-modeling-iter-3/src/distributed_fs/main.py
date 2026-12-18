"""Command-line entry point for the simplified distributed file system.

Run with:  python src/distributed_fs/main.py
"""

import os
import shlex
import sys

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <full|writable|readonly|private>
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


def _require_login(client):
    if client.session_id is None:
        raise FSError("Please login first.")


def cmd_login(args, proxy, client):
    if len(args) != 2:
        print("Usage: login <username> <password>")
        return None
    if client.session_id is not None:
        print("Already logged in as {}. Please logout first.".format(client.username))
        return None
    username, password = args
    session_id = proxy.login(username, password, client.client_id)
    client.attach_session(session_id, username)
    print("Login successful. Welcome, {}.".format(username))
    return None


def cmd_logout(args, proxy, client):
    _require_login(client)
    proxy.logout(client.session_id)
    client.detach_session()
    print("Logged out.")
    return None


def cmd_create(args, proxy, client):
    _require_login(client)
    if len(args) != 2:
        print("Usage: create <filename> <permission>")
        return None
    client.create_file(args[0], args[1])
    print("File created successfully.")
    return None


def cmd_read(args, proxy, client):
    _require_login(client)
    if len(args) != 1:
        print("Usage: read <filename>")
        return None
    content = client.read_file(args[0])
    print(content)
    return None


def cmd_write(args, proxy, client):
    _require_login(client)
    if len(args) < 2:
        print('Usage: write <filename> "<content>"')
        return None
    content = " ".join(args[1:])
    client.write_file(args[0], content)
    print("File written successfully.")
    return None


def cmd_delete(args, proxy, client):
    _require_login(client)
    if len(args) != 1:
        print("Usage: delete <filename>")
        return None
    client.delete_file(args[0])
    print("File deleted successfully.")
    return None


def cmd_search(args, proxy, client):
    _require_login(client)
    if len(args) != 1:
        print("Usage: search <keyword>")
        return None
    keyword = args[0]
    rows = client.search(keyword)
    print("Storage matches:")
    if not rows:
        print("  (none)")
    for row in rows:
        print("  {} owner={} permission={} readable={} locations={}".format(
            row["file_name"], row["owner"], row["permission"],
            "yes" if row["readable"] else "no",
            ", ".join(row["locations"]) or "none"))
    cached = client.search_cache(keyword)
    print("Cache matches:")
    if not cached:
        print("  (none)")
    for name in cached:
        print("  {}".format(name))
    return None


def cmd_ls(args, proxy, client):
    _require_login(client)
    if len(args) > 1:
        print("Usage: ls [username]")
        return None
    owner = args[0] if args else None
    rows = client.list_files(owner)
    if not rows:
        print("No files found.")
        return None
    print("{:<24}{:<12}{:<12}{:>8}  {:<11}{}".format(
        "NAME", "OWNER", "PERMISSION", "SIZE", "STATUS", "DISTRIBUTION"))
    for row in rows:
        distribution = ", ".join(
            "{}={}".format(server, "yes" if present else "no")
            for server, present in row["distribution"].items())
        print("{:<24}{:<12}{:<12}{:>7}B  {:<11}{}".format(
            row["file_name"], row["owner"], row["permission"],
            row["size"], row["status"], distribution))
    return None


def cmd_clear_cache(args, proxy, client):
    client.clear_cache()
    print("Cache cleared.")
    return None


def cmd_integrity(args, proxy, client):
    rows = proxy.integrity_check()
    if not rows:
        print("No files to check.")
        return None
    for row in rows:
        replicas = " ".join("{}={}".format(s, st) for s, st in row["replicas"].items())
        line = "{}: {} | {}".format(row["file_id"], row["status"], replicas)
        if row["repaired"]:
            line += " | repaired: {}".format(", ".join(row["repaired"]))
        print(line)
    return None


def cmd_status(args, proxy, client):
    report = proxy.status_report()
    print("Active clients:")
    if not report["active_clients"]:
        print("  (none)")
    for record in report["active_clients"]:
        print("  {} user={} pid={} login_time={}".format(
            record.get("client_id"), record.get("username"),
            record.get("pid"), record.get("login_time")))
    print("Storage servers:")
    for name, state in report["servers"].items():
        print("  {}: {}".format(name, state))
    print("File distribution:")
    if not report["files"]:
        print("  (no files)")
    for item in report["files"]:
        print("  {}: {}".format(item["file_id"], ", ".join(item["locations"]) or "none"))
    return None


def cmd_config(args, proxy, client):
    cfg = proxy.config_info()
    print("Storage server count: {}".format(cfg["storage_server_count"]))
    print("Maximum clients: {}".format(cfg["max_clients"]))
    print("Cache capacity limit (files): {}".format(cfg["cache_size"]))
    print("Operation timeout (seconds): {}".format(cfg["operation_timeout"]))
    return None


def cmd_init(args, proxy, client):
    proxy.init_system()
    print("System initialized.")
    return None


def cmd_cleanup(args, proxy, client):
    proxy.cleanup_system()
    client.cache_queue.clear()
    print("System data cleaned up.")
    return None


def cmd_help(args, proxy, client):
    print(HELP_TEXT)
    return None


def cmd_exit(args, proxy, client):
    return False


COMMANDS = {
    "login": cmd_login,
    "logout": cmd_logout,
    "create": cmd_create,
    "read": cmd_read,
    "write": cmd_write,
    "delete": cmd_delete,
    "search": cmd_search,
    "ls": cmd_ls,
    "clear-cache": cmd_clear_cache,
    "clear_cache": cmd_clear_cache,
    "integrity": cmd_integrity,
    "status": cmd_status,
    "config": cmd_config,
    "init": cmd_init,
    "cleanup": cmd_cleanup,
    "help": cmd_help,
    "exit": cmd_exit,
}


def run_command(line, proxy, client):
    """Execute one command line. Returns False when the program should exit."""
    try:
        tokens = shlex.split(line)
    except ValueError:
        print("Error: unbalanced quotes in command.")
        return True
    if not tokens:
        return True
    name = tokens[0].lower()
    args = tokens[1:]
    handler = COMMANDS.get(name)
    if handler is None:
        print("Unknown command: {}. Type 'help' for available commands.".format(name))
        return True
    try:
        result = handler(args, proxy, client)
    except FSError as err:
        print(err.message)
    except OSError as err:
        print("System error: {}".format(err))
    else:
        return result is not False
    return True


def shutdown(proxy, client):
    if client.session_id is not None:
        try:
            proxy.logout(client.session_id)
        except FSError:
            pass
        client.detach_session()
    client.close()


def main():
    proxy = Proxy()
    client = Client(proxy)
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                sys.stdout.write("> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            if not run_command(line, proxy, client):
                break
    except KeyboardInterrupt:
        print()
    finally:
        shutdown(proxy, client)
    return 0


if __name__ == "__main__":
    sys.exit(main())
