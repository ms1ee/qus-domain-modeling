"""Operation queue records stored as JSON files in temp/.

Each request is written as its own uniquely named file containing the client ID,
request timestamp, operation type and target. The file is updated with the outcome
when the operation completes and is kept in temp/ afterwards.
"""
import os
import time
import uuid

from distributed_fs import fsutil, paths
from distributed_fs.protocol import OperationRequest


class OperationQueue:
    """Creates and updates operation queue files in the temp/ directory."""

    PREFIX = "queue_"

    def enqueue(self, client_id, operation_type, target_file, parameters=None):
        """Record a new pending request. Returns (OperationRequest, record_path)."""
        request = OperationRequest(
            request_id=uuid.uuid4().hex,
            client_id=str(client_id),
            request_timestamp=time.time(),
            operation_type=operation_type,
            target_file=target_file or "-",
            parameters=dict(parameters or {}),
        )
        stamp = time.time_ns()
        file_name = (
            f"{self.PREFIX}{stamp:020d}_{client_id}_{operation_type}_{request.request_id[:8]}.json"
        )
        path = os.path.join(paths.TEMP_DIR, file_name)
        record = {"request": request.to_dict(), "status": "pending", "response": None}
        fsutil.write_json_atomic(path, record)
        return request, path

    def complete(self, path, response):
        """Store the response of a request and mark it as completed or failed."""
        record = fsutil.read_json(path, None)
        if not isinstance(record, dict):
            return
        record["status"] = "completed" if response.status_code < 400 else "failed"
        record["response"] = response.to_dict()
        record["completed_at"] = time.time()
        fsutil.write_json_atomic(path, record)

    def pending_requests(self):
        """Return records of requests that have not been completed."""
        pending = []
        if not os.path.isdir(paths.TEMP_DIR):
            return pending
        for entry in sorted(os.listdir(paths.TEMP_DIR)):
            if not entry.startswith(self.PREFIX):
                continue
            record = fsutil.read_json(os.path.join(paths.TEMP_DIR, entry), None)
            if isinstance(record, dict) and record.get("status") == "pending":
                pending.append(record)
        return pending
