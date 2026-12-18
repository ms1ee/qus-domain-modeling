"""Interactive command line application: main menu and sub-menus."""

from datetime import datetime

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, DISPLAY_STYLES, DISPLAY_STYLE_NAMES

DEFAULT_DB_PATH = "gomoku_battle.db"
MENU_ITEMS = [
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
]
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
RESULT_NAMES = {"win": "胜负已分", "draw": "平局", "forfeit": "认输"}


def fmt_time(ts):
    if ts is None:
        return "-"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


class App:
    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db = DatabaseManager(db_path)
        self.players = PlayerManager(self.db)
        self.config = ConfigManager()
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------ utils
    def _read(self, prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise SystemExit(0)

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        if game_type == "xiangqi":
            return XiangqiGame(player1, player2, self.db, self.config)
        raise ValueError("未知的棋类类型")

    def _print_players(self):
        players = self.players.list_players()
        if not players:
            print("（暂无玩家，请先创建玩家）")
        for p in players:
            print(f"  [{p.player_id}] {p.name}")
        return players

    def _select_player(self, label):
        print(f"--- {label} ---")
        self._print_players()
        print("输入玩家编号选择已有玩家，输入 n 创建新玩家，回车取消。")
        while True:
            raw = self._read("请输入: ")
            if raw == "":
                return None
            if raw.lower() == "n":
                name = self._read("新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称无效或已存在。")
                    continue
                print(f"已创建玩家 {player.name} (编号 {player.player_id})")
                return player
            if raw.isdigit():
                player = self.players.get_player(int(raw))
                if player is not None:
                    return player
                print("玩家编号不存在，请重新输入。")
                continue
            print("输入无效，请输入玩家编号、n 或回车。")

    def _select_existing_player(self):
        self._print_players()
        raw = self._read("请输入玩家编号 (回车取消): ")
        if not raw.isdigit():
            return None
        return self.players.get_player(int(raw))

    # ------------------------------------------------------------- main loop
    def run(self):
        try:
            print("欢迎使用命令行棋类对战与数据统计系统")
            self._notify_unfinished()
            while True:
                self._print_main_menu()
                choice = self._read("请输入功能编号: ").lower()
                if choice == "1":
                    self._start_new_battle()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analysis_center()
                elif choice == "5":
                    print("感谢使用，再见！")
                    break
                elif choice == "c":
                    self._system_config()
                else:
                    print("输入错误：请输入菜单中的数字编号 1-5（输入 c 进入系统配置）。")
        finally:
            self.db.close()

    def _print_main_menu(self):
        print("\n==================== 主菜单 ====================")
        for index, item in enumerate(MENU_ITEMS, 1):
            print(f"{index}. {item}")
        print("（输入 c 进入系统配置）")

    def _notify_unfinished(self):
        unfinished = self.db.list_games(status="ongoing")
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对局，可选择 '2. Continue Battle' 继续。")

    # ------------------------------------------------------------- battles
    def _start_new_battle(self):
        print("请选择棋类: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read("请输入: ")
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入错误：请输入 0、1 或 2。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        first_label = "选择玩家1 (黑方)" if game_type == "gomoku" else "选择玩家1 (红方)"
        second_label = "选择玩家2 (白方)" if game_type == "gomoku" else "选择玩家2 (黑方)"
        player1 = self._select_player(first_label)
        if player1 is None:
            return
        player2 = self._select_player(second_label)
        if player2 is None:
            return
        if player1.player_id == player2.player_id:
            print("同一玩家不能同时执行双方，请重新选择。")
            return
        game = self._create_game(game_type, player1, player2)
        result = game.run()
        print("对局已返回主菜单。" if result == "suspended" else "对局结束。")

    def _continue_battle(self):
        rows = self.db.list_games(status="ongoing")
        if not rows:
            print("没有未完成的对局。")
            return
        print("未完成的对局:")
        for r in rows:
            print(f"  [{r['game_id']}] {GAME_TYPE_NAMES.get(r['game_type'], r['game_type'])} "
                  f"{r['player1_name']} vs {r['player2_name']} | 开始 {fmt_time(r['start_time'])} "
                  f"| 已走 {r['total_moves']} 步")
        raw = self._read("输入要继续的对局编号 (回车返回): ")
        if not raw:
            return
        if not raw.isdigit():
            print("输入错误：请输入对局编号。")
            return
        record = None
        for r in rows:
            if r["game_id"] == int(raw):
                record = r
                break
        if record is None:
            print("编号无效：没有对应的未完成对局。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("无法恢复对局：玩家信息缺失。")
            return
        game = self._create_game(record["game_type"], player1, player2)
        try:
            game.run(game_id=record["game_id"])
        except ValueError as exc:
            print(f"无法恢复对局: {exc}")

    # ------------------------------------------------------------- history
    def _view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        print("\n编号 类型 对战双方 开始时间 结束时间 步数 结果 状态")
        for r in rows:
            if r["winner_id"] is not None:
                result = f"胜者 {r['winner_name']}"
                if r["result_type"] == "forfeit":
                    result += "(认输)"
            elif r["status"] == "finished":
                result = "平局"
            else:
                result = "-"
            status = "已完成" if r["status"] == "finished" else "未完成"
            print(f"{r['game_id']:>4} {GAME_TYPE_NAMES.get(r['game_type'], r['game_type'])} "
                  f"{r['player1_name']} vs {r['player2_name']} | {fmt_time(r['start_time'])} "
                  f"| {fmt_time(r['end_time'])} | {r['total_moves']} | {result} | {status}")
        raw = self._read("输入对局编号查看操作日志 (回车返回): ")
        if not raw:
            return
        if not raw.isdigit():
            print("输入错误：请输入对局编号。")
            return
        logs = self.db.get_operation_logs(int(raw))
        if not logs:
            print("该对局没有操作日志。")
            return
        for log in logs:
            print(f"  {fmt_time(log['timestamp'])} {log['operation']} {log['detail'] or ''}")

    # ------------------------------------------------------------- analysis
    def _analysis_center(self):
        while True:
            print("\n------------ 数据分析中心 ------------")
            print("1. 七日对局频率排行")
            print("2. 胜率统计")
            print("3. 开局序列模式与热力图")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = self._read("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_opening_analysis()
            elif choice == "4":
                self._export_csv()
            else:
                print("输入错误，请重新选择。")

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日内没有对局记录。")
            return
        print("近7日对局频率排行:")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"  {index}. {name}: {count} 场")

    def _show_win_rate(self):
        player = self._select_existing_player()
        if player is None:
            print("未选择有效玩家。")
            return
        print("棋类范围: 1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._read("请选择: ")
        game_type = {"1": None, "2": "gomoku", "3": "xiangqi"}.get(choice, "invalid")
        if game_type == "invalid":
            print("输入错误，请重新选择。")
            return
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} 的胜率: {rate * 100:.2f}%")
        print("\n按周统计:")
        for label, r, total in self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type):
            print(f"  {label}: 胜率 {r * 100:.2f}% (共 {total} 场)")
        print("\n按月统计:")
        for label, r, total in self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type):
            print(f"  {label}: 胜率 {r * 100:.2f}% (共 {total} 场)")
        print("\n按对手等级统计:")
        for level, total, r in self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type):
            print(f"  {level}: 胜率 {r * 100:.2f}% (共 {total} 场)")

    def _show_opening_analysis(self):
        patterns = self.analytics.get_opening_patterns("gomoku", length=3, min_support=2, opening_moves=8)
        print("五子棋高频开局走法序列 (Top 10):")
        if not patterns:
            print("  暂无满足支持度要求的序列。")
        for pattern, support in patterns[:10]:
            print(f"  {pattern}  (支持度 {support})")
        grid = self.analytics.get_opening_heatmap("gomoku", opening_moves=10)
        print("\n开局落子热力图 (前10步):")
        print(self.analytics.render_heatmap(grid))

    def _export_csv(self):
        path = self._read("导出路径 (回车默认 analysis_report.csv): ") or "analysis_report.csv"
        try:
            count = self.analytics.export_analysis_csv(path, 7)
        except OSError as exc:
            print(f"导出失败: {exc}")
            return
        print(f"导出完成，共 {count} 条记录，文件: {path}")

    # ------------------------------------------------------------- config
    def _system_config(self):
        while True:
            print("\n------------ 系统配置 ------------")
            print(f"1. 棋盘显示样式（当前: {self.config.style_label()}）")
            print("2. 玩家管理")
            print("3. 清空全部数据")
            print("0. 返回主菜单")
            choice = self._read("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self._choose_style()
            elif choice == "2":
                self._manage_players()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入错误，请重新选择。")

    def _choose_style(self):
        for index, style in enumerate(DISPLAY_STYLES, 1):
            print(f"{index}. {DISPLAY_STYLE_NAMES[style]} ({style})")
        choice = self._read("请选择样式编号: ")
        if not choice.isdigit() or not (1 <= int(choice) <= len(DISPLAY_STYLES)):
            print("输入错误：请输入 1-3 之间的数字。")
            return
        style = DISPLAY_STYLES[int(choice) - 1]
        self.config.set_display_style(style)
        print(f"棋盘显示样式已设置为: {DISPLAY_STYLE_NAMES[style]}")

    def _manage_players(self):
        while True:
            print("\n--- 玩家管理 ---")
            self._print_players()
            print("1. 创建玩家  2. 删除玩家  0. 返回")
            choice = self._read("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                name = self._read("玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称不能为空、不能超过12个字符，且不能重复。")
                else:
                    print(f"已创建玩家 {player.name} (编号 {player.player_id})")
            elif choice == "2":
                raw = self._read("要删除的玩家编号: ")
                if not raw.isdigit():
                    print("输入错误：请输入玩家编号。")
                    continue
                confirm = self._read("删除玩家将同时删除其对局记录，确认请输入 y: ")
                if confirm.lower() != "y":
                    print("已取消删除。")
                    continue
                if self.players.delete_player(int(raw)):
                    print("玩家已删除。")
                else:
                    print("玩家不存在。")
            else:
                print("输入错误，请重新选择。")

    def _clear_all_data(self):
        confirm = self._read("该操作将清空所有玩家与对局数据，确认请输入 YES: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        print("所有数据已清空，系统已恢复默认状态。")
