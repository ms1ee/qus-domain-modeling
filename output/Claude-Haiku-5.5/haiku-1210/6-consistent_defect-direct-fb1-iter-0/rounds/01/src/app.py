"""主菜单与模块调度逻辑。"""

from src.menus import (
    clean_menu,
    export_menu,
    format_menu,
    history_menu,
    import_menu,
    stats_menu,
)
from src.state import AppState
from src.utils import NavigateTo, ask_choice

HANDLERS = {
    "import": import_menu,
    "format": format_menu,
    "clean": clean_menu,
    "stats": stats_menu,
    "export": export_menu,
    "history": history_menu,
}

MAIN_MENU = [
    ("import", "数据导入"),
    ("format", "数据格式操作"),
    ("clean", "数据内容清洗"),
    ("stats", "统计分析"),
    ("export", "数据拆分与导出"),
    ("history", "操作历史记录"),
    ("exit", "退出程序"),
]


def run():
    """启动交互式命令行程序。"""
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    print("提示：在任意输入处输入 #1~#6 可直接切换功能模块，输入 #m 返回主菜单。")
    target = None
    while True:
        try:
            if target is None:
                target = ask_choice("===== 主菜单 =====", MAIN_MENU)
            if target == "exit":
                break
            HANDLERS[target](state)
            target = None
        except NavigateTo as nav:
            target = None if nav.target == "main" else nav.target
        except (EOFError, KeyboardInterrupt):
            print("\n检测到退出指令，程序结束。")
            break
    print("感谢使用。")
