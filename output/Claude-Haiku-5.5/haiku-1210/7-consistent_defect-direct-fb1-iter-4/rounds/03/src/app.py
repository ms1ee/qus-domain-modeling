"""Command line application: main menu, lobby, configuration and analysis screens."""
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DEFAULT_DB_PATH, ConfigManager

MAIN_MENU = (
    "1. 开始新对局",
    "2. 继续对局",
    "3. 查看历史数据",
    "4. 数据分析中心",
    "5. 退出系统",
)
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


class GameApp:
    """Top-level controller for the command line system."""

    def __init__(self, db_path=DEFAULT_DB_PATH, config_manager=None):
        self.config = config_manager or ConfigManager()
        self.db = DatabaseManager(db_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- helpers -----
    @staticmethod
    def _read_choice(prompt, low, high):
        while True:
            raw = input(prompt).strip()
            if raw.isdecimal() and low <= int(raw) <= high:
                return int(raw)
            print(f"输入无效：请输入 {low} 到 {high} 之间的数字编号。")

    @staticmethod
    def _format_time(timestamp):
        if not timestamp:
            return "-"
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))

    def _player_name_map(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _print_players(self, players):
        if not players:
            print("（暂无玩家）")
            return
        for player in players:
            print(f"  编号 {player.player_id}: {player.name}")

    def _select_player(self, prompt, exclude_id=None):
        while True:
            raw = input(prompt).strip()
            if not raw.isdecimal():
                print("请输入玩家编号（数字）。")
                continue
            player = self.players.get_player(int(raw))
            if player is None:
                print("该编号不存在，请重新输入。")
                continue
            if exclude_id is not None and player.player_id == exclude_id:
                print("两名玩家不能是同一人。")
                continue
            return player

    def _player_or_placeholder(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, f"玩家{player_id}")

    @staticmethod
    def _show_result(game):
        if game.finished:
            if game.winner:
                print(f"对局结束，胜者：{game.winner.name}")
            else:
                print("对局结束，平局。")
        else:
            print("对局已暂存，可通过【继续对局】恢复。")

    # ----- main loop -----
    def run(self):
        print("=" * 50)
        print("        棋类对战与数据统计系统")
        print("=" * 50)
        try:
            while True:
                print("\n--- 主菜单 ---")
                for item in MAIN_MENU:
                    print(item)
                choice = self._read_choice("请输入功能编号: ", 1, 5)
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                else:
                    print("正在退出系统，进行中的对局已自动保存。")
                    break
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，正在安全退出，进行中的对局已保存。")
        finally:
            try:
                self.config.save()
            except OSError:
                pass
            self.db.close()

    # ----- 1. start new battle -----
    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统配置（玩家管理/显示样式/清空数据）")
        print("0. 返回主菜单")
        choice = self._read_choice("请选择: ", 0, 3)
        if choice == 1:
            self._start_battle("gomoku")
        elif choice == 2:
            self._start_battle("xiangqi")
        elif choice == 3:
            self.system_config()

    def _start_battle(self, game_type):
        players = self.players.list_players()
        if len(players) < 2:
            print("玩家数量不足两名，请先在【系统配置】中创建玩家。")
            return
        self._print_players(players)
        player1 = self._select_player("请输入玩家一（先手）的编号: ")
        player2 = self._select_player("请输入玩家二（后手）的编号: ", exclude_id=player1.player_id)
        game_cls = GomokuGame if game_type == "gomoku" else XiangqiGame
        game = game_cls(player1, player2, self.db, self.config)
        game.run()
        self._show_result(game)

    # ----- 2. continue battle -----
    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有可继续的未完成对局。")
            return
        names = self._player_name_map()
        print("\n--- 未完成对局 ---")
        for index, rec in enumerate(unfinished, start=1):
            print(f"{index}. [{GAME_NAMES.get(rec['game_type'], rec['game_type'])}] "
                  f"{names.get(rec['player1_id'], '?')} vs {names.get(rec['player2_id'], '?')} "
                  f"| 已走 {rec['total_moves']} 步 | 开始于 {self._format_time(rec['start_time'])}")
        index = self._read_choice("请选择要继续的对局序号（0 返回）: ", 0, len(unfinished))
        if index == 0:
            return
        rec = unfinished[index - 1]
        player1 = self._player_or_placeholder(rec["player1_id"])
        player2 = self._player_or_placeholder(rec["player2_id"])
        game_cls = GomokuGame if rec["game_type"] == "gomoku" else XiangqiGame
        game = game_cls(player1, player2, self.db, self.config)
        try:
            game.resume(rec["game_id"], rec["move_sequence"])
        except ValueError as exc:
            print(f"无法恢复对局：{exc}")
            return
        game.run()
        self._show_result(game)

    # ----- 3. history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_name_map()
        print("\n--- 历史对局数据 ---")
        for rec in games:
            winner = "-"
            if rec["status"] == "finished":
                winner = "平局" if rec["winner_id"] is None else names.get(rec["winner_id"], "?")
            status = "已结束" if rec["status"] == "finished" else "未结束"
            moves = rec["move_sequence"] or ""
            if len(moves) > 40:
                moves = moves[:40] + "..."
            print(f"对局编号: {rec['game_id']}")
            print(f"  类型: {GAME_NAMES.get(rec['game_type'], rec['game_type'])}  "
                  f"棋盘: {rec['board_size']}  状态: {status}")
            print(f"  玩家: {names.get(rec['player1_id'], '?')} vs {names.get(rec['player2_id'], '?')}")
            print(f"  开始: {self._format_time(rec['start_time'])}  结束: {self._format_time(rec['end_time'])}")
            print(f"  总步数: {rec['total_moves']}  胜者: {winner}")
            print(f"  关键走法序列: {moves or '-'}")
            print("-" * 50)

    # ----- 4. analysis -----
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 近7天活跃度排行（滑动窗口）")
            print("2. 胜率统计")
            print("3. 高频走法序列与开局热力图")
            print("4. 导出分析结果为CSV")
            print("0. 返回主菜单")
            choice = self._read_choice("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._activity_report()
            elif choice == 2:
                self._win_rate_report()
            elif choice == 3:
                self._sequence_report()
            elif choice == 4:
                path = self.analytics.export_analysis_to_csv(days=7)
                print(f"分析结果已导出到: {path}")

    def _activity_report(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天没有对局记录。")
            return
        print("近7天对局频次排行：")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"  {index}. {name}  对局次数: {count}")

    def _win_rate_report(self):
        self._print_players(self.players.list_players())
        pid_raw = input("请输入要统计的玩家编号: ").strip()
        if not pid_raw.isdecimal():
            print("玩家编号无效。")
            return
        player = self.players.get_player(int(pid_raw))
        if player is None:
            print("该玩家不存在。")
            return
        print("1. 全部类型  2. 五子棋  3. 中国象棋")
        type_choice = self._read_choice("请选择游戏类型: ", 1, 3)
        game_type = {1: None, 2: "gomoku", 3: "xiangqi"}[type_choice]
        print(f"\n玩家 {player.name} 的胜率统计：")
        print(f"  总体胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        for period in ("weekly", "monthly"):
            label = "按周" if period == "weekly" else "按月"
            stats = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            print(f"  {label}:")
            if not stats:
                print("    （无数据）")
            for key, rate in stats.items():
                print(f"    {key}: {rate:.2%}")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        level_names = {"novice": "新手对手(<5局)", "intermediate": "中级对手(5-19局)",
                       "expert": "高手对手(>=20局)"}
        print("  按对手水平:")
        if not levels:
            print("    （无数据）")
        for level, rate in levels.items():
            print(f"    {level_names.get(level, level)}: {rate:.2%}")

    def _sequence_report(self):
        sequences = self.analytics.get_frequent_sequences("gomoku", length=3, min_support=2)
        print("五子棋高频走法序列（Top 10）：")
        if not sequences:
            print("  （数据不足）")
        for seq, support in sequences[:10]:
            print(f"  {' -> '.join(seq)}  支持度: {support}")
        print("\n开局热力图（落子次数统计）：")
        print(self.analytics.render_heatmap(self.analytics.get_opening_heatmap("gomoku")))

    # ----- 5. system configuration -----
    def system_config(self):
        while True:
            style = self.config.get_board_style()
            print("\n--- 系统配置 ---")
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 查看玩家列表")
            print(f"4. 切换棋盘显示样式（当前: {STYLE_NAMES.get(style, style)}）")
            print("5. 清空所有系统数据")
            print("0. 返回")
            choice = self._read_choice("请选择: ", 0, 5)
            if choice == 0:
                return
            if choice == 1:
                name = input("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、超过长度限制或已存在。")
                else:
                    print(f"创建成功，玩家编号为 {player.player_id}。")
            elif choice == 2:
                self._print_players(self.players.list_players())
                raw = input("请输入要删除的玩家编号: ").strip()
                if raw.isdecimal() and self.players.delete_player(int(raw)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家编号不存在。")
            elif choice == 3:
                self._print_players(self.players.list_players())
            elif choice == 4:
                print("1. 紧凑  2. 标准  3. 扩展")
                index = self._read_choice("请选择显示样式: ", 1, 3)
                style_key = list(BOARD_STYLES)[index - 1]
                self.config.set_board_style(style_key)
                self._save_config()
                print(f"棋盘样式已切换为：{STYLE_NAMES[style_key]}")
            elif choice == 5:
                confirm = input("确认清空所有数据吗？此操作不可恢复 (y/N): ").strip().lower()
                if confirm == "y":
                    self.db.clear_all_data()
                    self.config.reset_to_defaults()
                    self._save_config()
                    print("系统数据已清空，配置已恢复默认。")
                else:
                    print("已取消清空操作。")

    def _save_config(self):
        try:
            self.config.save()
        except OSError:
            print("警告：配置文件保存失败。")


def main():
    GameApp().run()
