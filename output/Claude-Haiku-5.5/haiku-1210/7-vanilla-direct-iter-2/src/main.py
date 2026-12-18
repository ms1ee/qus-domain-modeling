"""Entry point: command line board game battle and data statistics system."""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.database import DatabaseManager  # noqa: E402
from data.analytics import AnalyticsCenter, GAME_TYPE_LABELS  # noqa: E402
from game.player import Player, PlayerManager  # noqa: E402
from game.gomoku import GomokuGame  # noqa: E402
from game.xiangqi import XiangqiGame  # noqa: E402
from utils.config import ConfigManager  # noqa: E402
from utils.console import read_input  # noqa: E402

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "data", "game_records.db")
DEFAULT_EXPORT_DIR = os.path.join(PROJECT_ROOT, "data", "exports")
INVALID_INPUT = "输入无效，请输入菜单中列出的数字编号。"
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
RATE_TYPES = (None, "gomoku", "xiangqi")
RATE_TYPE_LABELS = {None: "全部", "gomoku": "五子棋", "xiangqi": "中国象棋"}


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class GameApp:
    """Top-level application controller with menus."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager()
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.running = True

    # ------------------------------------------------------------------
    # Main menu
    # ------------------------------------------------------------------
    def run(self):
        print("=" * 50)
        print("  棋类对战与数据统计系统")
        print("=" * 50)
        self._report_unfinished()
        while self.running:
            self._print_main_menu()
            choice = read_input("请输入功能编号: ").lower()
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                self.running = False
                print("感谢使用，再见！")
            elif choice == "c":
                self.system_config()
            else:
                print(INVALID_INPUT)
        self.db.close()

    def _print_main_menu(self):
        print("\n========== 游戏大厅 ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("（输入 C 进入系统设置）")

    def _report_unfinished(self):
        games = self.db.get_unfinished_games()
        if games:
            print(f"检测到 {len(games)} 局未完成的对局（上次退出时自动保存），"
                  "可选择“2. 继续对局”恢复。")

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    # ------------------------------------------------------------------
    # Battles
    # ------------------------------------------------------------------
    def _choose_game_type(self):
        print("\n请选择游戏类型:")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("0. 返回")
        while True:
            choice = read_input("请输入编号: ")
            if choice == "0":
                return None
            if choice == "1":
                return "gomoku"
            if choice == "2":
                return "xiangqi"
            print(INVALID_INPUT)

    def _create_player_interactive(self):
        name = read_input("请输入新玩家名称(1-20个字符): ")
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建失败：名称为空或超过20个字符、玩家数量已达上限(10人)、或名称已存在。")
            return None
        print(f"已创建玩家 {player.name}。")
        return player

    def _select_player(self, title, exclude=None):
        while True:
            players = self.player_manager.list_players()
            print(f"\n{title}:")
            if not players:
                print("  （暂无玩家，请先新建）")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} (ID {player.player_id})")
            print("  N. 新建玩家")
            print("  0. 取消")
            choice = read_input("请选择: ").lower()
            if choice == "0":
                return None
            if choice == "n":
                player = self._create_player_interactive()
                if player is not None:
                    return player
                continue
            if choice.isdigit() and 1 <= int(choice) <= len(players):
                player = players[int(choice) - 1]
                if exclude is not None and player.player_id == exclude.player_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print(INVALID_INPUT)

    def start_new_battle(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        player1 = self._select_player("请选择玩家一（五子棋执黑 / 象棋执红）")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家二", exclude=player1)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.run()
        print("已返回游戏大厅。")

    def _resolve_player(self, player_id):
        player = self.player_manager.get_player(player_id)
        if player is None:
            return Player(player_id, "已删除玩家")
        return player

    def continue_battle(self):
        games = self.db.get_unfinished_games()
        if not games:
            print("当前没有未完成的对局。")
            return
        print("\n未完成的对局:")
        for index, record in enumerate(games, 1):
            name1 = self._resolve_player(record["player1_id"]).name
            name2 = self._resolve_player(record["player2_id"]).name
            print(f"  {index}. [ID {record['game_id']}] "
                  f"{GAME_TYPE_LABELS.get(record['game_type'], record['game_type'])} "
                  f"{name1} vs {name2} 已走 {record['total_moves']} 手 "
                  f"开始于 {format_time(record['start_time'])}")
        print("  0. 返回")
        while True:
            choice = read_input("请输入要继续的编号: ")
            if choice == "0":
                return
            if choice.isdigit() and 1 <= int(choice) <= len(games):
                break
            print(INVALID_INPUT)
        record = games[int(choice) - 1]
        player1 = self._resolve_player(record["player1_id"])
        player2 = self._resolve_player(record["player2_id"])
        moves = record["move_sequence"].split() if record["move_sequence"] else []
        game = self._create_game(record["game_type"], player1, player2)
        game.run(resume_moves=moves, game_id=record["game_id"])
        print("已返回游戏大厅。")

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------
    def _player_name_map(self):
        return {p.player_id: p.name for p in self.player_manager.list_players()}

    def view_history(self):
        records = self.db.get_all_games()
        if not records:
            print("暂无历史对局记录。")
            return
        names = self._player_name_map()
        for record in records:
            p1 = names.get(record["player1_id"], "已删除玩家")
            p2 = names.get(record["player2_id"], "已删除玩家")
            winner = "和棋/未结束"
            if record["winner_id"] is not None:
                winner = names.get(record["winner_id"], "已删除玩家")
            status = "已结束" if record["status"] == "finished" else "未完成"
            key_moves = " ".join(record["move_sequence"].split()[:10]) or "-"
            print("-" * 50)
            print(f"对局ID: {record['game_id']}   类型: "
                  f"{GAME_TYPE_LABELS.get(record['game_type'], record['game_type'])}")
            print(f"玩家一: {p1} (ID {record['player1_id']})  "
                  f"玩家二: {p2} (ID {record['player2_id']})")
            print(f"开始时间: {format_time(record['start_time'])}  "
                  f"结束时间: {format_time(record['end_time'])}")
            print(f"总步数: {record['total_moves']}  胜者: {winner}  状态: {status}")
            print(f"关键走法(前10手): {key_moves}")
        print("-" * 50)

    # ------------------------------------------------------------------
    # Analysis center
    # ------------------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 最近7天对局频率排名")
            print("2. 胜率统计（按游戏类型）")
            print("3. 胜率统计（按周/月时间段）")
            print("4. 胜率统计（按对手等级）")
            print("5. 开局热力图")
            print("6. 高频走法序列")
            print("7. 导出分析结果(CSV)")
            print("0. 返回主菜单")
            choice = read_input("请输入功能编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_period_rates()
            elif choice == "4":
                self._show_opponent_rates()
            elif choice == "5":
                game_type = self._choose_rate_game_type(include_all=False)
                if game_type:
                    print(self.analytics.get_opening_heatmap(game_type))
            elif choice == "6":
                game_type = self._choose_rate_game_type(include_all=False)
                if game_type:
                    self._show_sequences(game_type)
            elif choice == "7":
                self._export_data()
            else:
                print(INVALID_INPUT)

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天没有对局记录。")
            return
        print("最近7天对局频率排名:")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  第{rank}名  {name}: {count} 场")

    def _show_win_rates(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
            return
        for player in players:
            print(f"{player.name}:")
            for game_type in RATE_TYPES:
                wins, total = self.analytics.get_finished_stats(player.player_id, game_type)
                rate = self.analytics.get_win_rate(player.player_id, game_type)
                print(f"  {RATE_TYPE_LABELS[game_type]}: 胜率 {rate:.1%} "
                      f"({wins}胜/{total}场)")

    def _choose_rate_game_type(self, include_all=True):
        print("请选择游戏类型:")
        print("1. 五子棋")
        print("2. 中国象棋")
        if include_all:
            print("3. 全部")
        print("0. 返回")
        mapping = {"1": "gomoku", "2": "xiangqi"}
        if include_all:
            mapping["3"] = None
        while True:
            choice = read_input("请输入编号: ")
            if choice == "0":
                return False
            if choice in mapping:
                return mapping[choice]
            print(INVALID_INPUT)

    def _choose_existing_player(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
            return None
        for index, player in enumerate(players, 1):
            print(f"  {index}. {player.name} (ID {player.player_id})")
        print("  0. 返回")
        while True:
            choice = read_input("请选择玩家: ")
            if choice == "0":
                return None
            if choice.isdigit() and 1 <= int(choice) <= len(players):
                return players[int(choice) - 1]
            print(INVALID_INPUT)

    def _show_period_rates(self):
        player = self._choose_existing_player()
        if player is None:
            return
        print("1. 按周  2. 按月  0. 返回")
        choice = read_input("请选择时间粒度: ")
        if choice == "1":
            period = "weekly"
        elif choice == "2":
            period = "monthly"
        else:
            if choice != "0":
                print(INVALID_INPUT)
            return
        rates = self.analytics.get_win_rate_by_period(player.player_id, period)
        if not rates:
            print("该玩家暂无已完成的对局。")
            return
        for key, rate in rates.items():
            print(f"  {key}: 胜率 {rate:.1%}")

    def _show_opponent_rates(self):
        player = self._choose_existing_player()
        if player is None:
            return
        rates = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        if not rates:
            print("该玩家暂无已完成的对局。")
            return
        for level, rate in rates.items():
            print(f"  对手{level}: 胜率 {rate:.1%}")

    def _show_sequences(self, game_type):
        patterns = self.analytics.mine_frequent_sequences(game_type)
        if not patterns:
            print("暂无满足支持度条件的高频走法序列。")
            return
        print("高频走法序列(支持度=出现的对局数):")
        for pattern, support in patterns:
            print(f"  {pattern}  (支持度 {support})")

    def _export_data(self):
        print("1. 导出7日对局频率排名")
        print("2. 导出玩家胜率统计")
        print("0. 返回")
        choice = read_input("请选择导出内容: ")
        default_name = {"1": "activity_ranking.csv", "2": "win_rates.csv"}
        if choice not in default_name:
            if choice != "0":
                print(INVALID_INPUT)
            return
        path = read_input(f"请输入导出路径(回车使用默认 {DEFAULT_EXPORT_DIR}): ")
        if not path:
            path = os.path.join(DEFAULT_EXPORT_DIR, default_name[choice])
        if choice == "1":
            saved = self.analytics.export_activity_csv(path, 7)
        else:
            saved = self.analytics.export_win_rate_csv(path)
        print(f"导出完成: {saved}")

    # ------------------------------------------------------------------
    # System configuration
    # ------------------------------------------------------------------
    def system_config(self):
        while True:
            print("\n========== 系统设置 ==========")
            print("1. 玩家管理")
            print("2. 棋盘显示样式")
            print("3. 清空所有数据")
            print("0. 返回主菜单")
            choice = read_input("请输入功能编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._set_display_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print(INVALID_INPUT)

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("\n玩家列表:")
            if not players:
                print("  （暂无玩家）")
            for player in players:
                print(f"  ID {player.player_id}: {player.name}")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = read_input("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._create_player_interactive()
            elif choice == "2":
                raw = read_input("请输入要删除的玩家ID(0 取消): ")
                if raw == "0":
                    continue
                if raw.isdigit() and self.player_manager.delete_player(int(raw)):
                    print("玩家已删除（其历史对局记录保留）。")
                else:
                    print("删除失败：玩家ID不存在。")
            else:
                print(INVALID_INPUT)

    def _set_display_style(self):
        current = STYLE_LABELS.get(self.config.get_display_style(), "标准")
        print(f"当前显示样式: {current}")
        print("1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = read_input("请选择样式: ")
        if choice == "0":
            return
        style = STYLE_CHOICES.get(choice)
        if style is None:
            print(INVALID_INPUT)
            return
        self.config.set_display_style(style)
        print(f"已切换为{STYLE_LABELS[style]}模式。")

    def _clear_all_data(self):
        print("此操作将删除所有玩家与对局数据，并恢复默认设置。")
        confirm = read_input("确认请输入 YES（其他输入取消）: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")


def main():
    app = GameApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
    finally:
        app.db.close()


if __name__ == "__main__":
    main()
