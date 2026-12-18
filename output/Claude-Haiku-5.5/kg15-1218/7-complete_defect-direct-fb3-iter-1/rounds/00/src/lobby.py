"""Command-line lobby: main menu, battle entry, history, analytics and system settings."""
import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLE_NAMES, DATA_DIR

MAIN_MENU = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}
STYLE_OPTIONS = {1: "compact", 2: "standard", 3: "expanded"}


def read_choice(prompt, options):
    """Read an integer menu choice, re-prompting with a Chinese error message on bad input."""
    while True:
        raw = input(prompt).strip()
        if raw.isdigit() and int(raw) in options:
            return int(raw)
        print(f"输入错误：请输入 {min(options)} 到 {max(options)} 之间的有效数字。")


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class Lobby:
    """Top-level interactive controller."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    def run(self):
        try:
            self._show_startup_notice()
            while True:
                self._print_main_menu()
                choice = read_choice("请输入功能编号: ", (1, 2, 3, 4, 5))
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analytics_menu()
                else:
                    print("感谢使用，再见！")
                    break
        except (EOFError, KeyboardInterrupt):
            print("\n系统已退出。")

    # ----------------------------------------------------------- menus
    def _show_startup_notice(self):
        unfinished = self.db.get_ongoing_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成对局，可通过“继续对局”恢复。")

    def _print_main_menu(self):
        print("\n==== 棋类对战与数据统计系统 ====")
        for index, item in enumerate(MAIN_MENU, 1):
            print(f"{index}. {item}")

    # ------------------------------------------------------ new battle
    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统配置")
        print("0. 返回主菜单")
        choice = read_choice("请选择: ", (0, 1, 2, 3))
        if choice == 0:
            return
        if choice == 3:
            self.system_settings()
            return
        player1 = self._select_player("玩家1")
        if player1 is None:
            return
        player2 = self._select_player("玩家2", exclude=player1)
        if player2 is None:
            return
        game_class = GomokuGame if choice == 1 else XiangqiGame
        game = game_class(player1, player2, self.db, self.config)
        game.play()

    def _select_player(self, label, exclude=None):
        while True:
            name = input(f"请输入{label}名称(不存在则自动创建，直接回车取消): ").strip()
            if not name:
                return None
            player = self.player_manager.get_player_by_name(name)
            if player is None:
                player = self.player_manager.create_player(name)
            if player is None:
                print("玩家创建失败，名称可能无效（长度1-20）。")
                continue
            if exclude is not None and player.player_id == exclude.player_id:
                print("两位玩家不能相同，请重新输入。")
                continue
            return player

    # ---------------------------------------------------- continue game
    def continue_battle(self):
        ongoing = self.db.get_ongoing_games()
        if not ongoing:
            print("没有未完成的对局。")
            return
        print("\n--- 未完成对局 ---")
        for index, game in enumerate(ongoing, 1):
            moves = len(self.db.get_game_moves(game["game_id"]))
            print(f"{index}. [{GAME_NAMES.get(game['game_type'], game['game_type'])}] "
                  f"#{game['game_id']} {game['player1_name']} vs {game['player2_name']} "
                  f"开始于 {format_time(game['start_time'])} 已记录 {moves} 手")
        print("0. 返回主菜单")
        choice = read_choice("请选择对局编号: ", tuple(range(0, len(ongoing) + 1)))
        if choice == 0:
            return
        info = ongoing[choice - 1]
        player1 = Player(info["player1_id"], info["player1_name"] or "未知玩家")
        player2 = Player(info["player2_id"], info["player2_name"] or "未知玩家")
        game_class = GomokuGame if info["game_type"] == "gomoku" else XiangqiGame
        game = game_class(player1, player2, self.db, self.config)
        try:
            restored = game.resume(info["game_id"])
        except ValueError as error:
            print(f"无法继续该对局: {error}")
            return
        print(f"已恢复对局，共 {restored} 手。")
        game.play()

    # ---------------------------------------------------- history
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n--- 历史对局 ---")
        print("ID  类型      玩家1        玩家2        开始时间             结束时间             "
              "手数  胜者       状态")
        for game in games:
            print(f"{game['game_id']:<4}{GAME_NAMES.get(game['game_type'], ''):<10}"
                  f"{str(game['player1_name']):<13}{str(game['player2_name']):<13}"
                  f"{format_time(game['start_time']):<21}{format_time(game['end_time']):<21}"
                  f"{game['total_moves']:<6}{str(game['winner_name'] or '-'):<11}"
                  f"{STATUS_NAMES.get(game['status'], game['status'])}")
        raw = input("输入对局ID查看详细着法(直接回车返回): ").strip()
        if not raw:
            return
        if not raw.isdigit():
            print("无效的对局ID。")
            return
        detail = self.db.get_game(int(raw))
        if detail is None:
            print("未找到该对局。")
            return
        print(f"对局 #{detail['game_id']} 着法: {detail['move_sequence'] or '（暂无着法记录）'}")
        for operation in self.db.get_operations(detail["game_id"]):
            print(f"  [{format_time(operation['op_time'])}] {operation['description']}")

    # ------------------------------------------------------ analytics
    def analytics_menu(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 近7天对局频率排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频着法序列")
            print("4. 导出分析结果(CSV)")
            print("0. 返回主菜单")
            choice = read_choice("请选择: ", (0, 1, 2, 3, 4))
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_heatmap()
            else:
                self._export_report()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n近7天对局频率排行:")
        if not ranking:
            print("暂无数据。")
            return
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank}. {name}  对局次数: {count}")

    def _select_existing_player(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
            return None
        for player in players:
            print(f"ID {player.player_id}: {player.name}")
        raw = input("请输入玩家ID(直接回车取消): ").strip()
        if not raw:
            return None
        if not raw.isdigit():
            print("无效的玩家ID。")
            return None
        player = self.player_manager.get_player(int(raw))
        if player is None:
            print("未找到该玩家。")
        return player

    def _show_win_rates(self):
        player = self._select_existing_player()
        if player is None:
            return
        pid = player.player_id
        print(f"\n玩家 {player.name} 的胜率统计:")
        print(f"总体胜率: {self.analytics.get_win_rate(pid):.2%}")
        for game_type, label in (("gomoku", "五子棋"), ("xiangqi", "中国象棋")):
            print(f"{label}胜率: {self.analytics.get_win_rate(pid, game_type):.2%}")
        for period, label in (("weekly", "按周"), ("monthly", "按月")):
            print(f"{label}胜率:")
            rates = self.analytics.get_win_rate_by_period(pid, period)
            if not rates:
                print("  暂无数据")
            for key, rate in rates.items():
                print(f"  {key}: {rate:.2%}")
        print("按对手水平胜率 (strong=强 medium=中 weak=弱):")
        levels = self.analytics.get_win_rate_by_opponent_level(pid)
        if not levels:
            print("  暂无数据")
        for level, rate in levels.items():
            print(f"  {level}: {rate:.2%}")

    def _show_heatmap(self):
        counts = self.analytics.build_opening_heatmap("gomoku", opening_plies=10)
        print("\n五子棋开局热力图(前10手):")
        print(self.analytics.render_heatmap(counts))
        for game_type, label in (("gomoku", "五子棋"), ("xiangqi", "中国象棋")):
            patterns = self.analytics.get_move_patterns(game_type, opening_plies=10)
            print(f"\n{label}高频着法序列(前10手, 支持度≥2):")
            if not patterns:
                print("  暂无数据")
            for pattern, support in patterns[:10]:
                print(f"  {' -> '.join(pattern)}  (支持度 {support})")

    def _export_report(self):
        default_path = os.path.join(DATA_DIR, "analysis_report.csv")
        raw = input(f"导出路径(回车使用 {default_path}): ").strip()
        path = raw or default_path
        directory = os.path.dirname(os.path.abspath(path))
        try:
            os.makedirs(directory, exist_ok=True)
            self.analytics.export_report_csv(path, days=7)
            print(f"分析结果已导出至: {path}")
        except OSError as error:
            print(f"导出失败: {error}")

    # ------------------------------------------------- system settings
    def system_settings(self):
        while True:
            print("\n--- 系统配置 ---")
            print("1. 玩家管理")
            style = self.config.get_board_style()
            print(f"2. 棋盘显示样式 (当前: {BOARD_STYLE_NAMES.get(style, style)})")
            print("3. 清空所有数据")
            print("0. 返回")
            choice = read_choice("请选择: ", (0, 1, 2, 3))
            if choice == 0:
                return
            if choice == 1:
                self._player_management()
            elif choice == 2:
                self._switch_board_style()
            else:
                self._clear_all_data()

    def _player_management(self):
        while True:
            print("\n--- 玩家管理 ---")
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 查看玩家列表")
            print("0. 返回")
            choice = read_choice("请选择: ", (0, 1, 2, 3))
            if choice == 0:
                return
            if choice == 1:
                name = input("请输入玩家名称: ").strip()
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                else:
                    print(f"玩家创建成功，ID: {player.player_id}")
            elif choice == 2:
                player = self._select_existing_player()
                if player is None:
                    continue
                if self.player_manager.delete_player(player.player_id):
                    print(f"已删除玩家 {player.name}。")
                else:
                    print("删除失败。")
            else:
                players = self.player_manager.list_players()
                if not players:
                    print("暂无玩家。")
                for player in players:
                    print(f"ID {player.player_id}: {player.name}")

    def _switch_board_style(self):
        print("1. 紧凑 (compact)")
        print("2. 标准 (standard)")
        print("3. 展开 (expanded)")
        choice = read_choice("请选择显示样式: ", (1, 2, 3))
        if self.config.set_board_style(STYLE_OPTIONS[choice]):
            print("棋盘显示样式已更新。")
        else:
            print("样式设置失败。")

    def _clear_all_data(self):
        confirm = input("此操作将清空所有对局与玩家数据，确认请输入 YES: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        print("所有数据已清空，系统已恢复默认状态。")
