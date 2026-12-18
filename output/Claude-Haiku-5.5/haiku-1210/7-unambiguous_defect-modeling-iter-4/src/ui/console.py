"""Console menus and screens for the board game system."""
import datetime

from data.analytics import AnalyticsCenter, REPORT_TYPES
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, DEFAULT_DB_PATH, DISPLAY_STYLES

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
REPORT_NAMES = {
    "activity": "七日对局活跃度排名",
    "winrate": "胜率统计",
    "patterns": "高频走法序列",
    "battles": "历史对局数据",
}


def fmt_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class ConsoleApp:
    """Top-level application controller."""

    def __init__(self, db_path=None, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path or DEFAULT_DB_PATH)
        self.players = PlayerManager(self.db, self.config)
        self.analytics = AnalyticsCenter(self.db)

    # ----- lifecycle -----
    def run(self):
        self._startup_notice()
        try:
            while True:
                self._main_menu()
        except (KeyboardInterrupt, EOFError, SystemExit):
            print("\n系统已退出。")
        finally:
            self._shutdown()

    def _startup_notice(self):
        if not self.config.is_last_exit_clean():
            print("检测到上次异常退出，正在检查未完成的对局...")
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            print("发现 %d 局未完成的对局，可通过'继续对局'恢复。" % len(unfinished))
        self.config.set_last_exit_clean(False)

    def _shutdown(self):
        self.config.set_last_exit_clean(True)
        self.db.close()

    # ----- input helpers -----
    @staticmethod
    def _input(prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            raise KeyboardInterrupt

    def _read_choice(self, prompt, low, high):
        while True:
            text = self._input(prompt)
            if text.isdigit() and low <= int(text) <= high:
                return int(text)
            print("输入错误：请输入 %d 到 %d 之间的数字。" % (low, high))

    def _name_of(self, player_id):
        row = self.db.get_player(player_id)
        return row["name"] if row else player_id

    # ----- main menu -----
    def _main_menu(self):
        print("\n==========  棋类对战与数据统计系统  ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        choice = self._read_choice("请选择功能 (1-5): ", 1, 5)
        if choice == 1:
            self._new_battle_menu()
        elif choice == 2:
            self._continue_battle()
        elif choice == 3:
            self._view_history()
        elif choice == 4:
            self._analysis_menu()
        else:
            self.running_exit()

    def running_exit(self):
        raise SystemExit(0)

    # ----- new battle and system configuration -----
    def _new_battle_menu(self):
        print("\n----- 开始新对局 / 系统配置 -----")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 玩家管理")
        print("4. 显示样式设置")
        print("5. 清空所有数据(恢复默认状态)")
        print("0. 返回主菜单")
        choice = self._read_choice("请选择 (0-5): ", 0, 5)
        if choice == 1:
            self._start_game("gomoku")
        elif choice == 2:
            self._start_game("xiangqi")
        elif choice == 3:
            self._player_management()
        elif choice == 4:
            self._display_style_setting()
        elif choice == 5:
            self._clear_all_data()

    def _start_game(self, game_type):
        if self.players.list_players() == [] and not self._create_player_interactive():
            return
        first = self._select_player("请选择第一位玩家 (五子棋: 黑子 / 象棋: 红方)")
        if first is None:
            return
        second = self._select_player("请选择第二位玩家 (五子棋: 白子 / 象棋: 黑方)", exclude=first.player_id)
        if second is None:
            return
        game = GAME_CLASSES[game_type](first, second, self.db, self.config)
        game.run()
        if game.finished:
            self._print_result(game)

    def _print_result(self, game):
        if game.result == "draw":
            print("对局结束：平局。")
        elif game.winner is not None:
            print("对局结束：%s 获胜 (%s)。" % (game.winner.name, game.result))

    def _select_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            if not players:
                print("暂无玩家，请先创建玩家。")
                if not self._create_player_interactive():
                    return None
                continue
            print("\n%s" % title)
            for p in players:
                print("  %s  %s" % (p.player_id, p.name))
            text = self._input("输入玩家ID选择 (new 新建玩家, 0 返回): ")
            if text == "0":
                return None
            if text.lower() == "new":
                self._create_player_interactive()
                continue
            player = self.players.get_player(text.upper())
            if player is None:
                print("未找到该玩家ID，请重新输入。")
                continue
            if exclude is not None and player.player_id == exclude:
                print("两名玩家不能相同。")
                continue
            return player

    def _create_player_interactive(self):
        name = self._input("请输入新玩家名称 (1-20字符，不可重复): ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空/过长/重复，或已达到玩家数量上限(%d)。"
                  % self.players.max_profiles())
            return False
        print("玩家创建成功，ID: %s" % player.player_id)
        return True

    def _player_management(self):
        while True:
            print("\n----- 玩家管理 (上限 %d 人) -----" % self.players.max_profiles())
            print("1. 查看玩家列表")
            print("2. 创建玩家")
            print("3. 删除玩家")
            print("0. 返回")
            choice = self._read_choice("请选择 (0-3): ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家。")
                for p in players:
                    print("  %s  %s" % (p.player_id, p.name))
            elif choice == 2:
                self._create_player_interactive()
            elif choice == 3:
                pid = self._input("请输入要删除的玩家ID: ").upper()
                if self.players.delete_player(pid):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家ID。")

    def _display_style_setting(self):
        print("\n当前显示样式: %s" % STYLE_NAMES.get(self.config.get_display_style()))
        print("1. 紧凑 (compact)")
        print("2. 标准 (standard)")
        print("3. 扩展 (expanded)")
        print("0. 返回")
        choice = self._read_choice("请选择 (0-3): ", 0, 3)
        if choice == 0:
            return
        style = list(DISPLAY_STYLES)[choice - 1]
        if self.config.set_display_style(style):
            print("显示样式已切换为: %s" % STYLE_NAMES[style])

    def _clear_all_data(self):
        answer = self._input("此操作将删除所有玩家与对局数据并恢复默认设置，输入 YES 确认: ")
        if answer != "YES":
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset_to_default()
        print("系统数据已清空，已恢复默认状态。")

    # ----- continue battle -----
    def _continue_battle(self):
        rows = self.db.list_unfinished_games()
        if not rows:
            print("没有未完成的对局。")
            return
        print("\n未完成的对局:")
        for row in rows:
            print("  编号 %-4d %-6s %s vs %s  已走 %d 手  开始于 %s" % (
                row["game_id"], GAME_NAMES.get(row["game_type"], row["game_type"]),
                self._name_of(row["player1_id"]), self._name_of(row["player2_id"]),
                row["total_moves"], fmt_time(row["start_time"])))
        text = self._input("请输入要继续的对局编号 (0 返回): ")
        if not text.isdigit() or int(text) == 0:
            return
        row = self.db.get_game(int(text))
        if row is None or row["status"] != "in_progress":
            print("未找到可继续的对局编号。")
            return
        p1 = self.players.get_player(row["player1_id"])
        p2 = self.players.get_player(row["player2_id"])
        if p1 is None or p2 is None:
            print("对局玩家数据缺失，无法恢复。")
            return
        game = GAME_CLASSES[row["game_type"]](p1, p2, self.db, self.config)
        tokens = row["move_sequence"].split()
        game.resume(row["game_id"], row["start_time"], tokens)
        print("已恢复对局 %d，共 %d 手。" % (row["game_id"], len(game.moves)))
        game.run()
        if game.finished:
            self._print_result(game)

    # ----- history -----
    def _view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        print("\n历史对局列表 (共 %d 局)" % len(rows))
        for row in rows:
            print("-" * 78)
            print("对局编号: %d    类型: %s    状态: %s" % (
                row["game_id"], GAME_NAMES.get(row["game_type"], row["game_type"]), row["status"]))
            print("玩家: 1) %s (%s)    2) %s (%s)" % (
                self._name_of(row["player1_id"]), row["player1_id"],
                self._name_of(row["player2_id"]), row["player2_id"]))
            print("开始时间: %s    结束时间: %s" % (fmt_time(row["start_time"]), fmt_time(row["end_time"])))
            winner = self._name_of(row["winner_id"]) if row["winner_id"] else "-"
            print("总步数: %d    胜者: %s    结果: %s" % (row["total_moves"], winner, row["result"]))
            print("关键走法: %s" % (row["key_move_sequence"] or "-"))
        print("-" * 78)

    # ----- analysis center -----
    def _analysis_menu(self):
        while True:
            print("\n----- 数据分析中心 -----")
            print("1. 七日对局活跃度排名")
            print("2. 胜率统计")
            print("3. 高频走法序列与开局热力图")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = self._read_choice("请选择 (0-4): ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_patterns()
            elif choice == 4:
                self._export_menu()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n最近7天对局频次排名 (滑动窗口)")
        if not ranking:
            print("最近7天没有对局记录。")
            return
        for rank, (name, count) in enumerate(ranking, 1):
            print("  第%d名  %-12s %d 局" % (rank, name, count))

    def _show_win_rate(self):
        text = self._input("请输入玩家ID查询胜率 (直接回车返回): ").upper()
        if not text:
            return
        player = self.players.get_player(text)
        if player is None:
            print("未找到该玩家ID。")
            return
        print("\n%s 总胜率: %.2f%%" % (player.name, self.analytics.get_win_rate(player.player_id) * 100))
        for game_type in ("gomoku", "xiangqi"):
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print("  %s 胜率: %.2f%%" % (GAME_NAMES[game_type], rate * 100))
        period = "weekly" if self._input("统计周期 1.周 2.月 (默认周): ") != "2" else "monthly"
        stats = self.analytics.get_win_rate_statistics(player.player_id, period)
        if not stats:
            print("暂无已完成对局的统计数据。")
            return
        print("%-10s %-12s %-8s %-6s %-8s" % ("游戏", "周期", "对手水平", "局数", "胜率"))
        for stat in stats:
            print("%-10s %-12s %-8s %-6d %.2f%%" % (
                GAME_NAMES.get(stat["gameType"], stat["gameType"]), stat["period"],
                stat["opponentLevel"], stat["battles"], stat["winRate"] * 100))

    def _show_patterns(self):
        patterns = self.analytics.mine_frequent_patterns(game_type="gomoku", opening_length=10,
                                                         min_support=2, max_len=3, top_n=10)
        print("\n五子棋开局高频走法序列 (前10手, 最小支持度2)")
        if not patterns:
            print("暂无满足条件的高频序列。")
        for seq, support in patterns:
            print("  %-24s 支持度: %d" % (seq, support))
        print()
        print(self.analytics.build_opening_heatmap(opening_length=10))

    def _export_menu(self):
        print("\n导出类型:")
        keys = list(REPORT_TYPES)
        for i, key in enumerate(keys, 1):
            print("%d. %s" % (i, REPORT_NAMES[key]))
        print("0. 返回")
        choice = self._read_choice("请选择 (0-%d): " % len(keys), 0, len(keys))
        if choice == 0:
            return
        path = self.analytics.export_csv(keys[choice - 1])
        print("导出成功: %s" % path)
