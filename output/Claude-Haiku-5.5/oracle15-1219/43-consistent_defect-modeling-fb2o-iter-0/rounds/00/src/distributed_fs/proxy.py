"""Proxy server: the single entry point between clients and the storage layer."""
import os

from distributed_fs import config_manager, logger
from distributed_fs.errors import FileSystemError
from distributed_fs.file_service import FileService
from distributed_fs.session_manager import SessionManager
from distributed_fs.storage import StorageCluster


class Proxy:
    def __init__(self):
        config_manager.ensure_layout()
        self.system_config = config_manager.load_system_config()
        timeout = self.system_config["operation_timeout"]
        self.sessions = SessionManager(self.system_config["max_clients"], timeout)
        self.cluster = StorageCluster(self.system_config["storage_servers"])
        self.files = FileService(self.cluster, timeout, self.system_config["max_file_size"])

    # ----- internal helpers ----------------------------------------------

    def _session(self, session_id):
        return self.sessions.get_session(session_id)

    def _actor(self, session_id):
        if session_id is None:
            return "system"
        return self._session(session_id)["username"]

    # ----- session management --------------------------------------------

    def login(self, username, password, client_id):
        users = config_manager.load_users()
        if username not in users:
            logger.log(username, "LOGIN_FAILURE", "-", "USER_NOT_FOUND", client=client_id)
            raise FileSystemError("User does not exist.")
        if users[username] != password:
            logger.log(username, "LOGIN_FAILURE", "-", "WRONG_PASSWORD", client=client_id)
            raise FileSystemError("Incorrect password.")
        try:
            session_id = self.sessions.create_session(username, client_id)
        except FileSystemError:
            logger.log(username, "LOGIN_FAILURE", "-", "MAX_CLIENTS", client=client_id)
            raise
        logger.log(username, "LOGIN_SUCCESS", "-", "SUCCESS", client=client_id)
        return session_id

    def logout(self, session_id):
        session = self.sessions.end_session(session_id)
        if session is None:
            return "No active session."
        logger.log(session["username"], "LOGOUT", "-", "SUCCESS", client=session["client_id"])
        return "Logout successful."

    # ----- file operations -----------------------------------------------

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        return self.files.create(session["username"], session["client_id"], file_name, permission)

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        return self.files.read(session["username"], session["client_id"], file_name)

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        return self.files.write(session["username"], session["client_id"], file_name, content)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        return self.files.delete(session["username"], session["client_id"], file_name)

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        return self.files.search(session["username"], keyword)

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        return self.files.list_files(session["username"], owner)

    # ----- system management ---------------------------------------------

    def integrity_check(self, session_id=None):
        actor = self._actor(session_id)
        return self.files.integrity(actor)

    def system_status(self, session_id=None):
        if session_id is not None:
            self._session(session_id)
        lines = [f"Active Sessions: {self.sessions.active_count()} / {self.sessions.max_clients}",
                 "Storage Servers:"]
        for server_id, state in self.cluster.health_report():
            lines.append(f"  {server_id}: {state}")
        files = self.cluster.all_files()
        lines.append(f"File Distribution: {len(files)} file(s)")
        for server in self.cluster.servers:
            if server.is_healthy():
                count = sum(1 for owner, fid in files
                            if os.path.isfile(server.file_path(owner, fid)))
                lines.append(f"  {server.server_id}: {count} replica(s)")
            else:
                lines.append(f"  {server.server_id}: unavailable")
        return "\n".join(lines)

    def show_config(self):
        servers = self.system_config["storage_servers"]
        return "\n".join([
            "System Configuration:",
            f"  Storage servers: {len(servers)} ({', '.join(servers)})",
            f"  Maximum clients: {self.system_config['max_clients']}",
            f"  Cache capacity limit: {self.system_config['cache_size']} files",
            f"  Operation timeout threshold: {self.system_config['operation_timeout']} seconds",
        ])

    def init_system(self):
        config_manager.ensure_layout()
        return "System initialized."

    def cleanup_system(self):
        config_manager.cleanup_user_data()
        return "System cleaned up."
