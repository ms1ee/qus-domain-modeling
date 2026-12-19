"""Main menu model and input validation helpers."""

MAIN_MENU_OPTIONS = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]


def read_choice(prompt, valid_choices):
    """Repeatedly ask for a numeric choice until it is in valid_choices. Returns int."""
    valid = set(valid_choices)
    while True:
        raw = input(prompt).strip()
        if raw.isdigit() and int(raw) in valid:
            return int(raw)
        print("输入无效，请输入有效的数字选项: " + ", ".join(str(v) for v in sorted(valid)))


class MainMenu:
    def __init__(self):
        self.options = list(MAIN_MENU_OPTIONS)
        self.selected_option = 0

    def show(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        for index, option in enumerate(self.options, start=1):
            print(f"  {index}. {option}")
        print("  c. 系统配置（玩家管理 / 显示样式 / 清空数据）")
        print("=============================================")

    def read_selection(self):
        """Returns 1-5 for menu options, or 0 for system configuration ('c')."""
        while True:
            raw = input(f"请选择功能 [1-{len(self.options)}, c]: ").strip().lower()
            if raw == "c":
                self.selected_option = 0
                return 0
            if raw.isdigit() and 1 <= int(raw) <= len(self.options):
                self.selected_option = int(raw)
                return self.selected_option
            print(f"输入无效，请输入 1-{len(self.options)} 之间的数字或 c")
