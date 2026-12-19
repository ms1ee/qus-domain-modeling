"""程序入口：主菜单与功能模块调度，支持在功能之间直接切换。"""
from __future__ import annotations

from typing import Callable

from . import menus
from .io_utils import (
    NavigationSignal,
    QuitProgram,
    ReturnToMain,
    SwitchModule,
    ask_choice,
    print_error,
    print_info,
)
from .state import AppState

MODULES: dict[str, tuple[str, Callable[[AppState], None]]] = {
    "1": ("数据导入与元数据解析", menus.run_import_menu),
    "2": ("数据格式操作", menus.run_format_menu),
    "3": ("数据内容清洗", menus.run_cleaning_menu),
    "4": ("统计分析", menus.run_stats_menu),
    "5": ("数据拆分与导出", menus.run_export_menu),
    "6": ("历史记录", menus.run_history_menu),
}


def _show_main_menu() -> str:
    options = [(key, label) for key, (label, _) in MODULES.items()]
    options.append(("0", "退出程序"))
    return ask_choice("主菜单", options)


def main() -> None:
    """程序主循环。"""
    state = AppState()
    print_info("欢迎使用命令行数据预处理与分析工具。")
    print_info("在任意输入位置可输入 :m 返回主菜单，:q 退出，:f数字 直接切换功能。")
    pending: str | None = None
    while True:
        try:
            if pending is None:
                key = _show_main_menu()
                if key == "0":
                    raise QuitProgram()
            else:
                key = pending
                pending = None
            if key not in MODULES:
                print_error("无效的功能编号。")
                continue
            label, handler = MODULES[key]
            print_info(f"进入功能：{label}")
            handler(state)
        except ReturnToMain:
            pending = None
        except SwitchModule as exc:
            target = str(exc.target)
            if target in MODULES:
                pending = target
            else:
                print_error(f"功能编号 {exc.target} 不存在。")
                pending = None
        except QuitProgram:
            print_info("感谢使用，再见！")
            return
        except NavigationSignal:
            pending = None
        except Exception as exc:  # noqa: BLE001 - 顶层兜底，保证程序不异常退出
            print_error(f"操作失败：{exc}")


if __name__ == "__main__":
    main()
