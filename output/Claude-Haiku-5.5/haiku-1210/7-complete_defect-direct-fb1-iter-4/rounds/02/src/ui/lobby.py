"""Command line lobby: main menu, battle entry, history, analysis and configuration."""

import datetime
import os

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame

MENU_ITEMS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
STYLE_ORDER = ("compact", "standard", "expanded")


def format_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.datetime.fromtimestamp(int(timestamp)).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    """Top-level interactive controller for the whole system."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.export_dir = os.getcwd()

    # ----- input helpers -----
    def _input(self, prompt):
        return input(prompt).strip()

    def _read_number(self, prompt, valid_numbers):
        """Keep asking until the user enters one of the valid integers."""
        valid_numbers = set(valid_numbers)
        options = ", ".join(str(n) for n in sorted(valid_numbers))
        while True:
            raw = self._input(prompt)
            if raw.isdigit() and int(raw) in valid_numbers:
                return int(raw)
            print("输入无效，请输入有效编号（可选：%s）。" % options)

    def _name_map(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    def _choose_player(self, prompt, exclude=None):
        players = self.players.list_players()
        if not players:
            print("暂无玩家，请先在系统配置中创建玩家。")
            return None
        print("可选玩家：")
        for player in players:
            print("  %d. %s" % (player.player_id, player.name))
        while True:
            raw = self._input(prompt)
            if raw in ("", "0"):
                return None
            if not raw.isdigit():
                print("输入无效，请输入玩家编号。")
                continue
            if exclude is not None and int(raw) == exclude:
                print("两名玩家不能相同，请重新选择。")
                continue
            player = self.players.get_player(int(raw))
            if player is not None:
                return player
            print("未找到该玩家编号，请重新输入。")

    def _choose_game_type(self, include_all=False):
        """Return 'gomoku', 'xiangqi', 'all' (if allowed) or None to cancel."""
        print("请选择游戏类型：1. 五子棋  2. 中国象棋" + ("  3. 全部" if include_all else "")
              + "  0. 返回")
        valid = {0, 1, 2, 3} if include_all else {0, 1, 2}
        choice = self._read_number("请输入编号: ", valid)
        if choice == 0:
            return None
        if choice == 1:
            return "gomoku"
        if choice == 2:
            return "xiangqi"
        return "all"

    # ----- startup -----
    def _print_recovery_notice(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print("\n[恢复提示] 检测到 %d 场未完成对局（可能由上次异常退出保存），"
                  "可通过'继续对局'恢复。" % len(unfinished))

    def _print_main_menu(self):
        print("\n==== 棋类对战与数据统计系统 ====")
        for index, item in enumerate(MENU_ITEMS, 1):
            print("  %d. %s" % (index, item))
        print("  c. 系统配置（玩家管理 / 显示样式 / 清空数据）")

    def run(self):
        try:
            self._print_recovery_notice()
            while True:
                self._print_main_menu()
                raw = self._input("请输入功能编号: ")
                if raw.lower() in ("c", "config", "设置"):
                    self.system_config()
                    continue
                if not raw.isdigit() or not 1 <= int(raw) <= len(MENU_ITEMS):
                    print("输入无效，请输入 1 到 5 之间的数字编号。")
                    continue
                choice = int(raw)
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                else:
                    print("感谢使用，再见！")
                    return
        except (EOFError, KeyboardInterrupt):
            print("\n系统已退出。")

    # ----- battles -----
    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _play(self, game):
        status = game.run()
        if status == "suspended":
            print("对局已保存，可通过'继续对局'恢复。")
        elif game.winner is not None:
            print("本局胜者：%s" % game.winner.name)
        else:
            print("本局结果：平局。")

    def start_new_battle(self):
        print("\n请选择游戏类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_number("请输入编号: ", {0, 1, 2})
        if choice == 0:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        player1 = self._choose_player("请选择玩家一（五子棋黑棋先手 / 象棋红方）编号(0返回): ")
        if player1 is None:
            return
        player2 = self._choose_player("请选择玩家二编号(0返回): ", exclude=player1.player_id)
        if player2 is None:
            return
        self._play(self._create_game(game_type, player1, player2))

    def continue_battle(self):
        games = self.db.get_unfinished_games()
        if not games:
            print("当前没有未完成的对局。")
            return
        names = self._name_map()
        print("未完成对局：")
        for g in games:
            print("  编号 %d | %s | %s vs %s | 开始: %s | 已走 %d 手" % (
                g["game_id"], GAME_TYPE_NAMES.get(g["game_type"], g["game_type"]),
                names.get(g["player1_id"], "未知"), names.get(g["player2_id"], "未知"),
                format_time(g["start_time"]), g["total_moves"]))
        valid = {g["game_id"] for g in games} | {0}
        game_id = self._read_number("请输入要继续的对局编号(0返回): ", valid)
        if game_id == 0:
            return
        record = next(g for g in games if g["game_id"] == game_id)
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据缺失，无法恢复。")
            return
        game = self._create_game(record["game_type"], player1, player2)
        if not game.resume(game_id):
            print("对局数据校验失败，无法恢复。")
            return
        print("对局已恢复。")
        self._play(game)

    # ----- history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        for g in games:
            if g["winner_id"] is not None:
                winner = names.get(g["winner_id"], "未知")
            elif g["status"] == "finished":
                winner = "平局"
            else:
                winner = "-"
            print("-" * 60)
            print("编号 %d | %s | 状态: %s" % (
                g["game_id"], GAME_TYPE_NAMES.get(g["game_type"], g["game_type"]),
                STATUS_NAMES.get(g["status"], g["status"])))
            print("  玩家: %s vs %s" % (names.get(g["player1_id"], "未知"),
                                       names.get(g["player2_id"], "未知")))
            print("  开始: %s  结束: %s" % (format_time(g["start_time"]), format_time(g["end_time"])))
            print("  总步数: %d | 胜者: %s | 结束原因: %s" % (
                g["total_moves"], winner, g["result_reason"] or "-"))
            print("  关键走法序列: %s" % (g["move_sequence"] or "-"))
        print("-" * 60)

    # ----- analysis centre -----
    def analysis_center(self):
        while True:
            print("\n==== 数据分析中心 ====")
            print("  1. 七日对战频次排行")
            print("  2. 胜率统计（按游戏类型 / 周期 / 对手等级）")
            print("  3. 对局行为分析（高频开局序列 + 开局热力图）")
            print("  4. 导出分析结果为CSV")
            print("  0. 返回主菜单")
            choice = self._read_number("请输入编号: ", {0, 1, 2, 3, 4})
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_behaviour()
            else:
                self._export_menu()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        if not ranking:
            print("近7日暂无对战记录。")
            return
        print("近7日对战频次排行：")
        for index, (name, count) in enumerate(ranking, 1):
            print("  %d. %s  %d 场" % (index, name, count))

    def _show_win_rate(self):
        player = self._choose_player("请输入要统计的玩家编号(0返回): ")
        if player is None:
            return
        game_type = self._choose_game_type(include_all=True)
        if game_type is None:
            return
        filter_type = None if game_type == "all" else game_type
        rate = self.analytics.get_win_rate(player.player_id, filter_type)
        print("%s 的胜率：%.1f%%" % (player.name, rate * 100))
        for period, label in (("weekly", "周"), ("monthly", "月")):
            print("按%s统计：" % label)
            rows = self.analytics.get_win_rate_by_period(player.player_id, period, filter_type)
            if not rows:
                print("  暂无已结束对局")
            for name, total, wins, value in rows:
                print("  %s: %d/%d 胜 (%.1f%%)" % (name, wins, total, value * 100))
        print("按对手等级统计：")
        for label, total, wins, value in self.analytics.get_win_rate_by_opponent_level(
                player.player_id, filter_type):
            print("  %s: %d/%d 胜 (%.1f%%)" % (label, wins, total, value * 100))

    def _show_behaviour(self):
        patterns = self.analytics.get_opening_patterns("gomoku", min_support=2,
                                                       max_length=3, top_n=10)
        if patterns:
            print("高频开局序列（前10手，支持度≥2）：")
            for pattern, support in patterns:
                print("  %s  支持度 %d" % (" -> ".join(pattern), support))
        else:
            print("暂无满足最小支持度的五子棋开局序列。")
        print(self.analytics.render_opening_heatmap("gomoku"))

    def _export_menu(self):
        print("  1. 七日对战频次排行  2. 胜率统计  3. 五子棋开局高频序列  0. 返回")
        choice = self._read_number("请输入编号: ", {0, 1, 2, 3})
        if choice == 0:
            return
        defaults = {1: "activity_ranking.csv", 2: "win_rate.csv", 3: "opening_patterns.csv"}
        filename = self._input("请输入导出文件名(回车使用默认 %s): " % defaults[choice])
        filename = filename or defaults[choice]
        path = os.path.join(self.export_dir, filename)
        try:
            if choice == 1:
                count = self.analytics.export_activity_csv(path, days=7)
            elif choice == 2:
                count = self.analytics.export_win_rate_csv(path)
            else:
                count = self.analytics.export_opening_csv(path, "gomoku")
        except OSError as exc:
            print("导出失败：%s" % exc)
            return
        print("已导出 %d 条记录至 %s" % (count, path))

    # ----- system configuration -----
    def system_config(self):
        while True:
            print("\n==== 系统配置 ====")
            print("  1. 玩家管理（创建/删除玩家ID）")
            print("  2. 棋盘显示样式（当前：%s）" % STYLE_NAMES.get(self.config.get_board_style()))
            print("  3. 清空全部数据（恢复默认状态）")
            print("  0. 返回主菜单")
            choice = self._read_number("请输入编号: ", {0, 1, 2, 3})
            if choice == 0:
                return
            if choice == 1:
                self._player_management()
            elif choice == 2:
                self._style_switch()
            else:
                self._clear_all_data()

    def _player_management(self):
        while True:
            players = self.players.list_players()
            listing = ", ".join("%d:%s" % (p.player_id, p.name) for p in players) or "无"
            print("当前玩家：" + listing)
            print("  1. 创建玩家  2. 删除玩家  0. 返回")
            choice = self._read_number("请输入编号: ", {0, 1, 2})
            if choice == 0:
                return
            if choice == 1:
                name = self._input("请输入玩家名称(1-20个字符): ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称无效或已存在。")
                else:
                    print("已创建玩家 %s（编号 %d）" % (player.name, player.player_id))
            else:
                if not players:
                    print("当前没有可删除的玩家。")
                    continue
                valid = {p.player_id for p in players} | {0}
                pid = self._read_number("请输入要删除的玩家编号(0取消): ", valid)
                if pid == 0:
                    continue
                if self.players.delete_player(pid):
                    print("已删除玩家编号 %d。" % pid)
                else:
                    print("删除失败。")

    def _style_switch(self):
        print("  1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)  0. 返回")
        choice = self._read_number("请选择显示样式: ", {0, 1, 2, 3})
        if choice == 0:
            return
        style = STYLE_ORDER[choice - 1]
        if self.config.set_board_style(style):
            print("棋盘显示样式已切换为：%s" % STYLE_NAMES[style])

    def _clear_all_data(self):
        print("警告：此操作将删除所有玩家、对局记录和日志，并恢复默认配置。")
        confirm = self._input("如确认请输入 YES: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_default()
        print("所有数据已清空，系统已恢复默认状态。")
