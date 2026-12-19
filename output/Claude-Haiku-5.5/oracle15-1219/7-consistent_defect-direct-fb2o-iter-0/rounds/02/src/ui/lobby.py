"""Game lobby: main menu, battle flows, history view, analysis center and system configuration."""

from __future__ import annotations

import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import VALID_BOARD_STYLES


class Lobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- input helpers -----
    @staticmethod
    def _ask(prompt, valid=None):
        """Read input until it matches the valid options (if given)."""
        while True:
            try:
                text = input(prompt).strip()
            except EOFError:
                raise SystemExit(0)
            if valid is None or text in valid:
                return text
            print("输入无效，请输入有效的选项编号。")

    @staticmethod
    def _time_text(timestamp):
        if not timestamp:
            return "-"
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))

    def _player_name(self, player_id):
        return self.db.get_player_name(player_id)

    def _player_for(self, player_id):
        return self.players.get_player(player_id) or Player(player_id, self._player_name(player_id))

    # ----- main loop -----
    def run(self):
        self._show_recovery_notice()
        while True:
            print("\n========== Command Line Board Game Battle System ==========")
            print("1. Start New Battle")
            print("2. Continue Battle")
            print("3. View Historical Data")
            print("4. Data Analysis Center")
            print("5. Exit System")
            choice = self._ask("Please select an option (1-5): ", {"1", "2", "3", "4", "5"})
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            else:
                print("Thank you for using the system. Goodbye!")
                break

    def _show_recovery_notice(self):
        unfinished = self.db.get_games(status="in_progress")
        if unfinished:
            print(f"Detected {len(unfinished)} unfinished battle(s) from the last session. "
                  "Use 'Continue Battle' to resume them.")

    # ----- battles -----
    def start_new_battle(self):
        print("\n--- Start New Battle ---")
        print("1. Gomoku   2. Chinese Chess   3. System Configuration   0. Back")
        choice = self._ask("Select: ", {"0", "1", "2", "3"})
        if choice == "0":
            return
        if choice == "3":
            self.system_configuration()
            return
        player1 = self._select_player("Select Player 1 (Black / Red)", None)
        if player1 is None:
            return
        player2 = self._select_player("Select Player 2 (White / Black)", player1.player_id)
        if player2 is None:
            return
        if choice == "1":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.play()

    def _select_player(self, title, exclude_id):
        while True:
            profiles = self.players.list_players()
            if not profiles:
                print("No player profiles exist. Please create one.")
                return self._create_player_interactive()
            print(f"\n{title}")
            for profile in profiles:
                if profile.player_id != exclude_id:
                    print(f"  [{profile.player_id}] {profile.name}")
            print("  n. Create new player    0. Cancel")
            text = self._ask("Enter player ID: ")
            if text == "0":
                return None
            if text.lower() == "n":
                created = self._create_player_interactive()
                if created is None:
                    continue
                if created.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return created
            if text.isdigit():
                player = self.players.get_player(int(text))
                if player is None:
                    print("无效的玩家 ID。")
                    continue
                if player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入无效，请输入玩家 ID、n 或 0。")

    def _create_player_interactive(self):
        name = self._ask("Enter new player name: ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、名称已存在，或已达到 10 个玩家档案上限。")
        else:
            print(f"玩家创建成功：ID={player.player_id}, 名称={player.name}")
        return player

    def continue_battle(self):
        unfinished = self.db.get_games(status="in_progress")
        if not unfinished:
            print("没有未完成的对局。")
            return
        print("\n--- Unfinished Battles ---")
        for rec in unfinished:
            print(f"[{rec['game_id']}] {rec['game_type']} | "
                  f"{self._player_name(rec['player1_id'])} vs {self._player_name(rec['player2_id'])} | "
                  f"moves: {rec['total_moves']} | saved: {self._time_text(rec['updated_at'])}")
        print("0. Back")
        text = self._ask("Select battle ID to resume: ")
        if text == "0":
            return
        record = next((r for r in unfinished if str(r["game_id"]) == text), None)
        if record is None:
            print("无效的对局 ID。")
            return
        player1 = self._player_for(record["player1_id"])
        player2 = self._player_for(record["player2_id"])
        game_cls = GomokuGame if record["game_type"] == "gomoku" else XiangqiGame
        game = game_cls(player1, player2, self.db, self.config)
        game.game_id = record["game_id"]
        game.start_time = record["start_time"]
        tokens = [t for t in (record["move_sequence"] or "").split(";") if t]
        try:
            game.load_moves(tokens)
        except ValueError as exc:
            print(f"无法恢复对局：{exc}")
            return
        print(f"Resumed battle {record['game_id']} with {len(tokens)} saved move(s).")
        game.play()

    def view_history(self):
        games = self.db.get_games()
        if not games:
            print("No battle records yet.")
            return
        print("\n--- Historical Battle Records ---")
        header = (f"{'ID':>4} {'Type':<9} {'Player 1':<14} {'Player 2':<14} {'Start':<17} "
                  f"{'End':<17} {'Moves':>5} {'Winner':<14} {'Status':<11} Sequence")
        print(header)
        print("-" * len(header))
        for g in games:
            winner = self._player_name(g["winner_id"]) if g["winner_id"] else "-"
            sequence = g["move_sequence"] or ""
            if len(sequence) > 40:
                sequence = sequence[:37] + "..."
            print(f"{g['game_id']:>4} {g['game_type']:<9} {self._player_name(g['player1_id']):<14} "
                  f"{self._player_name(g['player2_id']):<14} {self._time_text(g['start_time']):<17} "
                  f"{self._time_text(g['end_time']):<17} {g['total_moves']:>5} {winner:<14} "
                  f"{g['status']:<11} {sequence}")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            print("\n--- Data Analysis Center ---")
            print("1. Player activity ranking (7-day sliding window)")
            print("2. Win rate statistics")
            print("3. Opening heatmap and frequent move sequences")
            print("4. Export analysis to CSV")
            print("0. Back")
            choice = self._ask("Select: ", {"0", "1", "2", "3", "4"})
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmap()
            else:
                self._export_csv()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n--- 7-Day Battle Frequency Ranking ---")
        if not ranking:
            print("No battles in the last 7 days.")
            return
        print(f"{'Rank':>4}  {'Player':<20} Battles")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:>4}  {name:<20} {count}")

    def _show_win_rates(self):
        pid_text = self._ask("Enter player ID: ")
        if not pid_text.isdigit() or self.players.get_player(int(pid_text)) is None:
            print("无效的玩家 ID。")
            return
        pid = int(pid_text)
        print("Game type: 0. All  1. Gomoku  2. Chinese Chess")
        gt_choice = self._ask("Select: ", {"0", "1", "2"})
        game_type = {"0": None, "1": "gomoku", "2": "xiangqi"}[gt_choice]
        name = self._player_name(pid)
        print(f"\n--- Win Rate: {name} ({game_type or 'all games'}) ---")
        print(f"Overall win rate: {self.analytics.get_win_rate(pid, game_type):.2%}")
        for period in ("weekly", "monthly"):
            print(f"{period.capitalize()} win rates:")
            rates = self.analytics.get_win_rate_by_period(pid, period, game_type)
            if not rates:
                print("  (no finished battles)")
            for key, rate in rates.items():
                print(f"  {key}: {rate:.2%}")
        print("Win rate by opponent level:")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(pid, game_type).items():
            print(f"  {level}: {rate:.2%}")

    def _show_heatmap(self):
        print("Game type: 1. Gomoku  2. Chinese Chess")
        choice = self._ask("Select: ", {"1", "2"})
        game_type = "gomoku" if choice == "1" else "xiangqi"
        print()
        print(self.analytics.render_heatmap(game_type))
        patterns = self.analytics.get_frequent_sequences(game_type, length=2, min_support=2, top_n=10)
        print("\nFrequent move sequences (length 2, support >= 2):")
        if not patterns:
            print("  (none)")
        for pattern, support in patterns:
            print(f"  {' -> '.join(pattern)}  support={support}")

    def _export_csv(self):
        default_path = os.path.join(self.config.data_dir, "analysis_export.csv")
        text = self._ask(f"Output file path (Enter for {default_path}): ")
        path = text or default_path
        try:
            self.analytics.export_csv(path)
        except OSError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"Analysis exported to {path}")

    # ----- system configuration -----
    def system_configuration(self):
        while True:
            print("\n--- System Configuration ---")
            print("1. Create player profile")
            print("2. Delete player profile")
            print("3. List player profiles")
            print(f"4. Board display style (current: {self.config.get_board_style()})")
            print("5. Clear all system data (reset to default)")
            print("0. Back")
            choice = self._ask("Select: ", {"0", "1", "2", "3", "4", "5"})
            if choice == "0":
                return
            if choice == "1":
                self._create_player_interactive()
            elif choice == "2":
                self._delete_player_interactive()
            elif choice == "3":
                self._list_players()
            elif choice == "4":
                self._change_board_style()
            else:
                self._clear_all_data()

    def _list_players(self):
        profiles = self.players.list_players()
        if not profiles:
            print("No player profiles.")
            return
        for profile in profiles:
            print(f"  [{profile.player_id}] {profile.name}")

    def _delete_player_interactive(self):
        self._list_players()
        text = self._ask("Enter player ID to delete (0 to cancel): ")
        if text == "0":
            return
        if not text.isdigit():
            print("无效的玩家 ID。")
            return
        if self.players.delete_player(int(text)):
            print("玩家档案已删除。")
        else:
            print("无效的玩家 ID。")

    def _change_board_style(self):
        print("1. compact   2. standard   3. expanded")
        choice = self._ask("Select style: ", {"1", "2", "3"})
        style = VALID_BOARD_STYLES[int(choice) - 1]
        self.config.set_board_style(style)
        print(f"Board display style set to {style}.")

    def _clear_all_data(self):
        text = self._ask("This will delete ALL players and battle records. Type YES to confirm: ")
        if text != "YES":
            print("操作已取消。")
            return
        self.db.clear_all()
        self.config.reset()
        print("All system data has been cleared and settings reverted to default.")
