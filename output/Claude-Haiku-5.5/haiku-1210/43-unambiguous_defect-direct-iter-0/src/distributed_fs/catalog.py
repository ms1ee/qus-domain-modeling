"""File metadata index (servers/index.json): owner, name, size, checksum, replicas."""

from distributed_fs.jsonio import read_json, write_json


class Catalog:
    def __init__(self, path):
        self.path = path

    def load(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def save(self, files):
        write_json(self.path, files)
