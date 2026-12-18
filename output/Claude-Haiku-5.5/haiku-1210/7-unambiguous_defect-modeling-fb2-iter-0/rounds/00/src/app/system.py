"""Command line application controller: main menu, lobby, configuration and analysis menus."""

import os
import time

from data.analytics import AnalyticsCenter, render_heatmap
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES, ConfigManager

MENU_OPTIONS = [
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
]

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class GameSystem:
    """Top-level controller that owns the database, configuration and menus."""

    def __init__(self, db_path="battle_data.db", config_path=None):
        self.config_manager = ConfigManager(config_path)
        self.db_manager = DatabaseManager(db_path)
        self.player_manager = PlayerManager(self.db_manager)
        self.analytics = AnalyticsCenter(self.db_manager)

    # ------------------------------------------------------------------
    # Main lobby
    # ------------------------------------------------------------------
    def run(self):
        try:
            self._report_unfinished()
            while True:
                self._print_main_menu()
                choice = self._ask_choice("请选择功能编号", 1, 5)
                if choice == 1:
                    self._start_new_battle()
                elif choice == 2:
                    self._continue_battle()
                elif choice == 3:
                    self._view_history()
                elif choice == 4:
                    self._analysis_center()
                else:
                    print("感谢使用，再见！")
                    break
        except (EOFError, KeyboardInterrupt):
            print("\n检测到输入中断，系统退出。")
        finally:
            self.db_manager.close()

    def _print_main_menu(self):
        print("\n==================================================")
        print("        棋类对战与数据统计系统 (Board Battle)")
        print("==================================================")
        for idx, option in enumerate(MENU_OPTIONS, 1):
            print(f"  {idx}. {option}")
        print("==================================================")

    def _report_unfinished(self):
        rows = self.db_manager.list_unfinished_games()
        if rows:
            print(f"系统检测到 {len(rows)} 场未完成的对局，可在 Continue Battle 中继续。")

    def _ask_choice(self, prompt, low, high):
        while True:
            raw = input(f"{prompt} ({low}-{high})> ").strip()
            if raw.isdigit() and low <= int(raw) <= high:
                return int(raw)
            print(f"输入无效：请输入 {low} 到 {high} 之间的数字。")

    def _pause(self):
        input("按回车键继续...")

    # ------------------------------------------------------------------
    # Start new battle
    # ------------------------------------------------------------------
    def _start_new_battle(self):
        while True:
            print("\n=== 开始新对局 (Start New Battle) ===")
            print("  1. 五子棋 (Gomoku)")
            print("  2. 中国象棋 (Chinese Chess)")
            print("  3. 系统配置 (System Configuration)")
            print("  0. 返回主菜单")
            choice = self._ask_choice("请选择", 0, 3)
            if choice == 0:
                return
            if choice == 3:
                self._system_configuration()
                continue

            player1 = self._select_player("请选择先手玩家（五子棋为黑子，象棋为红方）")
            if player1 is None:
                return
            player2 = self._select_player("请选择后手玩家（五子棋为白子，象棋为黑方）", exclude=player1)
            if player2 is None:
                return

            game_class = GomokuGame if choice == 1 else XiangqiGame
            game = game_class(player1, player2, self.db_manager, self.config_manager)
            game.start_new()
            self._play(game)
            return

    def _play(self, game):
        result = game.run()
        if result == "finished":
            print(f"\n对局 #{game.game_id} 已结束：{game.result_text()}")
        else:
            print(f"\n对局 #{game.game_id} 已保存为未完成状态，可通过 Continue Battle 继续。")

    def _select_player(self, title, exclude=None):
        while True:
            players = self.player_manager.list_players()
            if not players:
                print("当前没有玩家档案，请先在 系统配置 中创建玩家。")
                return None
            print(f"\n{title}:")
            self._print_players(players)
            print("  0. 取消")
            index = self._ask_choice("请输入玩家编号", 0, len(players))
            if index == 0:
                return None
            selected = players[index - 1]
            if exclude is not None and selected.player_id == exclude.player_id:
                print("不能选择同一名玩家作为双方，请重新选择。")
                continue
            return selected

    def _print_players(self, players):
        print(f"  {'编号':<4}{'玩家ID':<10}{'名称':<18}{'创建时间'}")
        for idx, player in enumerate(players, 1):
            print(f"  {idx:<4}{player.player_id:<10}{player.name:<18}{format_time(player.created_at)}")

    # ------------------------------------------------------------------
    # Continue battle (data recovery)
    # ------------------------------------------------------------------
    def _continue_battle(self):
        rows = self.db_manager.list_unfinished_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        print("\n=== 未完成的对局 ===")
        print(f"  {'编号':<4}{'对局ID':<8}{'类型':<10}{'红/黑或黑/白':<24}{'步数':<6}{'开始时间'}")
        for idx, row in enumerate(rows, 1):
            names = f"{self._player_name(row['player1_id'])} vs {self._player_name(row['player2_id'])}"
            print(f"  {idx:<4}{row['game_id']:<8}{GAME_NAMES.get(row['game_type'], row['game_type']):<10}"
                  f"{names:<24}{row['total_moves']:<6}{format_time(row['start_time'])}")
        print("  0. 返回")
        index = self._ask_choice("请选择要继续的对局编号", 0, len(rows))
        if index == 0:
            return

        row = rows[index - 1]
        player1 = self._player_or_placeholder(row["player1_id"])
        player2 = self._player_or_placeholder(row["player2_id"])
        game_class = GomokuGame if row["game_type"] == "gomoku" else XiangqiGame
        game = game_class(player1, player2, self.db_manager, self.config_manager)
        moves = self.db_manager.load_moves(row["game_id"])
        try:
            game.restore(row["game_id"], row["start_time"], moves)
        except ValueError as exc:
            print(f"对局恢复失败：{exc}")
            return
        print(f"已恢复对局 #{row['game_id']}，共 {len(moves)} 步。")
        self._play(game)

    def _player_name(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player.name if player else f"{player_id}(已删除)"

    def _player_or_placeholder(self, player_id):
        player = self.player_manager.get_player(player_id)
        if player is None:
            player = Player(player_id, f"{player_id}(已删除)")
        return player

    # ------------------------------------------------------------------
    # Historical data
    # ------------------------------------------------------------------
    def _view_history(self):
        games = self.db_manager.fetch_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n=== 历史对局记录 ===")
        header = (f"{'对局ID':<8}{'类型':<8}{'先手':<12}{'后手':<12}{'开始时间':<21}"
                  f"{'结束时间':<21}{'步数':<6}{'结果':<14}{'状态'}")
        print(header)
        print("-" * len(header))
        for game in games:
            print(f"{game['game_id']:<8}{GAME_NAMES.get(game['game_type'], game['game_type']):<8}"
                  f"{self._player_name(game['player1_id']):<12}{self._player_name(game['player2_id']):<12}"
                  f"{format_time(game['start_time']):<21}{format_time(game['end_time']):<21}"
                  f"{game['total_moves']:<6}{(game['victory_result'] or '-'):<14}"
                  f"{STATUS_NAMES.get(game['status'], game['status'])}")
        detail = input("输入对局ID查看完整步序（回车返回）> ").strip()
        if not detail:
            return
        if not detail.isdigit():
            print("对局ID必须为数字。")
            return
        game = self.db_manager.get_game(int(detail))
        if game is None:
            print("未找到该对局。")
            return
        print(f"对局 #{game['game_id']} 完整步序: {game['move_sequence'] or '(无)'}")
        print(f"关键步序: {game['key_move_sequence'] or '(无)'}")

    # ------------------------------------------------------------------
    # System configuration
    # ------------------------------------------------------------------
    def _system_configuration(self):
        while True:
            print("\n=== 系统配置 (System Configuration) ===")
            print("  1. 创建玩家档案")
            print("  2. 删除玩家档案")
            print("  3. 查看玩家列表")
            print(f"  4. 切换棋盘显示模式（当前: {STYLE_NAMES.get(self.config_manager.get_display_style())}）")
            print("  5. 清空所有系统数据（恢复默认状态）")
            print("  0. 返回")
            choice = self._ask_choice("请选择", 0, 5)
            if choice == 0:
                return
            if choice == 1:
                self._create_player()
            elif choice == 2:
                self._delete_player()
            elif choice == 3:
                players = self.player_manager.list_players()
                if players:
                    self._print_players(players)
                else:
                    print("当前没有玩家档案。")
            elif choice == 4:
                new_style = self.config_manager.cycle_display_style()
                print(f"棋盘显示模式已切换为: {STYLE_NAMES.get(new_style, new_style)} "
                      f"({' / '.join(DISPLAY_STYLES)})")
            elif choice == 5:
                self._clear_all_data()

    def _create_player(self):
        name = input("请输入玩家名称（1-16个字符）> ").strip()
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建失败：名称无效，或已达到最大玩家档案数量。")
        else:
            print(f"创建成功：{player.name}（玩家ID: {player.player_id}）")

    def _delete_player(self):
        players = self.player_manager.list_players()
        if not players:
            print("当前没有玩家档案。")
            return
        self._print_players(players)
        print("  0. 取消")
        index = self._ask_choice("请输入要删除的玩家编号", 0, len(players))
        if index == 0:
            return
        player = players[index - 1]
        confirm = input(f"确认删除玩家 {player.name}({player.player_id})？输入 y 确认> ").strip().lower()
        if confirm != "y":
            print("已取消删除。")
            return
        if self.player_manager.delete_player(player.player_id):
            print("玩家档案已删除。")
        else:
            print("删除失败。")

    def _clear_all_data(self):
        if not self.config_manager.is_data_reset_allowed():
            print("当前配置不允许清空系统数据。")
            return
        confirm = input("该操作将清空所有对局、玩家和日志数据，输入 YES 确认> ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db_manager.clear_all_data()
        self.config_manager.reset_to_defaults()
        print("系统数据已清空，配置已恢复为默认状态。")

    # ------------------------------------------------------------------
    # Data analysis center
    # ------------------------------------------------------------------
    def _analysis_center(self):
        while True:
            print("\n=== 数据分析中心 (Data Analysis Center) ===")
            print("  1. 近7日对战频率排行 (Activity Ranking)")
            print("  2. 胜率统计 (Win Rate Statistics)")
            print("  3. 开局热力图 (Opening Heatmap)")
            print("  4. 高频走法序列挖掘 (Sequence Pattern Mining)")
            print("  5. 导出分析结果为 CSV")
            print("  0. 返回主菜单")
            choice = self._ask_choice("请选择", 0, 5)
            if choice == 0:
                return
            if choice == 1:
                self._analysis_ranking()
            elif choice == 2:
                self._analysis_win_rate()
            elif choice == 3:
                self._analysis_heatmap()
            elif choice == 4:
                self._analysis_patterns()
            elif choice == 5:
                self._analysis_export()

    def _select_game_type(self):
        print("  1. 五子棋")
        print("  2. 中国象棋")
        print("  0. 取消")
        choice = self._ask_choice("请选择游戏类型", 0, 2)
        if choice == 0:
            return None
        return "gomoku" if choice == 1 else "xiangqi"

    def _analysis_ranking(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        print("\n=== 近7日对战频率排行 ===")
        if not ranking:
            print("近7日内没有对战记录。")
            return
        print(f"{'排名':<6}{'玩家':<18}{'对战次数'}")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:<6}{name:<18}{count}")

    def _analysis_win_rate(self):
        player = self._select_player("请选择要统计胜率的玩家")
        if player is None:
            return
        print(f"\n=== {player.name} 的胜率统计 ===")
        for game_type, label in ((None, "全部"), ("gomoku", "五子棋"), ("xiangqi", "中国象棋")):
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print(f"  {label} 总胜率: {rate * 100:.1f}%")
        for period in ("weekly", "monthly"):
            label = "周" if period == "weekly" else "月"
            stats = self.analytics.get_win_rate_by_period(player.player_id, None, period)
            if stats:
                print(f"  按{label}统计:")
                for key, rate in stats.items():
                    print(f"    {key}: {rate * 100:.1f}%")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        if levels:
            names = {"novice": "新手(<5场)", "intermediate": "中级(5-19场)", "expert": "高手(>=20场)"}
            print("  按对手等级统计:")
            for level, rate in levels.items():
                print(f"    {names.get(level, level)}: {rate * 100:.1f}%")

    def _analysis_heatmap(self):
        game_type = self._select_game_type()
        if game_type is None:
            return
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print()
        print(heatmap.ascii_output)

    def _analysis_patterns(self):
        game_type = self._select_game_type()
        if game_type is None:
            return
        patterns = self.analytics.mine_frequent_sequences(game_type)
        print(f"\n=== {GAME_NAMES[game_type]} 高频开局走法序列 ===")
        if not patterns:
            print("数据不足，未发现高频序列。")
            return
        print(f"{'支持度':<8}序列")
        for pattern in patterns:
            print(f"{pattern.support:<8}{pattern.sequence}")

    def _analysis_export(self):
        default_path = os.path.join(os.getcwd(), "analysis_export.csv")
        path = input(f"请输入导出文件路径（回车默认 {default_path}）> ").strip() or default_path
        try:
            written = self.analytics.export_csv(path, days=7)
        except OSError as exc:
            print(f"导出失败: {exc}")
            return
        print(f"分析结果已导出到: {written}")
