"""Application entry point: lobby menu, battle flow, configuration and data center."""
import sys

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter, render_heatmap
from game.player import Player, PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, BOARD_STYLES

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def _ask(prompt):
    """Read input; returns None on EOF/interrupt so callers can back out."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        return None


class BoardGameApp:
    def __init__(self, db_path="board_game.db", config_path=None):
        self.config = ConfigManager(config_path) if config_path else ConfigManager()
        self.db = DatabaseManager(db_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self._closed = False

    # ------------------------------------------------------------- lifecycle
    def shutdown(self):
        if self._closed:
            return
        self._closed = True
        self.config.mark_exit()
        self.db.close()

    def _notify_unfinished(self):
        ongoing = self.db.list_ongoing_games()
        if ongoing:
            print("检测到 %d 局未完成的对局，可通过'继续对局'恢复。" % len(ongoing))

    def _print_menu(self):
        print("\n==========  棋类对战与数据统计系统  ==========")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")

    def run(self):
        self._notify_unfinished()
        while True:
            self._print_menu()
            choice = _ask("请选择功能编号 (1-5): ")
            if choice is None:
                break
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                print("正在退出系统，已保存数据。再见！")
                break
            else:
                print("输入无效，请输入 1 到 5 之间的数字。")
        self.shutdown()

    # ----------------------------------------------------------- battles
    def _player_or_placeholder(self, player_id):
        return self.players.get_player(player_id) or Player(player_id, "Player#%s" % player_id)

    def _select_player(self, label, exclude=None):
        while True:
            players = self.players.list_players()
            if not players:
                print("暂无玩家档案，请输入 n 新建玩家。")
            for p in players:
                print("  %d: %s" % (p.player_id, p.name))
            text = _ask("选择%s的玩家ID，输入 n 新建，0 取消: " % label)
            if text is None or text == "0":
                return None
            if text.lower() == "n":
                name = _ask("请输入玩家名称: ")
                if name is None:
                    return None
                player = self.players.create_player(name)
                if player is None:
                    print("玩家名称无效（不能为空，最长20字符）。")
                    continue
                print("已创建玩家 %d: %s" % (player.player_id, player.name))
            elif text.isdigit():
                player = self.players.get_player(int(text))
                if player is None:
                    print("玩家ID不存在。")
                    continue
            else:
                print("输入无效，请输入玩家ID、n 或 0。")
                continue
            if exclude is not None and player.player_id == exclude:
                print("两名玩家不能相同。")
                continue
            return player

    def start_new_battle(self):
        print("1. 五子棋 (Gomoku)")
        print("2. 中国象棋 (Xiangqi)")
        print("3. 系统配置 (System Configuration)")
        print("0. 返回")
        choice = _ask("请选择: ")
        if choice in (None, "0"):
            return
        if choice == "3":
            self.system_configuration()
            return
        if choice not in ("1", "2"):
            print("输入无效。")
            return
        player1 = self._select_player("玩家一(黑/红)")
        if player1 is None:
            return
        player2 = self._select_player("玩家二(白/黑)", exclude=player1.player_id)
        if player2 is None:
            return
        if choice == "1":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        winner = game.run()
        if winner is not None:
            print("对局结束，胜者: %s" % winner.name)

    def continue_battle(self):
        ongoing = self.db.list_ongoing_games()
        if not ongoing:
            print("没有未完成的对局。")
            return
        for g in ongoing:
            p1 = self._player_or_placeholder(g["player1_id"]).name
            p2 = self._player_or_placeholder(g["player2_id"]).name
            print("  ID %d | %s | %s vs %s | 已走 %d 步" % (
                g["game_id"], GAME_TYPE_NAMES.get(g["game_type"], g["game_type"]),
                p1, p2, g["total_moves"]))
        text = _ask("请输入要继续的对局ID (0 取消): ")
        if text is None or not text.isdigit() or text == "0":
            return
        record = next((g for g in ongoing if g["game_id"] == int(text)), None)
        if record is None:
            print("未找到该未完成对局。")
            return
        p1 = self._player_or_placeholder(record["player1_id"])
        p2 = self._player_or_placeholder(record["player2_id"])
        if record["game_type"] == "gomoku":
            game = GomokuGame(p1, p2, self.db, self.config)
        else:
            game = XiangqiGame(p1, p2, self.db, self.config)
        game.resume(record["game_id"], record["move_sequence"])
        winner = game.run()
        if winner is not None:
            print("对局结束，胜者: %s" % winner.name)

    # ----------------------------------------------------------- history
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {r["player_id"]: r["name"] for r in self.db.list_player_rows()}

        def name_of(pid):
            return names.get(pid, "Player#%s" % pid)

        print("%-5s %-8s %-22s %-18s %-6s %-10s %-10s" % (
            "ID", "类型", "对阵", "开始时间", "步数", "状态", "胜者"))
        for g in games:
            versus = "%s vs %s" % (name_of(g["player1_id"]), name_of(g["player2_id"]))
            winner = name_of(g["winner_id"]) if g["winner_id"] is not None else "-"
            start = _fmt_time(g["start_time"])
            print("%-5d %-8s %-22s %-18s %-6d %-10s %-10s" % (
                g["game_id"], GAME_TYPE_NAMES.get(g["game_type"], g["game_type"]),
                versus, start, g["total_moves"], g["status"], winner))
        text = _ask("输入对局ID查看详情 (回车返回): ")
        if not text or not text.isdigit():
            return
        g = self.db.get_game(int(text))
        if g is None:
            print("对局不存在。")
            return
        print("对局ID: %d" % g["game_id"])
        print("游戏类型: %s" % GAME_TYPE_NAMES.get(g["game_type"], g["game_type"]))
        print("玩家: %s (ID %d) vs %s (ID %d)" % (
            name_of(g["player1_id"]), g["player1_id"], name_of(g["player2_id"]), g["player2_id"]))
        print("开始时间: %s" % _fmt_time(g["start_time"]))
        print("结束时间: %s" % (_fmt_time(g["end_time"]) if g["end_time"] else "-"))
        print("总步数: %d" % g["total_moves"])
        print("胜者: %s" % (name_of(g["winner_id"]) if g["winner_id"] is not None else "-"))
        print("状态: %s" % g["status"])
        print("关键走法序列: %s" % (g["move_sequence"][:500] or "-"))

    # --------------------------------------------------- analysis center
    def analysis_center(self):
        while True:
            print("\n---------- 数据分析中心 ----------")
            print("1. 近7天对局频率排名 (Activity Ranking)")
            print("2. 胜率统计 (Win Rate Statistics)")
            print("3. 开局热力图 (Opening Heatmap)")
            print("4. 高频走法序列 (Frequent Move Sequences)")
            print("5. 导出CSV (Export CSV)")
            print("0. 返回")
            choice = _ask("请选择: ")
            if choice in (None, "0"):
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                print(render_heatmap(self.analytics.get_opening_heatmap()))
            elif choice == "4":
                self._show_sequences()
            elif choice == "5":
                path = _ask("导出文件路径 (默认 analysis_report.csv): ") or "analysis_report.csv"
                try:
                    count = self.analytics.export_csv(path)
                    print("已导出 %d 条记录到 %s" % (count, path))
                except OSError as exc:
                    print("导出失败: %s" % exc)
            else:
                print("输入无效。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天没有对局记录。")
            return
        print("排名  玩家            对局次数")
        for index, (name, count) in enumerate(ranking, start=1):
            print("%-5d %-15s %d" % (index, name, count))

    def _show_win_rates(self):
        text = _ask("请输入玩家ID: ")
        if text is None or not text.isdigit():
            print("玩家ID无效。")
            return
        pid = int(text)
        player = self.players.get_player(pid)
        if player is None:
            print("玩家不存在。")
            return
        print("玩家 %s 胜率:" % player.name)
        print("  总体: %.2f%%" % (self.analytics.get_win_rate(pid) * 100))
        for gt in ("gomoku", "xiangqi"):
            print("  %s: %.2f%%" % (GAME_TYPE_NAMES[gt], self.analytics.get_win_rate(pid, gt) * 100))
        for period in ("weekly", "monthly"):
            data = self.analytics.get_win_rate_by_period(pid, period)
            for key, rate in data.items():
                print("  %s %s: %.2f%%" % (period, key, rate * 100))
        for level, rate in self.analytics.get_win_rate_by_opponent_level(pid).items():
            print("  对手等级 %s: %.2f%%" % (level, rate * 100))

    def _show_sequences(self):
        patterns = self.analytics.get_frequent_sequences(length=2, min_support=2)
        if not patterns:
            print("没有满足支持度的高频走法序列。")
            return
        for pattern, support in patterns:
            print("%-20s 支持度 %d" % (pattern, support))

    # -------------------------------------------------------- configuration
    def system_configuration(self):
        while True:
            print("\n---------- 系统配置 ----------")
            print("1. 切换棋盘样式 (当前: %s)" % self.config.get_board_style())
            print("2. 玩家管理 (Player Management)")
            print("3. 清空所有数据 (Clear All Data)")
            print("0. 返回")
            choice = _ask("请选择: ")
            if choice in (None, "0"):
                return
            if choice == "1":
                print("可选样式: %s" % " / ".join(BOARD_STYLES))
                style = _ask("请输入样式名称: ")
                if style in BOARD_STYLES:
                    self.config.set_board_style(style)
                    print("棋盘样式已切换为 %s。" % style)
                else:
                    print("无效的样式名称。")
            elif choice == "2":
                self.player_management()
            elif choice == "3":
                confirm = _ask("此操作将删除所有玩家与对局数据，输入 YES 确认: ")
                if confirm == "YES":
                    self.db.clear_all()
                    self.config.reset()
                    print("所有数据已清空，系统恢复默认状态。")
                else:
                    print("已取消。")
            else:
                print("输入无效。")

    def player_management(self):
        while True:
            print("1. 列出玩家  2. 新建玩家  3. 删除玩家  0. 返回")
            choice = _ask("请选择: ")
            if choice in (None, "0"):
                return
            if choice == "1":
                players = self.players.list_players()
                if not players:
                    print("暂无玩家。")
                for p in players:
                    print("  %d: %s" % (p.player_id, p.name))
            elif choice == "2":
                name = _ask("请输入玩家名称: ")
                player = self.players.create_player(name or "")
                if player is None:
                    print("玩家名称无效（不能为空，最长20字符）。")
                else:
                    print("已创建玩家 %d: %s" % (player.player_id, player.name))
            elif choice == "3":
                text = _ask("请输入要删除的玩家ID: ")
                if text and text.isdigit() and self.players.delete_player(int(text)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家ID无效。")
            else:
                print("输入无效。")


def _fmt_time(ts):
    import time
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def main():
    app = BoardGameApp()
    try:
        app.run()
    except KeyboardInterrupt:
        print("\n系统已中断退出，数据已保存。")
        app.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
