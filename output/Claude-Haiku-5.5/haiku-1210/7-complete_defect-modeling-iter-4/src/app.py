"""Command line lobby: main menu, battle selection, history, analysis and configuration."""
import os
from datetime import datetime

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager, Player
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, DISPLAY_STYLES

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data_store")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battles.db")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULT_EXPORT_NAME = "analysis_report.csv"

ERR_MENU = "输入无效，请输入菜单中列出的选项编号。"
GAME_CLASSES = {"1": GomokuGame, "2": XiangqiGame}


def read_choice(prompt, options, error_message=ERR_MENU):
    """Repeatedly read input until it matches one of the allowed options."""
    while True:
        text = input(prompt).strip().lower()
        if text in options:
            return text
        print(error_message)


def fmt_time(ts):
    if ts is None:
        return "-"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


class Application:
    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=CONFIG_PATH):
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.config_path = config_path
        self.config = ConfigManager()
        self.config.load_from_file(config_path)
        self.db = DatabaseManager(db_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------ main loop
    def run(self):
        print("=== Board Game Battle & Data Statistics System ===")
        self._show_unfinished_notice()
        try:
            while True:
                self._print_main_menu()
                choice = read_choice("请选择功能: ", ["1", "2", "3", "4", "5", "c"])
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
                elif choice == "c":
                    self.system_configuration()
        except (KeyboardInterrupt, EOFError):
            print("\n检测到中断，正在保存数据...")
        finally:
            self.config.save_to_file(self.config_path)
            self.db.close()

    def _print_main_menu(self):
        print("\n==== Main Menu ====")
        print("1. Start New Battle")
        print("2. Continue Battle")
        print("3. View Historical Data")
        print("4. Data Analysis Center")
        print("5. Exit System")
        print("(Type 'c' for System Configuration)")

    def _show_unfinished_notice(self):
        count = len(self.db.list_unfinished_games())
        if count:
            print(f"发现 {count} 场未完成的对局，可通过 Continue Battle 继续。")

    # ------------------------------------------------------------ battles
    def start_new_battle(self):
        print("Select game type:\n 1. Gomoku\n 2. Chinese Chess (Xiangqi)\n 0. Back")
        choice = read_choice("> ", ["0", "1", "2"])
        if choice == "0":
            return
        player1 = self._select_player("Select Player 1")
        if player1 is None:
            return
        player2 = self._select_player("Select Player 2", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[choice](player1, player2, self.db, self.config)
        game.run()
        self._after_game(game)

    def continue_battle(self):
        rows = self.db.list_unfinished_games()
        if not rows:
            print("没有未完成的对局。")
            return
        print("Unfinished battles:")
        for idx, row in enumerate(rows, 1):
            count = len(self.db.load_active_moves(row["game_id"]))
            print(f" {idx}. [#{row['game_id']}] {row['game_type']}: "
                  f"{row['player1_name']} vs {row['player2_name']} | "
                  f"moves={count} | started {fmt_time(row['start_time'])}")
        print(" 0. Back")
        text = read_choice("Select battle number: ",
                           [str(i) for i in range(0, len(rows) + 1)],
                           "输入无效，请输入列表中的编号。")
        if text == "0":
            return
        row = rows[int(text) - 1]
        player1 = self.players.get_player(row["player1_id"]) or Player(row["player1_id"], row["player1_name"])
        player2 = self.players.get_player(row["player2_id"]) or Player(row["player2_id"], row["player2_name"])
        game = GAME_CLASSES.get("1" if row["game_type"] == "gomoku" else "2")(
            player1, player2, self.db, self.config)
        moves = self.db.load_active_moves(row["game_id"])
        try:
            game.restore_session(row["game_id"], row["start_time"], moves)
        except ValueError as exc:
            print(f"恢复对局失败：{exc}")
            return
        print("对局已恢复。")
        game.run()
        self._after_game(game)

    def _after_game(self, game):
        if game.finished:
            print(f"对局结束：{game.describe_result()}")
        else:
            print("对局已保存，可在 Continue Battle 中继续。")

    def _select_player(self, title, exclude_id=None, allow_new=True):
        while True:
            players = self.players.list_players()
            print(f"\n{title}")
            for idx, p in enumerate(players, 1):
                print(f" {idx}. {p.name} ({p.player_id})")
            if allow_new:
                print(" N. Create new player")
            print(" 0. Cancel")
            text = input("> ").strip().lower()
            if text == "0":
                return None
            if text == "n" and allow_new:
                player = self._create_player_interactive()
                if player is not None and player.player_id != exclude_id:
                    return player
                continue
            if text.isdigit() and 1 <= int(text) <= len(players):
                player = players[int(text) - 1]
                if player.player_id == exclude_id:
                    print("不能选择同一位玩家作为对手。")
                    continue
                return player
            print("输入无效，请输入列表中的编号。")

    def _create_player_interactive(self):
        name = input("Enter new player name (max 20 chars): ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、过长或已存在。")
        else:
            print(f"玩家 {player.name} 创建成功，ID: {player.player_id}")
        return player

    # ------------------------------------------------------------ history
    def view_history(self):
        rows = self.db.list_battles()
        if not rows:
            print("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.players.list_players()}
        print(f"{'ID':>4}  {'Type':<9}{'Player 1':<14}{'Player 2':<14}{'Start':<17}"
              f"{'Moves':>6}  {'Result':<26}{'Status':<12}{'Key moves'}")
        for r in rows:
            if r["status"] == "finished":
                if r["winner_id"]:
                    result = f"{names.get(r['winner_id'], r['winner_id'])} wins"
                else:
                    result = "Draw"
            else:
                result = "-"
            print(f"{r['game_id']:>4}  {r['game_type']:<9}{r['player1_name']:<14}"
                  f"{r['player2_name']:<14}{fmt_time(r['start_time']):<17}"
                  f"{r['total_moves']:>6}  {result:<26}{r['status']:<12}"
                  f"{r['key_move_sequence']}")

    # ------------------------------------------------------------ analysis
    def analysis_center(self):
        while True:
            print("\n==== Data Analysis Center ====")
            print("1. 7-Day Battle Frequency Ranking")
            print("2. Win Rate Statistics")
            print("3. Move Sequence Mining & Opening Heatmap")
            print("4. Export Analysis to CSV")
            print("0. Back")
            choice = read_choice("> ", ["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_sequences_and_heatmap()
            elif choice == "4":
                self._export_csv()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近 7 天没有对局记录。")
            return
        print("Rank  Player                    Battles (last 7 days)")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:>4}  {name:<25} {count}")

    def _show_win_rates(self):
        player = self._select_player("Select player for win-rate statistics", allow_new=False)
        if player is None:
            return
        pid = player.player_id
        print(f"\nWin rate statistics for {player.name}:")
        print(f"  Overall: {self.analytics.get_win_rate(pid):.1%}")
        for gt in ("gomoku", "xiangqi"):
            print(f"  {gt}: {self.analytics.get_win_rate(pid, gt):.1%}")
        for period in ("weekly", "monthly"):
            print(f"  By {period} period:")
            stats = self.analytics.get_win_rate_by_period(pid, period)
            if not stats:
                print("    (no finished battles)")
            for label, rate, games in stats:
                print(f"    {label}: {rate:.1%} ({games} battles)")
        print("  By opponent level:")
        for level, (games, rate) in self.analytics.get_win_rate_by_opponent_level(pid).items():
            print(f"    {level}: {rate:.1%} ({games} battles)")

    def _show_sequences_and_heatmap(self):
        print("Select game type:\n 1. Gomoku\n 2. Chinese Chess (Xiangqi)\n 0. Back")
        choice = read_choice("> ", ["0", "1", "2"])
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        patterns = self.analytics.mine_move_sequences(game_type)
        print("\nHigh-frequency move sequences (top 10):")
        if not patterns:
            print("  (not enough finished battles)")
        for seq, support in patterns[:10]:
            print(f"  {seq}  support={support}")
        print()
        print(self.analytics.build_opening_heatmap(game_type))

    def _export_csv(self):
        default_path = os.path.join(DATA_DIR, DEFAULT_EXPORT_NAME)
        text = input(f"Export path [{default_path}]: ").strip()
        path = text or default_path
        try:
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            rows = self.analytics.export_analysis_csv(path)
            print(f"导出完成：{path}（{rows} 行）")
        except OSError as exc:
            print(f"导出失败：{exc}")

    # ------------------------------------------------------------ configuration
    def system_configuration(self):
        while True:
            print("\n==== System Configuration ====")
            print("1. Manage Players")
            print(f"2. Board Display Style (current: {self.config.get_display_style()})")
            print("3. Clear All System Data")
            print("0. Back")
            choice = read_choice("> ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._change_display_style()
            elif choice == "3":
                self._clear_all_data()

    def _manage_players(self):
        while True:
            print("\n-- Player Management --")
            print("1. List players\n2. Create player\n3. Delete player\n0. Back")
            choice = read_choice("> ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                players = self.players.list_players()
                self._print_players(players)
            elif choice == "2":
                self._create_player_interactive()
            elif choice == "3":
                players = self.players.list_players()
                if not players:
                    print("当前没有玩家。")
                    continue
                self._print_players(players)
                text = input("Enter number of player to delete (0 to cancel): ").strip()
                if not text.isdigit() or not 0 <= int(text) <= len(players):
                    print("输入无效，请输入列表中的编号。")
                    continue
                if text == "0":
                    print("已取消。")
                    continue
                target = players[int(text) - 1]
                if self.players.delete_player(target.player_id):
                    print(f"玩家 {target.name} 已删除。")
                else:
                    print("删除失败。")

    def _print_players(self, players):
        if not players:
            print("(no players)")
            return
        for idx, p in enumerate(players, 1):
            print(f" {idx}. {p.name} ({p.player_id}) created {fmt_time(p.created_at)}")

    def _change_display_style(self):
        print("Display styles:\n 1. compact\n 2. standard\n 3. expanded\n 0. Back")
        choice = read_choice("> ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        style = list(DISPLAY_STYLES)[int(choice) - 1]
        self.config.set_display_style(style)
        print(f"棋盘显示模式已切换为 {style}。")

    def _clear_all_data(self):
        text = input("This will delete ALL players and battles. Type YES to confirm: ").strip()
        if text != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认设置。")
