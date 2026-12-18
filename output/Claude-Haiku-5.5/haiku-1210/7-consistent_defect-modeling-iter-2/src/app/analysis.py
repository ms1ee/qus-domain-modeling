"""Data Analysis Center menu."""
from app.ui import read_choice, read_text
from data.analytics import AnalyticsCenter

ANALYSIS_MENU = (
    "\n========== 数据分析中心 ==========\n"
    "  1. 7 日对战频率排名 (Activity Ranking)\n"
    "  2. 胜率统计 (Win Rate Statistics)\n"
    "  3. 开局热力图 (Opening Heatmap)\n"
    "  4. 高频走法序列 (Sequence Pattern Mining)\n"
    "  5. 导出分析报告 CSV (Export)\n"
    "  0. 返回主菜单\n"
    "=================================="
)


class AnalysisMenu:
    def __init__(self, db_manager, console):
        self.db = db_manager
        self.console = console
        self.center = AnalyticsCenter(db_manager)

    def run(self):
        while True:
            self.console.print(ANALYSIS_MENU)
            choice = read_choice(self.console, "请选择分析功能 (0-5): ",
                                 ["0", "1", "2", "3", "4", "5"])
            if choice == "0":
                return
            if choice == "1":
                self._ranking()
            elif choice == "2":
                self._win_rate()
            elif choice == "3":
                self._heatmap()
            elif choice == "4":
                self._patterns()
            elif choice == "5":
                self._export()

    def _game_type_filter(self):
        choice = read_choice(self.console, "游戏类型 0=全部 1=五子棋 2=中国象棋: ",
                             ["0", "1", "2"])
        return {"0": None, "1": "gomoku", "2": "xiangqi"}[choice]

    def _ranking(self):
        ranking = self.center.get_activity_ranking()
        self.console.print(f"\n近 {self.center.window_days} 天对战频率排名：")
        if not ranking:
            self.console.print("  （窗口内暂无对战记录）")
        for i, (name, count) in enumerate(ranking, 1):
            self.console.print(f"  {i}. {name}: {count} 场")

    def _win_rate(self):
        players = self.db.list_players()
        if not players:
            self.console.print("暂无玩家档案。")
            return
        for p in players:
            self.console.print(f"  ID {p['id']}: {p['name']} (等级 {p['level']})")
        raw = read_text(self.console, "请输入玩家 ID: ")
        if not raw.isdigit() or self.db.get_player(int(raw)) is None:
            self.console.print("玩家 ID 无效。")
            return
        pid = int(raw)
        game_type = self._game_type_filter()
        mode = read_choice(self.console,
                           "统计维度 1=整体 2=按周 3=按月 4=按对手等级: ", ["1", "2", "3", "4"])
        if mode == "1":
            rate = self.center.get_win_rate(pid, game_type)
            self.console.print(f"整体胜率：{rate:.2%}")
        elif mode in ("2", "3"):
            period = "weekly" if mode == "2" else "monthly"
            data = self.center.get_win_rate_by_period(pid, period, game_type)
            if not data:
                self.console.print("暂无已完成对局。")
            for key, rate in data.items():
                self.console.print(f"  {key}: {rate:.2%}")
        else:
            data = self.center.get_win_rate_by_opponent_level(pid, game_type)
            if not data:
                self.console.print("暂无已完成对局。")
            for level, rate in data.items():
                self.console.print(f"  对手等级 {level}: {rate:.2%}")

    def _heatmap(self):
        choice = read_choice(self.console, "选择游戏 1=五子棋 2=中国象棋: ", ["1", "2"])
        game_type = "gomoku" if choice == "1" else "xiangqi"
        self.console.print(self.center.get_opening_heatmap(game_type)["asciiRender"])

    def _patterns(self):
        game_type = self._game_type_filter()
        patterns = self.center.get_sequence_patterns(game_type=game_type)
        if not patterns:
            self.console.print("未发现满足最小支持度的高频走法序列。")
        for seq, support in patterns:
            self.console.print(f"  {seq}  (支持度 {support})")

    def _export(self):
        path = read_text(self.console, "导出文件路径（回车默认 analysis_report.csv）: ")
        path = path or "analysis_report.csv"
        report = self.center.export_report_csv(path)
        self.console.print(f"已导出 {report['format']} 报告：{report['filePath']}")
