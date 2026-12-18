"""Operation queue implemented with request/response files in temp/.

Each request is recorded as a temporary JSON file named
queue_req_<client_id>_<stamp>_<request_id>.json containing the client ID,
request timestamp, operation type and other information. The response is
recorded as queue_resp_... in the same directory. The files stay in temp/
after the operation completes.
"""
import os
import time
import uuid

from distributed_fs.jsonio import write_json


class OperationQueue:
    """Records every request and its response as JSON files in temp/."""

    def __init__(self, temp_dir):
        self.temp_dir = temp_dir

    def _path(self, kind, client_id, stamp, request_id):
        return os.path.join(
            self.temp_dir,
            f"queue_{kind}_{client_id}_{stamp}_{request_id[:8]}.json",
        )

    def submit(self, client_id, operation_type, target_file, parameters):
        stamp = time.time_ns()
        request_id = uuid.uuid4().hex
        timestamp = time.strftime("%Y-%m-%dT%H:%M:%S")
        request = {
            "request_id": request_id,
            "client_id": client_id,
            "timestamp": timestamp,
            "request_timestamp": timestamp,
            "stamp": stamp,
            "operation_type": operation_type,
            "operation": operation_type,
            "target_file": target_file,
            "parameters": parameters,
            "status": "PENDING",
        }
        write_json(self._path("req", client_id, stamp, request_id), request)
        return request

    def complete(self, request, status_code, message, data=None):
        response = {
            "request_id": request["request_id"],
            "client_id": request["client_id"],
            "operation_type": request["operation_type"],
            "status_code": status_code,
            "message": message,
            "data": data,
        }
        write_json(
            self._path(
                "resp",
                request["client_id"],
                request["stamp"],
                request["request_id"],
            ),
            response,
        )
        return response
