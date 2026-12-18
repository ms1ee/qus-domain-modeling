"""Lobby: main menu, battle management, historical data, analysis center and system configuration."""

import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import VALID_BOARD_STYLES, ConfigManager

DEFAULT_DB_NAME = "boardgame.db"
MAIN_MENU_ITEMS = (
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
)
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_TITLES = {"gomoku": "五子棋 (Gomoku)", "xiangqi": "中国象棋 (Xiangqi)"}
STYLE_TITLES = {"compact": "紧凑 compact", "standard": "标准 standard", "expanded": "扩展 expanded"}


def _fmt_time(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def _shorten(text, limit=60):
    text = text or ""
    return text if len(text) <= limit else text[: limit - 3] + "..."


class Lobby:
    """Top-level interactive application."""

    def __init__(self, db_path=None):
        if db_path is None:
            db_path = os.path.join(os.getcwd(), DEFAULT_DB_NAME)
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager()
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    def close(self):
        self.db.close()

    # ------------------------------------------------------------------
    # input helpers
    # ------------------------------------------------------------------
    @staticmethod
    def parse_menu_choice(text, option_count):
        """Return the chosen 1-based option, or None when the input is invalid."""
        text = (text or "").strip()
        if not text.isdigit():
            return None
        value = int(text)
        if 1 <= value <= option_count:
            return value
        return None

    def _input(self, prompt):
        try:
            return input(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            return None

    def _player_name(self, player_id):
        name = self.db.get_player_name(player_id)
        return name if name is not None else f"玩家#{player_id}"

    def _load_player(self, player_id):
        player = self.player_manager.get_player(player_id)
        if player is None:
            player = Player(player_id, f"玩家#{player_id}")
        return player

    # ------------------------------------------------------------------
    # main loop
    # ------------------------------------------------------------------
    def run(self):
        self._print_recovery_notice()
        while True:
            self._print_main_menu()
            text = self._input("请选择功能编号: ")
            if text is None:
                break
            if text.strip().lower() == "c":
                self.system_config_menu()
                continue
            choice = self.parse_menu_choice(text, len(MAIN_MENU_ITEMS))
            if choice is None:
                print("输入无效：请输入菜单中的数字编号（1-5）。")
                continue
            if choice == 1:
                self.start_new_battle()
            elif choice == 2:
                self.continue_battle()
            elif choice == 3:
                self.view_history()
            elif choice == 4:
                self.analysis_center()
            elif choice == 5:
                print("感谢使用，系统已退出。")
                break

    def _print_recovery_notice(self):
        record = self.db.get_unfinished_game()
        if record is not None:
            title = GAME_TITLES.get(record["game_type"], record["game_type"])
            print(
                f"检测到未完成的对局（编号 {record['game_id']}，{title}，"
                f"已保存 {record['total_moves']} 步）。可选择 Continue Battle 继续。"
            )

    def _print_main_menu(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        for index, item in enumerate(MAIN_MENU_ITEMS, 1):
            print(f"  {index}. {item}")
        print("  (输入 c 进入系统配置 System Configuration)")
        print("=============================================")

    # ------------------------------------------------------------------
    # battles
    # ------------------------------------------------------------------
    def create_game(self, game_type, player1, player2):
        return GAME_CLASSES[game_type](player1, player2, self.db, self.config)

    def start_new_battle(self):
        print("请选择游戏类型: 1. 五子棋 (Gomoku)  2. 中国象棋 (Xiangqi)  0. 返回")
        text = self._input("请输入编号: ")
        if text is None or text.strip() == "0":
            return
        choice = self.parse_menu_choice(text, 2)
        if choice is None:
            print("输入无效：请输入 0、1 或 2。")
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"

        player1 = self.select_player("Player 1")
        if player1 is None:
            return
        player2 = self.select_player("Player 2", exclude_id=player1.player_id)
        if player2 is None:
            return

        game = self.create_game(game_type, player1, player2)
        game.run()
        self._print_result(game)

    def continue_battle(self):
        record = self.db.get_unfinished_game()
        if record is None:
            print("没有未完成的对局。")
            return
        player1 = self._load_player(record["player1_id"])
        player2 = self._load_player(record["player2_id"])
        game = self.create_game(record["game_type"], player1, player2)
        try:
            game.resume_from_record(record)
        except ValueError as exc:
            print(f"对局恢复失败: {exc}")
            self.db.abandon_game(record["game_id"])
            return
        print(f"已恢复对局 #{record['game_id']}，已有 {len(game.moves)} 步。")
        game.run()
        self._print_result(game)

    def _print_result(self, game):
        if game.finished and game.winner is not None:
            print(f"对局结束：胜者 {game.winner.name}（{game.result_reason}）")
        elif game.finished:
            print(f"对局结束：平局（{game.result_reason}）")
        else:
            print("对局已暂停，进度已保存。")

    def select_player(self, label, exclude_id=None):
        """Let the user pick a registered player. Returns Player or None (cancelled)."""
        while True:
            players = self.player_manager.list_players()
            if not players:
                print("尚无玩家档案，请先新建玩家。")
                if self._create_player_interactive() is None:
                    return None
                continue
            print(f"可选玩家（{label}）:")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name}")
            text = self._input("输入玩家编号选择，n 新建玩家，0 返回: ")
            if text is None or text.strip() == "0":
                return None
            if text.strip().lower() == "n":
                self._create_player_interactive()
                continue
            choice = self.parse_menu_choice(text, len(players))
            if choice is None:
                print("输入无效：请输入列表中的编号。")
                continue
            player = players[choice - 1]
            if exclude_id is not None and player.player_id == exclude_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            return player

    def _create_player_interactive(self):
        name = self._input("请输入新玩家名称: ")
        if name is None:
            return None
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建失败：名称为空、重复、超过长度限制，或已达到 10 名玩家上限。")
        else:
            print(f"玩家 {player.name} 创建成功。")
        return player

    # ------------------------------------------------------------------
    # historical data
    # ------------------------------------------------------------------
    def view_history(self):
        games = self.db.query_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print(f"共 {len(games)} 场对局：")
        for game in games:
            title = GAME_TITLES.get(game["game_type"], game["game_type"])
            if game["winner_id"] is not None:
                winner = self._player_name(game["winner_id"])
            elif game["status"] == "finished":
                winner = "平局"
            else:
                winner = "-"
            print(
                f"#{game['game_id']} {title} | {self._player_name(game['player1_id'])} vs "
                f"{self._player_name(game['player2_id'])} | 状态: {game['status']} | "
                f"开始: {_fmt_time(game['start_time'])} | 结束: {_fmt_time(game['end_time'])} | "
                f"总步数: {game['total_moves']} | 胜者: {winner}"
            )
            if game["result_reason"]:
                print(f"    结果说明: {game['result_reason']}")
            print(f"    关键走法: {_shorten(game['move_sequence'])}")

    # ------------------------------------------------------------------
    # data analysis center
    # ------------------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n---------- 数据分析中心 ----------")
            print("  1. 7-day battle frequency ranking")
            print("  2. Win rate statistics")
            print("  3. Opening heatmap & move patterns")
            print("  4. Export analysis to CSV")
            print("  0. Back")
            text = self._input("请选择: ")
            if text is None or text.strip() == "0":
                return
            choice = self.parse_menu_choice(text, 4)
            if choice is None:
                print("输入无效：请输入 0-4 之间的数字。")
                continue
            if choice == 1:
                self._show_activity()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_heatmap()
            elif choice == 4:
                self._export_csv()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近 7 日无对局记录。")
            return
        print("排名  玩家            对局数")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"{index:>4}  {name:<14}  {count}")

    def _select_game_type_optional(self):
        text = self._input("游戏类型: 1. 全部 2. 五子棋 3. 中国象棋: ")
        if text is None:
            return None, False
        choice = self.parse_menu_choice(text, 3)
        if choice is None:
            return None, False
        return {1: None, 2: "gomoku", 3: "xiangqi"}[choice], True

    def _show_win_rates(self):
        game_type, ok = self._select_game_type_optional()
        if not ok:
            print("输入无效。")
            return
        players = self.db.get_players()
        if not players:
            print("暂无玩家数据。")
            return
        for player in players:
            pid = player["player_id"]
            rate = self.analytics.get_win_rate(pid, game_type)
            print(f"{player['name']}: 总胜率 {rate:.2%}")
            monthly = self.analytics.get_win_rate_by_period(pid, "monthly", game_type)
            for period, value in monthly.items():
                print(f"    月度 {period}: {value:.2%}")
            levels = self.analytics.get_win_rate_by_opponent_level(pid, game_type)
            for level, value in levels.items():
                print(f"    对手等级 {level}: {value:.2%}")

    def _show_heatmap(self):
        print("选择游戏类型: 1. 五子棋  2. 中国象棋")
        text = self._input("请输入编号: ")
        if text is None:
            return
        choice = self.parse_menu_choice(text, 2)
        if choice is None:
            print("输入无效。")
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        print(self.analytics.render_opening_heatmap(game_type))
        patterns = self.analytics.mine_frequent_sequences(game_type)
        if not patterns:
            print("暂无高频走法序列。")
            return
        print("高频开局走法序列（支持度 = 出现的对局数）:")
        for sequence, support in patterns:
            print(f"  {' -> '.join(sequence)}  (支持度 {support})")

    def _export_csv(self):
        prefix = self._input("请输入导出文件名前缀（默认 analysis）: ")
        if prefix is None:
            return
        prefix = prefix.strip() or "analysis"
        activity_path = f"{prefix}_activity.csv"
        winrate_path = f"{prefix}_winrate.csv"
        try:
            count_a = self.analytics.export_activity_csv(activity_path, 7)
            count_w = self.analytics.export_win_rate_csv(winrate_path)
        except OSError as exc:
            print(f"导出失败: {exc}")
            return
        print(f"已导出 {count_a} 条活跃度记录至 {activity_path}")
        print(f"已导出 {count_w} 条胜率记录至 {winrate_path}")

    # ------------------------------------------------------------------
    # system configuration
    # ------------------------------------------------------------------
    def system_config_menu(self):
        while True:
            style = self.config.get_board_style()
            print("\n---------- 系统配置 ----------")
            print("  1. 玩家管理 (Player management)")
            print(f"  2. 棋盘显示风格 (当前: {STYLE_TITLES.get(style, style)})")
            print("  3. 清空所有系统数据 (Clear all data)")
            print("  0. 返回")
            text = self._input("请选择: ")
            if text is None or text.strip() == "0":
                return
            choice = self.parse_menu_choice(text, 3)
            if choice is None:
                print("输入无效：请输入 0-3 之间的数字。")
                continue
            if choice == 1:
                self._player_management()
            elif choice == 2:
                self._switch_board_style()
            elif choice == 3:
                self._clear_all_data()

    def _player_management(self):
        while True:
            players = self.player_manager.list_players()
            print("\n当前玩家:")
            if not players:
                print("  (无)")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name}")
            print("  1. 新建玩家  2. 删除玩家  0. 返回")
            text = self._input("请选择: ")
            if text is None or text.strip() == "0":
                return
            choice = self.parse_menu_choice(text, 2)
            if choice == 1:
                self._create_player_interactive()
            elif choice == 2:
                if not players:
                    print("没有可删除的玩家。")
                    continue
                target_text = self._input("输入要删除的玩家编号: ")
                if target_text is None:
                    return
                target = self.parse_menu_choice(target_text, len(players))
                if target is None:
                    print("输入无效。")
                    continue
                player = players[target - 1]
                if self.player_manager.delete_player(player.player_id):
                    print(f"玩家 {player.name} 已删除。")
                else:
                    print("删除失败。")
            else:
                print("输入无效。")

    def _switch_board_style(self):
        print("请选择棋盘显示风格: 1. 紧凑 compact  2. 标准 standard  3. 扩展 expanded  0. 返回")
        text = self._input("请输入编号: ")
        if text is None or text.strip() == "0":
            return
        choice = self.parse_menu_choice(text, 3)
        if choice is None:
            print("输入无效。")
            return
        style = VALID_BOARD_STYLES[choice - 1]
        if self.config.set_board_style(style):
            print(f"棋盘显示风格已切换为 {STYLE_TITLES[style]}。")
        else:
            print("切换失败。")

    def _clear_all_data(self):
        text = self._input("此操作将删除所有玩家与对局数据并恢复默认设置，输入 CONFIRM 确认: ")
        if text is None or text.strip() != "CONFIRM":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        print("系统数据已清空，设置已恢复为默认状态。")
