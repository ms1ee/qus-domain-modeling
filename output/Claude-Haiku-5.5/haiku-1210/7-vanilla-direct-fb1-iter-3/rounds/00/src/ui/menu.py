"""Game lobby, system configuration, history and analysis menus."""

import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
LEVEL_LABELS = {
    "beginner": "新手(<5局)",
    "intermediate": "中级(5-19局)",
    "advanced": "高手(>=20局)",
}


def _fmt_time(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


class LobbyMenu:
    def __init__(self, db_manager, config_manager, config_path, export_path):
        self.db = db_manager
        self.config = config_manager
        self.config_path = config_path
        self.export_path = export_path
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ---------------- common helpers ----------------
    @staticmethod
    def _ask_index(prompt, count, allow_back=True):
        """Ask for a 1-based choice and return a 0-based index, or None for back."""
        while True:
            raw = input(prompt).strip()
            if allow_back and raw == "0":
                return None
            if raw.isdigit() and 1 <= int(raw) <= count:
                return int(raw) - 1
            hint = "，输入 0 返回" if allow_back else ""
            print(f"输入错误：请输入 1 到 {count} 之间的数字{hint}。")

    def _get_player(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, f"玩家#{player_id}")

    def _player_names(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    def _name_of(self, player_id):
        return self._player_names().get(player_id, f"玩家#{player_id}")

    def _show_players(self, players):
        for idx, p in enumerate(players, 1):
            print(f"  {idx}. {p.name}")

    # ---------------- main loop ----------------
    def run(self):
        self._report_unfinished()
        while True:
            self._print_main_menu()
            choice = input("请输入选项编号: ").strip().lower()
            if choice == "c":
                self._system_config()
            elif choice == "1":
                self._start_new_battle()
            elif choice == "2":
                self._continue_battle()
            elif choice == "3":
                self._view_history()
            elif choice == "4":
                self._analysis_center()
            elif choice == "5":
                print("系统已退出。未完成的对局已自动保存，可在下次启动时继续。")
                return
            else:
                print("输入错误：请输入 1-5 之间的数字选项（系统配置请输入 c）。")

    def _print_main_menu(self):
        print("\n===== 棋类对战与数据统计系统 =====")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("（输入 c 进入系统配置）")

    def _report_unfinished(self):
        count = len(self.db.get_unfinished_games())
        if count:
            print(f"检测到 {count} 局未完成的对局，可通过“继续对局”恢复。")

    # ---------------- battles ----------------
    def _start_new_battle(self):
        print("\n请选择对局类型:\n1. 五子棋\n2. 中国象棋\n0. 返回")
        idx = self._ask_index("请输入选项编号: ", 2)
        if idx is None:
            return
        players = self.players.list_players()
        if len(players) < 2:
            print("玩家数量不足两人，请先进入系统配置创建玩家。")
            return
        print("\n玩家列表:")
        self._show_players(players)
        i1 = self._ask_index("选择玩家1(五子棋黑方 / 象棋红方)编号: ", len(players))
        if i1 is None:
            return
        while True:
            i2 = self._ask_index("选择玩家2(五子棋白方 / 象棋黑方)编号: ", len(players))
            if i2 is None:
                return
            if i2 != i1:
                break
            print("两名玩家不能相同，请重新选择。")
        if idx == 0:
            game = GomokuGame(players[i1], players[i2], self.db, self.config)
        else:
            game = XiangqiGame(players[i1], players[i2], self.db, self.config)
        result = game.run()
        self._print_result(result)

    def _continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        print("\n未完成对局:")
        for idx, row in enumerate(unfinished, 1):
            print(
                f"{idx}. [ID {row['game_id']}] {GAME_TYPE_NAMES.get(row['game_type'], row['game_type'])} "
                f"{self._name_of(row['player1_id'])} vs {self._name_of(row['player2_id'])}  "
                f"已走 {row['total_moves']} 步  开始于 {_fmt_time(row['start_time'])}"
            )
        idx = self._ask_index("请选择要继续的对局编号: ", len(unfinished))
        if idx is None:
            return
        game = self._restore_game(unfinished[idx])
        if game is None:
            print("对局数据恢复失败，无法继续该对局。")
            return
        print("对局已恢复。")
        result = game.run()
        self._print_result(result)

    def _restore_game(self, row):
        p1 = self._get_player(row["player1_id"])
        p2 = self._get_player(row["player2_id"])
        cls = GomokuGame if row["game_type"] == "gomoku" else XiangqiGame
        game = cls(p1, p2, self.db, self.config)
        game.game_id = row["game_id"]
        game.start_time = row["start_time"]
        if not game.restore_moves(self.db.get_moves(row["game_id"])):
            return None
        return game

    @staticmethod
    def _print_result(result):
        if result == "suspended":
            print("对局已暂停并保存。")
        else:
            print("对局结束，结果已记录。")

    # ---------------- history ----------------
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n历史对局列表（最近 50 局）:")
        print(f"{'ID':>4}  {'类型':<8} {'玩家1 vs 玩家2':<28} {'开始时间':<17} {'步数':>4}  结果")
        for row in games[:50]:
            print(self._history_line(row))
        raw = input("输入对局ID查看详情(回车返回): ").strip()
        if not raw.isdigit():
            return
        row = self.db.get_game(int(raw))
        if row is None:
            print("未找到该对局。")
            return
        self._show_game_detail(row)

    def _history_line(self, row):
        result = self._result_text(row)
        versus = f"{self._name_of(row['player1_id'])} vs {self._name_of(row['player2_id'])}"
        return (f"{row['game_id']:>4}  {GAME_TYPE_NAMES.get(row['game_type'], row['game_type']):<8} "
                f"{versus:<28} {_fmt_time(row['start_time']):<17} {row['total_moves']:>4}  {result}")

    def _result_text(self, row):
        if row["status"] != "finished":
            return "未完成"
        if row["winner_id"] is None:
            return "平局"
        return f"胜者: {self._name_of(row['winner_id'])}"

    def _show_game_detail(self, row):
        print(f"\n对局 ID: {row['game_id']}")
        print(f"类型: {GAME_TYPE_NAMES.get(row['game_type'], row['game_type'])}")
        print(f"玩家1: {self._name_of(row['player1_id'])}  玩家2: {self._name_of(row['player2_id'])}")
        print(f"开始: {_fmt_time(row['start_time'])}  结束: {_fmt_time(row['end_time'])}")
        print(f"总步数: {row['total_moves']}  结果: {self._result_text(row)}  状态: {row['status']}")
        moves = self.db.get_moves(row["game_id"])
        print("关键走法序列:")
        for i in range(0, len(moves), 10):
            chunk = moves[i:i + 10]
            print(f"  {i + 1:>3}: " + " ".join(chunk))
        logs = self.db.get_logs(row["game_id"])
        if logs:
            print("操作日志:")
            for log in logs[-20:]:
                print(f"  {_fmt_time(log['created_at'])} {log['action']} {log['detail'] or ''}")

    # ---------------- analysis center ----------------
    def _analysis_center(self):
        while True:
            print("\n===== 数据分析中心 =====")
            print("1. 七日对战频次排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果(CSV)")
            print("0. 返回主菜单")
            choice = input("请输入选项编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export_csv()
            else:
                print("输入错误：请输入菜单中的数字选项。")

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n七日对战频次排行（滑动窗口）:")
        if not ranking:
            print("暂无玩家数据。")
            return
        for idx, (name, count) in enumerate(ranking, 1):
            print(f"{idx:>3}. {name:<16} {count} 局")

    def _show_win_rate(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家数据。")
            return
        self._show_players(players)
        idx = self._ask_index("选择玩家编号: ", len(players))
        if idx is None:
            return
        pid = players[idx].player_id
        print(f"\n玩家 {players[idx].name} 的胜率统计:")
        print(f"  总体胜率: {self.analytics.get_win_rate(pid):.2%}")
        for gt, rate in self.analytics.get_win_rate_by_game_type(pid).items():
            print(f"  {GAME_TYPE_NAMES[gt]}胜率: {rate:.2%}")
        weekly = self.analytics.get_win_rate_by_period(pid, "week")
        for key, rate in weekly.items():
            print(f"  周胜率 {key}: {rate:.2%}")
        monthly = self.analytics.get_win_rate_by_period(pid, "month")
        for key, rate in monthly.items():
            print(f"  月胜率 {key}: {rate:.2%}")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(pid).items():
            print(f"  对手等级 {LEVEL_LABELS.get(level, level)} 胜率: {rate:.2%}")

    def _show_heatmap(self):
        counts = self.analytics.get_opening_heatmap("gomoku", 10)
        print()
        print(self.analytics.render_heatmap(counts))
        patterns = self.analytics.mine_frequent_openings("gomoku", 10, min_support=2, max_length=3)
        patterns = [p for p in patterns if len(p[0]) >= 2][:10]
        print("\n高频开局走法序列（PrefixSpan 挖掘，前10手）:")
        if not patterns:
            print("  暂无满足支持度的序列。")
        for pattern, support in patterns:
            print(f"  {' -> '.join(pattern):<24} 支持度 {support}")

    def _export_csv(self):
        raw = input(f"导出路径(回车默认 {self.export_path}): ").strip()
        path = raw or self.export_path
        try:
            self.analytics.export_csv(path)
            print(f"分析结果已导出至: {os.path.abspath(path)}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ---------------- system configuration ----------------
    def _system_config(self):
        while True:
            print("\n===== 系统配置 =====")
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 查看玩家列表")
            print("4. 切换棋盘显示模式")
            print("5. 清空所有系统数据")
            print("0. 返回主菜单")
            choice = input("请输入选项编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._create_player()
            elif choice == "2":
                self._delete_player()
            elif choice == "3":
                self._list_players()
            elif choice == "4":
                self._switch_style()
            elif choice == "5":
                self._clear_all_data()
            else:
                print("输入错误：请输入菜单中的数字选项。")

    def _create_player(self):
        name = input("请输入玩家名称(1-20个字符): ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空或重复、长度超过20，或玩家数量已达上限(10人)。")
        else:
            print(f"玩家“{player.name}”创建成功（ID {player.player_id}）。")

    def _delete_player(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家可删除。")
            return
        self._show_players(players)
        idx = self._ask_index("选择要删除的玩家编号: ", len(players))
        if idx is None:
            return
        if self.players.delete_player(players[idx].player_id):
            print(f"玩家“{players[idx].name}”已删除。")
        else:
            print("删除失败。")

    def _list_players(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        print("玩家列表:")
        self._show_players(players)

    def _switch_style(self):
        styles = list(self.config.DISPLAY_STYLES)
        print(f"当前显示模式: {STYLE_NAMES.get(self.config.get_display_style())}")
        for idx, style in enumerate(styles, 1):
            print(f"{idx}. {STYLE_NAMES[style]}")
        idx = self._ask_index("选择显示模式编号: ", len(styles))
        if idx is None:
            return
        self.config.set_display_style(styles[idx])
        self.config.save(self.config_path)
        print(f"显示模式已切换为: {STYLE_NAMES[styles[idx]]}")

    def _clear_all_data(self):
        confirm = input("该操作将清空所有对局、玩家和配置数据，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        self.config.save(self.config_path)
        print("所有系统数据已清空，已恢复默认状态。")
