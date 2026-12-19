"""Command-line entry point. Run as: python src/distributed_fs/main.py

Commands are read line by line from stdin until 'exit' or end of input.
"""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402


class UsageError(Exception):
    pass


def _expect(args, count, usage):
    if len(args) != count:
        raise UsageError(usage)


def _print_ls(rows):
    if not rows:
        print("No files.")
        return
    for row in rows:
        locations = ", ".join(row["locations"]) or "none"
        print(f"{row['name']:<20} permission={row['permission']:<9} "
              f"size={row['size']:>7} bytes  replicas=[{locations}]  {row['status']}")


def _print_integrity(rows):
    if not rows:
        print("No files to check.")
        return
    for row in rows:
        states = ", ".join(f"{s}={st}" for s, st in row["states"].items())
        print(f"{row['identifier']}: {row['status']} ({states})")


def _print_status(info):
    print("Active clients:")
    if not info["active_clients"]:
        print("  (none)")
    for client in info["active_clients"]:
        print(f"  client={client['client_id']} user={client['username']} "
              f"session={client['session_id']}")
    print("Storage servers:")
    for name, state in info["servers"].items():
        print(f"  {name}: {state}")
    print("File distribution:")
    for name, files in info["distribution"].items():
        print(f"  {name}: {', '.join(files) if files else '(none)'}")
    print(f"Total files: {info['file_count']}")


def _print_config(cfg):
    print(f"Storage servers: {cfg['storage_server_count']}")
    print(f"Max clients: {cfg['max_clients']}")
    print(f"Cache capacity: {cfg['cache_capacity']} files")
    print(f"Operation timeout: {cfg['operation_timeout']} seconds")


def handle(proxy, client, cmd, args):
    """Execute one command. Returns False when the program should exit."""
    if cmd == "login":
        _expect(args, 2, "login <username> <password>")
        print(client.login(args[0], args[1]))
    elif cmd == "logout":
        print(client.logout())
    elif cmd == "create":
        _expect(args, 2, "create <filename> <permission>")
        print(client.create_file(args[0], args[1]))
    elif cmd == "read":
        _expect(args, 1, "read <filename>")
        print(client.read_file(args[0]))
    elif cmd == "write":
        if len(args) < 2:
            raise UsageError('write <filename> "<content>"')
        print(client.write_file(args[0], " ".join(args[1:])))
    elif cmd == "delete":
        _expect(args, 1, "delete <filename>")
        print(client.delete_file(args[0]))
    elif cmd == "search":
        _expect(args, 1, "search <keyword>")
        cache_hits, storage_hits = client.search(args[0])
        if not cache_hits and not storage_hits:
            print("No matching files.")
        for name in cache_hits:
            print(f"{name} [cache]")
        for rec in storage_hits:
            print(f"{rec['name']} (owner={rec['owner']}, identifier={rec['identifier']}) "
                  f"[storage: {', '.join(rec['locations'])}]")
    elif cmd == "ls":
        _expect(args, 0, "ls")
        _print_ls(client.ls())
    elif cmd == "clear-cache":
        print(client.clear_cache())
    elif cmd == "integrity":
        _print_integrity(proxy.integrity())
    elif cmd == "status":
        _print_status(proxy.status())
    elif cmd == "config":
        _print_config(proxy.get_config())
    elif cmd == "init":
        print(proxy.init_system())
    elif cmd == "cleanup":
        print(proxy.cleanup())
        client.clear_cache()
    elif cmd in ("exit", "quit"):
        return False
    else:
        print(f"Unknown command: {cmd}")
    return True


def main():
    proxy = Proxy()
    client = Client(proxy)
    try:
        for raw in sys.stdin:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            try:
                parts = shlex.split(line)
            except ValueError as exc:
                print(f"Invalid command: {exc}")
                continue
            cmd = parts[0].lower()
            args = parts[1:]
            try:
                if not handle(proxy, client, cmd, args):
                    break
            except UsageError as exc:
                print(f"Usage: {exc}")
            except FSError as exc:
                print(exc.message)
            except Exception as exc:  # keep the shell running on unexpected errors
                print(f"Error: {exc}")
            sys.stdout.flush()
    finally:
        if client.is_logged_in():
            try:
                client.logout()
            except Exception:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
