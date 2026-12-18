"""Command line lobby: main menu, battle start and continuation, history, configuration
and the data analysis center."""

import datetime
import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
OPPONENT_LEVEL_NAMES = {"novice": "新手(<5局)", "intermediate": "中级(5-19局)",
                        "expert": "高手(>=20局)"}


def format_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class MainMenu:
    GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}

    def __init__(self, db_path, config_path=None, export_dir=None, input_func=input):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager(config_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.export_dir = export_dir or os.getcwd()
        self._input = input_func

    # ----- common helpers --------------------------------------------------------
    def _ask(self, prompt):
        return self._input(prompt).strip()

    def ask_int(self, prompt, minimum, maximum):
        """Repeat until the user enters an integer in [minimum, maximum]."""
        while True:
            raw = self._ask(prompt)
            if raw.isdigit() and minimum <= int(raw) <= maximum:
                return int(raw)
            print(f"输入错误，请输入 {minimum} 至 {maximum} 之间的数字。")

    # ----- lobby -----------------------------------------------------------------
    def run(self):
        self._report_recovery()
        try:
            while True:
                self._print_main_menu()
                choice = self.ask_int("请输入功能编号: ", 1, 5)
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                else:
                    self._exit_system()
                    break
        except (EOFError, KeyboardInterrupt):
            print("\n检测到异常退出，正在保存系统状态...")
            self._exit_system()
        finally:
            self.db.close()

    def _print_main_menu(self):
        print("\n==============================")
        print("  棋类对战与数据统计系统")
        print("==============================")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")

    def _report_recovery(self):
        unfinished = self.db.list_unfinished_games()
        state = self.db.get_system_state()
        if state["last_exit_time"]:
            print(f"上次退出时间: {format_time(state['last_exit_time'])}")
        if unfinished:
            ids = ", ".join(str(row["game_id"]) for row in unfinished)
            print(f"检测到 {len(unfinished)} 局未完成的对局（编号: {ids}），"
                  f"可在菜单中选择'继续对局'恢复。")

    def _exit_system(self):
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            self.db.set_unfinished_game(unfinished[0]["game_id"])
            print("已记录未完成的对局，下次可继续。")
        else:
            self.db.set_unfinished_game(None)
        print("系统已退出，再见！")

    # ----- battles ---------------------------------------------------------------
    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋 (Gomoku)")
        print("2. 中国象棋 (Xiangqi)")
        print("3. 系统配置 (System Configuration)")
        print("0. 返回主菜单")
        choice = self.ask_int("请选择: ", 0, 3)
        if choice == 0:
            return
        if choice == 3:
            self.system_configuration()
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        player1 = self._select_player("请输入玩家一(先手)的ID (0 返回): ")
        if player1 is None:
            return
        player2 = self._select_player("请输入玩家二的ID (0 返回): ", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        self._run_game(game)

    def _select_player(self, prompt, exclude_id=None):
        players = self.players.list_players()
        if not players:
            print("当前没有玩家，请先在'系统配置'中创建玩家。")
            return None
        self._print_players(players)
        valid = {p.player_id: p for p in players if p.player_id != exclude_id}
        while True:
            raw = self._ask(prompt)
            if raw == "0":
                return None
            if raw.isdigit() and int(raw) in valid:
                return valid[int(raw)]
            print("输入错误：请输入列表中有效的玩家ID（0 返回）。")

    def _create_game(self, game_type, player1, player2):
        game_class = self.GAME_CLASSES[game_type]
        return game_class(player1, player2, self.db, self.config)

    def _run_game(self, game):
        result = game.play()
        if result == "suspended":
            print("对局已暂存，可通过'继续对局'恢复。")

    def continue_battle(self):
        rows = self.db.list_unfinished_games()
        if not rows:
            print("没有未完成的对局。")
            return
        print("\n编号  类型      玩家一        玩家二        开始时间             已下步数")
        for row in rows:
            print(f"{row['game_id']:<6}{GAME_NAMES.get(row['game_type'], ''):<10}"
                  f"{str(row['player1_name']):<14}{str(row['player2_name']):<14}"
                  f"{format_time(row['start_time']):<21}{row['total_moves']}")
        available = {row["game_id"]: row for row in rows}
        while True:
            raw = self._ask("请输入要继续的对局编号 (0 返回): ")
            if raw == "0":
                return
            if raw.isdigit() and int(raw) in available:
                break
            print("输入错误：未找到该未完成对局的编号。")
        row = available[int(raw)]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局的玩家信息缺失，无法继续。")
            return
        game = self._create_game(row["game_type"], player1, player2)
        try:
            game.resume(row["game_id"], row["start_time"], row["move_sequence"] or "")
        except ValueError as exc:
            print(f"对局恢复失败：{exc}")
            return
        print(f"已恢复对局 {row['game_id']}，共 {len(game.notations)} 手。")
        self._run_game(game)

    # ----- history ---------------------------------------------------------------
    def _result_text(self, row):
        if row["status"] == "in_progress":
            return "进行中"
        if row["victory_result"] == "draw":
            return "平局"
        if row["winner_name"]:
            return f"{row['winner_name']} 获胜"
        return "胜负未知"

    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        print("\n编号  类型      玩家一        玩家二        开始时间             "
              "结束时间             步数  结果            状态")
        for row in rows:
            print(f"{row['game_id']:<6}{GAME_NAMES.get(row['game_type'], ''):<10}"
                  f"{str(row['player1_name']):<14}{str(row['player2_name']):<14}"
                  f"{format_time(row['start_time']):<21}{format_time(row['end_time']):<21}"
                  f"{row['total_moves']:<6}{self._result_text(row):<16}{row['status']}")
            print(f"       关键走法序列: {row['move_sequence'] or '-'}")

    # ----- analysis center -------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 近7日对局频率排行")
            print("2. 胜率统计")
            print("3. 开局序列分析与热力图")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = self.ask_int("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_openings()
            else:
                self._export_data()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日内没有对局记录。")
            return
        print("\n排名  玩家              近7日对局数")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"{rank:<6}{name:<18}{count}")

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            print("当前没有玩家。")
            return
        print("\nID    玩家              已完成对局   总胜率")
        for player in players:
            rate = self.analytics.get_win_rate(player.player_id)
            games = len(self.analytics._finished_games_of(player.player_id))
            print(f"{player.player_id:<6}{player.name:<18}{games:<13}{rate:.2%}")
        raw = self._ask("输入玩家ID查看详细统计 (0 返回): ")
        valid = {p.player_id: p for p in players}
        if raw.isdigit() and int(raw) in valid:
            self._show_player_win_detail(valid[int(raw)])

    def _show_player_win_detail(self, player):
        print(f"\n--- {player.name} 的胜率详情 ---")
        for game_type, label in (("gomoku", "五子棋"), ("xiangqi", "中国象棋"), (None, "全部")):
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print(f"{label} 胜率: {rate:.2%}")
        print("按周统计:")
        for period, rate, games in self.analytics.get_win_rate_by_period(player.player_id, "weekly"):
            print(f"  {period}: {rate:.2%} ({games} 局)")
        print("按月统计:")
        for period, rate, games in self.analytics.get_win_rate_by_period(player.player_id, "monthly"):
            print(f"  {period}: {rate:.2%} ({games} 局)")
        print("按对手等级统计:")
        by_level = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        if not by_level:
            print("  暂无数据")
        for level, rate in by_level.items():
            print(f"  {OPPONENT_LEVEL_NAMES[level]}: {rate:.2%}")

    def _show_openings(self):
        print("1. 五子棋  2. 中国象棋  0. 返回")
        choice = self.ask_int("请选择棋类: ", 0, 2)
        if choice == 0:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        patterns = self.analytics.get_opening_patterns(game_type)
        print("\n高频开局走法序列 (SPMF 风格序列模式挖掘):")
        if not patterns:
            print("  数据不足，无法发现高频序列。")
        for pattern in patterns[:20]:
            print(f"  {pattern.sequence}   支持度: {pattern.support}")
        print("\n开局热力图 (前10手落点):")
        print(self.analytics.build_opening_heatmap(game_type))

    def _export_data(self):
        print("1. 近7日对局频率排行  2. 胜率统计  3. 五子棋开局序列  4. 象棋开局序列  0. 返回")
        choice = self.ask_int("请选择导出内容: ", 0, 4)
        if choice == 0:
            return
        stamp = int(time.time())
        if choice == 1:
            path = os.path.join(self.export_dir, f"activity_ranking_{stamp}.csv")
            self.analytics.export_activity_ranking(path, 7)
        elif choice == 2:
            path = os.path.join(self.export_dir, f"win_rates_{stamp}.csv")
            self.analytics.export_win_rates(path)
        else:
            game_type = "gomoku" if choice == 3 else "xiangqi"
            path = os.path.join(self.export_dir, f"opening_patterns_{game_type}_{stamp}.csv")
            self.analytics.export_opening_patterns(path, game_type)
        print(f"导出完成: {path}")

    # ----- system configuration ----------------------------------------------------
    def system_configuration(self):
        while True:
            style = STYLE_NAMES.get(self.config.get_display_style(), "标准")
            print("\n--- 系统配置 ---")
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 查看玩家列表")
            print(f"4. 切换棋盘显示样式 (当前: {style})")
            print("5. 清空所有系统数据（恢复默认状态）")
            print("0. 返回")
            choice = self.ask_int("请选择: ", 0, 5)
            if choice == 0:
                return
            if choice == 1:
                self._create_player()
            elif choice == 2:
                self._delete_player()
            elif choice == 3:
                self._list_players()
            elif choice == 4:
                self._switch_style()
            else:
                self._clear_all_data()

    def _print_players(self, players):
        print("\nID    玩家名称")
        for player in players:
            print(f"{player.player_id:<6}{player.name}")

    def _create_player(self):
        name = self._ask("请输入玩家名称 (1-20 个字符): ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、超过20个字符或已存在。")
        else:
            print(f"创建成功：玩家 {player.name}，ID 为 {player.player_id}。")

    def _delete_player(self):
        players = self.players.list_players()
        if not players:
            print("当前没有玩家。")
            return
        self._print_players(players)
        raw = self._ask("请输入要删除的玩家ID (0 取消): ")
        if raw == "0":
            return
        if not raw.isdigit():
            print("输入错误：请输入数字ID。")
            return
        if self.players.delete_player(int(raw)):
            print("玩家已删除。")
        else:
            print("删除失败：玩家不存在或正在进行未完成的对局。")

    def _list_players(self):
        players = self.players.list_players()
        if not players:
            print("当前没有玩家。")
            return
        self._print_players(players)

    def _switch_style(self):
        new_style = self.config.cycle_display_style()
        self.config.save()
        print(f"棋盘显示样式已切换为: {STYLE_NAMES[new_style]}")

    def _clear_all_data(self):
        confirm = self._ask("此操作将清空所有对局、玩家和日志数据。输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self.config.save()
        print("所有系统数据已清空，系统已恢复默认状态。")
