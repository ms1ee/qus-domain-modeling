"""Command line application: main menu, system configuration, history and analysis screens."""

import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import (
    ConfigManager,
    DEFAULT_DB_PATH,
    DATA_DIR,
    BOARD_STYLES,
    STYLE_NAMES,
)
from utils.console import prompt, read_choice, read_int, confirm

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}
RESULT_NAMES = {"win": "胜负已分", "draw": "和棋", "forfeit": "认输", "ongoing": "-"}
LEVEL_NAMES = {
    "novice": "新手(<5局)",
    "intermediate": "中级(5-19局)",
    "advanced": "高手(>=20局)",
}


class App:
    """Top-level controller of the command line system."""

    def __init__(self, db_path=None):
        self.db = DatabaseManager(db_path or DEFAULT_DB_PATH)
        self.config = ConfigManager()
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self._running = False

    # ------------------------------------------------------------------ main loop
    def run(self):
        self._running = True
        try:
            self._startup_notice()
            while self._running:
                self._print_main_menu()
                choice = read_choice("请输入功能编号 (1-5): ", range(1, 6))
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                elif choice == 5:
                    self._running = False
                    print("感谢使用，系统已退出。")
        except (KeyboardInterrupt, EOFError):
            print("\n检测到异常退出，未完成的对局已保存，可在下次通过“继续对局”恢复。")
        finally:
            self.db.close()

    def _startup_notice(self):
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            print(f"提示：检测到 {len(unfinished)} 局未完成的对局，可通过“继续对局”恢复。")

    @staticmethod
    def _print_main_menu():
        print("\n==================================")
        print("      棋类对战与数据统计系统")
        print("==================================")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("----------------------------------")

    # ------------------------------------------------------------------ helpers
    def _show_players(self):
        players = self.players.list_players()
        if not players:
            print("当前没有玩家。")
            return False
        print("玩家列表:")
        for p in players:
            print(f"  ID {p.player_id}: {p.name}")
        return True

    def _select_player(self, title, exclude=None):
        """Ask for a player ID. Returns Player or None when cancelled."""
        while True:
            if not self._show_players():
                print("请先在“系统配置 -> 玩家管理”中创建玩家。")
                return None
            print(title)
            pid = read_int("请输入玩家ID (输入 0 取消): ")
            if pid is None:
                print("输入错误：请输入数字形式的玩家ID。")
                continue
            if pid == 0:
                return None
            player = self.players.get_player(pid)
            if player is None:
                print("输入错误：该玩家ID不存在。")
                continue
            if exclude is not None and player.player_id == exclude.player_id:
                print("输入错误：两名玩家不能相同。")
                continue
            return player

    @staticmethod
    def _format_time(ts):
        if not ts:
            return "-"
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))

    # ------------------------------------------------------------------ battle
    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统配置")
        print("0. 返回主菜单")
        choice = read_choice("请选择: ", range(0, 4))
        if choice == 0:
            return
        if choice == 3:
            self.system_config()
            return

        player1 = self._select_player("请选择玩家1（五子棋为黑子先手，象棋为红方先手）")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家2", exclude=player1)
        if player2 is None:
            return

        if choice == 1:
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        result = game.play()
        print(f"本局状态：{result}")

    def continue_battle(self):
        games = self.db.list_unfinished_games()
        if not games:
            print("没有未完成的对局。")
            return
        print("\n--- 未完成的对局 ---")
        for g in games:
            print(
                f"  ID {g['game_id']}: {GAME_TYPE_NAMES.get(g['game_type'], g['game_type'])} "
                f"{g['player1_name']} vs {g['player2_name']} | "
                f"开始于 {self._format_time(g['start_time'])} | 已走 {g['total_moves']} 步"
            )
        game_id = read_int("请输入要继续的对局ID (输入 0 取消): ")
        if not game_id:
            return
        record = self.db.get_game(game_id)
        if record is None or record["status"] != "ongoing":
            print("输入错误：该对局不存在或已结束。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("恢复失败：对局中的玩家数据已缺失。")
            return
        logs = self.db.get_battle_logs(game_id)
        cls = GomokuGame if record["game_type"] == "gomoku" else XiangqiGame
        game = cls(player1, player2, self.db, self.config)
        try:
            game.restore(game_id, record["start_time"], logs)
        except ValueError as exc:
            print(f"恢复失败：{exc}")
            return
        print("对局已从缓存日志恢复。")
        result = game.play()
        print(f"本局状态：{result}")

    # ------------------------------------------------------------------ history
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n--- 历史对局记录 ---")
        print("ID    类型      玩家1         玩家2         开始时间          步数  结果      状态")
        for g in games:
            print(
                f"{g['game_id']:<6}{GAME_TYPE_NAMES.get(g['game_type'], ''):<10}"
                f"{g['player1_name']:<14}{g['player2_name']:<14}"
                f"{self._format_time(g['start_time']):<18}{g['total_moves']:<6}"
                f"{RESULT_NAMES.get(g['result'], g['result']):<10}"
                f"{STATUS_NAMES.get(g['status'], g['status'])}"
            )
        game_id = read_int("输入对局ID查看完整记录 (输入 0 返回): ")
        if not game_id:
            return
        record = self.db.get_game(game_id)
        if record is None:
            print("输入错误：对局不存在。")
            return
        self._print_game_detail(record)

    def _print_game_detail(self, record):
        names = {p.player_id: p.name for p in self.players.list_players()}
        winner = names.get(record["winner_id"], "-") if record["winner_id"] else "-"
        print(f"\n对局 #{record['game_id']} ({GAME_TYPE_NAMES.get(record['game_type'])})")
        print(f"玩家: {record['player1_name']} vs {record['player2_name']}")
        print(f"开始: {self._format_time(record['start_time'])}  结束: {self._format_time(record['end_time'])}")
        print(f"总步数: {record['total_moves']}  胜者: {winner}  结果: {RESULT_NAMES.get(record['result'], record['result'])}")
        print("关键走法序列:")
        tokens = (record["move_sequence"] or "").split()
        for i in range(0, len(tokens), 10):
            print("  " + " ".join(tokens[i:i + 10]))
        if not tokens:
            print("  (无)")

    # ------------------------------------------------------------------ analysis
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 7日对局频次排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = read_choice("请输入编号 (0-4): ", range(0, 5))
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_heatmap()
            elif choice == 4:
                self._export_csv()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n--- 7日对局频次排行 (滑动窗口) ---")
        if not ranking:
            print("最近7天没有对局记录。")
            return
        for i, (name, count) in enumerate(ranking, start=1):
            print(f"  第{i}名  {name:<16} {count} 局")

    def _show_win_rate(self):
        player = self._select_player("请选择要统计的玩家（输入ID）")
        if player is None:
            return
        print(f"\n--- {player.name} 的胜率统计 ---")
        for gtype, label in ((None, "全部"), ("gomoku", "五子棋"), ("xiangqi", "中国象棋")):
            rate = self.analytics.get_win_rate(player.player_id, gtype)
            print(f"  {label}胜率: {rate * 100:.1f}%")
        for period, label in (("weekly", "周"), ("monthly", "月")):
            print(f"  按{label}统计:")
            rows = self.analytics.get_win_rate_by_period(player.player_id, period)
            if not rows:
                print("    暂无数据")
            for period_label, rate, total in rows:
                print(f"    {period_label}: {rate * 100:.1f}% ({total} 局)")
        print("  按对手水平统计:")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        for key, (rate, total) in levels.items():
            print(f"    {LEVEL_NAMES.get(key, key)}: {rate * 100:.1f}% ({total} 局)")

    def _show_heatmap(self):
        print("\n--- 开局分析 ---")
        grid = self.analytics.get_opening_heatmap("gomoku", first_n=10)
        print("五子棋开局热力图（前10步落子分布）:")
        print(self.analytics.format_heatmap(grid))
        for game_type in ("gomoku", "xiangqi"):
            patterns = self.analytics.get_frequent_sequences(game_type, first_n=6, min_support=2, max_length=3)
            print(f"\n{GAME_TYPE_NAMES[game_type]} 高频走法序列（SPMF式序列模式挖掘）:")
            if not patterns:
                print("  暂无满足最小支持度的序列。")
            for pattern, support in patterns[:10]:
                print(f"  {' -> '.join(pattern)}  (支持度 {support})")

    def _export_csv(self):
        print("导出内容: 1. 7日频次排行  2. 玩家胜率  3. 高频走法序列")
        choice = read_choice("请选择 (1-3): ", range(1, 4))
        stamp = time.strftime("%Y%m%d%H%M%S")
        names = {1: "ranking", 2: "win_rate", 3: "sequences"}
        default_path = os.path.join(DATA_DIR, "exports", f"{names[choice]}_{stamp}.csv")
        path = prompt(f"请输入导出路径 (回车使用默认 {default_path}): ") or default_path
        try:
            if choice == 1:
                self.analytics.export_ranking_csv(path, days=7)
            elif choice == 2:
                self.analytics.export_win_rate_csv(path)
            else:
                self.analytics.export_sequences_csv(path, game_type="gomoku")
            print(f"导出成功: {os.path.abspath(path)}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ------------------------------------------------------------------ configuration
    def system_config(self):
        while True:
            print("\n--- 系统配置 ---")
            print("1. 玩家管理")
            print("2. 棋盘显示样式")
            print("3. 清空全部系统数据")
            print("0. 返回")
            choice = read_choice("请输入编号 (0-3): ", range(0, 4))
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._switch_board_style()
            elif choice == 3:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            print("\n--- 玩家管理 ---")
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 查看玩家")
            print("0. 返回")
            choice = read_choice("请输入编号 (0-3): ", range(0, 4))
            if choice == 0:
                return
            if choice == 1:
                name = prompt("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、超过20个字符或已存在。")
                else:
                    print(f"创建成功：ID {player.player_id}，名称 {player.name}")
            elif choice == 2:
                if not self._show_players():
                    continue
                pid = read_int("请输入要删除的玩家ID: ")
                if pid is None:
                    print("输入错误：请输入数字。")
                    continue
                if confirm("确定删除该玩家吗？(y/n): ") and self.players.delete_player(pid):
                    print("删除成功。")
                else:
                    print("删除未完成（玩家不存在或已取消）。")
            elif choice == 3:
                self._show_players()

    def _switch_board_style(self):
        current = self.config.get_board_style()
        print(f"当前显示样式: {STYLE_NAMES.get(current, current)}")
        print("1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)")
        choice = read_choice("请选择 (1-3): ", range(1, 4))
        self.config.set_board_style(BOARD_STYLES[choice - 1])
        print(f"棋盘显示样式已切换为: {STYLE_NAMES[BOARD_STYLES[choice - 1]]}")

    def _clear_all_data(self):
        if not confirm("警告：将清空所有玩家、对局和日志数据，且不可恢复。确定继续吗？(y/n): "):
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        print("系统数据已清空，配置已恢复为默认状态。")
