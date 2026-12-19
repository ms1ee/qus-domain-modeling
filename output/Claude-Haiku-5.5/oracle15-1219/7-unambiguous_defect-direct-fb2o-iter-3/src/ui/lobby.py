"""Command line lobby: main menu, battles, history, analysis and system configuration."""
import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES
from utils.paths import data_dir

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "Gomoku", "xiangqi": "Chinese Chess"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
MAIN_MENU = (
    "1. Start New Battle",
    "2. Continue Battle",
    "3. View Historical Data",
    "4. Data Analysis Center",
    "5. Exit System",
)


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


class Lobby:
    """Text-based main menu driving all system features."""

    def __init__(self, db_manager, config_manager, input_func=input, output_func=print):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self._input = input_func
        self._out = output_func

    # --------------------------------------------------------------- helpers
    def _ask(self, prompt):
        return self._input(prompt).strip()

    def _say(self, text=""):
        self._out(text)

    def _error(self, text):
        self._out(f"输入错误：{text}")

    def _name(self, player_id):
        player = self.players.get_player(player_id)
        return player.name if player else f"#{player_id}"

    # ------------------------------------------------------------ main loop
    def run(self):
        self._say("=== 棋类对战与数据统计系统 / Board Game Battle & Statistics System ===")
        self._notify_unfinished()
        try:
            self._main_loop()
        except EOFError:
            self._say("\n输入结束，系统退出。")

    def _notify_unfinished(self):
        count = len(self.db.get_unfinished_games())
        if count:
            self._say(f"检测到 {count} 场未完成的对局，可通过 Continue Battle 继续。")

    def _main_loop(self):
        while True:
            self._say()
            for item in MAIN_MENU:
                self._say(item)
            choice = self._ask("Select an option (1-5, or C for system configuration): ")
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                self._say("感谢使用，再见！")
                return
            elif choice.lower() == "c":
                self.system_config_menu()
            else:
                self._error("请输入 1 到 5 之间的数字（或输入 C 进入系统配置）。")

    # --------------------------------------------------------------- battles
    def start_new_battle(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        player1 = self._choose_player("Player 1 (Black / Red, moves first)")
        if player1 is None:
            return
        player2 = self._choose_player("Player 2 (White / Black)", exclude=player1)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self._play(game)

    def _choose_game_type(self):
        self._say("1. Gomoku (15x15)")
        self._say("2. Chinese Chess (9x10)")
        self._say("0. Back")
        choice = self._ask("Select game: ")
        if choice == "0":
            return None
        mapping = {"1": "gomoku", "2": "xiangqi"}
        if choice not in mapping:
            self._error("请输入 0、1 或 2。")
            return None
        return mapping[choice]

    def _choose_player(self, label, exclude=None):
        while True:
            self._say(f"--- {label} ---")
            players = self.players.list_players()
            if not players:
                self._say("  (no players yet)")
            for player in players:
                self._say(f"  [{player.player_id}] {player.name}")
            choice = self._ask("Enter player ID, 'n' to create a new player, or 0 to cancel: ")
            if choice == "0":
                return None
            if choice.lower() == "n":
                name = self._ask("Enter new player name: ")
                player = self.players.create_player(name)
                if player is None:
                    self._error("无法创建玩家（名称无效、名称重复或玩家数量已达上限）。")
                    continue
                self._say(f"Player created: [{player.player_id}] {player.name}")
                return player
            if choice.isdigit():
                player = self.players.get_player(int(choice))
                if player is None:
                    self._error("玩家ID不存在。")
                    continue
                if exclude is not None and player.player_id == exclude.player_id:
                    self._error("两名玩家不能是同一人。")
                    continue
                return player
            self._error("请输入玩家ID、n 或 0。")

    def _play(self, game):
        try:
            result = game.run()
        except KeyboardInterrupt:
            game.suspend()
            self._say("\n对局已保存，可稍后通过 Continue Battle 继续。")
            return
        if result == "suspended":
            self._say("对局已保存，可通过 Continue Battle 继续。")

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            self._say("没有未完成的对局。")
            return
        self._say("--- Unfinished battles ---")
        for rec in unfinished:
            self._say(f"  [{rec['game_id']}] {GAME_LABELS.get(rec['game_type'], rec['game_type'])} | "
                      f"{self._name(rec['player1_id'])} vs {self._name(rec['player2_id'])} | "
                      f"moves: {rec['total_moves']} | started: {_fmt_time(rec['start_time'])}")
        choice = self._ask("Enter game ID to resume, or 0 to cancel: ")
        if choice == "0":
            return
        record = next((r for r in unfinished if str(r["game_id"]) == choice), None)
        if record is None:
            self._error("未找到该对局编号。")
            return
        game = self._restore_game(record)
        if game is not None:
            self._play(game)

    def _restore_game(self, record):
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        game_class = GAME_CLASSES.get(record["game_type"])
        if player1 is None or player2 is None or game_class is None:
            self._error("对局信息不完整，无法恢复。")
            return None
        game = game_class(player1, player2, self.db, self.config)
        game.game_id = record["game_id"]
        game.start_time = record["start_time"]
        tokens = record["move_sequence"].split()
        try:
            game.restore(tokens)
        except ValueError as exc:
            self._error(f"对局数据损坏，无法恢复：{exc}")
            return None
        self._say(f"已恢复对局 {record['game_id']}，共 {len(tokens)} 步。")
        return game

    # --------------------------------------------------------------- history
    def view_history(self):
        games = self.db.list_games()
        if not games:
            self._say("暂无历史对局记录。")
            return
        self._say(f"{'ID':>4} {'Type':<14} {'Player 1':<14} {'Player 2':<14} "
                  f"{'Moves':>5} {'Result':<22} {'Start':<17} {'End':<17}")
        for g in games:
            if g["status"] != "finished":
                result = "ongoing"
            elif g["winner_id"] is None:
                result = "draw"
            else:
                result = f"winner: {self._name(g['winner_id'])}"
            self._say(f"{g['game_id']:>4} {GAME_LABELS.get(g['game_type'], g['game_type']):<14} "
                      f"{self._name(g['player1_id']):<14} {self._name(g['player2_id']):<14} "
                      f"{g['total_moves']:>5} {result:<22} {_fmt_time(g['start_time']):<17} "
                      f"{_fmt_time(g['end_time']):<17}")
        self._say(f"Moves recorded: sequence stored per battle (total {len(games)} battles).")

    # -------------------------------------------------------------- analysis
    def analysis_center(self):
        while True:
            self._say()
            self._say("--- Data Analysis Center ---")
            self._say("1. 7-day battle frequency ranking")
            self._say("2. Win rate statistics")
            self._say("3. Opening behaviour analysis (sequence mining & heatmap)")
            self._say("4. Export analysis to CSV")
            self._say("0. Back")
            choice = self._ask("Select: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_opening()
            elif choice == "4":
                self._export()
            else:
                self._error("请输入 0 到 4 之间的数字。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self._say("最近7天没有对战记录。")
            return
        self._say("Rank  Player               Battles (last 7 days)")
        for index, (name, count) in enumerate(ranking, 1):
            self._say(f"{index:>4}  {name:<20} {count}")

    def _show_win_rates(self):
        player_id_text = self._ask("Enter player ID: ")
        if not player_id_text.isdigit() or self.players.get_player(int(player_id_text)) is None:
            self._error("玩家ID不存在。")
            return
        player_id = int(player_id_text)
        self._say("Game type: 1. all  2. gomoku  3. xiangqi")
        game_type = {"1": None, "2": "gomoku", "3": "xiangqi"}.get(self._ask("Select: "))
        if game_type is None and False:
            return
        rate = self.analytics.get_win_rate(player_id, game_type)
        self._say(f"Overall win rate: {rate:.2%}")
        self._say("Period: 1. weekly  2. monthly")
        period = {"1": "weekly", "2": "monthly"}.get(self._ask("Select: "), "weekly")
        for key, value in self.analytics.get_win_rate_by_period(player_id, period, game_type).items():
            self._say(f"  {key}: {value:.2%}")
        self._say("By opponent level:")
        for level, value in self.analytics.get_win_rate_by_opponent_level(player_id, game_type).items():
            self._say(f"  {level}: {value:.2%}")

    def _show_opening(self):
        patterns = self.analytics.get_frequent_opening_sequences(min_support=2, max_length=3)
        self._say("Frequent opening move sequences (top 10):")
        if not patterns:
            self._say("  (not enough gomoku data)")
        for pattern, support in patterns[:10]:
            self._say(f"  {' -> '.join(pattern)}  (support: {support})")
        self._say(self.analytics.render_heatmap(self.analytics.get_opening_heatmap()))

    def _export(self):
        default_path = os.path.join(data_dir(), "analysis_export.csv")
        path = self._ask(f"Export path [{default_path}]: ") or default_path
        try:
            written = self.analytics.export_csv(path)
        except OSError as exc:
            self._error(f"导出失败：{exc}")
            return
        self._say(f"分析结果已导出到：{written}")

    # ----------------------------------------------------------------- config
    def system_config_menu(self):
        while True:
            self._say()
            self._say("--- System Configuration ---")
            self._say(f"1. Board display style (current: {self.config.get_board_style()})")
            self._say("2. Player management")
            self._say("3. Clear all system data")
            self._say("0. Back")
            choice = self._ask("Select: ")
            if choice == "0":
                return
            if choice == "1":
                self._say("1. compact  2. standard  3. expanded")
                style = STYLE_CHOICES.get(self._ask("Select style: "))
                if style is None or style not in BOARD_STYLES:
                    self._error("请输入 1、2 或 3。")
                    continue
                self.config.set_board_style(style)
                self._say(f"Board style set to {style}.")
            elif choice == "2":
                self._player_management()
            elif choice == "3":
                confirm = self._ask("This deletes ALL battles and players. Type YES to confirm: ")
                if confirm == "YES":
                    self.db.clear_all_data()
                    self.config.reset_to_defaults()
                    self._say("All system data has been cleared and settings restored to default.")
                else:
                    self._say("Cancelled.")
            else:
                self._error("请输入 0 到 3 之间的数字。")

    def _player_management(self):
        while True:
            self._say("--- Players ---")
            for player in self.players.list_players():
                self._say(f"  [{player.player_id}] {player.name}")
            self._say("1. Create player  2. Delete player  0. Back")
            choice = self._ask("Select: ")
            if choice == "0":
                return
            if choice == "1":
                player = self.players.create_player(self._ask("Player name: "))
                if player is None:
                    self._error("无法创建玩家（名称无效、名称重复或玩家数量已达上限）。")
                else:
                    self._say(f"Player created: [{player.player_id}] {player.name}")
            elif choice == "2":
                pid = self._ask("Player ID to delete: ")
                if not pid.isdigit() or not self.players.delete_player(int(pid)):
                    self._error("删除失败：玩家不存在或仍有进行中的对局。")
                else:
                    self._say("Player deleted.")
            else:
                self._error("请输入 0、1 或 2。")
