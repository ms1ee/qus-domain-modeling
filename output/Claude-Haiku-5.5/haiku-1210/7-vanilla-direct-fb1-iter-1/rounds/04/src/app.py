"""Command line application: main menu, battle setup, history, analysis and configuration."""
import os
import time

from data.database import DatabaseManager, DEFAULT_DB_PATH, STATUS_IN_PROGRESS
from data.analytics import AnalyticsCenter
from game.player import PlayerManager, Player, MAX_PLAYERS
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, BOARD_STYLES

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def _fmt_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class App:
    def __init__(self, db_path=None):
        self.db = DatabaseManager(db_path or DEFAULT_DB_PATH)
        self.config = ConfigManager()
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- entry ---------------------------------------------------------
    def run(self):
        self._check_unfinished()
        try:
            while True:
                self._print_main_menu()
                choice = input("请选择功能编号: ").strip().lower()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    print("感谢使用，再见！")
                    break
                elif choice in ("c", "config"):
                    self.system_config()
                else:
                    print("输入无效，请输入 1-5 之间的数字。")
        except (EOFError, KeyboardInterrupt):
            print("\n程序异常退出，未完成对局的日志已保存，下次可继续对局。")
        finally:
            self.db.close()

    def _print_main_menu(self):
        print("\n==== 棋类对战与数据统计系统 ====")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("（输入 C 进入系统配置）")

    def _check_unfinished(self):
        pending = self.config.get_unfinished_game()
        if not pending:
            return
        game_id, game_type = pending
        record = self.db.get_game(game_id)
        if record and record["status"] == STATUS_IN_PROGRESS:
            print("检测到上次未完成的对局（编号 %s，%s），可通过菜单 2 继续。"
                  % (game_id, GAME_NAMES.get(game_type, game_type)))
        else:
            self.config.clear_unfinished_game()

    # ----- helpers -------------------------------------------------------
    def _choose_player(self, prompt, exclude=None):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家，请先在系统配置中创建玩家。")
            return None
        print("可选玩家：")
        for index, player in enumerate(players, start=1):
            print("  %d. %s" % (index, player.name))
        while True:
            raw = input(prompt).strip()
            if raw == "0":
                return None
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                chosen = players[int(raw) - 1]
                if exclude is not None and chosen == exclude:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return chosen
            print("输入无效，请输入列表中的编号（0 取消）。")

    def _load_player(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player if player is not None else Player(player_id, "已删除玩家")

    def _print_result(self, game):
        if game.finished:
            if game.winner is not None:
                print("对局结束（%s），胜者：%s" % (game.result_reason, game.winner.name))
            else:
                print("对局结束（%s）" % game.result_reason)
        else:
            print("对局已保存，可在菜单 2 中继续。")

    # ----- battles -------------------------------------------------------
    def start_new_battle(self):
        print("\n请选择对局类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = input("请输入编号: ").strip()
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入无效，请输入 0-2 之间的数字。")
            return
        if self.player_manager.count() < 2:
            print("至少需要两名玩家才能开始对局，请先在系统配置中创建玩家。")
            return
        if choice == "1":
            labels = ("黑方(先手)", "白方")
        else:
            labels = ("红方(先手)", "黑方")
        player1 = self._choose_player("请选择%s玩家编号（0 取消）: " % labels[0])
        if player1 is None:
            return
        player2 = self._choose_player("请选择%s玩家编号（0 取消）: " % labels[1], exclude=player1)
        if player2 is None:
            return
        if choice == "1":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.run()
        self._print_result(game)

    def continue_battle(self):
        games = self.db.get_in_progress_games()
        if not games:
            print("没有未完成的对局。")
            return
        print("未完成的对局：")
        print("%4s %-8s %-12s %-12s %-19s %5s" % ("编号", "类型", "玩家1", "玩家2", "开始时间", "手数"))
        for g in games:
            print("%4d %-8s %-12s %-12s %-19s %5d" % (
                g["game_id"], GAME_NAMES.get(g["game_type"], g["game_type"]),
                g["player1_name"] or "已删除玩家", g["player2_name"] or "已删除玩家",
                _fmt_time(g["start_time"]), g["total_moves"]))
        while True:
            raw = input("请输入要继续的对局编号（0 返回）: ").strip()
            if raw == "0":
                return
            selected = next((g for g in games if str(g["game_id"]) == raw), None)
            if selected is not None:
                break
            print("输入无效，请输入列表中的对局编号。")
        player1 = self._load_player(selected["player1_id"])
        player2 = self._load_player(selected["player2_id"])
        if selected["game_type"] == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.attach_existing(selected["game_id"])
        self.config.set_unfinished_game(selected["game_id"], selected["game_type"])
        game.run()
        self._print_result(game)

    # ----- history -------------------------------------------------------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("%4s %-8s %-10s %-10s %-19s %-19s %5s %-10s %-8s" % (
            "ID", "类型", "玩家1", "玩家2", "开始时间", "结束时间", "手数", "胜者", "状态"))
        for g in games:
            if g["status"] == "finished":
                winner = g["winner_name"] or ("平局" if g["winner_id"] is None else "已删除玩家")
            else:
                winner = "-"
            print("%4d %-8s %-10s %-10s %-19s %-19s %5d %-10s %-8s" % (
                g["game_id"], GAME_NAMES.get(g["game_type"], g["game_type"]),
                g["player1_name"] or "已删除", g["player2_name"] or "已删除",
                _fmt_time(g["start_time"]), _fmt_time(g["end_time"]),
                g["total_moves"], winner,
                "已结束" if g["status"] == "finished" else "进行中"))
        raw = input("输入对局编号查看走法（直接回车返回）: ").strip()
        if raw.isdigit():
            record = self.db.get_game(int(raw))
            if record is None:
                print("未找到该对局。")
            else:
                print("对局 %d 关键走法（共 %d 手）：" % (record["game_id"], record["total_moves"]))
                print(record["move_sequence"] or "（无走法记录）")

    # ----- analysis ------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n==== 数据分析中心 ====")
            print("1. 近7日对战频率排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法")
            print("4. 导出分析结果为 CSV")
            print("0. 返回")
            choice = input("请选择编号: ").strip()
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_openings()
            elif choice == "4":
                self._export_csv()
            elif choice == "0":
                return
            else:
                print("输入无效，请输入 0-4 之间的数字。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日没有对战记录。")
            return
        print("近7日对战频率排行：")
        for index, (name, count) in enumerate(ranking, start=1):
            print("  %d. %s  %d 场" % (index, name, count))

    def _show_win_rates(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
            return
        for player in players:
            pid = player.player_id
            print("\n玩家 %s：" % player.name)
            print("  总胜率: %.1f%%" % (self.analytics.get_win_rate(pid) * 100))
            print("  五子棋胜率: %.1f%%" % (self.analytics.get_win_rate(pid, "gomoku") * 100))
            print("  象棋胜率: %.1f%%" % (self.analytics.get_win_rate(pid, "xiangqi") * 100))
            monthly = self.analytics.get_win_rate_by_period(pid, "month")
            for label, rate in monthly.items():
                print("  %s 月胜率: %.1f%%" % (label, rate * 100))
            weekly = self.analytics.get_win_rate_by_period(pid, "week")
            for label, rate in weekly.items():
                print("  %s 周胜率: %.1f%%" % (label, rate * 100))
            for level, rate in self.analytics.get_win_rate_by_opponent_level(pid).items():
                print("  对手等级[%s]胜率: %.1f%%" % (level, rate * 100))

    def _show_openings(self):
        print(self.analytics.generate_opening_heatmap("gomoku", 10))
        patterns = self.analytics.mine_frequent_patterns("gomoku", 10, 2, 3)
        if not patterns:
            print("暂无达到支持度阈值的高频走法序列。")
            return
        print("高频开局走法序列（前10手，支持度>=2）：")
        for pattern, support in patterns[:15]:
            print("  %s  (支持度 %d)" % (" -> ".join(pattern), support))

    def _export_csv(self):
        default_path = os.path.join(os.path.dirname(DEFAULT_DB_PATH), "analysis_export.csv")
        raw = input("导出路径（回车使用 %s）: " % default_path).strip()
        path = raw or default_path
        try:
            count = self.analytics.export_csv(path)
        except OSError as exc:
            print("导出失败：%s" % exc)
            return
        print("已导出 %d 条记录到 %s" % (count, path))

    # ----- configuration -------------------------------------------------
    def system_config(self):
        while True:
            print("\n==== 系统配置 ====")
            print("1. 玩家管理")
            print("2. 棋盘显示样式")
            print("3. 清空所有数据（恢复默认状态）")
            print("0. 返回")
            choice = input("请选择编号: ").strip()
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all_data()
            elif choice == "0":
                return
            else:
                print("输入无效，请输入 0-3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("\n当前玩家（%d/%d）：" % (len(players), MAX_PLAYERS))
            for player in players:
                print("  [%d] %s" % (player.player_id, player.name))
            print("a. 创建玩家  d. 删除玩家  0. 返回")
            choice = input("请选择: ").strip().lower()
            if choice == "a":
                if len(players) >= MAX_PLAYERS:
                    print("玩家数量已达上限（%d 人）。" % MAX_PLAYERS)
                    continue
                name = input("请输入玩家名称（1-12 个字符）: ").strip()
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称无效或已存在。")
                else:
                    print("已创建玩家 %s（编号 %d）。" % (player.name, player.player_id))
            elif choice == "d":
                raw = input("请输入要删除的玩家编号: ").strip()
                if raw.isdigit() and self.player_manager.delete_player(int(raw)):
                    print("玩家已删除（其历史对局保留）。")
                else:
                    print("删除失败：未找到该玩家编号。")
            elif choice == "0":
                return
            else:
                print("输入无效。")

    def _switch_style(self):
        current = self.config.get_board_style()
        print("当前显示样式：%s" % STYLE_LABELS.get(current, current))
        print("1. 紧凑  2. 标准  3. 扩展  0. 取消")
        choice = input("请选择: ").strip()
        if choice == "0":
            return
        if choice in ("1", "2", "3"):
            style = BOARD_STYLES[int(choice) - 1]
            self.config.set_board_style(style)
            print("已切换为%s模式。" % STYLE_LABELS[style])
        else:
            print("输入无效。")

    def _clear_all_data(self):
        print("警告：此操作将删除所有玩家、对局记录并恢复默认配置。")
        if input("输入 CONFIRM 确认清空: ").strip() != "CONFIRM":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
