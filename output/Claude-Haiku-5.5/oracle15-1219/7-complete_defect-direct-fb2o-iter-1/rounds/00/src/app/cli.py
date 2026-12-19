"""Command line application: main lobby, battle flow, system configuration and analysis."""
import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, DATA_DIR, DISPLAY_STYLES

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


class _ExitRequested(Exception):
    """Raised when standard input is closed; the application exits gracefully."""


def _fmt_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class GameApp:
    """Top-level command line controller.

    Main lobby functions: 1 Start New Battle, 2 Continue Battle, 3 View Historical Data,
    4 Data Analysis Center, 5 Exit System. Type 'c' in the lobby to open System Configuration.
    """

    def __init__(self, db_path=None, config_manager=None, input_func=input, output_func=print):
        self.config = config_manager or ConfigManager()
        self.db = DatabaseManager(db_path or self.config.get_db_path())
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self._input = input_func
        self._print = output_func

    # ----- basic I/O -----
    def _ask(self, prompt):
        try:
            return self._input(prompt).strip()
        except EOFError:
            raise _ExitRequested()

    def _print_main_menu(self):
        self._print("-" * 40)
        self._print("1. 开始新对局")
        self._print("2. 继续对局")
        self._print("3. 查看历史数据")
        self._print("4. 数据分析中心")
        self._print("5. 退出系统")
        self._print("(输入 c 进入系统配置)")

    def run(self):
        try:
            self._print("=" * 40)
            self._print("欢迎使用棋类对战与数据统计系统")
            self._report_unfinished()
            while True:
                self._print_main_menu()
                choice = self._ask("请输入功能编号: ").lower()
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
                    self.system_config()
                else:
                    self._print("输入无效，请输入 1-5 之间的数字。")
        except _ExitRequested:
            self._print("检测到输入结束，系统已退出。")
        finally:
            self.db.close()

    def _report_unfinished(self):
        ongoing = self.db.get_ongoing_games()
        if ongoing:
            self._print(f"检测到 {len(ongoing)} 局未完成对局，可通过'继续对局'恢复。")
        else:
            self.config.set_unfinished_game_id(None)

    def exit_system(self):
        ongoing = self.db.get_ongoing_games()
        if ongoing:
            self._print(f"存在 {len(ongoing)} 局未完成对局，已记录，可在下次启动后继续。")
        self._print("感谢使用，再见！")

    # ----- battles -----
    def start_new_battle(self):
        self._print("请选择对局类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._ask("请输入编号: ")
        if choice == "0":
            return
        if choice not in ("1", "2"):
            self._print("输入无效。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self._select_player("玩家一")
        if player1 is None:
            return
        player2 = self._select_player("玩家二", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.start()
        self._play(game)

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _play(self, game):
        result = game.play(input_func=self._input, output_func=self._print)
        if result == "suspended":
            self._print("对局已保存，可稍后在'继续对局'中恢复。")
        else:
            self._print("对局已结束，结果已记录。")

    def _select_player(self, label, exclude_id=None):
        while True:
            players = self.players.list_players()
            if not players:
                self._print("当前没有玩家，请先创建。")
            for player in players:
                self._print(f"  {player.player_id}. {player.name}")
            raw = self._ask(f"请选择{label}的ID（输入 n 创建新玩家，b 返回）: ")
            lowered = raw.lower()
            if lowered == "b":
                return None
            if lowered == "n":
                name = self._ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self._print("创建失败：名称为空、过长或已存在。")
                    continue
                self._print(f"已创建玩家: {player.name} (ID: {player.player_id})")
                return player
            if raw.isdigit():
                player = self.players.get_player(int(raw))
                if player is None:
                    self._print("不存在该ID的玩家。")
                elif player.player_id == exclude_id:
                    self._print("两名玩家不能相同。")
                else:
                    return player
            else:
                self._print("输入无效，请输入玩家ID。")

    def continue_battle(self):
        games = self.db.get_ongoing_games()
        if not games:
            self._print("没有未完成的对局。")
            return
        names = {p.player_id: p.name for p in self.players.list_players()}
        self._print("未完成对局列表:")
        for game in games:
            self._print(
                f"  ID {game['game_id']} | {GAME_TYPE_NAMES.get(game['game_type'], game['game_type'])} | "
                f"{names.get(game['player1_id'], '?')} vs {names.get(game['player2_id'], '?')} | "
                f"开始 {_fmt_time(game['start_time'])}"
            )
        raw = self._ask("请输入要继续的对局ID（b 返回）: ")
        if raw.lower() == "b" or not raw.isdigit():
            return
        record = next((g for g in games if g["game_id"] == int(raw)), None)
        if record is None:
            self._print("未找到该未完成对局。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            self._print("对局玩家数据缺失，无法恢复。")
            return
        game = self._create_game(record["game_type"], player1, player2)
        game.game_id = record["game_id"]
        game.start_time = record["start_time"]
        try:
            game.replay_moves(self.db.load_moves(record["game_id"]))
        except ValueError as error:
            self._print(f"对局数据损坏，无法恢复: {error}")
            return
        self.config.set_unfinished_game_id(record["game_id"])
        self._print(f"已恢复对局 ID {record['game_id']}，共 {len(game.move_history)} 步。")
        if game.finished:
            self._print("该对局已结束。")
            return
        self._play(game)

    # ----- history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            self._print("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.players.list_players()}
        self._print("ID | 类型 | 玩家一 | 玩家二 | 开始时间 | 结束时间 | 步数 | 胜者 | 状态")
        for game in games:
            winner = names.get(game["winner_id"], "-") if game["winner_id"] is not None else "-"
            self._print(
                f"{game['game_id']} | {GAME_TYPE_NAMES.get(game['game_type'], game['game_type'])} | "
                f"{names.get(game['player1_id'], '?')} | {names.get(game['player2_id'], '?')} | "
                f"{_fmt_time(game['start_time'])} | {_fmt_time(game['end_time'])} | "
                f"{game['total_moves']} | {winner} | {game['status']}"
            )
        raw = self._ask("输入对局ID查看走法详情（回车返回）: ")
        if raw.isdigit():
            game = self.db.get_game(int(raw))
            if game is None:
                self._print("未找到该对局。")
            else:
                self._print(f"对局 {game['game_id']} 走法: {game['move_sequence'] or '(无)'}")
                self._print(f"结果: {game['result'] or '进行中'}")

    # ----- system configuration -----
    def system_config(self):
        while True:
            self._print("=== 系统配置 ===")
            self._print("1. 玩家管理")
            self._print("2. 切换棋盘显示风格 (当前: " + self.config.get_display_style() + ")")
            self._print("3. 清空所有数据")
            self._print("0. 返回")
            choice = self._ask("请输入编号: ")
            if choice == "1":
                self._player_management()
            elif choice == "2":
                self._change_display_style()
            elif choice == "3":
                self._clear_all_data()
            elif choice == "0":
                return
            else:
                self._print("输入无效。")

    def _player_management(self):
        while True:
            self._print("=== 玩家管理 ===")
            self._print("1. 查看玩家  2. 创建玩家  3. 删除玩家  0. 返回")
            choice = self._ask("请输入编号: ")
            if choice == "1":
                players = self.players.list_players()
                if not players:
                    self._print("暂无玩家。")
                for player in players:
                    self._print(f"  {player.player_id}. {player.name}")
            elif choice == "2":
                name = self._ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                self._print("创建成功。" if player else "创建失败：名称为空、过长或已存在。")
            elif choice == "3":
                raw = self._ask("请输入要删除的玩家ID: ")
                if raw.isdigit() and self.players.delete_player(int(raw)):
                    self._print("删除成功。")
                else:
                    self._print("删除失败：玩家不存在。")
            elif choice == "0":
                return
            else:
                self._print("输入无效。")

    def _change_display_style(self):
        self._print("可选风格: " + " / ".join(DISPLAY_STYLES))
        style = self._ask("请输入风格名称（回车取消）: ").lower()
        if not style:
            return
        try:
            self.config.set_display_style(style)
            self._print(f"显示风格已切换为 {style}。")
        except ValueError as error:
            self._print(str(error))

    def _clear_all_data(self):
        confirm = self._ask("此操作将清空所有数据并恢复默认状态，输入 YES 确认: ")
        if confirm != "YES":
            self._print("已取消。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        self._print("所有数据已清空，系统已恢复默认状态。")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            self._print("=== 数据分析中心 ===")
            self._print("1. 七日对局频率排行")
            self._print("2. 胜率统计（按类型）")
            self._print("3. 周/月胜率统计")
            self._print("4. 对手等级胜率")
            self._print("5. 开局序列挖掘与热力图")
            self._print("6. 导出 CSV")
            self._print("0. 返回")
            choice = self._ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_period_win_rate()
            elif choice == "4":
                self._show_opponent_level()
            elif choice == "5":
                self._show_opening_analysis()
            elif choice == "6":
                self._export_csv()
            else:
                self._print("输入无效。")

    def _choose_player_id(self):
        raw = self._ask("请输入玩家ID（b 返回）: ")
        if not raw.isdigit():
            return None
        player = self.players.get_player(int(raw))
        if player is None:
            self._print("不存在该玩家。")
            return None
        return player

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self._print("最近七天没有对局记录。")
            return
        self._print("排名 | 玩家 | 七日对局次数")
        for index, (name, count) in enumerate(ranking, start=1):
            self._print(f"{index:>4} | {name} | {count}")

    def _show_win_rate(self):
        player = self._choose_player_id()
        if player is None:
            return
        self._print("类型: 1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._ask("请输入编号: ")
        game_type = {"2": "gomoku", "3": "xiangqi"}.get(choice)
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        self._print(f"{player.name} 胜率: {rate * 100:.2f}%")

    def _show_period_win_rate(self):
        player = self._choose_player_id()
        if player is None:
            return
        period = self._ask("周期: 1. 周  2. 月: ")
        period_name = {"1": "weekly", "2": "monthly"}.get(period)
        if period_name is None:
            self._print("输入无效。")
            return
        rates = self.analytics.get_win_rate_by_period(player.player_id, period_name)
        if not rates:
            self._print("暂无已完成对局。")
            return
        for key, rate in rates.items():
            self._print(f"{key}: {rate * 100:.2f}%")

    def _show_opponent_level(self):
        player = self._choose_player_id()
        if player is None:
            return
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        if not levels:
            self._print("暂无已完成对局。")
            return
        labels = {"strong": "强者(>=60%)", "medium": "中等(40%-60%)", "weak": "弱者(<40%)"}
        for level, rate in levels.items():
            self._print(f"对手{labels[level]}: 胜率 {rate * 100:.2f}%")

    def _show_opening_analysis(self):
        self._print("1. 五子棋  2. 中国象棋")
        choice = self._ask("请输入编号: ")
        game_type = {"1": "gomoku", "2": "xiangqi"}.get(choice)
        if game_type is None:
            self._print("输入无效。")
            return
        patterns = self.analytics.get_opening_sequences(game_type)
        if not patterns:
            self._print("暂无足够的开局数据进行挖掘。")
        else:
            self._print("高频开局序列 (序列, 支持度):")
            for pattern, support in patterns[:10]:
                self._print(f"  {' -> '.join(pattern)}  ({support})")
        if game_type == "gomoku":
            matrix = self.analytics.get_opening_heatmap(game_type)
            self._print(self.analytics.render_heatmap_ascii(matrix))
        else:
            self._print("热力图目前仅支持五子棋。")

    def _export_csv(self):
        self._print("1. 活跃度排行  2. 胜率统计")
        choice = self._ask("请选择导出内容: ")
        default_path = os.path.join(DATA_DIR, "analysis_export.csv")
        path = self._ask(f"请输入导出路径（回车默认 {default_path}）: ") or default_path
        try:
            if choice == "1":
                self.analytics.export_activity_csv(path, 7)
            elif choice == "2":
                self.analytics.export_win_rate_csv(path)
            else:
                self._print("输入无效。")
                return
            self._print(f"已导出到 {path}")
        except OSError as error:
            self._print(f"导出失败: {error}")
