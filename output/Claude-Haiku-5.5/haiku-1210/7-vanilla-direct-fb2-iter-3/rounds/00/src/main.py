"""Application entry point: game lobby, battle flows, data center and system configuration."""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from data.analytics import AnalyticsCenter  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from game.gomoku import GomokuGame  # noqa: E402
from game.xiangqi import XiangqiGame  # noqa: E402
from utils.config import (  # noqa: E402
    ConfigManager, DEFAULT_DB_PATH, DATA_DIR, BOARD_STYLES)
from utils.formatting import format_timestamp  # noqa: E402

MAIN_MENU = """
============== 棋类对战与数据统计系统 ==============
  1. 开始新对局
  2. 继续对局
  3. 查看历史数据
  4. 数据分析中心
  5. 退出系统
  (输入 c 进入系统配置)
==================================================="""

ANALYSIS_MENU = """
---------------- 数据分析中心 ----------------
  1. 近7天对局频次排行
  2. 胜率统计（按游戏类型）
  3. 胜率统计（按时间周期 / 对手水平）
  4. 高频走法序列与开局热力图
  5. 导出分析结果为 CSV
  0. 返回主菜单
-----------------------------------------------"""

CONFIG_MENU = """
---------------- 系统配置 ----------------
  1. 棋盘显示样式（compact/standard/expanded）
  2. 玩家管理（创建/删除）
  3. 清空所有数据
  0. 返回主菜单
------------------------------------------"""

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}


def ask(prompt):
    return input(prompt).strip()


