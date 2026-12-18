"""Entry point: command line lobby for board game battles and data statistics."""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.gomoku import GomokuGame  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from game.xiangqi import XiangqiGame  # noqa: E402
from utils.config import ConfigManager  # noqa: E402

DB_PATH = os.path.join("data", "battles.db")
CONFIG_PATH = os.path.join("data", "system_config.json")
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "Gomoku", "xiangqi": "Chinese Chess"}
MENU_ITEMS = [
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
]


def fmt_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class Lobby:
    """Main menu and navigation for the whole system."""

    def __init__(self, db_path=DB_PATH, config_path=CONFIG_PATH):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager(config_path)
        self.players = PlayerManager(self.db, self.config.max_player_profiles)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------ helpers
    def _read_index(self, prompt, count):
        """Read a 1-based index. Returns None when the user cancels (blank or 0)."""
        while True:
            text = input(prompt).strip()
            if text in ("", "0"):
                return None
            if text.isdigit() and 1 <= int(text) <= count:
                return int(text)
            print(f"输入错误：请输入 1 至 {count} 之间的数字（0 返回）。")

    def _pick_player(self, title, players, exclude_id=None):
        candidates = [p for p in players if p.player_id != exclude_id]
        print(title)
        for index, player in enumerate(candidates, 1):
            print(f"  {index}. {player.name} ({player.player_id})")
        index = self._read_index("请选择编号: ", len(candidates))
        return None if index is None else candidates[index - 1]

    def _name_of(self, player_id):
        player = self.players.get_player(player_id)
        return player.name if player else str(player_id)

    def show_menu(self):
        print("\n==== Command Line Board Game Battle System ====")
        for index, item in enumerate(MENU_ITEMS, 1):
            print(f"{index}. {item}")
        print("c. System Configuration")

    # --------------------------------------------------------------- run
    def run(self):
        recovered = self.db.recover_interrupted_games()
        if recovered:
            print(f"检测到 {recovered} 场异常中断的对局，已保存为可继续状态。")
        while True:
            self.show_menu()
            choice = input("请选择功能编号 (1-5): ").strip().lower()
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                self.exit_system()
                break
            elif choice == "c":
                self.system_configuration()
            else:
                print("输入错误：请输入 1-5 之间的数字（或 c 进入系统配置）。")
        self.db.close()

    def exit_system(self):
        self.db.recover_interrupted_games()
        self.config.record_exit_time()
        print("感谢使用，再见！")

    # ------------------------------------------------------- battles
    def _report(self, game, result):
        if result == "finished":
            if game.winner is not None:
                print(f"对局结束，胜者: {game.winner.name}")
            else:
                print("对局结束，平局。")
        else:
            print("对局已保存，返回主菜单。")

    def start_new_battle(self):
        print("请选择对局类型: 1. 五子棋 (Gomoku)  2. 中国象棋 (Chinese Chess)")
        index = self._read_index("请选择: ", 2)
        if index is None:
            return
        game_type = "gomoku" if index == 1 else "xiangqi"
        players = self.players.list_players()
        if len(players) < 2:
            print("玩家不足两人：请先在系统配置中创建至少两名玩家。")
            return
        first = self._pick_player("选择玩家一（五子棋为黑方 / 象棋为红方，先手）:", players)
        if first is None:
            return
        second = self._pick_player("选择玩家二:", players, exclude_id=first.player_id)
        if second is None:
            return
        game = GAME_CLASSES[game_type](first, second, self.db, self.config)
        result = game.run()
        self._report(game, result)

    def continue_battle(self):
        suspended = self.db.list_games(status="suspended")
        if not suspended:
            print("没有可继续的对局。")
            return
        print("可继续的对局:")
        for index, record in enumerate(suspended, 1):
            print(f"  {index}. [{record['game_id']}] {GAME_NAMES.get(record['game_type'])} "
                  f"{self._name_of(record['player1_id'])} vs {self._name_of(record['player2_id'])} "
                  f"moves={record['total_moves']} started={fmt_time(record['start_time'])}")
        index = self._read_index("请选择要继续的对局编号: ", len(suspended))
        if index is None:
            return
        record = suspended[index - 1]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据缺失，无法继续。")
            return
        game_class = GAME_CLASSES[record["game_type"]]
        game = game_class(player1, player2, self.db, self.config)
        game.game_id = record["game_id"]
        sequence = record["move_sequence"] or ""
        try:
            game.load_moves([t for t in sequence.split(";") if t])
        except ValueError as error:
            print(f"对局数据损坏，无法恢复：{error}")
            return
        self.db.resume_game(record["game_id"])
        game.status = "ready"
        result = game.run()
        self._report(game, result)

    # ------------------------------------------------------- history
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print(f"{'ID':>4} {'Type':<12} {'Status':<10} {'Player 1':<14} {'Player 2':<14} "
              f"{'Moves':>5} {'Winner':<14} {'Start':<19} {'End':<19}")
        for g in games:
            winner = self._name_of(g["winner_id"]) if g["winner_id"] else "-"
            print(f"{g['game_id']:>4} {GAME_NAMES.get(g['game_type'], g['game_type']):<12} "
                  f"{g['status']:<10} {self._name_of(g['player1_id']):<14} "
                  f"{self._name_of(g['player2_id']):<14} {g['total_moves']:>5} {winner:<14} "
                  f"{fmt_time(g['start_time']):<19} {fmt_time(g['end_time']):<19}")
        raw = input("输入对局 ID 查看详情（回车返回）: ").strip()
        if not raw.isdigit():
            return
        game = self.db.get_game(int(raw))
        if game is None:
            print("未找到该对局。")
            return
        print(f"对局 {game['game_id']} 走子序列: {game['move_sequence'] or '(none)'}")
        for log in self.db.get_operation_logs(game["game_id"]):
            print(f"  [{fmt_time(log['timestamp'])}] {log['operation_type']}: {log['detail']}")

    # ------------------------------------------------------- analysis
    def analysis_center(self):
        while True:
            print("\n== Data Analysis Center ==")
            print("1. 7-Day Battle Frequency Ranking")
            print("2. Win Rate Statistics")
            print("3. Opening Heatmap & Move Sequence Patterns")
            print("4. Export Analysis to CSV")
            print("0. Back")
            choice = input("请选择: ").strip()
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export()
            elif choice == "0":
                return
            else:
                print("输入错误：请输入 0-4 之间的数字。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        print("7-day battle frequency ranking:")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  {rank}. {name}  battles={count}")

    def _show_win_rates(self):
        print("Game type: 1. All  2. Gomoku  3. Chinese Chess")
        index = self._read_index("请选择: ", 3)
        if index is None:
            return
        game_type = {1: None, 2: "gomoku", 3: "xiangqi"}[index]
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        print("Player:")
        for number, player in enumerate(players, 1):
            print(f"  {number}. {player.name}")
        index = self._read_index("请选择: ", len(players))
        if index is None:
            return
        player = players[index - 1]
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} overall win rate: {rate:.2%}")
        for period_type in ("weekly", "monthly"):
            print(f"-- {period_type} win rates --")
            for item in self.analytics.get_win_rate_by_period(game_type, period_type, player.player_id):
                print(f"  {item['period']}: {item['win_rate']:.2%} ({item['games']} games)")
        print("-- win rate by opponent level --")
        for level, value in self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type).items():
            print(f"  {level}: {value:.2%}")

    def _show_heatmap(self):
        print("Game type: 1. Gomoku  2. Chinese Chess")
        index = self._read_index("请选择: ", 2)
        if index is None:
            return
        game_type = "gomoku" if index == 1 else "xiangqi"
        print(self.analytics.build_opening_heatmap(game_type))
        patterns = self.analytics.mine_opening_sequences(game_type)
        print("Frequent opening sequences:")
        if not patterns:
            print("  (no patterns above support threshold)")
        for pattern in patterns[:20]:
            print(f"  {pattern['sequence']}  support={pattern['support']:.2%} "
                  f"frequency={pattern['frequency']}")

    def _export(self):
        path = input("导出文件路径 (默认 analysis_export.csv): ").strip() or "analysis_export.csv"
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        self.analytics.export_csv(path)
        print(f"分析结果已导出到: {path}")

    # ---------------------------------------------------- configuration
    def system_configuration(self):
        while True:
            print("\n== System Configuration ==")
            print("1. Manage Player Profiles")
            print(f"2. Board Display Style (current: {self.config.get_board_style()})")
            print("3. Clear All System Data")
            print("0. Back")
            choice = input("请选择: ").strip()
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._set_board_style()
            elif choice == "3":
                self._clear_all_data()
            elif choice == "0":
                return
            else:
                print("输入错误：请输入 0-3 之间的数字。")

    def _manage_players(self):
        print("1. Create player  2. Delete player  0. Back")
        choice = input("请选择: ").strip()
        if choice == "1":
            name = input("请输入玩家名称: ")
            player = self.players.create_player(name)
            if player:
                print(f"已创建玩家: {player.name} (ID: {player.player_id})")
            else:
                print("创建失败：名称为空或过长、名称重复，或已达到玩家上限。")
        elif choice == "2":
            players = self.players.list_players()
            if not players:
                print("暂无玩家。")
                return
            for number, player in enumerate(players, 1):
                print(f"  {number}. {player.name} ({player.player_id})")
            index = self._read_index("请选择要删除的玩家编号: ", len(players))
            if index is None:
                return
            target = players[index - 1]
            if input(f"确认删除玩家 {target.name}? (y/N): ").strip().lower() == "y":
                if self.players.delete_player(target.player_id):
                    print("玩家已删除。")
                else:
                    print("删除失败。")

    def _set_board_style(self):
        styles = ["compact", "standard", "expanded"]
        for number, style in enumerate(styles, 1):
            print(f"  {number}. {style}")
        index = self._read_index("请选择显示样式: ", len(styles))
        if index is None:
            return
        if self.config.set_board_style(styles[index - 1]):
            print(f"棋盘显示样式已切换为: {styles[index - 1]}")

    def _clear_all_data(self):
        text = input("此操作将清空所有对局、玩家和日志数据，输入 CONFIRM 确认: ").strip()
        if text != "CONFIRM":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，恢复默认设置。")


def main():
    try:
        lobby = Lobby()
        lobby.run()
    except (EOFError, KeyboardInterrupt):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
