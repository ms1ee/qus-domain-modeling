"""File metadata and permission records stored in config/file_index.json."""
from distributed_fs.jsonstore import read_json, update_json
from distributed_fs.paths import FILE_INDEX_FILE

INDEX_LOCK = "file_index"


def make_identifier(owner, file_name):
    return f"{owner}_{file_name}"


def all_records():
    data = read_json(FILE_INDEX_FILE, {})
    return data if isinstance(data, dict) else {}


def get_record(identifier):
    return all_records().get(identifier)


def put_record(identifier, record):
    def mutate(data):
        data[identifier] = record
    update_json(FILE_INDEX_FILE, INDEX_LOCK, {}, mutate)


def update_record(identifier, changes):
    def mutate(data):
        if identifier in data:
            data[identifier].update(changes)
    update_json(FILE_INDEX_FILE, INDEX_LOCK, {}, mutate)


def remove_record(identifier):
    def mutate(data):
        data.pop(identifier, None)
    update_json(FILE_INDEX_FILE, INDEX_LOCK, {}, mutate)
