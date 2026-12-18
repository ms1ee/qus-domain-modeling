"""File metadata index stored in config/files.json."""

from distributed_fs.config import FILES_FILE, lock_path
from distributed_fs.jsonstore import read_json, update_json


class FileIndex:
    """Maps file identifiers ({owner}_{name}) to metadata records."""

    def __init__(self):
        self.path = FILES_FILE
        self.lock_file = lock_path("files-index")

    def all(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        return self.all().get(file_id)

    def put(self, file_id, meta):
        def mutator(data):
            data[file_id] = meta

        update_json(self.path, self.lock_file, {}, mutator)

    def delete(self, file_id):
        def mutator(data):
            data.pop(file_id, None)

        update_json(self.path, self.lock_file, {}, mutator)

    def resolve(self, username, name):
        """Resolve a name to a file id.

        Order: an exact file id, the user's own file of that name, then any
        other user's file of that name.
        """
        files = self.all()
        if name in files:
            return name
        own = f"{username}_{name}"
        if own in files and files[own].get("name") == name:
            return own
        for file_id in sorted(files):
            if files[file_id].get("name") == name:
                return file_id
        return None