class BoardGameApp:
    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager()
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- main loop -----
    def run(self):
        try:
            self._report_unfinished()
            while True:
                print(MAIN_MENU)
                choice = ask("请输入功能编号: ")
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    print("系统已退出，再见！")
                    break
                elif choice.lower() == "c":
                    self.system_config()
                else:
                    print("输入错误：请输入 1-5 之间的数字。")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，系统已退出。")
        finally:
            self.db.close()

    def _report_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"提示：检测到 {len(unfinished)} 场未完成的对局，可通过选项 2 继续。")

    # ----- player selection -----
    def _print_players(self):
        players = self.players.list_players()
        if not players:
            print("（暂无玩家，请输入 n 新建）")
        for p in players:
            print(f"  ID {p.player_id}: {p.name}")

    def _choose_player(self, label, exclude=None):
        """Return a Player, or None if the user cancels with 0."""
        while True:
            self._print_players()
            text = ask(f"请选择{label}的ID（n=新建玩家，0=返回）: ")
            if text == "0":
                return None
            if text.lower() == "n":
                name = ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空或重复，或玩家数量已达上限(10人)。")
                    continue
                print(f"已创建玩家 {player.name} (ID: {player.player_id})")
                if exclude is None or player.player_id != exclude.player_id:
                    return player
                continue
            if text.isdigit():
                player = self.players.get_player(int(text))
                if player is None:
                    print("该ID不存在，请重新输入。")
                elif exclude is not None and player.player_id == exclude.player_id:
                    print("两名玩家不能相同，请重新选择。")
                else:
                    return player
                continue
            print("输入无效，请输入玩家ID、n 或 0。")

    # ----- 2.1 / battle creation -----
    def start_new_battle(self):
        print("请选择游戏类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = ask("请输入编号: ")
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入错误：请输入 0、1 或 2。")
            return
        player1 = self._choose_player("玩家一（先手/红方或黑子）")
        if player1 is None:
            return
        player2 = self._choose_player("玩家二", exclude=player1)
        if player2 is None:
            return
        if choice == "1":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.start()

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        print("未完成的对局:")
        for g in unfinished:
            print(f"  ID {g['game_id']}: {GAME_NAMES.get(g['game_type'], g['game_type'])} | "
                  f"{g['player1_name']} vs {g['player2_name']} | 已走 {g['total_moves']} 手 | "
                  f"开始于 {format_timestamp(g['start_time'])}")
        text = ask("请输入要继续的对局ID（0=返回）: ")
        if not text.isdigit() or text == "0":
            return
        record = self.db.get_game(int(text))
        if record is None or record["status"] != "ongoing":
            print("该对局不存在或已结束。")
            return
        p1 = self.players.get_player(record["player1_id"])
        p2 = self.players.get_player(record["player2_id"])
        if p1 is None or p2 is None:
            print("对局玩家信息缺失，无法恢复该对局。")
            return
        if record["game_type"] == "gomoku":
            game = GomokuGame(p1, p2, self.db, self.config)
        else:
            game = XiangqiGame(p1, p2, self.db, self.config)
        game.game_id = record["game_id"]
        game.start_time = record["start_time"]
        try:
            game.replay(record["move_sequence"].split())
        except ValueError as exc:
            print(f"对局数据损坏，无法恢复: {exc}")
            return
        if game.finished:
            print("该对局已分出胜负。")
            return
        print(f"已恢复对局，共 {len(game.move_history)} 手。")
        game.play()

    # ----- 2.5 history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("ID   | 类型     | 对局双方            | 开始时间            | 结束时间            | 手数 | 胜者     | 状态")
        for g in games:
            winner = g["winner_name"] or "-"
            print(f"{g['game_id']:<4} | {GAME_NAMES.get(g['game_type'], '-'):<8} | "
                  f"{str(g['player1_name']) + ' vs ' + str(g['player2_name']):<18} | "
                  f"{format_timestamp(g['start_time']):<19} | {format_timestamp(g['end_time']):<19} | "
                  f"{g['total_moves']:<4} | {winner:<8} | {STATUS_NAMES.get(g['status'], g['status'])}")
        text = ask("输入对局ID查看详情（直接回车返回）: ")
        if not text:
            return
        if not text.isdigit():
            print("请输入数字ID。")
            return
        g = self.db.get_game(int(text))
        if g is None:
            print("未找到该对局。")
            return
        print(f"对局ID: {g['game_id']}")
        print(f"游戏类型: {GAME_NAMES.get(g['game_type'], g['game_type'])}")
        print(f"玩家: {g['player1_name']} (ID {g['player1_id']}) vs {g['player2_name']} (ID {g['player2_id']})")
        print(f"开始时间: {format_timestamp(g['start_time'])}")
        print(f"结束时间: {format_timestamp(g['end_time'])}")
        print(f"总手数: {g['total_moves']}")
        print(f"胜者: {g['winner_name'] or '-'}")
        print(f"结束原因: {g['result_reason'] or '-'}")
        print(f"状态: {STATUS_NAMES.get(g['status'], g['status'])}")
        print(f"关键走法序列: {g['move_sequence'] or '-'}")
        logs = self.db.get_operation_logs(int(text))
        if logs:
            print("操作日志:")
            for log in logs:
                print(f"  [{format_timestamp(log['created_at'])}] {log['content']}")

    # ----- 2.6 analysis -----
    def analysis_center(self):
        while True:
            print(ANALYSIS_MENU)
            choice = ask("请输入功能编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_period_and_level()
            elif choice == "4":
                self._show_sequences_and_heatmap()
            elif choice == "5":
                self._export_csv()
            else:
                print("输入错误：请输入 0-5 之间的数字。")

    def _ask_game_type(self):
        """Return 'gomoku', 'xiangqi' or None for all games. Returns False on invalid input."""
        choice = ask("游戏类型: 1. 五子棋  2. 中国象棋  0. 全部: ")
        if choice == "1":
            return "gomoku"
        if choice == "2":
            return "xiangqi"
        if choice == "0":
            return None
        print("输入错误。")
        return False

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天内无对局记录。")
            return
        print("近7天对局频次排行:")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  第{rank}名: {name} - {count} 场")

    def _show_win_rate(self):
        game_type = self._ask_game_type()
        if game_type is False:
            return
        print("请选择玩家:")
        player = self._choose_player("要统计的玩家")
        if player is None:
            return
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} 胜率: {rate * 100:.1f}%")

    def _show_period_and_level(self):
        game_type = self._ask_game_type()
        if game_type is False:
            return
        print("请选择玩家:")
        player = self._choose_player("要统计的玩家")
        if player is None:
            return
        period_choice = ask("时间周期: 1. 每周  2. 每月: ")
        period = {"1": "week", "2": "month"}.get(period_choice)
        if period is None:
            print("输入错误。")
            return
        print("按时间周期的胜率:")
        by_period = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
        if not by_period:
            print("  暂无数据。")
        for key, rate in by_period.items():
            print(f"  {key}: {rate * 100:.1f}%")
        print("按对手水平的胜率:")
        names = {"high": "高水平对手", "medium": "中等水平对手", "low": "低水平对手"}
        for level, rate in self.analytics.get_win_rate_by_opponent_level(
                player.player_id, game_type).items():
            print(f"  {names[level]}: {rate * 100:.1f}%")

    def _show_sequences_and_heatmap(self):
        game_type = self._ask_game_type()
        if game_type is False:
            return
        target = game_type or "gomoku"
        sequences = self.analytics.get_frequent_sequences(target, length=3, min_support=2, top_k=10)
        print(f"高频走法序列（{GAME_NAMES[target]}，支持度≥2）:")
        if not sequences:
            print("  暂无满足条件的高频序列。")
        for seq, support in sequences:
            print(f"  {' -> '.join(seq)}  (出现于 {support} 场)")
        if target == "gomoku":
            matrix = self.analytics.get_opening_heatmap(opening_moves=10)
            print("开局热力图（前10手落子分布）:")
            print(self.analytics.render_heatmap(matrix))

    def _export_csv(self):
        default_path = os.path.join(DATA_DIR, "analysis_export.csv")
        path = ask(f"导出文件路径（回车使用 {default_path}）: ") or default_path
        game_type = self._ask_game_type()
        if game_type is False:
            return
        try:
            count = self.analytics.export_csv(path, days=7, game_type=game_type)
        except OSError as exc:
            print(f"导出失败: {exc}")
            return
        print(f"已导出 {count} 条分析记录到 {path}")

    # ----- 2.2 system configuration -----
    def system_config(self):
        while True:
            print(CONFIG_MENU)
            choice = ask("请输入功能编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._set_board_style()
            elif choice == "2":
                self._manage_players()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入错误：请输入 0-3 之间的数字。")

    def _set_board_style(self):
        print(f"当前棋盘样式: {self.config.get_board_style()}")
        choice = ask("请选择: 1. compact  2. standard  3. expanded: ")
        style = STYLE_CHOICES.get(choice)
        if style is None or style not in BOARD_STYLES:
            print("输入错误。")
            return
        self.config.set_board_style(style)
        print(f"棋盘样式已切换为 {style}。")

    def _manage_players(self):
        while True:
            print("玩家管理: 1. 创建玩家  2. 删除玩家  0. 返回")
            choice = ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                name = ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空或重复，或玩家数量已达上限(10人)。")
                else:
                    print(f"已创建玩家 {player.name} (ID: {player.player_id})")
            elif choice == "2":
                self._print_players()
                text = ask("请输入要删除的玩家ID（0=取消）: ")
                if not text.isdigit() or text == "0":
                    continue
                if self.players.delete_player(int(text)):
                    print("玩家已删除（其历史对局记录保留）。")
                else:
                    print("未找到该玩家。")
            else:
                print("输入错误。")

    def _clear_all_data(self):
        confirm = ask("此操作将清空所有对局、玩家与设置数据且不可恢复，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")


def main():
    app = BoardGameApp()
    app.run()


if __name__ == "__main__":
    main()
