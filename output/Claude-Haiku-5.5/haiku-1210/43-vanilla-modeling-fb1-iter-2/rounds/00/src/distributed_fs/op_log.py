"""Operation log written to logs/operations.log."""
import os
import time

from distributed_fs import paths


class OperationLog:
    def __init__(self, log_path=None):
        self.log_path = log_path or paths.OPERATIONS_LOG

    def record(self, user_id, operation, target, result, detail=""):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        fields = [
            timestamp,
            "user={}".format(user_id or "-"),
            "op={}".format(operation),
            "target={}".format(target or "-"),
            "result={}".format(result),
        ]
        if detail:
            fields.append(detail)
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        with open(self.log_path, "a", encoding="utf-8") as handle:
            handle.write(" | ".join(fields) + "\n")

    def permission_check(self, user_id, operation, target, level, allowed):
        self.record(
            user_id,
            "PERMISSION_CHECK",
            target,
            "ALLOWED" if allowed else "DENIED",
            "requested_op={} permission_level={}".format(operation, level),
        )
