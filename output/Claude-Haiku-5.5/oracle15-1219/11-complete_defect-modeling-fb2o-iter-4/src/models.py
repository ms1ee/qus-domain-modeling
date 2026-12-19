"""Domain model data classes."""

import datetime
import json
from dataclasses import dataclass, field, asdict
from typing import List


@dataclass
class Platform:
    name: str
    version: str


@dataclass
class User:
    employee_id: str = ""
    name: str = ""


@dataclass
class CommandLineExecution:
    command: str
    arguments: str
    timestamp: datetime.datetime = field(default_factory=datetime.datetime.now)


@dataclass
class ProcessingFunction:
    name: str
    category: str
    description: str


@dataclass
class ModuleScore:
    module_name: str
    pass_rate: float
    score: float
    total_tests: int = 0
    passed_tests: int = 0


@dataclass
class ScoreReport:
    total_score: float
    generated_at: datetime.datetime
    output_format: str
    user: User
    platform: Platform
    modules: List[ModuleScore] = field(default_factory=list)

    def to_dict(self):
        return {
            "platform": {"name": self.platform.name, "version": self.platform.version},
            "user": {"employeeId": self.user.employee_id, "name": self.user.name},
            "generatedAt": self.generated_at.isoformat(timespec="seconds"),
            "format": self.output_format,
            "totalScore": round(self.total_score, 2),
            "modules": [
                {
                    "moduleName": m.module_name,
                    "passRate": round(m.pass_rate, 4),
                    "passed": m.passed_tests,
                    "total": m.total_tests,
                    "score": round(m.score, 2),
                }
                for m in self.modules
            ],
        }

    def to_text(self):
        data = self.to_dict()
        lines = [
            "=" * 60,
            f"Platform : {data['platform']['name']} v{data['platform']['version']}",
            f"User     : {data['user']['name']} ({data['user']['employeeId']})",
            f"Generated: {data['generatedAt']}",
            "-" * 60,
            f"{'Module':<22}{'Passed/Total':>14}{'PassRate':>10}{'Score':>10}",
            "-" * 60,
        ]
        for m in data["modules"]:
            lines.append(
                f"{m['moduleName']:<22}{str(m['passed']) + '/' + str(m['total']):>14}"
                f"{m['passRate'] * 100:>9.1f}%{m['score']:>10.2f}"
            )
        lines.append("-" * 60)
        lines.append(f"Total score: {data['totalScore']:.2f} / 100")
        lines.append("=" * 60)
        return "\n".join(lines)

    def to_json(self):
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)
