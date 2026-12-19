"""Command line lobby: main menu and all sub-menus."""

import json
import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import (
    DEFAULT_RUNTIME_DIR,
    DISPLAY_STYLES,
    MAX_PLAYER_PROFILES,
    MIN_PLAYER_PROFILES,
)

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GAME_CHOICE_MAP = {1: "gomoku", 2: "xiangqi"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
RESULT_LABELS = {
    "win": "胜利",
    "draw": "和棋",
    "forfeit": "认输",
    "checkmate": "将死",
    "stalemate": "困毙",
    "in_progress": "进行中",
}


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


def format_percent(rate):
    return "%.2f%%" % (rate * 100)


class Lobby:
    """Top-level interactive menu for the application."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager, config_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- input helpers -----

    def _ask_choice(self, minimum, maximum, prompt="请输入功能编号: "):
        while True:
            text = input(prompt).strip()
            if text.isdigit() and minimum <= int(text) <= maximum:
                return int(text)
            print("输入无效，请输入 %d 到 %d 之间的数字。" % (minimum, maximum))

    def _confirm(self, prompt):
        return input(prompt).strip().lower() in ("y", "yes", "是")

    # ----- main loop -----

    def _print_main_menu(self):
        print("\n==============================")
        print("   棋类对战与数据统计系统")
        print("==============================")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")

    def _report_unfinished(self):
        rows = self.db.list_unfinished_games()
        if rows:
            print("检测到 %d 局未完成对局，可在【继续对局】中恢复。" % len(rows))

    def run(self):
        self._report_unfinished()
        try:
            while True:
                self._print_main_menu()
                choice = self._ask_choice(1, 5)
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                else:
                    break
        except (EOFError, KeyboardInterrupt):
            print()
        print("感谢使用，系统已退出。")

    def _play(self, game):
        try:
            game.run()
        finally:
            if not game.finished:
                game.suspend()

    # ----- players -----

    def _print_players(self, players):
        for index, player in enumerate(players, start=1):
            print("%d. %s (ID: %s)" % (index, player.name, player.player_id))

    def _select_two_players(self):
        players = self.players.list_players()
        if len(players) < 2:
            print("至少需要两名玩家，请先在【玩家管理】中创建玩家档案。")
            return None
        print("\n可选玩家:")
        self._print_players(players)
        first = self._ask_choice(0, len(players), "请选择玩家1编号(0取消): ")
        if first == 0:
            return None
        while True:
            second = self._ask_choice(0, len(players), "请选择玩家2编号(0取消): ")
            if second == 0:
                return None
            if second == first:
                print("两名玩家不能相同，请重新选择。")
                continue
            return players[first - 1], players[second - 1]

    def _load_player(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, player_id)

    def manage_players(self):
        while True:
            print("\n--- 玩家管理 ---")
            print("1. 查看玩家列表")
            print("2. 创建玩家档案")
            print("3. 删除玩家档案")
            print("0. 返回")
            choice = self._ask_choice(0, 3)
            if choice == 0:
                return
            if choice == 1:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家档案。")
                else:
                    self._print_players(players)
            elif choice == 2:
                name = input("请输入玩家名称(1-12个字符): ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称无效，或已达到玩家档案上限(%d)。"
                          % self.config.get_max_player_profiles())
                else:
                    print("创建成功: %s (ID: %s)" % (player.name, player.player_id))
            elif choice == 3:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家档案。")
                    continue
                self._print_players(players)
                index = self._ask_choice(0, len(players), "请选择要删除的玩家编号(0取消): ")
                if index == 0:
                    continue
                target = players[index - 1]
                if self._confirm("确认删除玩家 %s ? (y/n): " % target.name):
                    self.players.delete_player(target.player_id)
                    print("已删除玩家 %s" % target.name)

    # ----- new battle -----

    def start_new_battle(self):
        while True:
            print("\n--- 开始新对局 ---")
            print("1. 五子棋 (Gomoku)")
            print("2. 中国象棋 (Xiangqi)")
            print("3. 玩家管理 (Player Management)")
            print("4. 系统配置 (System Configuration)")
            print("0. 返回主菜单")
            choice = self._ask_choice(0, 4)
            if choice == 0:
                return
            if choice == 3:
                self.manage_players()
                continue
            if choice == 4:
                self.system_configuration()
                continue
            game_type = GAME_CHOICE_MAP[choice]
            pair = self._select_two_players()
            if pair is None:
                continue
            player1, player2 = pair
            game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
            self._play(game)
            return

    # ----- continue battle -----

    def _load_notations(self, row):
        snapshot = self.db.get_latest_snapshot(row["game_id"])
        if snapshot is not None:
            try:
                data = json.loads(snapshot["board_state"])
                moves = data.get("moves") if isinstance(data, dict) else None
                if isinstance(moves, list):
                    return [str(move) for move in moves]
            except ValueError:
                pass
        return (row["move_sequence"] or "").split()

    def _restore_game(self, row):
        game_class = GAME_CLASSES.get(row["game_type"])
        if game_class is None:
            return None
        player1 = self._load_player(row["player1_id"])
        player2 = self._load_player(row["player2_id"])
        game = game_class(player1, player2, self.db, self.config)
        game.restore(row["game_id"], row["start_time"], self._load_notations(row))
        return game

    def continue_battle(self):
        rows = self.db.list_unfinished_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        print("\n未完成对局:")
        for index, row in enumerate(rows, start=1):
            print("%d. 对局#%d [%s] %s vs %s 开始于 %s" % (
                index,
                row["game_id"],
                GAME_LABELS.get(row["game_type"], row["game_type"]),
                self._load_player(row["player1_id"]).name,
                self._load_player(row["player2_id"]).name,
                format_time(row["start_time"]),
            ))
        choice = self._ask_choice(0, len(rows), "请选择要继续的对局编号(0返回): ")
        if choice == 0:
            return
        game = self._restore_game(rows[choice - 1])
        if game is None:
            print("无法恢复该对局。")
            return
        self._play(game)

    # ----- history -----

    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        print("\n编号  类型      玩家1        玩家2        开始时间             结束时间             总步数  胜者        结果     状态")
        for row in rows:
            print("%-5d %-8s  %-10s  %-10s  %-19s  %-19s  %-6d  %-10s  %-7s  %s" % (
                row["game_id"],
                GAME_LABELS.get(row["game_type"], row["game_type"]),
                self._load_player(row["player1_id"]).name,
                self._load_player(row["player2_id"]).name,
                format_time(row["start_time"]),
                format_time(row["end_time"]),
                row["total_moves"],
                self._load_player(row["winner_id"]).name if row["winner_id"] else "-",
                RESULT_LABELS.get(row["result"] or row["status"], row["result"] or "-"),
                "已结束" if row["status"] == "finished" else "未完成",
            ))
        text = input("输入对局编号查看详情(回车返回): ").strip()
        if not text:
            return
        if not text.isdigit():
            print("输入无效，请输入对局编号。")
            return
        self._show_game_detail(int(text))

    def _show_game_detail(self, game_id):
        row = self.db.get_game(game_id)
        if row is None:
            print("未找到对局 %d。" % game_id)
            return
        print("\n--- 对局详情 ---")
        print("对局编号(BattleID): %d" % row["game_id"])
        print("游戏类型(GameType): %s" % GAME_LABELS.get(row["game_type"], row["game_type"]))
        print("玩家1(Player1): %s" % self._load_player(row["player1_id"]).name)
        print("玩家2(Player2): %s" % self._load_player(row["player2_id"]).name)
        print("开始时间(StartTime): %s" % format_time(row["start_time"]))
        print("结束时间(EndTime): %s" % format_time(row["end_time"]))
        print("总步数(TotalMoves): %d" % row["total_moves"])
        print("胜者(Winner): %s" % (self._load_player(row["winner_id"]).name if row["winner_id"] else "无"))
        print("对局结果(Result): %s" % RESULT_LABELS.get(row["result"] or "", row["result"] or "-"))
        print("状态(Status): %s" % row["status"])
        print("关键走法(KeyMoves): %s" % (row["key_move_sequence"] or "-"))
        print("完整走法(MoveSequence): %s" % (row["move_sequence"] or "-"))
        logs = self.db.get_operation_logs(game_id)
        print("操作日志(%d 条):" % len(logs))
        for log in logs[-20:]:
            print("  [%s] %s %s" % (format_time(log["timestamp"]), log["action_type"], log["details"]))

    # ----- analysis center -----

    def _ask_game_type(self):
        print("1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._ask_choice(0, 2)
        if choice == 0:
            return None
        return GAME_CHOICE_MAP[choice]

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日无对局记录。")
            return
        print("\n近7日对战频次排名 (滑动窗口)")
        print("排名  玩家            对局次数")
        for position, (name, count) in enumerate(ranking, start=1):
            print("%-5d %-14s  %d" % (position, name, count))

    def _show_win_rate(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家数据。")
            return
        self._print_players(players)
        choice = self._ask_choice(0, len(players), "请选择玩家编号(0返回): ")
        if choice == 0:
            return
        player = players[choice - 1]
        pid = player.player_id
        print("\n== %s 的胜率统计 ==" % player.name)
        print("总胜率: %s" % format_percent(self.analytics.get_win_rate(pid)))
        for game_type, label in GAME_LABELS.items():
            print("%s胜率: %s" % (label, format_percent(self.analytics.get_win_rate(pid, game_type))))
        for period, label in (("weekly", "按周"), ("monthly", "按月")):
            print("-- %s --" % label)
            rows = self.analytics.get_win_rate_by_period(pid, period)
            if not rows:
                print("  暂无数据")
            for start, total, rate in rows:
                print("  %s起 对局%d局 胜率%s" % (start, total, format_percent(rate)))
        print("-- 按对手等级 --")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(pid).items():
            print("  %s: %s" % (level, format_percent(rate)))

    def _show_heatmap(self):
        game_type = self._ask_game_type()
        if game_type is None:
            return
        print(self.analytics.build_opening_heatmap(game_type))

    def _show_patterns(self):
        game_type = self._ask_game_type()
        if game_type is None:
            return
        patterns = self.analytics.mine_frequent_sequences(game_type, min_support=2, max_length=3)
        if not patterns:
            print("没有满足最小支持度的高频走法序列。")
            return
        print("高频走法序列 (前20条):")
        for sequence, support in patterns[:20]:
            print("  %s  支持度=%d" % (sequence, support))

    def _export(self):
        default_path = os.path.join(DEFAULT_RUNTIME_DIR, "analysis_export.csv")
        path = input("导出路径(回车使用 %s): " % default_path).strip() or default_path
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            self.analytics.export_analysis_csv(path, days=7)
            print("导出成功: %s" % path)
        except OSError as error:
            print("导出失败: %s" % error)

    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 近7日对战频次排名")
            print("2. 胜率统计")
            print("3. 开局热力图")
            print("4. 高频走法序列挖掘")
            print("5. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = self._ask_choice(0, 5)
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_heatmap()
            elif choice == 4:
                self._show_patterns()
            elif choice == 5:
                self._export()

    # ----- system configuration -----

    def system_configuration(self):
        while True:
            print("\n--- 系统配置 ---")
            print("当前棋盘显示样式: %s" % STYLE_LABELS.get(self.config.get_display_style()))
            print("当前玩家档案上限: %d" % self.config.get_max_player_profiles())
            print("1. 切换棋盘显示样式 (紧凑/标准/扩展)")
            print("2. 设置玩家档案上限")
            print("3. 清空所有系统数据并恢复默认")
            print("0. 返回")
            choice = self._ask_choice(0, 3)
            if choice == 0:
                return
            if choice == 1:
                print("1. 紧凑  2. 标准  3. 扩展")
                style_index = self._ask_choice(1, 3, "请选择显示样式: ")
                style = DISPLAY_STYLES[style_index - 1]
                self.config.set_display_style(style)
                print("显示样式已切换为: %s" % STYLE_LABELS[style])
            elif choice == 2:
                value = self._ask_choice(
                    MIN_PLAYER_PROFILES, MAX_PLAYER_PROFILES,
                    "请输入玩家档案上限(%d-%d): " % (MIN_PLAYER_PROFILES, MAX_PLAYER_PROFILES),
                )
                self.config.set_max_player_profiles(value)
                print("玩家档案上限已设置为 %d" % value)
            elif choice == 3:
                if self._confirm("此操作将删除所有数据，确认继续? (y/n): "):
                    self.db.clear_all_data()
                    self.config.reset_to_defaults()
                    print("系统数据已清空，已恢复默认状态。")
