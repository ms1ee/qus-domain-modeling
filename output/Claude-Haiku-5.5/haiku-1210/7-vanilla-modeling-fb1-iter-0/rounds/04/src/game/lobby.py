"""Game lobby: main menu, battle sessions, history, analysis center and system configuration."""

import json
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES
from utils.console import read_line

GAME_NAMES = {"gomoku": "五子棋 (Gomoku)", "xiangqi": "中国象棋 (Xiangqi)"}
REASON_TEXT = {
    "five_in_a_row": "五连获胜",
    "forfeit": "认输",
    "checkmate": "将死",
    "stalemate": "困毙",
    "draw": "和棋",
}


def fmt_time(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class GameLobby:
    MENU_ITEMS = (
        ("Start New Battle", "开始新对局"),
        ("Continue Battle", "继续对局"),
        ("View Historical Data", "查看历史数据"),
        ("Data Analysis Center", "数据分析中心"),
        ("Exit System", "退出系统"),
    )

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = PlayerManager(db_manager, config_manager.max_player_profiles)
        self.analytics = AnalyticsCenter(db_manager)
        self.last_exit_time = None
        self.selected_menu_option = None

    # ----- startup / menu ------------------------------------------------
    def start(self):
        self._load_last_exit_time()
        self._show_recovery_notice()
        while True:
            self._show_main_menu()
            choice = read_line("请输入功能编号 (1-5，输入 C 进入系统配置): ").strip()
            if choice.lower() == "c":
                self.system_config_menu()
                continue
            if choice not in ("1", "2", "3", "4", "5"):
                print("输入无效：请输入 1 到 5 之间的数字。")
                continue
            self.selected_menu_option = self.MENU_ITEMS[int(choice) - 1][0]
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            else:
                self.exit_system()
                return

    def _show_main_menu(self):
        print("\n" + "=" * 44)
        print("     棋类对战与数据统计系统")
        print("=" * 44)
        for idx, (eng, cn) in enumerate(self.MENU_ITEMS, 1):
            print(f"  {idx}. {cn} ({eng})")
        print("=" * 44)

    def _load_last_exit_time(self):
        value = self.db.get_state("last_exit_time")
        try:
            self.last_exit_time = float(value) if value else None
        except ValueError:
            self.last_exit_time = None

    def _show_recovery_notice(self):
        unfinished = self.db.get_unfinished_games()
        if self.last_exit_time:
            print(f"上次退出时间: {fmt_time(self.last_exit_time)}")
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对局（已自动保存），可通过'继续对局'恢复。")

    def exit_system(self):
        self.db.set_state("last_exit_time", time.time())
        self.config.save()
        print("感谢使用，系统已退出。")

    # ----- helpers -------------------------------------------------------
    def _choose_player(self, title, exclude_id=None):
        players = [p for p in self.player_manager.list_players() if p.player_id != exclude_id]
        if not players:
            print("没有可选的玩家档案，请先在系统配置中创建玩家。")
            return None
        print(title)
        for idx, player in enumerate(players, 1):
            print(f"  {idx}. {player.name} (ID: {player.player_id})")
        print("  0. 取消")
        while True:
            choice = read_line("请输入编号: ").strip()
            if choice == "0":
                return None
            if choice.isdigit() and 1 <= int(choice) <= len(players):
                return players[int(choice) - 1]
            print("输入无效：请输入列表中的编号。")

    def _choose_game_type(self):
        print("请选择对局类型: 1. 五子棋 (Gomoku)  2. 中国象棋 (Xiangqi)  0. 返回")
        while True:
            choice = read_line("请输入编号: ").strip()
            if choice == "0":
                return None
            if choice == "1":
                return "gomoku"
            if choice == "2":
                return "xiangqi"
            print("输入无效：请输入 0、1 或 2。")

    def _player_name(self, player_id):
        row = self.db.get_player(player_id)
        return row["name"] if row else "(已删除)"

    def _run_game(self, game):
        result = game.play()
        if result == "finished":
            if game.winner_id:
                print(f"胜者: {self._player_name(game.winner_id)}")
            else:
                print("本局无胜者（和棋）。")
        else:
            print("对局已暂存，返回主菜单。")

    # ----- battles -------------------------------------------------------
    def start_new_battle(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        if len(self.player_manager.list_players()) < 2:
            print("至少需要两名玩家档案，请先在系统配置中创建玩家。")
            return
        player1 = self._choose_player("选择玩家1（五子棋黑方 / 象棋红方，先手）")
        if player1 is None:
            return
        player2 = self._choose_player("选择玩家2（五子棋白方 / 象棋黑方）", exclude_id=player1.player_id)
        if player2 is None:
            return
        cls = GomokuGame if game_type == "gomoku" else XiangqiGame
        game = cls(player1, player2, self.db, self.config)
        game.start_new()
        print(f"对局 #{game.game_id} 开始：{GAME_NAMES[game_type]}")
        self._run_game(game)

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        print("未完成对局列表:")
        for idx, row in enumerate(unfinished, 1):
            print(f"  {idx}. 对局#{row['game_id']} | {GAME_NAMES.get(row['game_type'], row['game_type'])} | "
                  f"{self._player_name(row['player1_id'])} vs {self._player_name(row['player2_id'])} | "
                  f"开始于 {fmt_time(row['start_time'])}")
        print("  0. 返回")
        while True:
            choice = read_line("请输入编号: ").strip()
            if choice == "0":
                return
            if choice.isdigit() and 1 <= int(choice) <= len(unfinished):
                break
            print("输入无效：请输入列表中的编号。")
        row = unfinished[int(choice) - 1]
        player1 = self.player_manager.get_player(row["player1_id"])
        player2 = self.player_manager.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家档案已被删除，无法恢复。")
            return
        snapshot = self.db.get_latest_snapshot(row["game_id"])
        try:
            moves = json.loads(snapshot["state_data"]) if snapshot else []
        except (ValueError, TypeError):
            moves = []
        cls = GomokuGame if row["game_type"] == "gomoku" else XiangqiGame
        game = cls(player1, player2, self.db, self.config)
        try:
            game.resume(row["game_id"], moves, row["start_time"])
        except ValueError as exc:
            print(f"恢复失败：{exc}")
            return
        print(f"已恢复对局 #{row['game_id']}，共 {len(game.moves)} 手。")
        self._run_game(game)

    # ----- history -------------------------------------------------------
    def view_history(self):
        rows = self.db.get_history()
        if not rows:
            print("暂无历史对局记录。")
            return
        print("\n" + "=" * 100)
        for row in rows:
            status = {"finished": "已结束", "in_progress": "进行中", "aborted": "已中止"}.get(
                row["status"], row["status"])
            winner = self._player_name(row["winner_id"]) if row["winner_id"] else "无"
            reason = REASON_TEXT.get(row["end_reason"], row["end_reason"] or "-")
            key_moves = " ".join((row["move_sequence"] or "").split()[:10]) or "-"
            print(f"对局ID: {row['game_id']} | 类型: {GAME_NAMES.get(row['game_type'], row['game_type'])}")
            print(f"  玩家1: {self._player_name(row['player1_id'])} | 玩家2: {self._player_name(row['player2_id'])}")
            print(f"  开始: {fmt_time(row['start_time'])} | 结束: {fmt_time(row['end_time'])}")
            print(f"  总步数: {row['total_moves']} | 胜者: {winner} | 结果: {reason} | 状态: {status}")
            print(f"  关键走法(前10手): {key_moves}")
            print("-" * 100)

    # ----- analysis center -----------------------------------------------
    def analysis_center(self):
        while True:
            print("\n=== 数据分析中心 ===")
            print("1. 近7天对局活跃度排行")
            print("2. 胜率统计")
            print("3. 高频走法序列挖掘")
            print("4. 开局热力图")
            print("5. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = read_line("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_patterns()
            elif choice == "4":
                self._show_heatmap()
            elif choice == "5":
                self._export_csv()
            else:
                print("输入无效：请输入 0 到 5 之间的数字。")

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天内没有对局记录。")
            return
        print("近7天对局频次排行（滑动窗口）:")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  第{rank}名: {name} - {count} 场")

    def _show_win_rates(self):
        game_type = self._choose_game_type_optional()
        player = self._choose_player("选择要统计的玩家")
        if player is None:
            return
        print(f"\n玩家 {player.name} 的胜率统计:")
        print(f"  总体胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        print("  周胜率:")
        for start, rate in self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type):
            print(f"    {start} 起: {rate:.2%}")
        print("  月胜率:")
        for start, rate in self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type):
            print(f"    {start} 起: {rate:.2%}")
        print("  按对手等级:")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type).items():
            print(f"    {level}: {rate:.2%}")

    def _choose_game_type_optional(self):
        print("选择对局类型: 1. 五子棋  2. 中国象棋  0. 全部")
        while True:
            choice = read_line("请输入编号: ").strip()
            if choice == "0":
                return None
            if choice == "1":
                return "gomoku"
            if choice == "2":
                return "xiangqi"
            print("输入无效：请输入 0、1 或 2。")

    def _show_patterns(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        patterns = self.analytics.get_move_patterns(game_type)
        if not patterns:
            print("没有满足最小支持度的高频走法序列（需要更多已完成对局）。")
            return
        print("高频开局走法序列（前6手，连续子序列）:")
        for pattern in patterns[:20]:
            print(f"  {pattern.sequence:<24} 支持度={pattern.support:.2%}  出现次数={pattern.frequency}")

    def _show_heatmap(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        print(self.analytics.get_opening_heatmap(game_type, opening_moves=10))

    def _export_csv(self):
        path = read_line("导出文件路径 (默认 analysis_export.csv): ").strip() or "analysis_export.csv"
        game_type = self._choose_game_type_optional()
        try:
            self.analytics.export_analysis_csv(path, days=7, game_type=game_type or "gomoku")
        except OSError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"分析结果已导出至: {path}")

    # ----- system configuration -----------------------------------------
    def system_config_menu(self):
        while True:
            print("\n=== 系统配置 ===")
            print("1. 玩家档案管理")
            print(f"2. 切换棋盘显示风格 (当前: {self.config.board_style})")
            print("3. 清空所有系统数据")
            print("0. 返回主菜单")
            choice = read_line("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self.manage_players()
            elif choice == "2":
                self.switch_board_style()
            elif choice == "3":
                self.clear_all_data()
            else:
                print("输入无效：请输入 0 到 3 之间的数字。")

    def manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print(f"\n当前玩家档案 ({len(players)}/{self.config.max_player_profiles}):")
            for idx, player in enumerate(players, 1):
                print(f"  {idx}. {player.name} (ID: {player.player_id})")
            print("操作: c 新建玩家 | d 删除玩家 | b 返回")
            choice = read_line("请输入操作: ").strip().lower()
            if choice == "b":
                return
            if choice == "c":
                if len(players) >= self.config.max_player_profiles:
                    print("玩家档案已满（最多10个）。")
                    continue
                name = read_line("请输入玩家名称 (1-20字符，不可重复): ").strip()
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称无效或已存在。")
                else:
                    print(f"已创建玩家 {player.name} (ID: {player.player_id})")
            elif choice == "d":
                index = read_line("请输入要删除的玩家编号: ").strip()
                if not index.isdigit() or not 1 <= int(index) <= len(players):
                    print("输入无效：请输入列表中的编号。")
                    continue
                target = players[int(index) - 1]
                if self.player_manager.delete_player(target.player_id):
                    print(f"已删除玩家 {target.name}。")
                else:
                    print("删除失败。")
            else:
                print("输入无效：请输入 c、d 或 b。")

    def switch_board_style(self):
        print("棋盘显示风格: 1. compact(紧凑)  2. standard(标准)  3. expanded(扩展)  0. 取消")
        choice = read_line("请输入编号: ").strip()
        if choice == "0":
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(BOARD_STYLES):
            print("输入无效：请输入 0 到 3 之间的数字。")
            return
        style = BOARD_STYLES[int(choice) - 1]
        self.config.set_board_style(style)
        self.config.save()
        print(f"棋盘显示风格已切换为 {style}。")

    def clear_all_data(self):
        print("警告：此操作将删除所有玩家、对局、日志数据，并恢复默认设置。")
        if read_line("请输入 YES 确认清空: ").strip() != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self.config.save()
        self.last_exit_time = None
        print("所有系统数据已清空，已恢复默认状态。")
