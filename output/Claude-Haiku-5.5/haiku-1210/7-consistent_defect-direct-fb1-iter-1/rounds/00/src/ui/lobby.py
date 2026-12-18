"""Command-line lobby: main menu, player selection, history, analysis and system settings."""

import time

from data.analytics import GRID_SHAPES, AnalyticsCenter, render_heatmap
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DEFAULT_DATA_DIR

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
_GAME_CHOICE_BACK = object()


def format_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class Lobby:
    """Main game lobby. All user interaction goes through the injected input/output callables."""

    def __init__(self, db_manager, config_manager, input_func=None, output_func=None):
        self.db = db_manager
        self.config = config_manager
        self._input = input_func or input
        self._output = output_func or print
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    def _say(self, message=""):
        self._output(message)

    def _ask(self, prompt=""):
        return self._input(prompt)

    def _player_names(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    # ----- main loop -----

    def run(self):
        try:
            self._say("=" * 52)
            self._say("        棋类对战与数据统计系统 (Board Game Battle System)")
            self._say("=" * 52)
            self._check_recovery()
            while True:
                self._show_main_menu()
                choice = self._ask("请输入功能编号: ").strip()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    self._say("感谢使用，再见！")
                    return
                elif choice.lower() == "c":
                    self.system_settings()
                else:
                    self._say("输入错误：请输入 1-5 之间的数字（输入 c 进入系统设置）。")
        except (EOFError, KeyboardInterrupt):
            self._say("\n检测到输入中断，系统已安全退出。")

    def _show_main_menu(self):
        self._say("\n========== 主菜单 ==========")
        self._say("  1. 开始新对局 (Start New Battle)")
        self._say("  2. 继续对局 (Continue Battle)")
        self._say("  3. 查看历史数据 (View Historical Data)")
        self._say("  4. 数据分析中心 (Data Analysis Center)")
        self._say("  5. 退出系统 (Exit System)")
        self._say("  c. 系统设置（玩家管理 / 棋盘样式 / 清空数据）")

    def _check_recovery(self):
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            self._say(f"检测到 {len(unfinished)} 场未完成的对局，已保存至上次退出时的进度，"
                      "可在【继续对局】中恢复。")

    # ----- new battle -----

    def start_new_battle(self):
        self._say("\n请选择对局类型：")
        self._say("  1. 五子棋 (15x15)")
        self._say("  2. 中国象棋 (9x10)")
        self._say("  0. 返回")
        choice = self._ask("请输入: ").strip()
        if choice == "0":
            return
        game_type = {"1": "gomoku", "2": "xiangqi"}.get(choice)
        if game_type is None:
            self._say("输入错误：请输入 0-2 之间的数字。")
            return
        player1 = self._select_player("选择玩家一（五子棋执黑 / 象棋执红）")
        if player1 is None:
            return
        player2 = self._select_player("选择玩家二", exclude=player1)
        if player2 is None:
            return
        game_class = GAME_CLASSES[game_type]
        game = game_class(player1, player2, self.db, self.config, self._input, self._output)
        self._play(game)

    def _select_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            self._say(f"\n{title}：")
            if not players:
                self._say("  (暂无玩家档案)")
            for index, player in enumerate(players, start=1):
                self._say(f"  {index}. {player.name}")
            self._say("  n. 新建玩家    0. 返回")
            choice = self._ask("请输入: ").strip().lower()
            if choice == "0":
                return None
            if choice == "n":
                name = self._ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self._say("创建失败：名称不能为空、不能超过20个字符，且不能与已有玩家重复。")
                    continue
                self._say(f"已创建玩家：{player.name}")
                return player
            if choice.isdigit() and 1 <= int(choice) <= len(players):
                chosen = players[int(choice) - 1]
                if exclude is not None and chosen.player_id == exclude.player_id:
                    self._say("玩家二不能与玩家一相同，请重新选择。")
                    continue
                return chosen
            self._say("输入错误，请重新选择。")

    def _play(self, game):
        result = game.run()
        if result == "suspended":
            self._say("对局已保存，可通过【继续对局】恢复。")
        elif game.winner is not None:
            self._say(f"对局结束，胜者：{game.winner.name}")
        else:
            self._say("对局结束，平局。")

    # ----- continue battle -----

    def continue_battle(self):
        records = self.db.list_unfinished_games()
        if not records:
            self._say("当前没有未完成的对局。")
            return
        names = self._player_names()
        self._say("\n未完成的对局：")
        for rec in records:
            p1 = names.get(rec["player1_id"], "已删除玩家")
            p2 = names.get(rec["player2_id"], "已删除玩家")
            self._say(f"  ID {rec['game_id']} | {GAME_NAMES.get(rec['game_type'], rec['game_type'])} | "
                      f"{p1} vs {p2} | 开始 {format_time(rec['start_time'])} | 已走 {rec['total_moves']} 步")
        choice = self._ask("请输入要继续的对局ID（0 返回）: ").strip()
        if choice in ("", "0"):
            return
        record = next((r for r in records if str(r["game_id"]) == choice), None)
        if record is None:
            self._say("未找到该未完成的对局。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            self._say("对局玩家档案已被删除，无法恢复该对局。")
            return
        game = GAME_CLASSES[record["game_type"]](
            player1, player2, self.db, self.config, self._input, self._output
        )
        tokens = record["move_sequence"].split()
        try:
            game.restore_record(record["game_id"], record["start_time"], tokens)
        except ValueError as exc:
            self._say(f"存档数据损坏，无法恢复：{exc}")
            return
        self._say(f"已恢复至最近一次缓存的进度（{len(game.move_tokens)} 步）。")
        self._play(game)

    # ----- history -----

    def view_history(self):
        games = self.db.list_games()
        if not games:
            self._say("暂无对局记录。")
            return
        names = self._player_names()
        self._say(f"\n{'ID':>4} {'类型':<8} {'玩家一':<10} {'玩家二':<10} {'开始时间':<20} "
                  f"{'步数':>4} {'胜者':<10} 状态")
        for g in games:
            p1 = names.get(g["player1_id"], "已删除")
            p2 = names.get(g["player2_id"], "已删除")
            if g["status"] == "finished":
                winner = names.get(g["winner_id"], "已删除") if g["winner_id"] else "平局"
                status = "已结束"
            else:
                winner = "-"
                status = "进行中"
            self._say(f"{g['game_id']:>4} {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                      f"{p1:<10} {p2:<10} {format_time(g['start_time']):<20} "
                      f"{g['total_moves']:>4} {winner:<10} {status}")
        choice = self._ask("\n输入对局ID查看完整走法（回车返回）: ").strip()
        if not choice:
            return
        record = next((g for g in games if str(g["game_id"]) == choice), None)
        if record is None:
            self._say("未找到该对局。")
            return
        tokens = record["move_sequence"].split()
        self._say(f"对局 {record['game_id']} 完整走法（共 {len(tokens)} 步）：")
        for index in range(0, len(tokens), 10):
            chunk = tokens[index:index + 10]
            self._say("  " + "  ".join(f"{index + i + 1}.{t}" for i, t in enumerate(chunk)))

    # ----- analysis -----

    def analysis_center(self):
        while True:
            self._say("\n========== 数据分析中心 ==========")
            self._say("  1. 近7日对局频次排行（滑动窗口）")
            self._say("  2. 胜率统计（类型 / 周期 / 对手等级）")
            self._say("  3. 开局热力图与高频走法序列")
            self._say("  4. 导出分析结果为 CSV")
            self._say("  0. 返回")
            choice = self._ask("请输入: ").strip()
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export_csv()
            elif choice == "0":
                return
            else:
                self._say("输入错误，请重新选择。")

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        self._say("\n近7日对局频次排行：")
        if not ranking:
            self._say("  暂无玩家数据。")
            return
        for rank, (name, count) in enumerate(ranking, start=1):
            self._say(f"  第{rank}名  {name}: {count} 场")

    def _choose_game_type(self):
        self._say("  1. 全部  2. 五子棋  3. 中国象棋  0. 返回")
        choice = self._ask("请选择对局类型: ").strip()
        mapping = {"1": None, "2": "gomoku", "3": "xiangqi"}
        if choice == "0":
            return _GAME_CHOICE_BACK
        if choice not in mapping:
            self._say("输入错误，已取消。")
            return _GAME_CHOICE_BACK
        return mapping[choice]

    def _show_win_rate(self):
        players = self.players.list_players()
        if not players:
            self._say("暂无玩家档案。")
            return
        self._say("\n请选择玩家：")
        for index, player in enumerate(players, start=1):
            self._say(f"  {index}. {player.name}")
        self._say("  0. 返回")
        choice = self._ask("请输入: ").strip()
        if not (choice.isdigit() and 1 <= int(choice) <= len(players)):
            return
        player = players[int(choice) - 1]
        game_type = self._choose_game_type()
        if game_type is _GAME_CHOICE_BACK:
            return
        overall = self.analytics.get_win_rate(player.player_id, game_type)
        self._say(f"{player.name} 总胜率: {overall:.2%}")
        self._say("按周期统计: 1. 周  2. 月  0. 跳过")
        period_choice = self._ask("请输入: ").strip()
        period = {"1": "week", "2": "month"}.get(period_choice)
        if period:
            rates = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            if not rates:
                self._say("  暂无已结束的对局数据。")
            for key, rate in rates.items():
                self._say(f"  {key}: {rate:.2%}")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        self._say("按对手等级统计:")
        if not levels:
            self._say("  暂无已结束的对局数据。")
        for level, rate in levels.items():
            self._say(f"  等级 {level}: {rate:.2%}")

    def _show_heatmap(self):
        self._say("\n请选择对局类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._ask("请输入: ").strip()
        game_type = {"1": "gomoku", "2": "xiangqi"}.get(choice)
        if game_type is None:
            return
        grid = self.analytics.get_opening_heatmap(game_type)
        self._say(render_heatmap(grid, game_type))
        patterns = self.analytics.get_frequent_move_sequences(game_type, min_support=2, max_len=3)
        self._say("\n高频走法序列 (PrefixSpan, 支持度>=2):")
        if not patterns:
            self._say("  暂无足够的数据。")
        for pattern, support in patterns[:15]:
            self._say(f"  {' -> '.join(pattern)}  (支持度 {support})")

    def _export_csv(self):
        default_path = f"{DEFAULT_DATA_DIR}/analysis_report.csv"
        path = self._ask(f"导出文件路径（回车使用默认路径 {default_path}）: ").strip()
        path = path or default_path
        try:
            saved = self.analytics.export_report_csv(path)
        except OSError as exc:
            self._say(f"导出失败：{exc}")
            return
        self._say(f"分析结果已导出至：{saved}")

    # ----- system settings -----

    def system_settings(self):
        while True:
            self._say("\n========== 系统设置 ==========")
            self._say("  1. 管理玩家档案")
            self._say(f"  2. 切换棋盘样式（当前: {STYLE_NAMES.get(self.config.board_style, self.config.board_style)}）")
            self._say("  3. 清空所有数据（恢复默认状态）")
            self._say("  0. 返回")
            choice = self._ask("请输入: ").strip()
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all_data()
            elif choice == "0":
                return
            else:
                self._say("输入错误，请重新选择。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            self._say("\n玩家档案：")
            if not players:
                self._say("  (暂无玩家)")
            for player in players:
                self._say(f"  [{player.player_id}] {player.name}")
            self._say("  1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._ask("请输入: ").strip()
            if choice == "0":
                return
            if choice == "1":
                name = self._ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self._say("创建失败：名称不能为空、不能超过20个字符，且不能与已有玩家重复。")
                else:
                    self._say(f"已创建玩家：{player.name}（ID {player.player_id}）")
            elif choice == "2":
                target = self._ask("请输入要删除的玩家ID: ").strip()
                if target.isdigit() and self.players.delete_player(int(target)):
                    self._say("玩家已删除（历史对局记录保留）。")
                else:
                    self._say("未找到该玩家ID。")
            else:
                self._say("输入错误，请重新选择。")

    def _switch_style(self):
        self._say("\n棋盘样式：")
        for index, style in enumerate(BOARD_STYLES, start=1):
            self._say(f"  {index}. {STYLE_NAMES[style]} ({style})")
        self._say("  0. 返回")
        choice = self._ask("请输入: ").strip()
        if choice == "0":
            return
        if choice.isdigit() and 1 <= int(choice) <= len(BOARD_STYLES):
            style = BOARD_STYLES[int(choice) - 1]
            self.config.set_board_style(style)
            self._say(f"棋盘样式已切换为：{STYLE_NAMES[style]}")
        else:
            self._say("输入错误，未修改。")

    def _clear_all_data(self):
        confirm = self._ask("警告：将删除所有玩家与对局数据并恢复默认设置。输入 YES 确认: ").strip()
        if confirm != "YES":
            self._say("已取消清空操作。")
            return
        self.db.delete_all_data()
        self.config.reset_to_defaults()
        self._say("所有数据已清空，系统已恢复默认状态。")
