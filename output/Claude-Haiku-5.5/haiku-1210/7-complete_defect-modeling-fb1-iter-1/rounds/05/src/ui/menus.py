"""Interactive command line interface: lobby, battles, history, analysis and configuration."""
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DEFAULT_CONFIG_PATH, ConfigManager

DEFAULT_DB_PATH = "board_games.db"
DEFAULT_EXPORT_PATH = "analysis_export.csv"
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
RESULT_NAMES = {"win": "获胜", "draw": "平局", "forfeit": "认输", "": "-"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已完成"}


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class ConsoleApp:
    """Top-level command line application."""

    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=DEFAULT_CONFIG_PATH):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager(config_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- input helpers -----
    def _input(self, prompt):
        return input(prompt)

    def _read_choice(self, prompt, low, high):
        while True:
            raw = self._input(prompt).strip()
            if raw.isdigit() and low <= int(raw) <= high:
                return int(raw)
            print("输入错误：请输入 %d-%d 之间的数字。" % (low, high))

    # ----- entry -----
    def run(self):
        try:
            self._print_recovery_notice()
            while True:
                self._print_main_menu()
                choice = self._read_choice("请输入功能编号 (1-5): ", 1, 5)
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
        except (KeyboardInterrupt, EOFError):
            print("\n程序已中断，未完成的对局已自动保存。")
        finally:
            self.db.close()

    def _print_main_menu(self):
        print("\n==============================")
        print("   棋类对战与数据统计系统")
        print("==============================")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")

    def _print_recovery_notice(self):
        ongoing = self.db.get_ongoing_games()
        if ongoing:
            print("检测到 %d 局未完成的对局（上次退出时已自动保存），可通过“继续对局”恢复。" % len(ongoing))

    # ----- player helpers -----
    def _player_from_db(self, player_id):
        player = self.players.get_player(player_id)
        if player is None:
            return Player(player_id, "已删除玩家")
        return player

    def _create_player_interactive(self):
        name = self._input("请输入玩家名称 (1-20个字符，不可重复): ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、过长或已存在。")
        else:
            print("玩家 %s 创建成功。" % player.name)
        return player

    def _select_player(self, title, exclude=None):
        while True:
            players = [p for p in self.players.list_players() if p.player_id != exclude]
            print("\n%s:" % title)
            for index, player in enumerate(players, 1):
                print("  %d. %s" % (index, player.name))
            print("  n. 新建玩家")
            print("  0. 取消")
            raw = self._input("请输入编号: ").strip().lower()
            if raw == "0":
                return None
            if raw == "n":
                player = self._create_player_interactive()
                if player is not None:
                    return player
                continue
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                return players[int(raw) - 1]
            print("输入错误：请输入列表中的编号、n 或 0。")

    # ----- battles -----
    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统配置")
        print("0. 返回主菜单")
        choice = self._read_choice("请选择: ", 0, 3)
        if choice == 0:
            return
        if choice == 3:
            self.system_configuration()
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        first_title = "选择先手玩家（黑方●）" if game_type == "gomoku" else "选择红方玩家（先手）"
        player1 = self._select_player(first_title)
        if player1 is None:
            return
        player2 = self._select_player("选择对手玩家", exclude=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.start()
        print("对局已开始（编号 %s，棋盘样式：%s）。" % (game.game_id, STYLE_NAMES.get(game.board_style)))
        self.battle_loop(game)

    def _restore_game(self, row):
        player1 = self._player_from_db(row["player1_id"])
        player2 = self._player_from_db(row["player2_id"])
        game = self._create_game(row["game_type"], player1, player2)
        tokens = (row["move_sequence"] or "").split()
        try:
            game.resume(row["battle_id"], tokens)
        except ValueError as exc:
            print("恢复失败: %s" % exc)
            return None
        return game

    def continue_battle(self):
        ongoing = self.db.get_ongoing_games()
        if not ongoing:
            print("没有未完成的对局。")
            return
        print("\n--- 未完成的对局 ---")
        for row in ongoing:
            print("编号 %d | %s | %s vs %s | 已落子 %d 手 | 开始于 %s" % (
                row["battle_id"], GAME_NAMES.get(row["game_type"], row["game_type"]),
                self._player_from_db(row["player1_id"]).name,
                self._player_from_db(row["player2_id"]).name,
                row["total_moves"], format_time(row["start_time"])))
        valid_ids = {row["battle_id"]: row for row in ongoing}
        while True:
            raw = self._input("请输入要继续的对局编号 (0 返回): ").strip()
            if raw == "0":
                return
            if raw.isdigit() and int(raw) in valid_ids:
                break
            print("输入错误：请输入列表中的对局编号或 0。")
        game = self._restore_game(valid_ids[int(raw)])
        if game is None:
            return
        print("对局已恢复，已落子 %d 手。" % len(game.history))
        self.battle_loop(game)

    def battle_loop(self, game):
        is_xiangqi = isinstance(game, XiangqiGame)
        commands = "输入坐标落子；命令: u=悔棋(仅撤销上一步)  f=认输  q=保存并退出"
        if is_xiangqi:
            commands += "  t=走法提示"
        print(commands)
        try:
            while not game.finished:
                print()
                print(game.render())
                print(game.turn_text())
                raw = self._input("> ").strip()
                if not raw:
                    continue
                command = raw.lower()
                if command == "q":
                    game.persist()
                    print("对局已保存，可稍后通过“继续对局”恢复。")
                    return
                if command == "u":
                    _, message = game.undo()
                elif command == "f":
                    confirm = self._input("确认认输？(y/n): ").strip().lower()
                    if confirm == "y":
                        _, message = game.forfeit()
                    else:
                        message = "已取消认输。"
                elif command == "t" and is_xiangqi:
                    tip = game.get_tactical_tip()
                    message = tip.suggestion if tip is not None else "走法提示仅在对局进行到第10手及以后提供。"
                else:
                    _, message = game.make_move(raw)
                print(message)
            print()
            print(game.render())
            self._show_result(game)
        except (KeyboardInterrupt, EOFError):
            game.persist()
            raise

    def _show_result(self, game):
        if game.winner is not None:
            print("对局结束：%s 获胜（%s）。" % (game.winner.name, RESULT_NAMES.get(game.victory_result, "")))
        else:
            print("对局结束：平局。")

    # ----- history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.players.list_players()}

        def name_of(player_id):
            return names.get(player_id, "已删除玩家")

        print("\n--- 历史对局记录 (共 %d 局) ---" % len(games))
        for game in games:
            winner = name_of(game["winner_id"]) if game["winner_id"] else "-"
            print("-" * 60)
            print("对局编号: %d" % game["battle_id"])
            print("游戏类型: %s" % GAME_NAMES.get(game["game_type"], game["game_type"]))
            print("玩家一:   %s" % name_of(game["player1_id"]))
            print("玩家二:   %s" % name_of(game["player2_id"]))
            print("开始时间: %s" % format_time(game["start_time"]))
            print("结束时间: %s" % format_time(game["end_time"]))
            print("总步数:   %d" % game["total_moves"])
            print("胜负结果: %s" % RESULT_NAMES.get(game["victory_result"] or "", "-"))
            print("获胜方:   %s" % winner)
            print("关键走法: %s" % (game["key_move_sequence"] or "-"))
            print("对局状态: %s" % STATUS_NAMES.get(game["status"], game["status"]))
            print("棋盘样式: %s" % STYLE_NAMES.get(game["board_style"], game["board_style"]))
        print("-" * 60)

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 7日对战频率排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法")
            print("4. 导出统计结果 (CSV)")
            print("0. 返回主菜单")
            choice = self._read_choice("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_openings()
            else:
                self._export_csv()

    def _choose_game_type(self, allow_all=True):
        print("1. 五子棋")
        print("2. 中国象棋")
        if allow_all:
            print("0. 全部")
        low = 0 if allow_all else 1
        choice = self._read_choice("请选择游戏类型: ", low, 2)
        if choice == 0:
            return None
        return "gomoku" if choice == 1 else "xiangqi"

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n--- 最近7日对战频率排行 ---")
        if not ranking:
            print("暂无玩家数据。")
            return
        print("排名  玩家                 7日对局数")
        for rank, (name, count) in enumerate(ranking, 1):
            print("%-5d %-20s %d" % (rank, name, count))

    def _show_win_rates(self):
        print("请选择游戏类型:")
        game_type = self._choose_game_type(allow_all=True)
        print("请选择统计周期: 1. 周  2. 月")
        period = "weekly" if self._read_choice("请选择: ", 1, 2) == 1 else "monthly"
        rows = self.analytics.get_win_rate_statistics(game_type, period)
        print("\n--- 胜率统计 (%s) ---" % period)
        if not rows:
            print("暂无已完成的对局数据。")
        else:
            print("游戏类型   周期        对手等级      对局数  胜场  胜率")
            for row in rows:
                print("%-10s %-11s %-13s %-7d %-5d %.2f%%" % (
                    GAME_NAMES.get(row["game_type"], row["game_type"]), row["period"],
                    row["opponent_level"], row["games"], row["wins"], row["win_rate"] * 100))
        print("\n--- 玩家胜率 ---")
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
        for player in players:
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print("%-20s %.2f%%" % (player.name, rate * 100))

    def _show_openings(self):
        game_type = self._choose_game_type(allow_all=False)
        print("\n--- 开局热力图 (前6手) ---")
        print(self.analytics.get_opening_heatmap(game_type, 6))
        patterns = self.analytics.get_frequent_sequences(game_type, min_support=2, max_length=3,
                                                         opening_moves=6)
        print("\n--- 高频走法序列 (支持度 >= 2) ---")
        if not patterns:
            print("暂无高频序列。")
        for sequence, support in patterns[:10]:
            print("%-30s 支持度: %d" % (sequence, support))

    def _export_csv(self):
        raw = self._input("导出文件路径 (默认 %s): " % DEFAULT_EXPORT_PATH).strip()
        path = raw or DEFAULT_EXPORT_PATH
        try:
            self.analytics.export_statistics_csv(path)
        except OSError as exc:
            print("导出失败: %s" % exc)
            return
        print("统计结果已导出到: %s" % path)

    # ----- system configuration -----
    def system_configuration(self):
        while True:
            print("\n--- 系统配置 ---")
            print("1. 玩家管理")
            print("2. 棋盘显示样式")
            print("3. 清空所有数据")
            print("0. 返回")
            choice = self._read_choice("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._change_board_style()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n--- 玩家列表 ---")
            if not players:
                print("（暂无玩家）")
            for index, player in enumerate(players, 1):
                print("%d. %s (ID: %s)" % (index, player.name, player.player_id))
            print("1. 新建玩家")
            print("2. 删除玩家")
            print("0. 返回")
            choice = self._read_choice("请选择: ", 0, 2)
            if choice == 0:
                return
            if choice == 1:
                self._create_player_interactive()
            else:
                if not players:
                    print("当前没有可删除的玩家。")
                    continue
                index = self._read_choice("请输入要删除的玩家编号 (0 取消): ", 0, len(players))
                if index == 0:
                    continue
                target = players[index - 1]
                if self.players.delete_player(target.player_id):
                    print("已删除玩家 %s。" % target.name)
                else:
                    print("删除失败。")

    def _change_board_style(self):
        print("当前棋盘样式: %s" % STYLE_NAMES.get(self.config.get_board_style()))
        print("1. 紧凑 (compact)")
        print("2. 标准 (standard)")
        print("3. 扩展 (expanded)")
        print("0. 返回")
        choice = self._read_choice("请选择: ", 0, 3)
        if choice == 0:
            return
        style = BOARD_STYLES[choice - 1]
        if self.config.set_board_style(style):
            print("棋盘样式已切换为: %s" % STYLE_NAMES[style])

    def _clear_all_data(self):
        print("警告：该操作将删除全部对局、玩家与日志数据，并恢复默认设置。")
        confirm = self._input("请输入 YES 确认清空: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        print("系统数据已清空，已恢复默认状态。")
