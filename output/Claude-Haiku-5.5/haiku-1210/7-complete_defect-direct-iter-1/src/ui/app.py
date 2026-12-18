"""Command line user interface: lobby, battle selection, history, analysis, configuration."""
import os

from data.analytics import AnalyticsCenter, OPPONENT_LEVELS
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, BOARD_STYLE_NAMES, PROJECT_ROOT
from utils.helpers import format_timestamp

MAIN_MENU = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}


class GameApp:
    def __init__(self, db_manager, config_manager, input_func=input, output=print,
                 report_path=None):
        self.db = db_manager
        self.config = config_manager
        self.player_mgr = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.input_func = input_func
        self.out = output
        self.report_path = report_path or os.path.join(PROJECT_ROOT, "data",
                                                       "analysis_report.csv")

    # ----- input helpers -----
    def _ask(self, prompt):
        return (self.input_func(prompt) or "").strip()

    def _choose(self, prompt, options):
        valid = set(options)
        while True:
            raw = self._ask(prompt)
            if raw.isdigit() and int(raw) in valid:
                return int(raw)
            self.out("输入错误：请输入菜单中列出的有效数字选项。")

    def _confirm(self, prompt):
        return self._ask(prompt).lower() in ("y", "yes", "是")

    # ----- main loop -----
    def run(self):
        try:
            self.out("欢迎使用棋类对战与数据统计系统")
            ongoing = self.db.get_ongoing_games()
            if ongoing:
                self.out(f"检测到 {len(ongoing)} 局未完成的对局，可通过【继续对局】恢复。")
            while True:
                self.out("\n========== 主菜单 ==========")
                for i, title in enumerate(MAIN_MENU, 1):
                    self.out(f"  {i}. {title}")
                choice = self._choose("请选择功能 (1-5): ", range(1, 6))
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                else:
                    self.out("系统已退出。未完成的对局已保存，可在下次启动时继续。")
                    break
        except (EOFError, KeyboardInterrupt):
            self.out("\n程序被中断，未完成的对局已保存（如有）。")

    # ----- players -----
    def _print_players(self):
        players = self.player_mgr.list_players()
        if not players:
            self.out("（暂无玩家，请先在【系统配置】中创建玩家）")
        for p in players:
            self.out(f"  ID {p.player_id}: {p.name}")
        return players

    def _select_player(self, prompt, exclude=None):
        self._print_players()
        while True:
            raw = self._ask(prompt)
            if raw == "0":
                return None
            if not raw.isdigit():
                self.out("输入错误：请输入玩家ID数字（0为返回）。")
                continue
            player = self.player_mgr.get_player(int(raw))
            if player is None:
                self.out("玩家不存在，请重新输入。")
                continue
            if exclude is not None and player.player_id == exclude.player_id:
                self.out("两名玩家不能相同，请重新选择。")
                continue
            return player

    # ----- 2.1 start new battle -----
    def start_new_battle(self):
        self.out("\n---------- 开始新对局 ----------")
        self.out("  1. 五子棋\n  2. 中国象棋\n  3. 系统配置\n  0. 返回主菜单")
        choice = self._choose("请选择: ", (0, 1, 2, 3))
        if choice == 0:
            return
        if choice == 3:
            self.system_config()
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        if len(self.player_mgr.list_players()) < 2:
            self.out("玩家数量不足两人，请先在【系统配置-玩家管理】中创建玩家。")
            return
        player1 = self._select_player("请输入先手玩家ID (0返回): ")
        if player1 is None:
            return
        player2 = self._select_player("请输入后手玩家ID (0返回): ", exclude=player1)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        result = game.run(input_func=self.input_func, output=self.out)
        if result == "suspended":
            self.out("对局已暂停并保存，可通过【继续对局】恢复。")

    # ----- 2.1 continue battle -----
    def continue_battle(self):
        ongoing = self.db.get_ongoing_games()
        if not ongoing:
            self.out("当前没有未完成的对局。")
            return
        self.out("\n---------- 未完成的对局 ----------")
        for g in ongoing:
            self.out(self._game_line(g))
        valid_ids = {g["id"] for g in ongoing}
        while True:
            raw = self._ask("请输入要继续的对局ID (0返回): ")
            if raw == "0":
                return
            if raw.isdigit() and int(raw) in valid_ids:
                break
            self.out("输入错误：请输入列表中的对局ID。")
        row = next(g for g in ongoing if g["id"] == int(raw))
        player1 = self.player_mgr.get_player(row["player1_id"])
        player2 = self.player_mgr.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            self.out("对局中的玩家信息缺失，无法恢复。")
            return
        tokens = row["move_sequence"].split() if row["move_sequence"] else []
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        try:
            game.resume(row["id"], row["start_time"], tokens)
        except ValueError as exc:
            self.out(f"对局恢复失败：{exc}")
            return
        self.out(f"已从最近的存档恢复对局 #{row['id']}，共 {len(tokens)} 手。")
        result = game.run(input_func=self.input_func, output=self.out)
        if result == "suspended":
            self.out("对局已暂停并保存，可再次通过【继续对局】恢复。")

    # ----- 2.1 history -----
    def _game_line(self, g):
        return (f"  #{g['id']:<4} {GAME_TYPE_NAMES.get(g['game_type'], g['game_type']):<6} "
                f"{g['player1_name']} vs {g['player2_name']}  "
                f"开始:{format_timestamp(g['start_time'])}  "
                f"结束:{format_timestamp(g['end_time'])}  "
                f"手数:{g['total_moves']}  状态:{g['status']}  "
                f"胜者:{g['winner_name'] or '-'}")

    def view_history(self):
        games = self.db.get_games()
        if not games:
            self.out("暂无历史对局记录。")
            return
        self.out("\n---------- 历史对局记录 ----------")
        for g in games:
            self.out(self._game_line(g))
        valid_ids = {g["id"] for g in games}
        while True:
            raw = self._ask("输入对局ID查看走法详情 (0返回): ")
            if raw == "0":
                return
            if raw.isdigit() and int(raw) in valid_ids:
                break
            self.out("输入错误：请输入列表中的对局ID。")
        game_id = int(raw)
        game = next(g for g in games if g["id"] == game_id)
        self.out(self._game_line(game))
        self.out(f"走法序列：{game['move_sequence'] or '（无）'}")
        for log in self.db.get_game_logs(game_id):
            if log["action"] == "result":
                self.out(f"结果：{log['detail']}")

    # ----- 2.6 analysis center -----
    def analysis_center(self):
        while True:
            self.out("\n---------- 数据分析中心 ----------")
            self.out("  1. 近7日对战频次排行\n  2. 胜率统计\n"
                     "  3. 开局行为分析与热力图\n  4. 导出CSV报表\n  0. 返回主菜单")
            choice = self._choose("请选择: ", (0, 1, 2, 3, 4))
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_opening_analysis()
            else:
                self._export_report()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        self.out("\n近7日对战频次排行（滑动窗口）：")
        if not ranking:
            self.out("  近7日内暂无对战记录。")
            return
        for rank, (name, count) in enumerate(ranking, 1):
            self.out(f"  第{rank}名  {name:<16} 对战场次: {count}")

    def _show_win_rates(self):
        raw = self._ask("请输入玩家ID查询胜率 (0返回): ")
        if raw == "0":
            return
        player = self.player_mgr.get_player(int(raw)) if raw.isdigit() else None
        if player is None:
            self.out("玩家不存在。")
            return
        self.out(f"\n玩家 {player.name} 的胜率统计：")
        total, wins, rate = self.analytics.get_win_rate_stats(player.player_id)
        self.out(f"  总体: 对局 {total}，胜 {wins}，胜率 {rate:.2%}")
        for gtype, label in GAME_TYPE_NAMES.items():
            t, w, r = self.analytics.get_win_rate_stats(player.player_id, gtype)
            self.out(f"  {label}: 对局 {t}，胜 {w}，胜率 {r:.2%}")
        for period, label in (("week", "按周"), ("month", "按月")):
            self.out(f"  {label}:")
            rows = self.analytics.get_win_rate_by_period(player.player_id, period)
            if not rows:
                self.out("    暂无数据")
            for period_label, total_p, wins_p, rate_p in rows:
                self.out(f"    {period_label}: 对局 {total_p}，胜 {wins_p}，胜率 {rate_p:.2%}")
        self.out("  按对手等级:")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        for level in OPPONENT_LEVELS:
            t, w, r = levels[level]
            self.out(f"    {level}: 对局 {t}，胜 {w}，胜率 {r:.2%}")

    def _show_opening_analysis(self):
        grid = self.analytics.get_opening_heatmap("gomoku", opening_moves=10)
        self.out("")
        self.out(self.analytics.render_heatmap(grid, "五子棋开局热力图（前10手）"))
        patterns = self.analytics.get_frequent_sequences("gomoku", opening_moves=10)
        self.out("\n高频开局走法序列（PrefixSpan，最小支持度2）：")
        if not patterns:
            self.out("  暂无足够的数据。")
        for pattern, support in patterns:
            self.out(f"  {' -> '.join(pattern):<24} 支持度: {support}")

    def _export_report(self):
        raw = self._ask(f"请输入导出路径 (回车默认 {self.report_path}): ")
        path = raw or self.report_path
        try:
            saved = self.analytics.export_report(path)
        except OSError as exc:
            self.out(f"导出失败：{exc}")
            return
        self.out(f"分析报表已导出到：{saved}")

    # ----- 2.2 system configuration -----
    def system_config(self):
        while True:
            self.out("\n---------- 系统配置 ----------")
            self.out("  1. 玩家管理\n  2. 棋盘显示风格\n  3. 清空所有数据\n  0. 返回")
            choice = self._choose("请选择: ", (0, 1, 2, 3))
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._switch_board_style()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            self.out("\n---------- 玩家管理 ----------")
            self.out("  1. 查看玩家\n  2. 创建玩家\n  3. 删除玩家\n  0. 返回")
            choice = self._choose("请选择: ", (0, 1, 2, 3))
            if choice == 0:
                return
            if choice == 1:
                if not self._print_players():
                    pass
            elif choice == 2:
                name = self._ask("请输入玩家名称（1-20个字符）: ")
                player = self.player_mgr.create_player(name)
                if player is None:
                    self.out("创建失败：名称为空、过长或已存在。")
                else:
                    self.out(f"创建成功：ID {player.player_id}，名称 {player.name}")
            else:
                self._print_players()
                raw = self._ask("请输入要删除的玩家ID (0取消): ")
                if raw == "0":
                    continue
                if not raw.isdigit():
                    self.out("输入错误：请输入玩家ID数字。")
                    continue
                if not self._confirm("删除玩家将同时删除其全部对局记录，确认请输入 y: "):
                    self.out("已取消删除。")
                    continue
                if self.player_mgr.delete_player(int(raw)):
                    self.out("玩家已删除。")
                else:
                    self.out("玩家不存在。")

    def _switch_board_style(self):
        current = self.config.get_board_style()
        self.out(f"当前棋盘风格：{BOARD_STYLE_NAMES.get(current, current)}")
        for i, style in enumerate(BOARD_STYLES, 1):
            self.out(f"  {i}. {BOARD_STYLE_NAMES[style]}")
        self.out("  0. 返回")
        choice = self._choose("请选择风格: ", (0, 1, 2, 3))
        if choice == 0:
            return
        style = BOARD_STYLES[choice - 1]
        self.config.set_board_style(style)
        self.out(f"棋盘风格已切换为：{BOARD_STYLE_NAMES[style]}")

    def _clear_all_data(self):
        self.out("警告：此操作将清空所有玩家、对局与日志，并恢复默认设置。")
        if self._ask("如确认清空，请输入 YES: ") != "YES":
            self.out("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        self.out("所有数据已清空，系统已恢复默认状态。")
