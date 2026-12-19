"""Command line lobby: main menu, system settings, history and analysis screens."""
import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.base import read_line
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, ConfigManager

MAIN_MENU = (
    "1. 开始新对局",
    "2. 继续对局",
    "3. 查看历史数据",
    "4. 数据分析中心",
    "5. 退出系统",
)
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


class Lobby:
    def __init__(self, db_manager=None, config_manager=None):
        self.db = db_manager or DatabaseManager()
        self.config = config_manager or ConfigManager()
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    def close(self):
        self.db.close()

    # ----- helpers --------------------------------------------------------
    def _print_players(self, players):
        if not players:
            print("（暂无玩家）")
            return
        for index, player in enumerate(players, 1):
            print(f"  {index}. {player.name}")

    def _pick_index(self, prompt, count):
        """Ask for a 1-based index; returns a 0-based index, or None for cancel/EOF."""
        while True:
            raw = read_line(prompt)
            if raw is None:
                return None
            raw = raw.strip()
            if raw in ("", "0"):
                return None
            if raw.isdigit() and 1 <= int(raw) <= count:
                return int(raw) - 1
            print(f"输入无效，请输入 1 到 {count} 之间的数字（0 取消）。")

    def _show_unfinished_notice(self):
        count = len(self.db.get_ongoing_games())
        if count:
            print(f"检测到 {count} 局未完成对局，可在【继续对局】中恢复。")

    # ----- main loop ------------------------------------------------------
    def run(self):
        self._show_unfinished_notice()
        while True:
            print("\n========== 棋类对战与数据统计系统 ==========")
            for item in MAIN_MENU:
                print(item)
            choice = read_line("请输入选项编号: ")
            if choice is None:
                return
            choice = choice.strip()
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                print("已退出系统，感谢使用。")
                return
            else:
                print("输入无效，请输入 1 到 5 之间的数字。")

    # ----- battles --------------------------------------------------------
    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统设置")
        print("0. 返回")
        choice = read_line("请选择: ")
        if choice is None:
            return
        choice = choice.strip()
        if choice == "3":
            self.system_settings()
            return
        if choice not in ("1", "2"):
            if choice != "0":
                print("输入无效，请输入 0 到 3 之间的数字。")
            return
        pair = self._choose_two_players()
        if pair is None:
            return
        player1, player2 = pair
        if choice == "1":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.run()

    def _choose_two_players(self):
        players = self.players.list_players()
        if len(players) < 2:
            print("玩家数量不足两名，请先在【系统设置 -> 玩家管理】中创建玩家。")
            return None
        print("可用玩家:")
        self._print_players(players)
        first = self._pick_index("选择第一位玩家编号 (0 取消): ", len(players))
        if first is None:
            return None
        second = self._pick_index("选择第二位玩家编号 (0 取消): ", len(players))
        if second is None:
            return None
        if first == second:
            print("两名玩家不能相同。")
            return None
        return players[first], players[second]

    def continue_battle(self):
        print("\n--- 继续对局 ---")
        ongoing = self.db.get_ongoing_games()
        if not ongoing:
            print("当前没有未完成的对局。")
            return
        for index, record in enumerate(ongoing, 1):
            print(f"  {index}. [{record['game_id']}] {GAME_TYPE_NAMES.get(record['game_type'])} "
                  f"开始于 {_fmt_time(record['start_time'])} 已走 {record['total_moves']} 步")
        index = self._pick_index("选择要继续的对局编号 (0 取消): ", len(ongoing))
        if index is None:
            return
        record = ongoing[index]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局中的玩家信息已被删除，无法恢复。")
            return
        if record["game_type"] == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        moves = [m for m in (record["move_sequence"] or "").split(";") if m]
        try:
            game.restore(record["game_id"], moves)
        except ValueError as exc:
            print(str(exc))
            return
        print("对局已恢复。")
        game.run()

    # ----- history --------------------------------------------------------
    def view_history(self):
        print("\n--- 历史对局数据 ---")
        games = self.db.get_game_history()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.players.list_players()}
        header = f"{'编号':>4} {'类型':<6} {'红/先手':<10} {'黑/后手':<10} {'开始时间':<17} " \
                 f"{'结束时间':<17} {'步数':>4} {'胜者':<10} {'状态':<6}"
        print(header)
        print("-" * len(header))
        for record in games:
            winner = names.get(record["winner_id"], "-") if record["winner_id"] else "-"
            status = "已结束" if record["status"] == "finished" else "进行中"
            print(f"{record['game_id']:>4} {GAME_TYPE_NAMES.get(record['game_type'], '-'):<6} "
                  f"{names.get(record['player1_id'], '?'):<10} "
                  f"{names.get(record['player2_id'], '?'):<10} "
                  f"{_fmt_time(record['start_time']):<17} {_fmt_time(record['end_time']):<17} "
                  f"{record['total_moves']:>4} {winner:<10} {status:<6}")
        raw = read_line("输入对局编号查看走法详情 (回车返回): ")
        if raw is None or not raw.strip():
            return
        if not raw.strip().isdigit():
            print("请输入有效的对局编号。")
            return
        record = self.db.get_game(int(raw.strip()))
        if record is None:
            print("未找到该对局。")
            return
        print(f"对局 {record['game_id']} 走法序列:")
        moves = [m for m in (record["move_sequence"] or "").split(";") if m]
        print(" ".join(f"{i}.{m}" for i, m in enumerate(moves, 1)) or "（无走法）")
        logs = self.db.get_operation_logs(record["game_id"])
        if logs:
            print("操作日志:")
            for entry in logs:
                print(f"  [{_fmt_time(entry['timestamp'])}] {entry['content']}")

    # ----- analysis -------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 7日对战频率排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法")
            print("4. 导出CSV报告")
            print("0. 返回")
            choice = read_line("请选择: ")
            if choice is None or choice.strip() == "0":
                return
            choice = choice.strip()
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_opening()
            elif choice == "4":
                self._export_report()
            else:
                print("输入无效，请输入 0 到 4 之间的数字。")

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近 7 天内没有对战记录。")
            return
        print("最近 7 天对战频率排行:")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  第{rank}名  {name:<12} {count} 场")

    def _show_win_rate(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        self._print_players(players)
        index = self._pick_index("选择玩家编号 (0 取消): ", len(players))
        if index is None:
            return
        player = players[index]
        raw = read_line("游戏类型 1全部 2五子棋 3中国象棋 (默认1): ")
        game_type = {"2": "gomoku", "3": "xiangqi"}.get((raw or "").strip())
        label = GAME_TYPE_NAMES.get(game_type, "全部")
        print(f"\n{player.name} 的胜率({label}): {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        for period in ("weekly", "monthly"):
            rates = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            title = "周" if period == "weekly" else "月"
            print(f"按{title}胜率:")
            if not rates:
                print("  （无数据）")
            for key, rate in rates.items():
                print(f"  {key}: {rate:.2%}")
        levels = {"strong": "强者", "medium": "中等", "weak": "弱者"}
        print("按对手水平胜率:")
        by_level = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        if not by_level:
            print("  （无数据）")
        for level, rate in by_level.items():
            print(f"  对手{levels[level]}: {rate:.2%}")

    def _show_opening(self):
        report = self.analytics.get_opening_report("gomoku", 5)
        if report["sequence_count"] == 0:
            print("暂无五子棋对局数据，无法生成开局热力图。")
            return
        print(f"开局热力图（基于 {report['sequence_count']} 局前 5 步）:")
        print(report["heatmap_text"])
        print("高频走法序列:")
        if not report["patterns"]:
            print("  （无满足最小支持度的序列）")
        for pattern, support in report["patterns"]:
            print(f"  {' -> '.join(pattern)}  (出现 {support} 局)")

    def _export_report(self):
        path = os.path.join("exports", f"battle_report_{int(time.time())}.csv")
        self.analytics.export_report(path)
        print(f"分析报告已导出: {path}")

    # ----- system settings ------------------------------------------------
    def system_settings(self):
        while True:
            print("\n--- 系统设置 ---")
            print("1. 玩家管理")
            print("2. 棋盘显示样式")
            print("3. 清空所有数据")
            print("0. 返回")
            choice = read_line("请选择: ")
            if choice is None or choice.strip() == "0":
                return
            choice = choice.strip()
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._change_board_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入无效，请输入 0 到 3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"\n--- 玩家管理 (当前 {len(players)}/{PlayerManager.MAX_PLAYERS}) ---")
            self._print_players(players)
            print("a. 创建玩家  d. 删除玩家  0. 返回")
            choice = read_line("请选择: ")
            if choice is None:
                return
            choice = choice.strip().lower()
            if choice in ("0", ""):
                return
            if choice == "a":
                name = read_line("请输入玩家名称 (1-12 个字符): ")
                if name is None:
                    return
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、重复、超过12个字符，或已达到玩家上限。")
                else:
                    print(f"玩家 {player.name} 创建成功。")
            elif choice == "d":
                if not players:
                    print("暂无可删除的玩家。")
                    continue
                index = self._pick_index("选择要删除的玩家编号 (0 取消): ", len(players))
                if index is None:
                    continue
                if self.players.delete_player(players[index].player_id):
                    print(f"玩家 {players[index].name} 已删除。")
                else:
                    print("删除失败。")
            else:
                print("输入无效。")

    def _change_board_style(self):
        print(f"当前棋盘样式: {STYLE_NAMES.get(self.config.get_board_style())}")
        print("1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = read_line("请选择: ")
        if choice is None:
            return
        choice = choice.strip()
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice in mapping and mapping[choice] in BOARD_STYLES:
            self.config.set_board_style(mapping[choice])
            print(f"棋盘样式已切换为: {STYLE_NAMES[mapping[choice]]}")
        elif choice != "0":
            print("输入无效。")

    def _clear_all_data(self):
        confirm = read_line("此操作将清空所有玩家与对局数据并恢复默认设置，输入 YES 确认: ")
        if confirm is None or confirm.strip() != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        print("所有数据已清空，系统已恢复默认状态。")
