"""Command line lobby, system configuration, history and analysis menus."""

import os
import time
from typing import List, Optional

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, ConfigManager
from utils.console import ask_int, confirm, prompt

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
MAIN_MENU = [
    "开始新对局",
    "继续对局",
    "查看历史数据",
    "数据分析中心",
    "退出系统",
]
STYLE_NAMES = {"compact": "紧凑模式", "standard": "标准模式", "expanded": "展开模式"}


def _project_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _default_db_path() -> str:
    return os.path.join(_project_root(), "data", "battle.db")


def _format_time(timestamp: Optional[int]) -> str:
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class GameApp:
    """Top-level application controller."""

    def __init__(self, db_path: Optional[str] = None, config_path: Optional[str] = None) -> None:
        self.db = DatabaseManager(db_path or _default_db_path())
        self.config = ConfigManager(config_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------
    # lobby
    # ------------------------------------------------------------------
    def run(self) -> None:
        try:
            unfinished = len(self.db.get_games(status="ongoing"))
            if unfinished:
                print(f"检测到 {unfinished} 场未完成对局，可在“继续对局”中恢复。")
            self._main_loop()
        finally:
            self.db.close()

    def _print_main_menu(self) -> None:
        print("\n==== 棋类对战与数据统计系统 ====")
        for index, title in enumerate(MAIN_MENU, start=1):
            print(f"{index}. {title}")
        print("（输入 c 进入系统配置）")

    def _main_loop(self) -> None:
        while True:
            self._print_main_menu()
            text = prompt("请输入功能编号 (1-5): ")
            if text.lower() == "c":
                self.system_config_menu()
                continue
            if not text.isdigit() or not 1 <= int(text) <= len(MAIN_MENU):
                print("输入无效，请输入 1 到 5 之间的数字。")
                continue
            choice = int(text)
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
                return

    # ------------------------------------------------------------------
    # battles
    # ------------------------------------------------------------------
    def _select_player(self, title: str, exclude_id: Optional[int] = None) -> Optional[Player]:
        players = self.players.list_players()
        if not players:
            print("暂无玩家，请先在系统配置中创建玩家。")
            return None
        print(title)
        for player in players:
            print(f"  ID {player.player_id}: {player.name}")
        while True:
            text = prompt("请输入玩家ID（输入 0 取消）: ")
            if text == "0":
                return None
            if not text.isdigit():
                print("输入无效，请输入玩家ID数字。")
                continue
            player = self.players.get_player(int(text))
            if player is None:
                print("未找到该玩家ID。")
                continue
            if exclude_id is not None and player.player_id == exclude_id:
                print("两名玩家不能相同。")
                continue
            return player

    def start_new_battle(self) -> None:
        choice = ask_int("请选择对局类型 (1 五子棋, 2 中国象棋, 0 返回): ", 0, 2)
        if choice == 0:
            return
        player1 = self._select_player("请选择第一位玩家（五子棋为黑方，象棋为红方）:")
        if player1 is None:
            return
        player2 = self._select_player("请选择第二位玩家:", exclude_id=player1.player_id)
        if player2 is None:
            return
        if choice == 1:
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.start()

    def continue_battle(self) -> None:
        records = [row for row in self.db.get_game_history() if row["status"] == "ongoing"]
        if not records:
            print("没有可继续的未完成对局。")
            return
        for row in records:
            print(
                f"ID {row['game_id']} | {GAME_NAMES.get(row['game_type'], row['game_type'])} | "
                f"{row['player1_name']} vs {row['player2_name']} | "
                f"已走 {row['total_moves']} 手 | 开始于 {_format_time(row['start_time'])}"
            )
        text = prompt("请输入要继续的对局ID（输入 0 取消）: ")
        if not text.isdigit() or int(text) == 0:
            return
        selected = next((row for row in records if row["game_id"] == int(text)), None)
        if selected is None:
            print("未找到该未完成对局。")
            return
        player1 = self.players.get_player(selected["player1_id"])
        player2 = self.players.get_player(selected["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家已被删除，无法恢复。")
            return
        moves = self.db.get_cached_moves(selected["game_id"])
        if selected["game_type"] == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        try:
            game.start(resume_game_id=selected["game_id"], resume_moves=moves)
        except ValueError as error:
            print(f"恢复对局失败：{error}")

    # ------------------------------------------------------------------
    # history
    # ------------------------------------------------------------------
    def view_history(self) -> None:
        rows = self.db.get_game_history()
        if not rows:
            print("暂无历史对局数据。")
            return
        print(f"{'ID':>4} {'类型':<8} {'玩家1':<12} {'玩家2':<12} {'开始时间':<17} "
              f"{'手数':>4} {'结果':<12} {'状态':<8}")
        for row in rows:
            if row["status"] == "finished":
                result = row["winner_name"] or "平局"
                result = f"胜者:{result}"
            else:
                result = "-"
            status = "已结束" if row["status"] == "finished" else "进行中"
            print(f"{row['game_id']:>4} {GAME_NAMES.get(row['game_type'], ''):<8} "
                  f"{str(row['player1_name']):<12} {str(row['player2_name']):<12} "
                  f"{_format_time(row['start_time']):<17} {row['total_moves']:>4} "
                  f"{result:<12} {status:<8}")
        text = prompt("输入对局ID查看详情（输入 0 返回）: ")
        if not text.isdigit() or int(text) == 0:
            return
        selected = next((row for row in rows if row["game_id"] == int(text)), None)
        if selected is None:
            print("未找到该对局。")
            return
        print(f"对局 {selected['game_id']} 走法序列: {selected['move_sequence'] or '(无)'}")
        logs = self.db.get_operation_logs(selected["game_id"])
        print("操作日志:")
        for entry in logs or ["(无)"]:
            print(f"  - {entry}")

    # ------------------------------------------------------------------
    # analysis
    # ------------------------------------------------------------------
    def analysis_center(self) -> None:
        while True:
            print("\n---- 数据分析中心 ----")
            print("1. 近7天活跃度排行")
            print("2. 胜率统计")
            print("3. 高频走法序列与开局热力图")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回")
            choice = ask_int("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_behaviour()
            else:
                self._export_csv()

    def _show_ranking(self) -> None:
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天暂无对局记录。")
            return
        print("近7天对战次数排行:")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"  {index}. {name}: {count} 场")

    def _show_win_rates(self) -> None:
        player = self._select_player("请选择要统计的玩家:")
        if player is None:
            return
        type_choice = ask_int("对局类型 (0 全部, 1 五子棋, 2 中国象棋): ", 0, 2)
        game_type = {0: None, 1: "gomoku", 2: "xiangqi"}[type_choice]
        print(f"总胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        for period in ("weekly", "monthly"):
            rates = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            label = "按周" if period == "weekly" else "按月"
            print(f"{label}胜率:")
            for key, rate in rates.items():
                print(f"  {key}: {rate:.2%}")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        print("按对手等级胜率:")
        for level, rate in levels.items():
            print(f"  {level}: {rate:.2%}")

    def _show_behaviour(self) -> None:
        print(self.analytics.get_opening_heatmap(10))
        sequences = self.analytics.get_frequent_move_sequences("gomoku")
        if not sequences:
            print("暂无足够的走法数据用于序列挖掘。")
            return
        print("高频开局走法序列（前6手，支持度≥2）:")
        for sequence, support in sequences[:10]:
            print(f"  {' -> '.join(sequence)}  (支持度: {support})")

    def _export_csv(self) -> None:
        default_path = os.path.join(_project_root(), "data", "analysis_export.csv")
        path = prompt(f"请输入导出路径（回车使用 {default_path}）: ") or default_path
        try:
            count = self.analytics.export_analysis_csv(path)
        except OSError as error:
            print(f"导出失败：{error}")
            return
        print(f"导出完成，共 {count} 条记录，文件: {path}")

    # ------------------------------------------------------------------
    # system configuration
    # ------------------------------------------------------------------
    def system_config_menu(self) -> None:
        while True:
            print("\n---- 系统配置 ----")
            print("1. 玩家管理")
            print("2. 棋盘显示风格")
            print("3. 清空全部数据（恢复默认状态）")
            print("0. 返回主菜单")
            choice = ask_int("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._player_management()
            elif choice == 2:
                self._style_menu()
            else:
                self._clear_all_data()

    def _player_management(self) -> None:
        while True:
            print("\n-- 玩家管理 --")
            for player in self.players.list_players():
                print(f"  ID {player.player_id}: {player.name}")
            print("1. 创建玩家  2. 删除玩家  0. 返回")
            choice = ask_int("请选择: ", 0, 2)
            if choice == 0:
                return
            if choice == 1:
                name = prompt("请输入玩家名称（1-20 个字符）: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                else:
                    print(f"创建成功，玩家ID为 {player.player_id}。")
            else:
                text = prompt("请输入要删除的玩家ID: ")
                if not text.isdigit():
                    print("输入无效，请输入玩家ID数字。")
                    continue
                if self.players.delete_player(int(text)):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家ID。")

    def _style_menu(self) -> None:
        print("\n-- 棋盘显示风格 --")
        for index, style in enumerate(BOARD_STYLES, start=1):
            marker = "*" if style == self.config.board_style else " "
            print(f"{marker} {index}. {STYLE_NAMES[style]}")
        choice = ask_int("请选择风格 (1-3，0 返回): ", 0, 3)
        if choice == 0:
            return
        if self.config.set_board_style(BOARD_STYLES[choice - 1]):
            self._save_config()
            print(f"已切换为{STYLE_NAMES[BOARD_STYLES[choice - 1]]}。")

    def _clear_all_data(self) -> None:
        if not confirm("警告：将清空所有玩家、对局与日志数据，输入 y 确认: "):
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        self._save_config()
        print("系统数据已清空，恢复为默认状态。")

    def _save_config(self) -> None:
        try:
            self.config.save()
        except OSError as error:
            print(f"配置保存失败：{error}")
