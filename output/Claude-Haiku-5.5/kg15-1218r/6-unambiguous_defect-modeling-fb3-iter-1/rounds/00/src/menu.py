"""Menu structures used by the interactive command-line interface."""
from dataclasses import dataclass, field
from typing import List


@dataclass
class MenuItem:
    label: str
    commandKey: str


@dataclass
class Menu:
    title: str
    items: List[MenuItem] = field(default_factory=list)

    def render(self, zero_label: str = "返回") -> str:
        width = 50
        lines = ["", "=" * width, f" {self.title}", "=" * width]
        for idx, item in enumerate(self.items, 1):
            lines.append(f" {idx}. {item.label}")
        lines.append(f" 0. {zero_label}")
        lines.append("=" * width)
        return "\n".join(lines)


MAIN_MENU = Menu(
    title="数据预处理与分析工具 - 主菜单",
    items=[
        MenuItem("数据导入", "import"),
        MenuItem("数据格式操作", "format"),
        MenuItem("数据内容清洗", "clean"),
        MenuItem("统计分析", "stats"),
        MenuItem("数据拆分与导出", "export"),
        MenuItem("操作历史", "history"),
    ],
)
