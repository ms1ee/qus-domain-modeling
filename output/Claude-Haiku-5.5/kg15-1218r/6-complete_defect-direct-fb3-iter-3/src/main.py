"""程序入口：命令行数据预处理与分析工具。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils import ask, print_title, NavigateMain, NavigateTo  # noqa: E402
from session import Session  # noqa: E402
from cli import (  # noqa: E402
    run_data_import,
    run_data_format,
    run_data_cleaning,
    run_statistics,
    run_split_export,
    run_history,
)

MODULES = [
    ("数据导入", run_data_import),
    ("数据格式操作", run_data_format),
    ("数据内容清洗", run_data_cleaning),
    ("统计分析", run_statistics),
    ("数据拆分与导出", run_split_export),
    ("操作历史", run_history),
]


def show_main_menu(session):
    print_title("数据预处理与分析工具 - 主菜单")
    for i, (name, _) in enumerate(MODULES, start=1):
        print(f"  {i}. {name}")
    print("  0. 退出程序")
    active = session.active_sheet or "未导入"
    print(f"  当前工作表：{active}")
    print("  提示：在任意功能中输入 m 返回主菜单，输入 @编号 直接切换功能模块")


def run_module(session, index):
    """运行功能模块，支持通过 @编号 在模块之间直接跳转。"""
    while index is not None:
        try:
            MODULES[index][1](session)
            return
        except NavigateMain:
            return
        except NavigateTo as nav:
            index = nav.target - 1
        except Exception as exc:
            print(f"操作失败：{exc}")
            return


def main():
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具。")
    try:
        while True:
            show_main_menu(session)
            try:
                text = ask("请选择功能编号: ")
            except NavigateTo as nav:
                run_module(session, nav.target - 1)
                continue
            except NavigateMain:
                continue
            if text == "0":
                print("感谢使用，再见！")
                break
            if text.isdigit() and 1 <= int(text) <= len(MODULES):
                run_module(session, int(text) - 1)
                continue
            print(f"输入无效，请输入 0 到 {len(MODULES)} 之间的编号。")
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
