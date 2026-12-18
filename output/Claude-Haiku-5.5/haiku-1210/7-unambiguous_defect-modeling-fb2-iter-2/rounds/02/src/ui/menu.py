"""Command line lobby: main menu, battle start/continue, history, analysis and configuration."""

import datetime

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import (
    DEFAULT_DB_PATH,
    DISPLAY_STYLES,
    ConfigManager,
)

BACK = "__back__"
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
MAIN_MENU_ITEMS = (
    "开始新对局 (Start New Battle)",
    "继续对局 (Continue Battle)",
    "查看历史数据 (View Historical Data)",
    "数据分析中心 (Data Analysis Center)",
    "退出系统 (Exit System)",
)
STYLE_NAMES = {"compact": "紧凑 (compact)", "standard": "标准 (standard)", "expanded": "扩展 (expanded)"}


def _fmt_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    """Top-level interactive controller."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager()
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------ input helpers
    @staticmethod
    def _ask_choice(prompt, low, high, extra=()):
        while True:
            raw = input(prompt).strip().lower()
            if raw.isdigit() and low <= int(raw) <= high:
                return int(raw)
            if raw and raw in extra:
                return raw
            print(f"输入错误：请输入 {low} 到 {high} 之间的数字。")

    @staticmethod
    def _ask_yes_no(prompt):
        return input(prompt).strip().lower() in ("y", "yes", "是")

    @staticmethod
    def _pause():
        input("按回车键继续...")

    def _ask_game_type(self, include_all=False):
        print("  1. 五子棋 (Gomoku)")
        print("  2. 中国象棋 (Xiangqi)")
        if include_all:
            print("  3. 全部 (All)")
        print("  0. 返回")
        high = 3 if include_all else 2
        choice = self._ask_choice("请选择游戏类型: ", 0, high)
        if choice == 0:
            return BACK
        if choice == 1:
            return "gomoku"
        if choice == 2:
            return "xiangqi"
        return None

    def _pick_player(self, title, exclude_id=None):
        players = self.player_manager.list_players()
        print(f"\n{title}:")
        for index, player in enumerate(players, 1):
            print(f"  {index}. {player.name} ({player.player_id})")
        print("  0. 返回")
        while True:
            raw = input("请输入玩家编号: ").strip()
            if raw == "0":
                return None
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                player = players[int(raw) - 1]
                if exclude_id is not None and player.player_id == exclude_id:
                    print("不能选择同一名玩家，请重新选择。")
                    continue
                return player
            print(f"输入错误：请输入 0 到 {len(players)} 之间的数字。")

    def _resolve_player(self, player_id):
        player = self.player_manager.get_player(player_id)
        if player is None:
            player = Player(player_id, f"{player_id}(已删除)")
        return player

    def _player_name(self, player_id):
        return self._resolve_player(player_id).name

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _export(self, headers, rows, descriptions, default_name):
        path = input(f"导出路径 (默认 {default_name}): ").strip() or default_name
        try:
            self.analytics.export_csv(path, headers, rows, descriptions)
            print(f"已导出到: {path}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ------------------------------------------------------------------ main loop
    def run(self):
        try:
            self._report_unfinished()
            while True:
                self._print_main_menu()
                choice = self._ask_choice(
                    "请选择功能编号 (1-5，输入 C 进入系统配置): ", 1, 5, extra=("c",)
                )
                if choice == "c":
                    self.system_configuration()
                elif choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.data_analysis_center()
                elif choice == 5:
                    print("感谢使用，再见！")
                    break
        except (EOFError, KeyboardInterrupt):
            print("\n检测到异常退出：未完成的对局已保留（最近一次缓存），可在下次启动时继续。")
        finally:
            self.db.close()

    def _report_unfinished(self):
        count = len(self.db.get_unfinished_games())
        if count:
            print(f"检测到 {count} 个未完成的对局（上次退出时保留），可选择【继续对局】恢复。")

    def _print_main_menu(self):
        print("\n" + "=" * 56)
        print("        棋类对战与数据统计系统 / Board Battle System")
        print("=" * 56)
        for index, item in enumerate(MAIN_MENU_ITEMS, 1):
            print(f"  {index}. {item}")
        print("=" * 56)

    # ------------------------------------------------------------------ battles
    def start_new_battle(self):
        print("\n请选择游戏类型:")
        game_type = self._ask_game_type()
        if game_type == BACK:
            return
        if self.player_manager.list_players().__len__() < 2:
            print("玩家数量不足（至少需要 2 名玩家），请先在【系统配置】中创建玩家。")
            self._pause()
            return
        player1 = self._pick_player("选择玩家1（五子棋黑方 / 象棋红方，先手）")
        if player1 is None:
            return
        player2 = self._pick_player("选择玩家2（五子棋白方 / 象棋黑方，后手）", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.run()

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            self._pause()
            return
        print("\n未完成的对局:")
        for index, row in enumerate(unfinished, 1):
            print(
                f"  {index}. [{GAME_TYPE_NAMES.get(row['game_type'], row['game_type'])}] "
                f"{self._player_name(row['player1_id'])} vs {self._player_name(row['player2_id'])} "
                f"| 已缓存 {row['last_cached_move_number']} 步 | 开始于 {_fmt_time(row['start_time'])}"
            )
        print("  0. 返回")
        choice = self._ask_choice("请选择要继续的对局编号: ", 0, len(unfinished))
        if choice == 0:
            return
        row = unfinished[choice - 1]
        game = self._create_game(
            row["game_type"],
            self._resolve_player(row["player1_id"]),
            self._resolve_player(row["player2_id"]),
        )
        moves = row["move_sequence"].split()
        try:
            game.load_from_record(row["game_id"], moves)
        except ValueError as exc:
            print(f"对局数据损坏，无法恢复: {exc}")
            self._pause()
            return
        game.run()

    # ------------------------------------------------------------------ history
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            self._pause()
            return
        print("\n编号 | 类型 | 玩家1(黑/红) | 玩家2(白/黑) | 开始时间 | 结束时间 | 步数 | 结果 | 状态")
        for row in games:
            if row["status"] == "finished":
                result = f"胜者 {self._player_name(row['winner_id'])}" if row["winner_id"] else "平局"
            else:
                result = "-"
            print(
                f"{row['game_id']} | {GAME_TYPE_NAMES.get(row['game_type'], row['game_type'])} | "
                f"{self._player_name(row['player1_id'])} | {self._player_name(row['player2_id'])} | "
                f"{_fmt_time(row['start_time'])} | {_fmt_time(row['end_time'])} | "
                f"{row['total_moves']} | {result} | "
                f"{'已结束' if row['status'] == 'finished' else '进行中'}"
            )
        raw = input("输入对局编号查看详情（直接回车返回）: ").strip()
        if not raw:
            return
        if not raw.isdigit():
            print("输入错误：请输入对局编号。")
            self._pause()
            return
        game = self.db.get_game(int(raw))
        if game is None:
            print("未找到该对局。")
            self._pause()
            return
        print(f"\n对局 #{game['game_id']} 详情")
        print(f"  关键走法(前10步): {game['key_move_sequence'] or '-'}")
        print(f"  完整走法: {game['move_sequence'] or '-'}")
        print(f"  最后缓存步数: {game['last_cached_move_number']}")
        print("  操作日志:")
        for log in self.db.get_operation_logs(game["game_id"]):
            print(f"    [{_fmt_time(log['timestamp'])}] {log['operation_type']}: {log['detail']}")
        print(f"  快照数量: {len(self.db.get_snapshots(game['game_id']))}")
        self._pause()

    # ------------------------------------------------------------------ analysis
    def data_analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("  1. 近7日对局频次排行 (滑动窗口)")
            print("  2. 胜率统计")
            print("  3. 开局热力图 (ASCII)")
            print("  4. 高频走法序列挖掘 (PrefixSpan)")
            print("  0. 返回")
            choice = self._ask_choice("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._activity_view()
            elif choice == 2:
                self._win_rate_view()
            elif choice == 3:
                self._heatmap_view()
            elif choice == 4:
                self._pattern_view()

    def _activity_view(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("系统中暂无玩家。")
            self._pause()
            return
        print("\n排名 | 玩家 | 近7日对局数")
        rows = []
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank} | {name} | {count}")
            rows.append([rank, name, count])
        if self._ask_yes_no("是否导出CSV? (y/n): "):
            self._export(
                ["rank", "player_name", "battle_count_7_days"],
                rows,
                {
                    "rank": "活跃度排名（1为最活跃）",
                    "player_name": "玩家名称",
                    "battle_count_7_days": "最近7天内参与的对局数（滑动窗口）",
                },
                "activity_ranking.csv",
            )
        self._pause()

    def _win_rate_view(self):
        player = self._pick_player("选择要统计的玩家")
        if player is None:
            return
        print("\n选择游戏类型:")
        game_type = self._ask_game_type(include_all=True)
        if game_type == BACK:
            return
        print("选择统计周期: 1. 周 (weekly)  2. 月 (monthly)")
        period = "weekly" if self._ask_choice("请选择: ", 1, 2) == 1 else "monthly"
        overall = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"\n{player.name} 总体胜率: {overall * 100:.2f}%")
        statistics = self.analytics.get_win_rate_statistics(player.player_id, game_type, period)
        if not statistics:
            print("暂无已结束的对局数据。")
            self._pause()
            return
        print("\n游戏类型 | 周期起始 | 对手水平 | 胜场 | 总场次 | 胜率")
        rows = []
        for stat in statistics:
            label = GAME_TYPE_NAMES.get(stat.game_type, stat.game_type)
            print(
                f"{label} | {stat.period_start.isoformat()} | {stat.opponent_level} | "
                f"{stat.wins} | {stat.total_games} | {stat.win_rate * 100:.2f}%"
            )
            rows.append([stat.game_type, period, stat.period_start.isoformat(), stat.opponent_level,
                         stat.wins, stat.total_games, stat.win_rate])
        if self._ask_yes_no("是否导出CSV? (y/n): "):
            self._export(
                ["game_type", "period_type", "period_start", "opponent_level", "wins", "total_games", "win_rate"],
                rows,
                {
                    "game_type": "游戏类型 (gomoku/xiangqi)",
                    "period_type": "统计周期 (weekly/monthly)",
                    "period_start": "周期起始日期",
                    "opponent_level": "对手水平 (strong/intermediate/weak/unrated)",
                    "wins": "胜场数",
                    "total_games": "总场次",
                    "win_rate": "胜率 (0-1)",
                },
                "win_rate.csv",
            )
        self._pause()

    def _heatmap_view(self):
        print("\n选择游戏类型:")
        game_type = self._ask_game_type()
        if game_type == BACK:
            return
        heatmap = self.analytics.generate_opening_heatmap(game_type)
        print(heatmap.ascii_output)
        self._pause()

    def _pattern_view(self):
        print("\n选择游戏类型:")
        game_type = self._ask_game_type(include_all=True)
        if game_type == BACK:
            return
        min_support = self._ask_choice("请输入最小支持度 (1-100): ", 1, 100)
        patterns = self.analytics.get_opening_patterns(game_type, min_support)
        if not patterns:
            print("未挖掘到满足支持度的高频序列。")
            self._pause()
            return
        print("\n序列 | 支持度(对局数)")
        rows = []
        for pattern in patterns:
            print(f"{pattern.sequence} | {pattern.support}")
            rows.append([pattern.sequence, pattern.support])
        if self._ask_yes_no("是否导出CSV? (y/n): "):
            self._export(
                ["sequence", "support"],
                rows,
                {"sequence": "高频走法序列（按出现顺序，空格分隔）", "support": "包含该序列的对局数"},
                "sequence_patterns.csv",
            )
        self._pause()

    # ------------------------------------------------------------------ system configuration
    def system_configuration(self):
        while True:
            print("\n========== 系统配置 ==========")
            print("  1. 玩家管理")
            print(f"  2. 显示样式切换 (当前: {STYLE_NAMES.get(self.config.get_display_style())})")
            print("  3. 清空全部数据（恢复默认状态）")
            print("  0. 返回")
            choice = self._ask_choice("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._switch_display_style()
            elif choice == 3:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            limit = self.config.get_max_player_profiles()
            print(f"\n玩家列表 ({len(players)}/{limit}):")
            for player in players:
                print(f"  {player.player_id}: {player.name}")
            print("  1. 创建玩家  2. 删除玩家  0. 返回")
            choice = self._ask_choice("请选择: ", 0, 2)
            if choice == 0:
                return
            if choice == 1:
                name = input("请输入玩家名称（最多20字符，不可重复）: ")
                player = self.player_manager.create_player(name)
                if player:
                    print(f"玩家创建成功: {player.player_id} - {player.name}")
                else:
                    print(f"创建失败：名称为空、名称重复或已达到玩家数量上限 ({limit})。")
            elif choice == 2:
                player_id = input("请输入要删除的玩家ID: ").strip()
                if self.player_manager.delete_player(player_id):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在或仍有未完成的对局。")

    def _switch_display_style(self):
        print("\n棋盘显示样式:")
        for index, style in enumerate(DISPLAY_STYLES, 1):
            print(f"  {index}. {STYLE_NAMES[style]}")
        choice = self._ask_choice("请选择: ", 1, len(DISPLAY_STYLES))
        style = DISPLAY_STYLES[choice - 1]
        if self.config.set_display_style(style):
            print(f"显示样式已切换为: {STYLE_NAMES[style]}")
        else:
            print("切换失败，请稍后重试。")

    def _clear_all_data(self):
        answer = input("此操作将删除所有对局、玩家与日志数据并恢复默认配置，输入 YES 确认: ").strip()
        if answer != "YES":
            print("已取消。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认状态。")
