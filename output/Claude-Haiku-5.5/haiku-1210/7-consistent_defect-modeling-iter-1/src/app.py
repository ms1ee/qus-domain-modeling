"""Command line application: lobby menu, battle sessions, history, analysis centre and system configuration."""

import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from data.export import CSVExporter, build_default_sections
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DATA_DIR, DEFAULT_DB_FILE, ConfigManager

MENU_OPTIONS = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
EXPORT_PATH = os.path.join(DATA_DIR, "analysis_export.csv")


class ExitProgram(Exception):
    """Raised when the input stream ends."""


def _fmt_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class BattleApp:
    def __init__(self, db_path=None, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path or DEFAULT_DB_FILE)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.active_game = None

    # ------------------------------------------------------------------ utils
    def _input(self, prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            raise ExitProgram()

    # -------------------------------------------------------------- lifecycle
    def run(self):
        try:
            self._show_startup_notice()
            while True:
                choice = self._main_menu()
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                else:
                    print("感谢使用，再见！")
                    break
        except ExitProgram:
            print("\n输入结束，系统退出。")
        finally:
            if self.active_game is not None:
                try:
                    self.active_game.save_progress()
                except Exception as exc:  # keep shutdown robust
                    print(f"保存未完成对局失败：{exc}")
                self.active_game = None
            self.db.close()

    def _show_startup_notice(self):
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对局，可通过『继续对局』恢复。")

    def _main_menu(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        for index, name in enumerate(MENU_OPTIONS, 1):
            print(f"  {index}. {name}")
        while True:
            raw = self._input(f"请输入功能编号 (1-{len(MENU_OPTIONS)}): ")
            if raw.isdigit() and 1 <= int(raw) <= len(MENU_OPTIONS):
                return int(raw)
            print(f"输入无效，请输入 1 到 {len(MENU_OPTIONS)} 之间的数字。")

    # ------------------------------------------------------------ new battle
    def start_new_battle(self):
        print("\n请选择游戏类型：")
        print("  1. 五子棋")
        print("  2. 中国象棋")
        print("  3. 系统配置")
        print("  0. 返回")
        while True:
            choice = self._input("请输入编号: ")
            if choice == "0":
                return
            if choice == "3":
                self.system_config()
                return
            if choice in ("1", "2"):
                break
            print("输入无效，请重新输入。")
        game_type = "gomoku" if choice == "1" else "xiangqi"

        player1 = self._select_player("请选择玩家1", None)
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家2", player1)
        if player2 is None:
            return

        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.start()
        print(f"已开始{GAME_NAMES[game_type]}对局 #{game.battle_id}")
        self.play_game(game)

    def _select_player(self, title, exclude):
        while True:
            players = self.player_manager.list_players()
            print(f"\n{title}  (玩家档案 {len(players)}/{self.config.max_player_profiles})")
            for player in players:
                print(f"  ID: {player.player_id}  名称: {player.name}")
            raw = self._input("输入玩家ID或名称选择；输入 new 新建玩家；0 取消: ")
            if raw == "0":
                return None
            if raw.lower() == "new":
                name = self._input("请输入新玩家名称: ")
                created = self.player_manager.create_player(name)
                if created is None:
                    print("创建失败：名称为空、过长或已存在。")
                    continue
                print(f"已创建玩家 {created.name}（ID: {created.player_id}）")
                candidate = created
            else:
                candidate = self.player_manager.find_player(raw)
                if candidate is None:
                    print("未找到该玩家，请重新输入。")
                    continue
            if exclude is not None and candidate.player_id == exclude.player_id:
                print("两名玩家不能是同一人，请重新选择。")
                continue
            return candidate

    # -------------------------------------------------------- battle session
    def _print_help(self, game):
        print("\n指令: help 帮助 | undo 悔棋(仅一步) | forfeit 认输 | save 保存退出")
        if isinstance(game, XiangqiGame):
            print("走法示例: b2 b4（列 a-i，行 0-9，红方在下方 9 行）| tip 提示")
        else:
            print("落子示例: A10（列 A-O，行 1-15）")

    def play_game(self, game):
        self.active_game = game
        self._print_help(game)
        style = self.config.board_style
        while not game.is_finished:
            print()
            print(game.render_board(style))
            print(f"当前回合: {game.current_player.name} ({game.current_side_label()})")
            raw = self._input("请输入走法或指令: ")
            if not raw:
                continue
            command = raw.lower()
            if command in ("help", "h", "帮助"):
                self._print_help(game)
                continue
            if command in ("save", "exit", "q", "保存退出"):
                if game.save_progress():
                    print("对局已保存，可在『继续对局』中恢复。")
                self.active_game = None
                return
            if command in ("undo", "悔棋"):
                _, message = game.undo()
                print(message)
                continue
            if command in ("forfeit", "认输", "resign"):
                print(game.forfeit())
                break
            if command in ("tip", "提示") and isinstance(game, XiangqiGame):
                print(game.request_tip())
                continue
            _, message = game.play_move(raw)
            print(message)

        print()
        print(game.render_board(style))
        if game.winner is None:
            print("对局结束：平局。")
        else:
            print(f"对局结束：{game.winner.name} 获胜！")
        self.active_game = None

    # ----------------------------------------------------- continue battle
    def continue_battle(self):
        rows = self.db.list_unfinished_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        names = self.db.get_player_names()
        print("\n未完成的对局：")
        for row in rows:
            moves = len(self.db.get_moves(row["battle_id"]))
            print(
                f"  {row['battle_id']}. {GAME_NAMES.get(row['game_type'], row['game_type'])} | "
                f"{names.get(row['player1_id'], row['player1_id'])} vs "
                f"{names.get(row['player2_id'], row['player2_id'])} | "
                f"开始于 {_fmt_time(row['start_time'])} | 已走 {moves} 步"
            )
        raw = self._input("请输入要继续的对局编号 (0 返回): ")
        if raw == "0":
            return
        selected = next((r for r in rows if str(r["battle_id"]) == raw), None)
        if selected is None:
            print("编号无效。")
            return
        player1 = self.player_manager.get_player(selected["player1_id"])
        player2 = self.player_manager.get_player(selected["player2_id"])
        if player1 is None or player2 is None:
            print("对局所属玩家档案已不存在，无法恢复该对局。")
            return
        game_class = GAME_CLASSES.get(selected["game_type"])
        if game_class is None:
            print("未知的游戏类型，无法恢复。")
            return
        game = game_class(player1, player2, self.db, self.config)
        try:
            game.resume(selected["battle_id"], selected["start_time"],
                        self.db.get_moves(selected["battle_id"]))
        except ValueError as exc:
            print(f"数据恢复失败：{exc}")
            return
        print(f"已恢复对局 #{selected['battle_id']}，共 {game.move_count} 步。")
        self.play_game(game)

    # ------------------------------------------------------------- history
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        names = self.db.get_player_names()
        print("\n编号 | 游戏 | 玩家1 | 玩家2 | 开始时间 | 结束时间 | 步数 | 结果 | 状态")
        for row in rows:
            result = row["victory_result"] or "-"
            if result in names:
                result = names[result]
            print(
                f"{row['battle_id']} | {GAME_NAMES.get(row['game_type'], row['game_type'])} | "
                f"{names.get(row['player1_id'], row['player1_id'])} | "
                f"{names.get(row['player2_id'], row['player2_id'])} | "
                f"{_fmt_time(row['start_time'])} | {_fmt_time(row['end_time'])} | "
                f"{row['total_moves']} | {result} | {row['status']}"
            )
        raw = self._input("输入编号查看详情 (0 返回): ")
        if raw == "0":
            return
        row = next((r for r in rows if str(r["battle_id"]) == raw), None)
        if row is None:
            print("未找到该编号。")
            return
        print(f"\n对局 #{row['battle_id']} 详情")
        print(f"走法序列: {row['key_move_sequence'] or '(无)'}")
        print("操作日志:")
        logs = self.db.get_operation_logs(row["battle_id"])
        if not logs:
            print("  (无)")
        for log in logs:
            print(f"  [{_fmt_time(log['timestamp'])}] {log['operation_type']} {log['details']}")

    # --------------------------------------------------- analysis centre
    def analysis_center(self):
        menu = [
            "7日对战频率排行",
            "胜率统计",
            "开局热力图(五子棋)",
            "高频走法序列挖掘",
            "导出分析结果(CSV)",
        ]
        while True:
            print("\n---------- 数据分析中心 ----------")
            for index, name in enumerate(menu, 1):
                print(f"  {index}. {name}")
            print("  0. 返回主菜单")
            choice = self._input("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._show_patterns()
            elif choice == "5":
                self._export_analysis()
            else:
                print("输入无效，请输入 0-5 之间的数字。")

    def _show_activity_ranking(self):
        days = self.analytics.analysis_window_days
        ranking = self.analytics.get_activity_ranking(days)
        if not ranking:
            print(f"最近 {days} 天没有对战记录。")
            return
        print(f"最近 {days} 天对战频率排行：")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  第{rank}名  {name}  对战 {count} 场")

    def _show_win_rates(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家数据。")
            return
        names = self.db.get_player_names()
        print("玩家胜率汇总：")
        for player in players:
            overall = self.analytics.get_win_rate(player.player_id)
            gomoku = self.analytics.get_win_rate(player.player_id, "gomoku")
            xiangqi = self.analytics.get_win_rate(player.player_id, "xiangqi")
            print(f"  {player.name}: 综合 {overall:.1%} | 五子棋 {gomoku:.1%} | 中国象棋 {xiangqi:.1%}")

        period_choice = self._input("统计周期 1.周 2.月 (默认 2): ")
        period = "weekly" if period_choice == "1" else "monthly"
        print(f"\n按{'周' if period == 'weekly' else '月'}统计：")
        for row in self.analytics.get_win_rate_by_period(period):
            print(
                f"  {names.get(row['player_id'], row['player_id'])} | "
                f"{GAME_NAMES.get(row['game_type'], row['game_type'])} | {row['period_value']} | "
                f"{row['wins']}/{row['games']} | {row['win_rate']:.1%}"
            )
        print("\n按对手等级统计：")
        for row in self.analytics.get_win_rate_by_opponent_level():
            print(
                f"  {names.get(row['player_id'], row['player_id'])} | "
                f"{GAME_NAMES.get(row['game_type'], row['game_type'])} | 对手{row['opponent_level']} | "
                f"{row['wins']}/{row['games']} | {row['win_rate']:.1%}"
            )

    def _show_heatmap(self):
        heatmap = self.analytics.get_opening_heatmap("gomoku")
        print(self.analytics.render_heatmap(heatmap))

    def _show_patterns(self):
        patterns = self.analytics.mine_sequence_patterns("gomoku")
        if not patterns:
            print("未发现满足支持度的高频走法序列。")
            return
        print("高频走法序列：")
        for pattern in patterns:
            print(f"  {pattern['sequence']}  支持度 {pattern['support']}")

    def _export_analysis(self):
        raw = self._input(f"导出路径(回车默认 {EXPORT_PATH}): ")
        path = raw or EXPORT_PATH
        exporter = CSVExporter(path, include_header=True)
        sections = build_default_sections(self.analytics)
        written = exporter.export_sections(sections)
        print(f"分析结果已导出到: {written}")

    # ------------------------------------------------- system configuration
    def system_config(self):
        while True:
            print("\n---------- 系统配置 ----------")
            print("  1. 玩家管理")
            print("  2. 棋盘显示样式切换")
            print("  3. 清空所有系统数据")
            print("  0. 返回")
            choice = self._input("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_board_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入无效，请重新输入。")

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print(f"\n玩家档案: {len(players)}/{self.config.max_player_profiles}"
                  "（超出档案槽位后仍可创建新玩家ID）")
            for player in players:
                print(f"  ID: {player.player_id}  名称: {player.name}  等级: {player.level}")
            print("  1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._input("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                name = self._input("请输入玩家名称: ")
                created = self.player_manager.create_player(name)
                if created is None:
                    print("创建失败：名称为空、过长或已存在。")
                else:
                    print(f"已创建玩家 {created.name}（ID: {created.player_id}）")
            elif choice == "2":
                key = self._input("请输入要删除的玩家ID或名称: ")
                target = self.player_manager.find_player(key)
                if target is None:
                    print("未找到该玩家。")
                    continue
                confirm = self._input(f"确认删除玩家 {target.name}？输入 y 确认: ")
                if confirm.lower() == "y" and self.player_manager.delete_player(target.player_id):
                    print("玩家已删除。")
                else:
                    print("已取消删除。")
            else:
                print("输入无效。")

    def _switch_board_style(self):
        print("请选择棋盘显示样式：")
        for index, style in enumerate(BOARD_STYLES, 1):
            print(f"  {index}. {style}({STYLE_NAMES[style]})")
        print(f"当前样式: {self.config.board_style}")
        raw = self._input("请输入编号: ")
        if raw.isdigit() and 1 <= int(raw) <= len(BOARD_STYLES):
            style = BOARD_STYLES[int(raw) - 1]
            self.config.set_board_style(style)
            print(f"棋盘样式已切换为 {style}。")
        else:
            print("输入无效，未修改样式。")

    def _clear_all_data(self):
        confirm = self._input("此操作将清空所有对战数据并恢复默认配置，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        print("系统数据已恢复为默认状态。")
