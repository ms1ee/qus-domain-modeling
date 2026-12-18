"""Interactive command line application: main menu and sub-menus."""

import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
STATUS_LABELS = {"ongoing": "进行中", "finished": "已结束"}
STYLE_BY_CHOICE = {"1": "compact", "2": "standard", "3": "expanded"}


def fmt_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class GameApp:
    def __init__(self, db_path, config_path=None):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager(config_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------ main loop
    def run(self):
        print("欢迎使用棋类对战与数据统计系统")
        self._report_unfinished()
        try:
            while True:
                self._print_main_menu()
                choice = self._ask_choice("请选择功能: ", ["1", "2", "3", "4", "5", "0"])
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    break
                elif choice == "0":
                    self.system_settings()
        finally:
            self.shutdown()
        print("感谢使用，再见！")

    def shutdown(self):
        self.config.set_last_exit_time(time.time())
        self.config.save()
        self.db.close()

    def _print_main_menu(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("0. 系统配置（玩家管理 / 显示样式 / 清空数据）")

    def _report_unfinished(self):
        count = len(self.db.get_unfinished_games())
        if count:
            last = fmt_time(self.config.get_last_exit_time())
            print(f"检测到 {count} 场未完成的对局（上次退出时间: {last}），"
                  f"可通过「继续对局」恢复。")

    def _ask_choice(self, prompt, options):
        while True:
            value = input(prompt).strip()
            if value in options:
                return value
            print(f"输入无效，请输入可选编号: {' / '.join(options)}")

    def _ask_index(self, prompt, count):
        """Return 0-based index, or None when the user enters 'q'."""
        while True:
            value = input(prompt).strip().lower()
            if value == "q":
                return None
            if value.isdigit() and 1 <= int(value) <= count:
                return int(value) - 1
            print(f"输入无效，请输入 1-{count} 之间的编号，或输入 q 返回。")

    def _name_map(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    # ------------------------------------------------------------ players
    def _create_player(self):
        name = input("请输入玩家名称(最多12个字符): ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、过长或已存在。")
        else:
            print(f"玩家 {player.name} 创建成功（ID: {player.player_id}）。")
        return player

    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"\n{title}")
            if not players:
                print("  (暂无玩家)")
            for i, player in enumerate(players, 1):
                print(f"  {i}. {player.name} [{player.player_id}]")
            print("  n. 新建玩家    q. 返回")
            raw = input("请输入选择: ").strip().lower()
            if raw == "q":
                return None
            if raw == "n":
                created = self._create_player()
                if created is not None:
                    return created
                continue
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                selected = players[int(raw) - 1]
                if selected.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return selected
            print("输入无效，请输入列表中的编号、n 或 q。")

    # ------------------------------------------------------------ battles
    def _show_result(self, game):
        if game.finished:
            print("对局已结束。")
        elif game.suspended:
            print("对局已保存，可在「继续对局」中恢复。")

    def start_new_battle(self):
        print("\n选择对战类型: 1. 五子棋   2. 中国象棋   0. 返回")
        choice = self._ask_choice("请选择: ", ["0", "1", "2"])
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self._select_player("请选择玩家一（五子棋黑子 / 象棋红方先手）")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家二", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.run()
        self._show_result(game)

    def _recover_tokens(self, game_id, sequence):
        tokens = sequence.split() if sequence else []
        snapshot = self.db.get_latest_snapshot(game_id)
        if snapshot:
            snap_tokens = snapshot["board_state"].split() if snapshot["board_state"] else []
            if len(snap_tokens) > len(tokens):
                tokens = snap_tokens
        return tokens

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        names = self._name_map()
        print("\n未完成的对局:")
        for i, g in enumerate(unfinished, 1):
            print(f"  {i}. [{GAME_LABELS.get(g['game_type'], g['game_type'])}] "
                  f"{names.get(g['player1_id'], '未知')} vs {names.get(g['player2_id'], '未知')} "
                  f"| 开始: {fmt_time(g['start_time'])} | 已走 {g['total_moves']} 手")
        index = self._ask_index("请选择要继续的对局编号(q返回): ", len(unfinished))
        if index is None:
            return
        row = unfinished[index]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据缺失，无法恢复。")
            return
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        tokens = self._recover_tokens(row["game_id"], row["move_sequence"])
        try:
            game.load_moves(row["game_id"], row["start_time"], tokens)
        except ValueError as exc:
            print(f"对局恢复失败: {exc}")
            return
        print(f"已恢复对局，共 {len(tokens)} 手。")
        game.run()
        self._show_result(game)

    # ------------------------------------------------------------ history
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        print("\n编号 | 类型 | 玩家一 vs 玩家二 | 开始时间 | 结束时间 | 总步数 | 胜者 | 状态")
        for g in games:
            if g["winner_id"]:
                winner = names.get(g["winner_id"], "未知")
            else:
                winner = "平局" if g["status"] == "finished" else "-"
            print(f"{g['game_id']} | {GAME_LABELS.get(g['game_type'], g['game_type'])} | "
                  f"{names.get(g['player1_id'], '未知')} vs {names.get(g['player2_id'], '未知')} | "
                  f"{fmt_time(g['start_time'])} | {fmt_time(g['end_time'])} | "
                  f"{g['total_moves']} | {winner} | {STATUS_LABELS.get(g['status'], g['status'])}")
        raw = input("输入对局编号查看详情（回车返回）: ").strip()
        if not raw.isdigit():
            return
        game = self.db.get_game(int(raw))
        if game is None:
            print("未找到该对局。")
            return
        print(f"对局 {game['game_id']} 走法: {game['move_sequence'] or '(无)'}")
        print("操作日志:")
        for log in self.db.get_operation_logs(game["game_id"]):
            print(f"  [{fmt_time(log['timestamp'])}] {log['operation_type']}: {log['description']}")

    # ------------------------------------------------------------ analysis
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 7日对战频次排行")
            print("2. 胜率统计（类型 / 周期 / 对手等级）")
            print("3. 开局分析（序列模式挖掘 + 开局热力图）")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = self._ask_choice("请选择: ", ["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_opening_analysis()
            elif choice == "4":
                self._export_reports()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("暂无玩家数据。")
            return
        print("\n排名 | 玩家 | 7日对战场次")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:>4} | {name} | {count}")

    def _show_win_rates(self):
        print("游戏类型: 0. 全部  1. 五子棋  2. 中国象棋")
        gt_choice = self._ask_choice("请选择: ", ["0", "1", "2"])
        game_type = {"0": None, "1": "gomoku", "2": "xiangqi"}[gt_choice]
        print("统计周期: 1. 周  2. 月")
        period = "weekly" if self._ask_choice("请选择: ", ["1", "2"]) == "1" else "monthly"
        print("对手等级: 0. 全部  1. 强(strong)  2. 中(medium)  3. 弱(weak)  4. 未评级(unrated)")
        level_choice = self._ask_choice("请选择: ", ["0", "1", "2", "3", "4"])
        level = {"0": None, "1": "strong", "2": "medium", "3": "weak", "4": "unrated"}[level_choice]
        stats = self.analytics.get_win_rate_statistics(game_type, period, level)
        if not stats:
            print("暂无符合条件的胜率数据。")
            return
        print("\n类型 | 周期 | 对手等级 | 对局数 | 胜率")
        for s in stats:
            print(f"{GAME_LABELS.get(s.game_type, s.game_type)} | {s.period} | "
                  f"{s.opponent_level} | {s.battles} | {s.win_rate * 100:.1f}%")

    def _show_opening_analysis(self):
        print("游戏类型: 1. 五子棋  2. 中国象棋")
        game_type = "gomoku" if self._ask_choice("请选择: ", ["1", "2"]) == "1" else "xiangqi"
        min_support = 2
        raw = input("最小支持度(默认2): ").strip()
        if raw:
            while not (raw.isdigit() and int(raw) >= 1):
                raw = input("请输入不小于1的整数: ").strip()
            min_support = int(raw)
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print(f"\n===== {GAME_LABELS[game_type]} 开局热力图（前10手） =====")
        print(heatmap.ascii_matrix)
        patterns = self.analytics.mine_frequent_sequences(game_type, min_support=min_support)
        print("\n高频开局走法序列（Top 15）:")
        if not patterns:
            print("  暂无满足支持度的序列。")
        for pattern in patterns[:15]:
            print(f"  {pattern.sequence}  (支持度: {pattern.support})")

    def _export_reports(self):
        raw = input("导出目录(默认 exports): ").strip() or "exports"
        os.makedirs(raw, exist_ok=True)
        paths = [
            self.analytics.export_activity_csv(os.path.join(raw, "activity_ranking.csv"), 7),
            self.analytics.export_win_rate_csv(os.path.join(raw, "win_rate.csv")),
            self.analytics.export_pattern_csv(os.path.join(raw, "opening_patterns_gomoku.csv"),
                                              "gomoku"),
            self.analytics.export_pattern_csv(os.path.join(raw, "opening_patterns_xiangqi.csv"),
                                              "xiangqi"),
        ]
        print("导出完成：")
        for path in paths:
            print(f"  {path}")

    # ------------------------------------------------------------ settings
    def system_settings(self):
        while True:
            print("\n========== 系统配置 ==========")
            print("1. 玩家管理（创建 / 删除）")
            print(f"2. 棋盘显示样式（当前: {STYLE_LABELS.get(self.config.get_display_style())}）")
            print("3. 清空所有数据（恢复默认状态）")
            print("0. 返回主菜单")
            choice = self._ask_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._change_style()
            elif choice == "3":
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n玩家列表:")
            if not players:
                print("  (暂无玩家)")
            for i, player in enumerate(players, 1):
                print(f"  {i}. {player.name} [{player.player_id}]")
            print("1. 新建玩家   2. 删除玩家   0. 返回")
            choice = self._ask_choice("请选择: ", ["0", "1", "2"])
            if choice == "0":
                return
            if choice == "1":
                self._create_player()
            elif choice == "2":
                if not players:
                    print("暂无可删除的玩家。")
                    continue
                index = self._ask_index("请输入要删除的玩家编号(q取消): ", len(players))
                if index is None:
                    continue
                target = players[index]
                if input(f"确认删除玩家 {target.name}？(y/n): ").strip().lower() == "y":
                    self.players.delete_player(target.player_id)
                    print("玩家已删除（历史对局保留）。")

    def _change_style(self):
        print("显示样式: 1. 紧凑(compact)  2. 标准(standard)  3. 扩展(expanded)")
        choice = self._ask_choice("请选择: ", ["1", "2", "3"])
        self.config.set_display_style(STYLE_BY_CHOICE[choice])
        print(f"已切换为 {STYLE_LABELS[STYLE_BY_CHOICE[choice]]} 模式。")

    def _clear_all_data(self):
        confirm = input("此操作将删除全部对局与玩家数据并恢复默认设置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
