"""Command-line interface reading commands line by line from stdin."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: writable | readonly | private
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


def main():
    proxy = Proxy()
    client = Client(proxy)
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                print("dfs> ", end="", flush=True)
            line = sys.stdin.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if not execute(line, proxy, client):
                break
    except KeyboardInterrupt:
        pass
    finally:
        try:
            client.shutdown()
        except Exception:
            pass
    return 0


def execute(line, proxy, client):
    """Execute one command line. Returns False when the session should end."""
    try:
        tokens = shlex.split(line)
    except ValueError:
        print("Invalid command syntax.")
        return True
    if not tokens:
        return True
    command, args = tokens[0].lower(), tokens[1:]
    try:
        return _run(command, args, proxy, client)
    except FSError as exc:
        print(exc.message)
    except Exception as exc:  # keep the shell alive on unexpected errors
        print(f"Error: {exc}")
    return True


def _run(command, args, proxy, client):
    if command == "login":
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return True
        client.login(args[0], args[1])
        print("Login successful.")

    elif command == "logout":
        client.logout()
        print("Logout successful.")

    elif command == "create":
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return True
        client.create_file(args[0], args[1])
        print("File created successfully.")

    elif command == "read":
        if len(args) != 1:
            print("Usage: read <filename>")
            return True
        content = client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    elif command == "write":
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return True
        client.write_file(args[0], " ".join(args[1:]))
        print("File written successfully.")

    elif command == "delete":
        if len(args) != 1:
            print("Usage: delete <filename>")
            return True
        client.delete_file(args[0])
        print("File deleted successfully.")

    elif command == "search":
        if len(args) != 1:
            print("Usage: search <keyword>")
            return True
        result = client.search(args[0])
        if not result["cache"] and not result["storage"]:
            print("No matching files found.")
        for name in result["cache"]:
            print(f"[cache] {name}")
        for item in result["storage"]:
            print(f"[storage] {item['file_id']} owner={item['owner']} "
                  f"locations={','.join(item['locations'])}")

    elif command == "ls":
        if len(args) > 1:
            print("Usage: ls [username]")
            return True
        target = args[0] if args else None
        rows = client.list_files(target)
        owner_label = target or client.username
        print(f"Files of {owner_label}:")
        if not rows:
            print("  (no files)")
        for row in rows:
            print(f"  {row['name']}  permission={row['permission']}  size={row['size']}  "
                  f"replicas={','.join(row['replicas']) or '-'}")

    elif command == "clear-cache":
        client.clear_cache()
        print("Cache cleared.")

    elif command == "integrity":
        reports = proxy.integrity(client.session_id) if client.session_id \
            else _integrity_without_session(proxy)
        if not reports:
            print("No files to check.")
        for report in reports:
            print(f"{report['file_id']}: {report['status']} "
                  f"(replicas: {','.join(report['replicas']) or '-'})"
                  f" - {report.get('detail', '')}")

    elif command == "status":
        info = proxy.status()
        print(f"Active Sessions: {info['active_sessions']} / {info['max_clients']}")
        print("Storage Servers:")
        for name, state in info["servers"].items():
            print(f"  {name}: {state}")
        print("File Distribution:")
        if not info["distribution"]:
            print("  (no files)")
        for file_id, locations in info["distribution"].items():
            print(f"  {file_id}: {', '.join(locations) or '-'}")

    elif command == "config":
        cfg = proxy.config()
        print("System Configuration:")
        print(f"  Storage server count: {cfg['storage_server_count']}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']}")
        print(f"  Operation timeout (seconds): {cfg['operation_timeout']}")

    elif command == "init":
        print(proxy.init())

    elif command == "cleanup":
        print(proxy.cleanup())
        client.clear_cache()

    elif command == "help":
        print(HELP_TEXT)

    elif command in ("exit", "quit"):
        return False

    else:
        print(f"Unknown command: {command}. Type 'help' for a list of commands.")
    return True


def _integrity_without_session(proxy):
    """Integrity checks do not depend on a user session; run them with a
    temporary session-less path by reusing the proxy's storage directly."""
    from distributed_fs.storage import StorageCluster  # local import, same package
    from distributed_fs.filelock import try_acquire, release
    from distributed_fs.paths import write_lock_file
    import os

    storage = StorageCluster(proxy.system_config["storage_servers"])
    reports = []
    for file_id, info in sorted(storage.list_files().items()):
        lock_path = write_lock_file(file_id)
        if not try_acquire(lock_path, os.getpid()):
            reports.append({"file_id": file_id, "status": "BUSY",
                            "replicas": info["replicas"], "detail": "file is being written"})
            continue
        try:
            reports.append(storage.integrity_check(info["owner"], file_id))
        finally:
            release(lock_path)
    return reports
