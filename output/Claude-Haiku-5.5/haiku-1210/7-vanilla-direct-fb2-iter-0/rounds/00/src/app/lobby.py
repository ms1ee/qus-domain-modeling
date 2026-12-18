"""Interactive command line lobby: main menu, battles, history, analysis and configuration."""

import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES
from utils.console import safe_input

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
REPORT_CHOICES = [
    ("activity", "7日活跃度排名"),
    ("win_rate", "玩家胜率统计"),
    ("openings", "高频走法序列"),
    ("heatmap", "开局热力图"),
]


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


class Lobby:
    """Main game lobby handling menu navigation and all system functions."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- main loop -----
    def run(self):
        self._report_unfinished()
        while True:
            self._print_main_menu()
            choice = safe_input("请输入功能编号: ")
            if choice is None:
                break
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
                break
            elif choice.lower() == "c":
                self.system_config()
            else:
                print("输入无效：请输入 1-5 之间的数字（输入 C 进入系统配置）。")
        print("感谢使用，再见！")

    def _print_main_menu(self):
        print("\n" + "=" * 44)
        print("        棋类对战与数据统计系统")
        print("=" * 44)
        print("  1. 开始新对局")
        print("  2. 继续对局")
        print("  3. 查看历史数据")
        print("  4. 数据分析中心")
        print("  5. 退出系统")
        print("  C. 系统配置（玩家管理/显示样式/清空数据）")
        print("-" * 44)

    def _report_unfinished(self):
        count = len(self.db.get_unfinished_games())
        if count:
            print(f"检测到 {count} 局未完成的对局（可在【2. 继续对局】中恢复）。")

    # ----- shared helpers -----
    def _ask_index(self, prompt, count):
        """Ask for a 1..count number. Returns None when cancelled (blank input or EOF)."""
        while True:
            text = safe_input(prompt)
            if text is None:
                return None
            text = text.strip()
            if text == "":
                return None
            if text.isdigit() and 1 <= int(text) <= count:
                return int(text)
            print(f"输入无效，请输入 1-{count} 之间的数字，直接回车取消。")

    def _select_player(self, exclude_id=None):
        while True:
            players = self.players.list_players()
            print("\n当前玩家列表：")
            if not players:
                print("  （暂无玩家，请输入 n 新建）")
            for p in players:
                print(f"  [{p.player_id}] {p.name}")
            text = safe_input("输入玩家ID选择，输入 n 新建玩家，回车取消: ")
            if text is None:
                return None
            text = text.strip()
            if text == "":
                return None
            if text.lower() == "n":
                name = safe_input("请输入新玩家名称(1-12个字符): ")
                if name is None:
                    return None
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、名称过长、名称重复或玩家数量已达上限(10人)。")
                    continue
                print(f"玩家 {player.name} 创建成功（ID={player.player_id}）。")
                return player
            if text.isdigit():
                player = self.players.get_player(int(text))
                if player is None:
                    print("未找到该玩家ID，请重新输入。")
                    continue
                if exclude_id is not None and player.player_id == exclude_id:
                    print("不能选择同一位玩家，请重新选择。")
                    continue
                return player
            print("输入无效，请输入玩家ID或 n。")

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _player_names(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    # ----- 1. new battle -----
    def start_new_battle(self):
        print("\n请选择对局类型：[1] 五子棋  [2] 中国象棋  （回车返回）")
        idx = self._ask_index("请输入编号: ", 2)
        if idx is None:
            return
        game_type = ("gomoku", "xiangqi")[idx - 1]
        if game_type == "gomoku":
            print("五子棋：第一位玩家执黑（●）先手，第二位玩家执白（○）。")
        else:
            print("中国象棋：第一位玩家执红方先手，第二位玩家执黑方。")
        player1 = self._select_player()
        if player1 is None:
            return
        player2 = self._select_player(exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.run()

    # ----- 2. continue battle -----
    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        names = self._player_names()
        print("\n未完成的对局：")
        for i, row in enumerate(rows, start=1):
            print(f"  {i}. [对局ID {row['game_id']}] {GAME_NAMES.get(row['game_type'], row['game_type'])} "
                  f"{names.get(row['player1_id'], '?')} vs {names.get(row['player2_id'], '?')} "
                  f"开始于 {_fmt_time(row['start_time'])} 已走 {row['total_moves']} 手")
        idx = self._ask_index("请选择要恢复的对局编号（回车取消）: ", len(rows))
        if idx is None:
            return
        row = rows[idx - 1]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家信息缺失，无法恢复。")
            return
        tokens = row["move_sequence"].split() if row["move_sequence"] else []
        game = self._create_game(row["game_type"], player1, player2)
        try:
            game.resume(row["game_id"], row["start_time"], tokens)
        except ValueError as exc:
            print(f"对局恢复失败: {exc}")
            return
        print(f"已恢复对局（已走 {game.total_moves} 手）。")
        game.run()

    # ----- 3. history -----
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print("\n" + "-" * 100)
        print(f"{'ID':>4} {'类型':<8} {'玩家1':<12} {'玩家2':<12} {'开始时间':<17} "
              f"{'结束时间':<17} {'步数':>4} {'胜者':<12} {'状态':<10}")
        print("-" * 100)
        for r in rows:
            winner = names.get(r["winner_id"], "-") if r["winner_id"] else "-"
            print(f"{r['game_id']:>4} {GAME_NAMES.get(r['game_type'], r['game_type']):<8} "
                  f"{names.get(r['player1_id'], '?'):<12} {names.get(r['player2_id'], '?'):<12} "
                  f"{_fmt_time(r['start_time']):<17} {_fmt_time(r['end_time']):<17} "
                  f"{r['total_moves']:>4} {winner:<12} "
                  f"{'已完成' if r['status'] == 'finished' else '未完成':<10}")
        print("-" * 100)
        text = safe_input("输入对局ID查看完整走法，回车返回: ")
        if text and text.strip().isdigit():
            row = self.db.get_game(int(text.strip()))
            if row is None:
                print("未找到该对局。")
            else:
                print(f"对局 {row['game_id']} 完整走法：")
                print(row["move_sequence"] or "（无走法记录）")

    # ----- 4. analysis center -----
    def analysis_center(self):
        while True:
            print("\n【数据分析中心】")
            print("  1. 近7日活跃度排名")
            print("  2. 胜率统计")
            print("  3. 开局热力图")
            print("  4. 高频走法序列挖掘")
            print("  5. 导出分析结果为CSV")
            print("  0. 返回主菜单")
            choice = safe_input("请输入功能编号: ")
            if choice is None:
                return
            choice = choice.strip()
            if choice in ("", "0"):
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._show_sequences()
            elif choice == "5":
                self._export_report()
            else:
                print("输入无效，请输入 0-5 之间的数字。")

    def _choose_game_type(self, allow_all):
        if allow_all:
            print("请选择对局类型：[1] 全部  [2] 五子棋  [3] 中国象棋")
            idx = self._ask_index("请输入编号(回车为全部): ", 3)
            if idx is None or idx == 1:
                return None
            return ("gomoku", "xiangqi")[idx - 2]
        print("请选择对局类型：[1] 五子棋  [2] 中国象棋")
        idx = self._ask_index("请输入编号(回车取消): ", 2)
        if idx is None:
            return "CANCEL"
        return ("gomoku", "xiangqi")[idx - 1]

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("暂无玩家数据。")
            return
        print("\n近7日对战频率排名（滑动窗口统计）：")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"  第{rank}名  {name:<12} {count} 场")

    def _show_win_rate(self):
        player = self._select_player()
        if player is None:
            return
        game_type = self._choose_game_type(allow_all=True)
        print("统计维度：[1] 总体  [2] 按周  [3] 按月  [4] 按对手水平")
        mode = self._ask_index("请输入编号(回车为总体): ", 4) or 1
        summary = self.analytics.get_win_rate_summary(player.player_id, game_type)
        label = GAME_NAMES.get(game_type, "全部类型")
        print(f"\n{player.name} 在 {label} 中：已完成 {summary['games']} 场，"
              f"胜 {summary['wins']} 场，胜率 {summary['win_rate'] * 100:.1f}%")
        if mode == 2 or mode == 3:
            period = "weekly" if mode == 2 else "monthly"
            result = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            print("按周统计" if mode == 2 else "按月统计")
            for key, data in result.items():
                print(f"  {key}: {data['games']} 场，胜 {data['wins']}，胜率 {data['win_rate'] * 100:.1f}%")
        elif mode == 4:
            result = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
            level_names = {"novice": "新手", "intermediate": "中级", "expert": "高手"}
            for level, data in result.items():
                print(f"  对手{level_names[level]}: {data['games']} 场，胜 {data['wins']}，"
                      f"胜率 {data['win_rate'] * 100:.1f}%")

    def _show_heatmap(self):
        game_type = self._choose_game_type(allow_all=False)
        if game_type == "CANCEL":
            return
        print(self.analytics.render_opening_heatmap(game_type, opening_moves=10))

    def _show_sequences(self):
        game_type = self._choose_game_type(allow_all=False)
        if game_type == "CANCEL":
            return
        patterns = self.analytics.get_frequent_move_sequences(game_type, opening_length=8,
                                                              min_support=2, max_length=3)
        if not patterns:
            print("暂无足够的数据挖掘高频走法（需至少2局已完成对局）。")
            return
        print("高频走法序列（前20条）：")
        for pattern, support in patterns[:20]:
            print(f"  {' -> '.join(pattern):<24} 出现于 {support} 局")

    def _export_report(self):
        print("请选择报告类型：")
        for i, (_, label) in enumerate(REPORT_CHOICES, start=1):
            print(f"  {i}. {label}")
        idx = self._ask_index("请输入编号(回车取消): ", len(REPORT_CHOICES))
        if idx is None:
            return
        report = REPORT_CHOICES[idx - 1][0]
        game_type = None
        if report in ("openings", "heatmap"):
            game_type = self._choose_game_type(allow_all=False)
            if game_type == "CANCEL":
                return
        default_path = os.path.join(self.config.data_dir, f"{report}_report.csv")
        path = safe_input(f"导出路径（回车默认 {default_path}）: ")
        if path is None:
            return
        path = path.strip() or default_path
        try:
            rows = self.analytics.export_csv(path, report=report, days=7, game_type=game_type)
        except (OSError, ValueError) as exc:
            print(f"导出失败: {exc}")
            return
        print(f"导出成功，共 {rows} 行数据，文件：{path}")

    # ----- 5. system configuration -----
    def system_config(self):
        while True:
            print("\n【系统配置】")
            print("  1. 玩家管理")
            print("  2. 棋盘显示样式（当前：{}）".format(
                STYLE_NAMES.get(self.config.get_board_style(), "标准")))
            print("  3. 清空所有数据")
            print("  0. 返回主菜单")
            choice = safe_input("请输入功能编号: ")
            if choice is None:
                return
            choice = choice.strip()
            if choice in ("", "0"):
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入无效，请输入 0-3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n玩家列表（最多10人）：")
            if not players:
                print("  （暂无玩家）")
            for p in players:
                print(f"  [{p.player_id}] {p.name}")
            text = safe_input("输入 a 新建玩家，d+ID 删除玩家（如 d2），回车返回: ")
            if text is None:
                return
            text = text.strip().lower()
            if text == "":
                return
            if text == "a":
                name = safe_input("请输入玩家名称: ")
                if name is None:
                    return
                player = self.players.create_player(name)
                print(f"创建成功（ID={player.player_id}）。" if player
                      else "创建失败：名称为空、名称过长、名称重复或玩家数量已达上限(10人)。")
            elif text.startswith("d") and text[1:].strip().isdigit():
                if self.players.delete_player(int(text[1:].strip())):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家ID。")
            else:
                print("输入无效。")

    def _switch_style(self):
        print("请选择棋盘显示样式：[1] 紧凑  [2] 标准  [3] 扩展")
        idx = self._ask_index("请输入编号(回车取消): ", len(BOARD_STYLES))
        if idx is None:
            return
        style = BOARD_STYLES[idx - 1]
        if self.config.set_board_style(style):
            print(f"棋盘显示样式已切换为：{STYLE_NAMES[style]}。")
        else:
            print("切换失败：不支持的样式。")

    def _clear_all_data(self):
        answer = safe_input("此操作将删除所有玩家、对局与分析数据并恢复默认设置，输入 YES 确认: ")
        if answer is None or answer.strip() != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
