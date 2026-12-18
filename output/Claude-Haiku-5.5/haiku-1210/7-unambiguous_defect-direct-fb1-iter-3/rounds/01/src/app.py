"""Command line controller: menus, battle flow, history, analysis and settings."""

import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager, STATUS_ONGOING
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DATA_DIR, ConfigManager

INVALID_CHOICE_MSG = "输入无效，请输入菜单中提供的数字选项。"
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
LEVEL_NAMES = {"strong": "强者(胜率≥60%)", "medium": "中等(40%-60%)", "weak": "新手(<40%)"}
GAME_TYPE_CHOICES = {"1": "gomoku", "2": "xiangqi"}


class GameApp:
    """Top-level application object wiring configuration, storage and games."""

    def __init__(self, db_path=None):
        self.config = ConfigManager()
        self.db = DatabaseManager(db_path or self.config.get_database_path())
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ask(prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            return None

    def _read_option(self, prompt, options):
        while True:
            value = self._ask(prompt)
            if value is None:
                return None
            if value in options:
                return value
            print(INVALID_CHOICE_MSG)

    def _load_player(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, f"已删除玩家#{player_id}")

    # ------------------------------------------------------------------
    # Entry and main menu
    # ------------------------------------------------------------------
    def run(self):
        try:
            self._check_recovery()
            while True:
                self._print_main_menu()
                choice = self._read_option("请选择功能: ", {"1", "2", "3", "4", "5", "c", "C"})
                if choice is None or choice == "5":
                    break
                if choice == "1":
                    self._start_new_battle()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analysis_center()
                else:
                    self._system_settings()
        except KeyboardInterrupt:
            print()
        finally:
            self.config.save()
            self.db.close()
        print("感谢使用，再见！")

    @staticmethod
    def _print_main_menu():
        print()
        print("=============== 棋类对战与数据统计系统 ===============")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")
        print("提示：输入 c 进入系统设置 (System Configuration)")

    def _check_recovery(self):
        """Detect unfinished battles left by an abnormal or normal exit."""
        ongoing = self.db.list_games(status=STATUS_ONGOING)
        ongoing_ids = {g["game_id"] for g in ongoing}
        for game_id in self.config.get_active_game_ids():
            if game_id not in ongoing_ids:
                self.config.remove_active_game(game_id)
        if ongoing:
            print(f"系统检测到 {len(ongoing)} 场未完成对局（已保存至数据库），"
                  f"可通过“继续对局”恢复。")

    # ------------------------------------------------------------------
    # Player selection
    # ------------------------------------------------------------------
    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"--- {title} ---")
            if players:
                for p in players:
                    print(f"  [{p.player_id}] {p.name}")
            else:
                print("  (暂无玩家)")
            print("  输入玩家编号选择；输入 n 新建玩家；输入 0 返回")
            choice = self._ask("请输入: ")
            if choice is None or choice == "0":
                return None
            if choice.lower() == "n":
                name = self._ask("请输入新玩家名称(1-12个非空白字符): ")
                if name is None:
                    return None
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称无效、重复或玩家数量已达上限(20)。")
                    continue
                print(f"已创建玩家 {player.name}（编号 {player.player_id}）")
                return player
            if choice.isdigit():
                player = self.players.get_player(int(choice))
                if player is None:
                    print(INVALID_CHOICE_MSG)
                    continue
                if player.player_id == exclude_id:
                    print("不能选择同一名玩家作为对手。")
                    continue
                return player
            print(INVALID_CHOICE_MSG)

    # ------------------------------------------------------------------
    # Battles
    # ------------------------------------------------------------------
    def _start_new_battle(self):
        print("--- 选择游戏 ---")
        print("1. 五子棋   2. 中国象棋   0. 返回")
        choice = self._read_option("请选择: ", {"0", "1", "2"})
        if choice in (None, "0"):
            return
        game_type = GAME_TYPE_CHOICES[choice]
        player1 = self._select_player("选择玩家一（先手）")
        if player1 is None:
            return
        player2 = self._select_player("选择玩家二", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.run()

    def _print_game_table(self, rows):
        names = self.db.get_player_names()
        print(f"{'编号':>6}  {'类型':<8} {'玩家一':<12} {'玩家二':<12} {'手数':>5}  "
              f"{'状态':<8} {'胜者':<12} 开始时间")
        for g in rows:
            winner = "-"
            if g["winner_id"] is not None:
                winner = names.get(g["winner_id"], "已删除")
            elif g["status"] == "finished":
                winner = "平局"
            started = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(g["start_time"]))
            print(f"{g['game_id']:>6}  {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                  f"{names.get(g['player1_id'], '已删除'):<12} "
                  f"{names.get(g['player2_id'], '已删除'):<12} {g['total_moves']:>5}  "
                  f"{('进行中' if g['status'] == STATUS_ONGOING else '已结束'):<8} "
                  f"{winner:<12} {started}")

    def _continue_battle(self):
        ongoing = self.db.list_games(status=STATUS_ONGOING)
        if not ongoing:
            print("当前没有未完成的对局。")
            return
        self._print_game_table(ongoing)
        valid = {str(g["game_id"]) for g in ongoing} | {"0"}
        choice = self._read_option("请输入要恢复的对局编号(0返回): ", valid)
        if choice in (None, "0"):
            return
        row = next(g for g in ongoing if str(g["game_id"]) == choice)
        player1 = self._load_player(row["player1_id"])
        player2 = self._load_player(row["player2_id"])
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        tokens = row["move_sequence"].split()
        try:
            game.restore(row["game_id"], row["start_time"], tokens)
        except ValueError:
            print("对局数据损坏，无法恢复。")
            return
        print(f"已恢复对局 {row['game_id']}，共 {len(tokens)} 手。")
        game.run()

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        self._print_game_table(games)
        valid = {str(g["game_id"]) for g in games} | {"0"}
        choice = self._read_option("输入对局编号查看详情(0返回): ", valid)
        if choice in (None, "0"):
            return
        game = self.db.get_game(int(choice))
        names = self.db.get_player_names()
        print(f"对局 {game['game_id']} | {GAME_NAMES.get(game['game_type'])} | "
              f"{names.get(game['player1_id'], '已删除')} vs {names.get(game['player2_id'], '已删除')}")
        print(f"状态: {game['status']}  总手数: {game['total_moves']}")
        print(f"走法序列: {game['move_sequence'] or '(无)'}")
        print("操作日志:")
        for log in self.db.get_operation_logs(game["game_id"]):
            stamp = time.strftime("%H:%M:%S", time.localtime(log["timestamp"]))
            print(f"  [{stamp}] {log['action']} {log['detail']}")

    # ------------------------------------------------------------------
    # Analysis center
    # ------------------------------------------------------------------
    def _analysis_center(self):
        while True:
            print()
            print("=============== 数据分析中心 ===============")
            print("1. 近7日对局频率排行")
            print("2. 胜率统计（按游戏类型）")
            print("3. 胜率统计（按周/月）")
            print("4. 胜率统计（按对手水平）")
            print("5. 开局热力图与高频走法序列")
            print("6. 导出 CSV 分析报告")
            print("0. 返回主菜单")
            choice = self._read_option("请选择: ", {"0", "1", "2", "3", "4", "5", "6"})
            if choice in (None, "0"):
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_period_win_rate()
            elif choice == "4":
                self._show_level_win_rate()
            elif choice == "5":
                self._show_heatmap()
            else:
                self._export_report()

    def _pick_player(self, title):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return None
        print(f"--- {title} ---")
        for p in players:
            print(f"  [{p.player_id}] {p.name}")
        valid = {str(p.player_id) for p in players} | {"0"}
        choice = self._read_option("请输入玩家编号(0返回): ", valid)
        if choice in (None, "0"):
            return None
        return self.players.get_player(int(choice))

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("--- 近7日对局频率排行 (滑动窗口 RFM-Frequency) ---")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"  第{index:>2}名  {name:<12} {count} 场")

    def _show_win_rate(self):
        player = self._pick_player("选择玩家")
        if player is None:
            return
        for game_type, label in ((None, "全部"), ("gomoku", "五子棋"), ("xiangqi", "中国象棋")):
            d = self.analytics.get_win_rate_details(player.player_id, game_type)
            print(f"{label}: 已完成 {d['total']} 场，胜 {d['wins']} 场，胜率 {d['win_rate'] * 100:.1f}%")

    def _show_period_win_rate(self):
        player = self._pick_player("选择玩家")
        if player is None:
            return
        print("1. 按周  2. 按月")
        choice = self._read_option("请选择: ", {"1", "2"})
        if choice is None:
            return
        period = "weekly" if choice == "1" else "monthly"
        rows = self.analytics.get_win_rate_by_period(player.player_id, period)
        if not rows:
            print("暂无已完成对局数据。")
            return
        for label, total, wins, rate in rows:
            print(f"  {label:<12} 对局 {total:>3}  胜 {wins:>3}  胜率 {rate * 100:.1f}%")

    def _show_level_win_rate(self):
        player = self._pick_player("选择玩家")
        if player is None:
            return
        result = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        if not result:
            print("暂无已完成对局数据。")
            return
        for level, (total, wins, rate) in result.items():
            print(f"  {LEVEL_NAMES[level]:<18} 对局 {total:>3}  胜 {wins:>3}  胜率 {rate * 100:.1f}%")

    def _show_heatmap(self):
        print("1. 五子棋  2. 中国象棋")
        choice = self._read_option("请选择: ", {"1", "2"})
        if choice is None:
            return
        game_type = GAME_TYPE_CHOICES[choice]
        matrix, row_labels, col_labels = self.analytics.build_opening_heatmap(game_type)
        print(f"--- {GAME_NAMES[game_type]} 开局热力图（前10手落点）---")
        print(AnalyticsCenter.render_heatmap(matrix, row_labels, col_labels))
        sequences = [s for s in self.analytics.mine_frequent_sequences(game_type) if len(s[0]) >= 2]
        print("--- 高频开局走法序列 (PrefixSpan) ---")
        if not sequences:
            print("暂无足够的数据挖掘高频序列。")
        for sequence, support in sequences[:15]:
            print(f"  {' -> '.join(sequence):<40} 出现 {support} 局")

    def _export_report(self):
        default_path = os.path.join(DATA_DIR, "analysis_report.csv")
        path = self._ask(f"输入导出路径(回车使用 {default_path}): ")
        if path is None:
            return
        path = path or default_path
        try:
            self.analytics.export_analysis_csv(path)
            print(f"分析报告已导出：{path}")
        except OSError as exc:
            print(f"导出失败：{exc}")

    # ------------------------------------------------------------------
    # System configuration
    # ------------------------------------------------------------------
    def _system_settings(self):
        while True:
            print()
            print("=============== 系统设置 ===============")
            print("1. 玩家管理")
            print(f"2. 棋盘显示风格（当前：{STYLE_NAMES.get(self.config.get_board_style())}）")
            print("3. 清空全部数据（恢复默认状态）")
            print("0. 返回主菜单")
            choice = self._read_option("请选择: ", {"0", "1", "2", "3"})
            if choice in (None, "0"):
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._change_board_style()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"--- 玩家列表（{len(players)}/20）---")
            for p in players:
                print(f"  [{p.player_id}] {p.name}")
            if not players:
                print("  (暂无玩家)")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._read_option("请选择: ", {"0", "1", "2"})
            if choice in (None, "0"):
                return
            if choice == "1":
                name = self._ask("请输入玩家名称(1-12个非空白字符): ")
                if name is None:
                    return
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称无效、重复或玩家数量已达上限(20)。")
                else:
                    print(f"已创建玩家 {player.name}（编号 {player.player_id}）")
            else:
                pid = self._ask("请输入要删除的玩家编号: ")
                if pid is None:
                    return
                if pid.isdigit() and self.players.delete_player(int(pid)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在。")

    def _change_board_style(self):
        print("1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)")
        choice = self._read_option("请选择: ", {"1", "2", "3"})
        if choice is None:
            return
        style = BOARD_STYLES[int(choice) - 1]
        self.config.set_board_style(style)
        print(f"棋盘显示风格已切换为：{STYLE_NAMES[style]}")

    def _clear_all_data(self):
        confirm = self._ask("此操作将清空所有对局与玩家数据且不可恢复，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认状态。")


def main():
    GameApp().run()
