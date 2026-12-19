"""Command line lobby: main menu, battle selection, history, analysis and system configuration."""
import os
from datetime import datetime

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES

MAIN_MENU = (
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
)
GAME_CHOICES = {1: "gomoku", 2: "xiangqi"}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_CHOICES = {1: "compact", 2: "standard", 3: "expanded"}


class _InputClosed(Exception):
    """Raised when standard input is closed; the lobby exits gracefully."""


def _format_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")


class GameLobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.menu_options = list(MAIN_MENU)
        self.current_selection = 0
        self.running = False

    # ---------- input helpers ----------
    def _ask(self, prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise _InputClosed()

    def _read_int(self, low, high, prompt):
        while True:
            text = self._ask(prompt)
            if text.isdigit() and low <= int(text) <= high:
                return int(text)
            print(f"无效输入，请输入 {low}-{high} 之间的数字。")

    def _player_name(self, player_id):
        if player_id is None:
            return "-"
        return self.db.get_player_name(player_id)

    # ---------- main loop ----------
    def run(self):
        self.running = True
        handlers = (
            self.start_new_battle,
            self.continue_battle,
            self.view_history,
            self.analysis_center,
            self.exit_system,
        )
        try:
            self._startup_notice()
            while self.running:
                self._print_main_menu()
                choice = self._read_int(1, len(self.menu_options), "请选择功能编号: ")
                self.current_selection = choice - 1
                handlers[choice - 1]()
        except _InputClosed:
            print("\n输入结束，系统退出。")

    def _startup_notice(self):
        unfinished = self.db.get_games(status="in_progress")
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成对局（可在 Continue Battle 中恢复）。")

    def _print_main_menu(self):
        print("\n==== 棋类对战与数据统计系统 ====")
        for index, option in enumerate(self.menu_options, 1):
            print(f"{index}. {option}")

    def exit_system(self):
        self.running = False
        print("感谢使用，再见！")

    # ---------- battles ----------
    def start_new_battle(self):
        print("\n=== Start New Battle ===")
        print("1. 五子棋 (Gomoku)")
        print("2. 中国象棋 (Chinese Chess)")
        print("3. 玩家管理 (Player Management)")
        print("4. 棋盘显示样式 (Board Display Style)")
        print("5. 清空所有数据 (Clear All Data)")
        print("0. 返回主菜单")
        choice = self._read_int(0, 5, "请选择: ")
        if choice == 0:
            return
        if choice in GAME_CHOICES:
            self._start_battle(GAME_CHOICES[choice])
        elif choice == 3:
            self.player_management()
        elif choice == 4:
            self.board_style_menu()
        else:
            self.clear_all_data()

    def _list_players(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家档案。")
        for index, player in enumerate(players, 1):
            print(f"{index}. {player.name} (ID {player.player_id})")
        return players

    def _pick_player(self, players, prompt):
        index = self._read_int(0, len(players), prompt)
        if index == 0:
            return None
        return players[index - 1]

    def _select_two_players(self):
        players = self.players.list_players()
        if len(players) < 2:
            print("至少需要两名玩家档案，请先在玩家管理中创建。")
            return None
        print("\n可选玩家:")
        self._list_players()
        first = self._pick_player(players, "选择玩家1编号(0取消): ")
        if first is None:
            return None
        while True:
            second = self._pick_player(players, "选择玩家2编号(0取消): ")
            if second is None:
                return None
            if second.player_id == first.player_id:
                print("两名玩家不能相同。")
                continue
            return first, second

    def _start_battle(self, game_type):
        pair = self._select_two_players()
        if pair is None:
            return
        player1, player2 = pair
        game_class = GomokuGame if game_type == "gomoku" else XiangqiGame
        game = game_class(player1, player2, self.db, self.config)
        game.run()

    def restore_game(self, row):
        player1 = self.players.get_player(row["player1_id"]) or Player(
            row["player1_id"], self.db.get_player_name(row["player1_id"])
        )
        player2 = self.players.get_player(row["player2_id"]) or Player(
            row["player2_id"], self.db.get_player_name(row["player2_id"])
        )
        game_class = GomokuGame if row["game_type"] == "gomoku" else XiangqiGame
        game = game_class(player1, player2, self.db, self.config)
        game.game_id = row["game_id"]
        game.start_time = row["start_time"]
        tokens = row["move_sequence"].split()
        game.load_moves(tokens)
        if game.finished:
            game._finish(game.winner, game.result)
        return game

    def continue_battle(self):
        games = self.db.get_games(status="in_progress")
        if not games:
            print("没有可以继续的未完成对局。")
            return
        print(f"\n{'No.':>4} {'ID':>5} {'Type':<8} {'Player1':<12} {'Player2':<12} {'Moves':>5} {'Start':<17}")
        for index, row in enumerate(games, 1):
            moves = len(row["move_sequence"].split())
            print(
                f"{index:>4} {row['game_id']:>5} {GAME_NAMES.get(row['game_type'], row['game_type']):<8} "
                f"{self._player_name(row['player1_id']):<12} {self._player_name(row['player2_id']):<12} "
                f"{moves:>5} {_format_time(row['start_time']):<17}"
            )
        index = self._read_int(0, len(games), "选择对局编号(0返回): ")
        if index == 0:
            return
        try:
            game = self.restore_game(games[index - 1])
        except ValueError as exc:
            print(f"恢复失败：{exc}")
            return
        game.run()

    # ---------- history ----------
    def view_history(self):
        games = self.db.get_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print(
            f"\n{'ID':>4} {'Type':<8} {'Player1':<12} {'Player2':<12} {'Start':<17} {'End':<17} "
            f"{'Moves':>5} {'Result':<9} {'Winner':<12} {'Status':<11}"
        )
        for g in games:
            winner = self._player_name(g["winner_id"]) if g["winner_id"] else "-"
            print(
                f"{g['game_id']:>4} {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                f"{self._player_name(g['player1_id']):<12} {self._player_name(g['player2_id']):<12} "
                f"{_format_time(g['start_time']):<17} {_format_time(g['end_time']):<17} "
                f"{g['total_moves']:>5} {g['result']:<9} {winner:<12} {g['status']:<11}"
            )
            if g["move_sequence"]:
                print(f"     moves: {g['move_sequence']}")

    # ---------- data analysis ----------
    def analysis_center(self):
        while True:
            print("\n=== Data Analysis Center ===")
            print("1. 7日对战频率排行 (Activity Ranking)")
            print("2. 胜率统计 (Win Rate)")
            print("3. 开局热力图与序列模式 (Opening Heatmap & Patterns)")
            print("4. 导出CSV (Export CSV)")
            print("0. 返回主菜单")
            choice = self._read_int(0, 4, "请选择: ")
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_heatmap()
            else:
                self._export_menu()

    def _ask_days(self):
        text = self._ask("统计天数(默认7): ")
        if not text:
            return 7
        if not text.isdigit() or int(text) <= 0:
            print("无效输入，请输入正整数。")
            return None
        return int(text)

    def _show_ranking(self):
        days = self._ask_days()
        if days is None:
            return
        ranking = self.analytics.get_activity_ranking(days)
        print(f"\n最近 {days} 天对战频率排行")
        if not ranking:
            print("暂无对战数据。")
            return
        print(f"{'Rank':>4}  {'Player':<16} {'Battles':>7}")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:>4}  {name:<16} {count:>7}")

    def _choose_player(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家档案。")
            return None
        self._list_players()
        player = self._pick_player(players, "选择玩家编号(0取消): ")
        return None if player is None else player.player_id

    def _show_win_rate(self):
        player_id = self._choose_player()
        if player_id is None:
            return
        print("\n-- 按游戏类型 --")
        for label, game_type in (("全部", None), ("五子棋", "gomoku"), ("中国象棋", "xiangqi")):
            rate = self.analytics.get_win_rate(player_id, game_type)
            print(f"{label}: 胜率 {rate:.1%}")
        for period, title in (("weekly", "按周"), ("monthly", "按月")):
            print(f"-- {title} --")
            rows = self.analytics.get_win_rate_by_period(player_id, period)
            if not rows:
                print("暂无数据")
            for label, rate, total in rows:
                print(f"{label}: 胜率 {rate:.1%} ({total} 场)")
        print("-- 按对手等级 --")
        for level, total, rate in self.analytics.get_win_rate_by_opponent_level(player_id):
            print(f"{level}: 胜率 {rate:.1%} ({total} 场)")

    def _show_heatmap(self):
        counts = self.analytics.build_opening_heatmap("gomoku")
        print(self.analytics.render_heatmap(counts))
        patterns = self.analytics.mine_sequence_patterns("gomoku")
        print("\n高频开局序列 (Top 10):")
        if not patterns:
            print("暂无满足支持度的序列。")
        for pattern, support in patterns[:10]:
            print(f"  {pattern}  (support={support})")

    def _export_menu(self):
        print("1. 活跃度排行 (Activity Ranking)")
        print("2. 胜率统计 (Win Rate)")
        print("3. 开局热力图 (Heatmap)")
        print("4. 高频序列模式 (Sequence Patterns)")
        print("0. 取消")
        choice = self._read_int(0, 4, "请选择导出类型: ")
        if choice == 0:
            return
        export_dir = os.path.join(os.getcwd(), "exports")
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if choice == 1:
            days = self._ask_days()
            if days is None:
                return
            path = os.path.join(export_dir, f"activity_{stamp}.csv")
            self.analytics.export_activity_csv(path, days)
        elif choice == 2:
            player_id = self._choose_player()
            if player_id is None:
                return
            path = os.path.join(export_dir, f"winrate_{stamp}.csv")
            self.analytics.export_win_rate_csv(path, player_id)
        elif choice == 3:
            path = os.path.join(export_dir, f"heatmap_{stamp}.csv")
            self.analytics.export_heatmap_csv(path, "gomoku")
        else:
            path = os.path.join(export_dir, f"patterns_{stamp}.csv")
            self.analytics.export_pattern_csv(path, "gomoku")
        print(f"已导出到: {path}")

    # ---------- configuration ----------
    def player_management(self):
        while True:
            print("\n=== Player Management ===")
            print("1. 查看玩家档案")
            print("2. 创建玩家")
            print("3. 删除玩家")
            print("0. 返回")
            choice = self._read_int(0, 3, "请选择: ")
            if choice == 0:
                return
            if choice == 1:
                if not self._list_players():
                    continue
            elif choice == 2:
                name = self._ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("玩家名称无效（不能为空，最多20个字符）。")
                    continue
                print(f"已创建玩家 {player.name} (ID {player.player_id})")
                if self.players.last_evicted:
                    print(f"档案已达上限，已自动移除最早的档案: {self.players.last_evicted}")
            else:
                self._list_players()
                player_id = self._ask("请输入要删除的玩家ID: ")
                if self.players.delete_player(player_id):
                    print("已删除该玩家档案。")
                else:
                    print("未找到该玩家ID。")

    def board_style_menu(self):
        print(f"\n当前棋盘样式: {self.config.get_board_style()}")
        print("1. compact 紧凑")
        print("2. standard 标准")
        print("3. expanded 扩展")
        print("0. 返回")
        choice = self._read_int(0, 3, "请选择: ")
        if choice == 0:
            return
        style = STYLE_CHOICES[choice]
        if style not in BOARD_STYLES:
            print("无效的样式。")
            return
        self.config.set_board_style(style)
        print(f"棋盘样式已切换为 {style}。")

    def clear_all_data(self):
        print("警告：将清空所有对局记录、玩家档案与系统配置。")
        if self._ask("输入 YES 确认清空: ") != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已恢复默认状态。")
