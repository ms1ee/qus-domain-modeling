"""Operation queue: one JSON request file per operation in temp/queue/.

Files are kept in temp/ after the operation completes and record the client
ID, request timestamp, operation type, target and the response.
"""
import json
import os
import re
import time
import uuid

from distributed_fs import paths, settings

_UNSAFE = re.compile(r"[^A-Za-z0-9_]")


class OperationRequest:
    def __init__(self, path, record):
        self.path = path
        self.record = record

    def finish(self, status_code, message, data=None):
        """Write the response into the queue file."""
        self.record["status"] = "DONE" if status_code == 0 else "FAILED"
        self.record["completedAt"] = settings.now_iso()
        self.record["response"] = {
            "statusCode": status_code,
            "message": message,
            "data": data,
        }
        settings.write_json_atomic(self.path, self.record)


class OperationQueue:
    @staticmethod
    def submit(client_id, operation_type, target_file, parameters=None):
        os.makedirs(paths.QUEUE_DIR, exist_ok=True)
        request_id = uuid.uuid4().hex
        safe_client = _UNSAFE.sub("_", str(client_id))
        safe_operation = _UNSAFE.sub("_", str(operation_type))
        file_name = f"{time.time_ns()}_{safe_client}_{request_id[:8]}_{safe_operation}.json"
        record = {
            "requestId": request_id,
            "clientId": client_id,
            "timestamp": settings.now_iso(),
            "operationType": operation_type,
            "targetFile": target_file,
            "parameters": json.dumps(parameters or {}, sort_keys=True),
            "status": "PENDING",
            "response": None,
        }
        path = os.path.join(paths.QUEUE_DIR, file_name)
        settings.write_json_atomic(path, record)
        return OperationRequest(path, record)
