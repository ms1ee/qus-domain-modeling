"""命令行菜单系统。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional

from validators import ValidationError, ask

Action = Callable[[], None]


@dataclass
class MenuItem:
    label: str
    command_key: str
    action: Optional[Action] = None


class Menu:
    """菜单：包含标题与菜单项，序号 "0" 通常表示返回或退出。"""

    def __init__(self, title: str, items: List[MenuItem]) -> None:
        self.title = title
        self.items = items

    def render(self) -> None:
        print("\n" + "=" * 56)
        print(f"  {self.title}")
        print("-" * 56)
        for item in self.items:
            print(f"  [{item.command_key}] {item.label}")
        print("-" * 56)
        print("  提示：/m 返回主菜单，/q 退出，/1~/6 直接切换到对应功能")

    def find(self, raw: str) -> MenuItem:
        text = raw.strip()
        for item in self.items:
            if item.command_key == text:
                return item
        raise ValidationError("请输入菜单中列出的序号")

    def choose(self) -> MenuItem:
        self.render()
        return ask("请选择功能序号：", parser=self.find)

    def run_loop(self) -> None:
        """循环显示菜单并执行所选功能，直到选择 "0"（返回）。"""
        while True:
            item = self.choose()
            if item.command_key == "0" or item.action is None:
                return
            run_action(item.action)


def run_action(action: Action) -> None:
    """执行功能并捕获业务异常，输出中文错误提示。导航信号不会被捕获。"""
    try:
        action()
    except ValidationError as exc:
        print(f"【错误】{exc.message_zh}")
    except KeyboardInterrupt:
        raise
    except Exception as exc:  # 兜底，保证程序不中断
        print(f"【操作失败】{exc}")
