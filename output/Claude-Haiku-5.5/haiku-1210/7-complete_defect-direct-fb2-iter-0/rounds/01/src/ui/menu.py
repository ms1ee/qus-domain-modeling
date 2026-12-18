"""Main menu, battle flow, history view, analysis center and system configuration."""
import os
import time

from data.analytics import AnalyticsCenter, render_heatmap
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import (
    DATA_DIR,
    DEFAULT_CONFIG_PATH,
    DEFAULT_DB_PATH,
    DISPLAY_STYLES,
    ConfigManager,
)

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋 Gomoku", "xiangqi": "中国象棋 Xiangqi"}
RESULT_NAMES = {"win": "Win", "forfeit": "Forfeit", "draw": "Draw"}
MENU_ITEMS = (
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
)


def fmt_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class MainMenu:
    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=DEFAULT_CONFIG_PATH):
        self.config_path = config_path
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager()
        self.config.load(config_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- top level -----
    def run(self):
        try:
            self._report_unfinished()
            while True:
                self._print_main_menu()
                choice = input("Select an option (1-5, or c for system configuration): ").strip()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    print("Goodbye.")
                    break
                elif choice.lower() == "c":
                    self.system_config()
                else:
                    print("输入无效，请输入 1-5 之间的数字。")
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")
        finally:
            self.config.set_last_exit_time(int(time.time()))
            self.config.save(self.config_path)
            self.db.close()

    def _report_unfinished(self):
        count = len(self.db.get_unfinished_games())
        if count:
            print(f"Found {count} unfinished battle(s) from a previous session. "
                  "Use option 2 to continue.")

    def _print_main_menu(self):
        print("\n==== Board Game Battle System ====")
        for index, item in enumerate(MENU_ITEMS, start=1):
            print(f"{index}. {item}")

    # ----- helpers -----
    def _ask_number(self, prompt, valid_choices):
        raw = input(prompt).strip()
        if raw in valid_choices:
            return raw
        print("输入无效，请重新选择。")
        return None

    def _create_player_interactive(self):
        name = input("New player name (1-16 characters, blank to cancel): ").strip()
        if not name:
            return None
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、超过长度限制或已存在。")
        else:
            print(f"Player created: ID {player.player_id} - {player.name}")
        return player

    def _select_player(self, label, exclude_id=None):
        while True:
            players = self.players.list_players()
            if not players:
                print("No players registered yet.")
                player = self._create_player_interactive()
                if player is None:
                    return None
                if exclude_id is None or player.player_id != exclude_id:
                    return player
                continue
            print("Registered players:")
            for player in players:
                print(f"  [{player.player_id}] {player.name}")
            raw = input(f"Choose {label} by ID (n = new player, b = back): ").strip().lower()
            if raw == "b":
                return None
            if raw == "n":
                player = self._create_player_interactive()
                if player is not None and player.player_id != exclude_id:
                    return player
                continue
            if not raw.isdigit():
                print("请输入有效的玩家编号。")
                continue
            player = self.players.get_player(int(raw))
            if player is None:
                print("玩家不存在，请重新选择。")
                continue
            if exclude_id is not None and player.player_id == exclude_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            return player

    def _play(self, game):
        try:
            result = game.run()
        except (KeyboardInterrupt, EOFError):
            game.suspend()
            result = "suspended"
        if result == "suspended":
            print("对局已保存，退出时将自动记录。")

    # ----- 1. start new battle -----
    def start_new_battle(self):
        print("\nSelect game type:")
        print("1. 五子棋 Gomoku")
        print("2. 中国象棋 Xiangqi")
        print("0. Back")
        choice = input("Choice: ").strip()
        if choice == "0":
            return
        game_type = {"1": "gomoku", "2": "xiangqi"}.get(choice)
        if game_type is None:
            print("输入无效，请输入 0-2 之间的数字。")
            return
        player1 = self._select_player("Player 1")
        if player1 is None:
            return
        player2 = self._select_player("Player 2", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self._play(game)

    # ----- 2. continue battle -----
    def continue_battle(self):
        games = self.db.get_unfinished_games()
        if not games:
            print("No unfinished battles to continue.")
            return
        print("\nUnfinished battles:")
        for index, record in enumerate(games, start=1):
            names = self._player_names()
            print(f"{index}. #{record['id']} {GAME_NAMES.get(record['game_type'], record['game_type'])} "
                  f"{names.get(record['player1_id'], '?')} vs {names.get(record['player2_id'], '?')} "
                  f"moves={record['total_moves']} started={fmt_time(record['start_time'])}")
        raw = input("Select battle number (0 = back): ").strip()
        if raw == "0":
            return
        if not raw.isdigit() or not (1 <= int(raw) <= len(games)):
            print("输入无效，请输入列表中的编号。")
            return
        record = games[int(raw) - 1]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("玩家数据缺失，无法恢复该对局。")
            return
        game = GAME_CLASSES[record["game_type"]](player1, player2, self.db, self.config)
        tokens = record["move_sequence"].split()
        try:
            game.resume(record["id"], record["start_time"], tokens)
        except ValueError as error:
            print(f"恢复对局失败：{error}")
            return
        self._play(game)

    def _player_names(self):
        return {row["id"]: row["name"] for row in self.db.list_players()}

    # ----- 3. history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("No battle records yet.")
            return
        names = self._player_names()
        header = (f"{'ID':>4} {'Game':<10} {'Player1':<14} {'Player2':<14} {'Start':<17} "
                  f"{'End':<17} {'Moves':>5} {'Winner':<14} {'Result':<8} {'Status':<9}")
        print(header)
        print("-" * len(header))
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] else "-"
            result = RESULT_NAMES.get(g["result_type"], "-") if g["result_type"] else "-"
            print(f"{g['id']:>4} {g['game_type']:<10} {names.get(g['player1_id'], '?'):<14} "
                  f"{names.get(g['player2_id'], '?'):<14} {fmt_time(g['start_time']):<17} "
                  f"{fmt_time(g['end_time']):<17} {g['total_moves']:>5} {winner:<14} "
                  f"{result:<8} {g['status']:<9}")

    # ----- 4. analysis center -----
    def analysis_center(self):
        while True:
            print("\n-- Data Analysis Center --")
            print("1. 7-day battle frequency ranking")
            print("2. Win rate statistics")
            print("3. Opening heatmap & frequent sequences (Gomoku)")
            print("4. Export analysis to CSV")
            print("0. Back")
            choice = input("Choice: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_opening_analysis()
            elif choice == "4":
                self._export_csv()
            else:
                print("输入无效，请输入 0-4 之间的数字。")

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        print("Rank  Player               Battles (last 7 days)")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"{rank:>4}  {name:<20} {count}")
        if not ranking:
            print("No players registered.")

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            print("No players registered.")
            return
        for player in players:
            print(f"[{player.player_id}] {player.name}")
        raw = input("Player ID: ").strip()
        if not raw.isdigit() or self.players.get_player(int(raw)) is None:
            print("玩家不存在。")
            return
        player_id = int(raw)
        game_type = input("Game type (gomoku/xiangqi, blank = all): ").strip().lower() or None
        if game_type not in (None, "gomoku", "xiangqi"):
            print("输入无效，请输入 gomoku、xiangqi 或留空。")
            return
        print(f"Overall win rate: {self.analytics.get_win_rate(player_id, game_type):.2%}")
        for period in ("week", "month"):
            rates = self.analytics.get_win_rate_by_period(player_id, period, game_type)
            print(f"By {period}:")
            for label, rate in rates.items():
                print(f"  {label}: {rate:.2%}")
        levels = self.analytics.get_win_rate_by_opponent_level(player_id, game_type)
        print("By opponent level:")
        for level, rate in levels.items():
            print(f"  {level}: {rate:.2%}")

    def _show_opening_analysis(self):
        result = self.analytics.get_opening_heatmap()
        print(f"Analysed finished gomoku battles: {result['games']}")
        print(render_heatmap(result["grid"]))
        print("Frequent opening sequences (support = number of battles):")
        if not result["patterns"]:
            print("  No frequent sequences found yet.")
        for pattern, support in result["patterns"][:20]:
            print(f"  {' -> '.join(pattern)}  (support {support})")

    def _export_csv(self):
        default_path = os.path.join(DATA_DIR, "analysis_report.csv")
        raw = input(f"Output path (blank = {default_path}): ").strip()
        path = raw or default_path
        try:
            self.analytics.export_report_csv(path)
            print(f"Exported analysis report to {path}")
        except OSError as error:
            print(f"导出失败：{error}")

    # ----- 5. system configuration -----
    def system_config(self):
        while True:
            print("\n-- System Configuration --")
            print("1. Manage players")
            print("2. Board display style (current: "
                  f"{self.config.get_display_style()})")
            print("3. Clear all system data")
            print("0. Back")
            choice = input("Choice: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._change_display_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入无效，请输入 0-3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("Players:")
            for player in players:
                print(f"  [{player.player_id}] {player.name}")
            if not players:
                print("  (none)")
            print("1. Create player   2. Delete player   0. Back")
            choice = input("Choice: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._create_player_interactive()
            elif choice == "2":
                raw = input("Player ID to delete: ").strip()
                if not raw.isdigit():
                    print("请输入有效的玩家编号。")
                elif self.players.delete_player(int(raw)):
                    print("Player deleted.")
                else:
                    print("玩家不存在。")
            else:
                print("输入无效，请输入 0-2 之间的数字。")

    def _change_display_style(self):
        print("1. compact   2. standard   3. expanded")
        choice = input("Choice: ").strip()
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        style = mapping.get(choice)
        if style is None or style not in DISPLAY_STYLES:
            print("输入无效，请输入 1-3 之间的数字。")
            return
        self.config.set_display_style(style)
        print(f"Display style set to {style}.")

    def _clear_all_data(self):
        answer = input("This deletes all players and battle records. Type YES to confirm: ")
        if answer.strip() != "YES":
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("All system data cleared and settings restored to defaults.")
