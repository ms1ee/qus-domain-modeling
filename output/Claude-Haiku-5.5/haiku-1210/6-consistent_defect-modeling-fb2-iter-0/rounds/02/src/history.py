"""操作历史记录与分析结果的保存、加载。"""
import json
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

from validators import ValidationError

DEFAULT_RESULT_DIR = "analysis_results"
_RESULT_ID_PATTERN = re.compile(r"[A-Za-z0-9]{1,64}")


@dataclass
class OperationRecord:
    timestamp: datetime
    operation_type: str
    parameters: str
    content: Optional[str] = None
    result_id: Optional[str] = None


@dataclass
class AnalysisResult:
    result_id: str
    saved_at: datetime
    content: str


class OperationHistory:
    """会话内的操作历史。"""

    def __init__(self):
        self._records: List[OperationRecord] = []

    def add(self, operation_type, parameters, content=None):
        record = OperationRecord(datetime.now(), operation_type, parameters, content)
        self._records.append(record)
        return record

    def records(self):
        return list(self._records)

    def __len__(self):
        return len(self._records)


def _result_path(result_dir, result_id):
    if not _RESULT_ID_PATTERN.fullmatch(result_id or ""):
        raise ValidationError("结果编号格式不正确（仅允许字母和数字）。")
    return os.path.join(result_dir, f"{result_id}.json")


def save_analysis_result(content, result_dir=DEFAULT_RESULT_DIR):
    """将分析结果以 JSON 保存到目录中，返回 AnalysisResult。"""
    os.makedirs(result_dir, exist_ok=True)
    result = AnalysisResult(uuid.uuid4().hex[:8], datetime.now(), content)
    payload = {
        "resultId": result.result_id,
        "savedAt": result.saved_at.isoformat(timespec="seconds"),
        "content": content,
    }
    path = _result_path(result_dir, result.result_id)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return result


def _read_result(path):
    with open(path, encoding="utf-8") as fh:
        payload = json.load(fh)
    return AnalysisResult(
        payload["resultId"],
        datetime.fromisoformat(payload["savedAt"]),
        payload["content"],
    )


def load_analysis_result(result_id, result_dir=DEFAULT_RESULT_DIR):
    path = _result_path(result_dir, result_id)
    if not os.path.isfile(path):
        raise ValidationError(f"未找到结果编号为 {result_id} 的已保存结果。")
    try:
        return _read_result(path)
    except (KeyError, ValueError, OSError) as exc:
        raise ValidationError("已保存的结果文件已损坏，无法读取。") from exc


def list_saved_results(result_dir=DEFAULT_RESULT_DIR):
    """列出目录中所有已保存的结果，按保存时间排序。"""
    if not os.path.isdir(result_dir):
        return []
    results = []
    for name in os.listdir(result_dir):
        if not name.endswith(".json"):
            continue
        try:
            results.append(_read_result(os.path.join(result_dir, name)))
        except (OSError, KeyError, ValueError):
            continue
    results.sort(key=lambda item: item.saved_at)
    return results
