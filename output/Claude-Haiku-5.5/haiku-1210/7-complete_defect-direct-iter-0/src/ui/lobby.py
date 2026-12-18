"""Command line lobby: main menu, battle setup, history and analysis menus."""

import datetime
import os
import time

from data.analytics import OPENING_LENGTH
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, PROJECT_ROOT

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
RESULT_NAMES = {"win": "胜利", "forfeit": "认输", "draw": "和棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def _fmt_time(ts):
    if not ts:
        return "-"
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    """Main menu controller for the whole application."""

    def __init__(self, db_manager, config_manager, player_manager, analytics_center):
        self.db = db_manager
        self.config_manager = config_manager
        self.player_manager = player_manager
        self.analytics = analytics_center

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    def _ask(self, prompt, valid=None):
        """Read input until it matches one of `valid` (if given)."""
        while True:
            text = input(prompt).strip()
            if valid is None or text in valid:
                return text
            print(f"输入无效，请输入有效的编号: {'、'.join(valid)}，请重新输入。")

    # ------------------------------------------------------------------
    # Entry
    # ------------------------------------------------------------------
    def run(self):
        try:
            self._main_loop()
        except (EOFError, KeyboardInterrupt):
            print("\n输入中断，系统退出。")
        print("感谢使用，再见！")

    def _show_recovery_notice(self):
        ongoing = self.db.get_ongoing_games()
        if ongoing:
            print(f"检测到 {len(ongoing)} 个未完成对局（已按缓存自动保存），"
                  f"可在'继续对局'中恢复。")

    def _main_loop(self):
        self._show_recovery_notice()
        while True:
            print("\n==================== 棋类对战系统 ====================")
            print("1. 开始新对局")
            print("2. 继续对局")
            print("3. 查看历史数据")
            print("4. 数据分析中心")
            print("5. 退出系统")
            choice = self._ask("请输入功能编号(1-5): ", ("1", "2", "3", "4", "5"))
            if choice == "1":
                self._start_new_battle()
            elif choice == "2":
                self._continue_battle()
            elif choice == "3":
                self._view_history()
            elif choice == "4":
                self._analysis_center()
            elif choice == "5":
                self.config_manager.save()
                return

    # ------------------------------------------------------------------
    # 2.1 / 2.3 / 2.4: New battle and system configuration
    # ------------------------------------------------------------------
    def _build_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config_manager)
        return XiangqiGame(player1, player2, self.db, self.config_manager)

    def _start_new_battle(self):
        while True:
            print("\n---------- 开始新对局 ----------")
            print("1. 五子棋")
            print("2. 中国象棋")
            print("3. 玩家管理")
            print("4. 棋盘显示样式")
            print("5. 清空所有数据")
            print("0. 返回主菜单")
            choice = self._ask("请选择: ", ("0", "1", "2", "3", "4", "5"))
            if choice == "0":
                return
            if choice in ("1", "2"):
                game_type = "gomoku" if choice == "1" else "xiangqi"
                pair = self._select_players()
                if pair is None:
                    continue
                game = self._build_game(game_type, pair[0], pair[1])
                game.run()
                if game.suspended:
                    print("对局已保存，返回主菜单后可在'继续对局'中恢复。")
                return
            if choice == "3":
                self._manage_players()
            elif choice == "4":
                self._set_board_style()
            elif choice == "5":
                self._clear_all_data()

    def _select_players(self):
        players = self.player_manager.list_players()
        if len(players) < 2:
            print("玩家数量不足两人，请先在'玩家管理'中创建玩家。")
            return None
        self._print_players(players)
        p1 = self._pick_player(players, "请选择玩家1(先手/黑)编号: ")
        others = [p for p in players if p.player_id != p1.player_id]
        self._print_players(others)
        p2 = self._pick_player(others, "请选择玩家2(后手/白)编号: ")
        return p1, p2

    @staticmethod
    def _print_players(players):
        for p in players:
            print(f"  [{p.player_id}] {p.name}")

    def _pick_player(self, players, prompt):
        valid_ids = [str(p.player_id) for p in players]
        choice = self._ask(prompt, valid_ids)
        return next(p for p in players if str(p.player_id) == choice)

    def _manage_players(self):
        while True:
            print("\n---------- 玩家管理 ----------")
            print("1. 查看玩家")
            print("2. 创建玩家")
            print("3. 删除玩家")
            print("0. 返回")
            choice = self._ask("请选择: ", ("0", "1", "2", "3"))
            if choice == "0":
                return
            if choice == "1":
                players = self.player_manager.list_players()
                if not players:
                    print("暂无玩家。")
                else:
                    self._print_players(players)
            elif choice == "2":
                name = input("请输入玩家名称(1-20个字符): ").strip()
                player = self.player_manager.create_player(name)
                if player:
                    print(f"玩家 {player.name} 创建成功，ID={player.player_id}。")
                else:
                    print("创建失败：名称为空、超过20个字符或已存在。")
            elif choice == "3":
                players = self.player_manager.list_players()
                if not players:
                    print("暂无玩家。")
                    continue
                self._print_players(players)
                pid = input("请输入要删除的玩家ID(回车取消): ").strip()
                if not pid:
                    continue
                if not pid.isdigit():
                    print("ID 格式错误。")
                    continue
                if self.player_manager.delete_player(int(pid)):
                    print("玩家及其相关对局记录已删除。")
                else:
                    print("未找到该玩家。")

    def _set_board_style(self):
        current = self.config_manager.get_board_style()
        print(f"当前显示样式: {STYLE_NAMES.get(current, current)}")
        print("1. 紧凑(compact)  2. 标准(standard)  3. 扩展(expanded)  0. 返回")
        choice = self._ask("请选择样式: ", ("0", "1", "2", "3"))
        if choice == "0":
            return
        style = BOARD_STYLES[int(choice) - 1]
        self.config_manager.set_board_style(style)
        self.config_manager.save()
        print(f"棋盘显示样式已切换为: {STYLE_NAMES[style]}")

    def _clear_all_data(self):
        print("警告：此操作将删除所有玩家、对局记录与配置，且不可恢复。")
        if self._ask("请输入 YES 确认清空，其他输入取消: ") != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config_manager.reset()
        print("系统数据已清空，恢复为默认状态。")

    # ------------------------------------------------------------------
    # 2.1: Continue battle
    # ------------------------------------------------------------------
    def _continue_battle(self):
        rows = self.db.get_ongoing_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        for i, r in enumerate(rows, 1):
            print(f"{i}. [{GAME_NAMES.get(r['game_type'], r['game_type'])}] "
                  f"对局#{r['id']}  {r['player1_name']} vs {r['player2_name']}  "
                  f"已走 {r['total_moves']} 手  开始于 {_fmt_time(r['start_time'])}")
        valid = [str(i) for i in range(0, len(rows) + 1)]
        choice = self._ask(f"请选择对局编号(1-{len(rows)}，0返回): ", valid)
        if choice == "0":
            return
        row = rows[int(choice) - 1]
        p1 = self.player_manager.get_player(row["player1_id"])
        p2 = self.player_manager.get_player(row["player2_id"])
        if p1 is None or p2 is None:
            print("玩家数据缺失，无法恢复该对局。")
            return
        game = self._build_game(row["game_type"], p1, p2)
        try:
            game.restore(row["id"], row["move_sequence"])
        except ValueError as exc:
            print(f"对局数据损坏，无法恢复: {exc}")
            return
        game.run()
        if game.suspended:
            print("对局已保存。")

    # ------------------------------------------------------------------
    # 2.5: History
    # ------------------------------------------------------------------
    def _view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        print(f"{'ID':>4}  {'类型':<8}{'玩家1':<12}{'玩家2':<12}{'开始时间':<20}"
              f"{'结束时间':<20}{'步数':>5}  {'胜者':<12}{'结果':<6}{'状态':<6}")
        for r in rows:
            result = RESULT_NAMES.get(r["result_type"], "-") if r["result_type"] else "-"
            print(f"{r['id']:>4}  {GAME_NAMES.get(r['game_type'], r['game_type']):<8}"
                  f"{r['player1_name']:<12}{r['player2_name']:<12}"
                  f"{_fmt_time(r['start_time']):<20}{_fmt_time(r['end_time']):<20}"
                  f"{r['total_moves']:>5}  {(r['winner_name'] or '-'):<12}"
                  f"{result:<6}{STATUS_NAMES.get(r['status'], r['status']):<6}")
        choice = input("输入对局ID查看详情(回车返回): ").strip()
        if not choice:
            return
        if not choice.isdigit():
            print("ID 格式错误。")
            return
        row = self.db.get_game(int(choice))
        if row is None:
            print("未找到该对局。")
            return
        print(f"对局#{row['id']} {GAME_NAMES.get(row['game_type'])} "
              f"{row['player1_name']} vs {row['player2_name']}")
        print(f"关键走法序列: {row['move_sequence'] or '(无)'}")
        print("操作日志:")
        for log in self.db.get_operation_logs(row["id"]):
            print(f"  {_fmt_time(log['timestamp'])}  {log['action']}  {log['detail']}")

    # ------------------------------------------------------------------
    # 2.6: Data analysis center
    # ------------------------------------------------------------------
    def _analysis_center(self):
        while True:
            print("\n---------- 数据分析中心 ----------")
            print("1. 七日活跃度排名")
            print("2. 胜率统计")
            print("3. 开局序列分析与热力图")
            print("4. 导出分析结果(CSV)")
            print("0. 返回主菜单")
            choice = self._ask("请选择: ", ("0", "1", "2", "3", "4"))
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                print(self.analytics.get_opening_report("gomoku", OPENING_LENGTH))
            elif choice == "4":
                self._export_results()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近七天内暂无对局记录。")
            return
        print("最近七天对局频率排名:")
        print(f"{'排名':>4}  {'玩家':<16}{'对局次数':>8}")
        for i, (name, count) in enumerate(ranking, 1):
            print(f"{i:>4}  {name:<16}{count:>8}")

    def _show_win_rates(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
            return
        self._print_players(players)
        pid = self._pick_player(players, "请选择玩家编号: ").player_id
        print("游戏类型: 1. 全部  2. 五子棋  3. 中国象棋")
        type_choice = self._ask("请选择: ", ("1", "2", "3"))
        game_type = {"1": None, "2": "gomoku", "3": "xiangqi"}[type_choice]
        wins, total = self.analytics.get_win_stats(pid, game_type)
        rate = self.analytics.get_win_rate(pid, game_type)
        print(f"总体胜率: {rate * 100:.1f}% （{wins}胜 / {total}场）")
        for period in ("week", "month"):
            data = self.analytics.get_win_rate_by_period(pid, period, game_type)
            label = "按周" if period == "week" else "按月"
            print(f"{label}胜率:")
            if not data:
                print("  暂无数据")
            for key, value in data.items():
                print(f"  {key}: {value * 100:.1f}%")
        print("按对手等级胜率:")
        for level, value in self.analytics.get_win_rate_by_opponent_level(pid, game_type).items():
            print(f"  {level}: {value * 100:.1f}%")

    def _export_results(self):
        print("导出内容: 1. 七日活跃度排名  2. 胜率统计  3. 开局高频序列")
        choice = self._ask("请选择: ", ("1", "2", "3"))
        default_dir = os.path.join(PROJECT_ROOT, "exports")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        default_path = os.path.join(default_dir, f"export_{choice}_{stamp}.csv")
        path = input(f"请输入导出路径(回车使用 {default_path}): ").strip() or default_path
        try:
            if choice == "1":
                count = self.analytics.export_activity_csv(path)
            elif choice == "2":
                count = self.analytics.export_win_rate_csv(path)
            else:
                count = self.analytics.export_opening_csv(path)
            print(f"导出成功，共 {count} 条记录: {path}")
        except OSError as exc:
            print(f"导出失败: {exc}")
