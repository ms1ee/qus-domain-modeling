"""Command-line entry point: run as `python src/distributed_fs/main.py`."""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.common import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402
from distributed_fs.client import Client  # noqa: E402


USAGE = {
    "login": "Usage: login <username> <password>",
    "create": "Usage: create <filename> <permission>",
    "read": "Usage: read <filename>",
    "write": 'Usage: write <filename> "<content>"',
    "delete": "Usage: delete <filename>",
    "search": "Usage: search <keyword>",
    "ls": "Usage: ls [username]",
}


def cmd_help(proxy, client, args):
    print("Commands:")
    print("  login <username> <password>")
    print("  logout")
    print("  create <filename> <permission>   (full, writable, readonly, private)")
    print('  read <filename>')
    print('  write <filename> "<content>"')
    print("  delete <filename>")
    print("  search <keyword>")
    print("  ls [username]")
    print("  clear-cache")
    print("  integrity")
    print("  status")
    print("  config")
    print("  init")
    print("  cleanup")
    print("  exit")


def cmd_login(proxy, client, args):
    if len(args) != 2:
        print(USAGE["login"])
        return
    client.login(args[0], args[1])
    print("Login successful.")


def cmd_logout(proxy, client, args):
    client.logout()
    print("Logged out successfully.")


def cmd_create(proxy, client, args):
    if len(args) != 2:
        print(USAGE["create"])
        return
    client.create_file(args[0], args[1])
    print("File created successfully.")


def cmd_read(proxy, client, args):
    if len(args) != 1:
        print(USAGE["read"])
        return
    content = client.read_file(args[0])
    print(f"--- Content of {args[0]} ---")
    print(content)


def cmd_write(proxy, client, args):
    if len(args) < 2:
        print(USAGE["write"])
        return
    content = " ".join(args[1:])
    client.write_file(args[0], content)
    print("File written successfully.")


def cmd_delete(proxy, client, args):
    if len(args) != 1:
        print(USAGE["delete"])
        return
    client.delete_file(args[0])
    print("File deleted successfully.")


def cmd_search(proxy, client, args):
    if len(args) != 1:
        print(USAGE["search"])
        return
    result = client.search(args[0])
    print("Local cache matches:")
    if result["cache"]:
        for name in result["cache"]:
            print(f"  {name}")
    else:
        print("  (none)")
    print("Storage server matches:")
    if result["storage"]:
        for item in result["storage"]:
            print(f"  {item['server']}: {item['file_id']} (file={item['file_name']}, owner={item['owner']})")
    else:
        print("  (none)")


def cmd_ls(proxy, client, args):
    if len(args) > 1:
        print(USAGE["ls"])
        return
    owner = args[0] if args else None
    files = client.list_files(owner)
    target = owner or client.username
    print(f"Files of {target}:")
    if not files:
        print("  (no files)")
        return
    for item in files:
        replicas = ", ".join(f"{s}={state}" for s, state in sorted(item["replicas"].items()))
        print(f"  {item['file_name']} | permission={item['permission']} | "
              f"size={item['size']} bytes | {replicas}")


def cmd_clear_cache(proxy, client, args):
    client.clear_cache()
    print("Cache cleared.")


def cmd_integrity(proxy, client, args):
    reports = client.integrity_check()
    if not reports:
        print("No files to check.")
        return
    for report in reports:
        replicas = ", ".join(f"{s}={state}" for s, state in sorted(report["replicas"].items()))
        print(f"{report['file_id']}: {report['consistency']} ({replicas}) checked at {report['checked_at']}")


def cmd_status(proxy, client, args):
    status = client.status()
    active = status["active_sessions"]
    print(f"Active Sessions: {len(active)} / {status['max_clients']}")
    for item in active:
        print(f"  {item['username']} ({item['client_id']}) since {item['login_time']}")
    print("Storage servers:")
    for server, state in sorted(status["servers"].items()):
        print(f"  {server}: {state}")
    print("File distribution:")
    for server, count in sorted(status["distribution"].items()):
        print(f"  {server}: {count} replica(s)")
    print(f"Total files: {status['total_files']}")


def cmd_config(proxy, client, args):
    cfg = client.proxy.system_config
    print("System configuration:")
    print(f"  Storage server count: {cfg['storage_server_count']}")
    print(f"  Maximum clients: {cfg['max_clients']}")
    print(f"  Cache capacity limit: {cfg['cache_size']}")
    print(f"  Operation timeout threshold: {cfg['operation_timeout']} seconds")


def cmd_init(proxy, client, args):
    proxy.initialize()
    print("System initialized.")


def cmd_cleanup(proxy, client, args):
    proxy.cleanup_system()
    print("System cleaned up.")


COMMANDS = {
    "help": cmd_help,
    "login": cmd_login,
    "logout": cmd_logout,
    "create": cmd_create,
    "read": cmd_read,
    "write": cmd_write,
    "delete": cmd_delete,
    "search": cmd_search,
    "ls": cmd_ls,
    "clear-cache": cmd_clear_cache,
    "integrity": cmd_integrity,
    "status": cmd_status,
    "config": cmd_config,
    "init": cmd_init,
    "cleanup": cmd_cleanup,
}


def split_command(line):
    try:
        return shlex.split(line)
    except ValueError:
        raise FSError("Invalid command syntax: unbalanced quotes.")


def run():
    proxy = Proxy()
    client = Client(proxy)
    print("Distributed file system ready. Type 'help' for commands, 'exit' to quit.")
    sys.stdout.flush()
    try:
        while True:
            line = sys.stdin.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            try:
                tokens = split_command(line)
                if not tokens:
                    continue
                cmd = tokens[0].lower()
                args = tokens[1:]
                if cmd == "exit":
                    print("Exiting system.")
                    break
                if cmd == "logout" and not client.session_id:
                    print("Please login first.")
                    continue
                handler = COMMANDS.get(cmd)
                if handler is None:
                    print(f"Unknown command: {cmd}")
                    continue
                handler(proxy, client, args)
            except FSError as exc:
                print(str(exc))
            except (OSError, ValueError) as exc:
                print(f"Error: {exc}")
            sys.stdout.flush()
    finally:
        client.disconnect()
        sys.stdout.flush()


if __name__ == "__main__":
    run()
