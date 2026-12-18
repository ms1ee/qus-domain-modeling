"""Main lobby menu."""
from app.analysis import AnalysisMenu
from app.battle import continue_battle, start_new_battle, view_history
from app.config_menu import ConfigMenu
from game.player import PlayerManager
from app.ui import read_text

MAIN_MENU_OPTIONS = [
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
]


class MainMenu:
    def __init__(self, db_manager, config_manager, console):
        self.db = db_manager
        self.config = config_manager
        self.console = console
        self.player_manager = PlayerManager(db_manager)
        self.options = list(MAIN_MENU_OPTIONS)
        self.selected_option = 0

    def display(self):
        lines = ["", "========== 棋类对战与数据统计系统 =========="]
        for i, option in enumerate(self.options, 1):
            lines.append(f"  {i}. {option}")
        lines.append("  c. System Configuration（系统配置）")
        lines.append("=" * 44)
        self.console.print("\n".join(lines))

    def _on_exit(self):
        unfinished = [g["id"] for g in self.db.get_unfinished_games()]
        self.config.record_exit(unfinished)
        self.config.save()
        self.console.print("已保存状态，再见！")

    def run(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            self.console.print(f"提示：检测到 {len(unfinished)} 个未完成的对局，可选择 2 继续。")
        while True:
            self.display()
            raw = read_text(self.console, "请输入选项编号: ").lower()
            if raw == "c":
                ConfigMenu(self.db, self.player_manager, self.config, self.console).run()
                continue
            if raw not in [str(i) for i in range(1, len(self.options) + 1)]:
                self.console.print("输入无效，请输入 1-5 之间的数字（或 c 进入系统配置）。")
                continue
            self.selected_option = int(raw) - 1
            if raw == "1":
                start_new_battle(self.db, self.player_manager, self.config, self.console)
            elif raw == "2":
                continue_battle(self.db, self.player_manager, self.config, self.console)
            elif raw == "3":
                view_history(self.db, self.console)
            elif raw == "4":
                AnalysisMenu(self.db, self.console).run()
            elif raw == "5":
                self._on_exit()
                break
