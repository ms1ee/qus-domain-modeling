"""Command menu system with navigation support."""
from dataclasses import dataclass, field
from typing import Callable, List

from state import Session
from utils import NavigateTo, print_error, read_input


@dataclass
class MenuItem:
    label: str
    action: Callable[[Session], None]


@dataclass
class CommandMenu:
    title: str
    items: List[MenuItem] = field(default_factory=list)
    zero_label: str = "返回上级菜单"

    def render(self) -> None:
        line = "=" * 56
        print(line)
        print(f" {self.title}")
        print(line)
        for idx, item in enumerate(self.items, 1):
            print(f"  {idx}. {item.label}")
        print(f"  0. {self.zero_label}")
        print("  全局命令：m=主菜单  h=操作历史  r=结果管理  q=退出  g1~g5=直接切换功能")

    def run(self, session: Session) -> None:
        session.current_function = self.title
        while True:
            self.render()
            raw = read_input("请输入功能编号：")
            if not raw.isdigit():
                print_error("请输入菜单中的数字编号。")
                continue
            choice = int(raw)
            if choice == 0:
                return
            if choice > len(self.items):
                print_error(f"请输入 0 到 {len(self.items)} 之间的编号。")
                continue
            try:
                self.items[choice - 1].action(session)
            except NavigateTo:
                raise
            except Exception as exc:  # report errors, keep the menu alive
                print_error(f"操作失败：{exc}")
