"""Command line application: main menu, battle flow, history, analysis and settings."""

import time

from data.analytics import AnalyticsCenter, GAME_TYPE_LABELS
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, ConfigManager

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


class BoardGameApp:
    """Top-level interactive application."""

    def __init__(self, data_dir=None, db_path=None, input_func=input, output_func=print):
        self.config = ConfigManager(data_dir)
        self.db = DatabaseManager(db_path or self.config.db_path)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self._input = input_func
        self._output = output_func
        self.active_game = None

    # ----- basic I/O -----
    def say(self, text=""):
        self._output(text)

    def ask(self, prompt):
        return self._input(prompt).strip()

    def _ask_choice(self, prompt, valid):
        while True:
            text = self.ask(prompt).lower()
            if text in valid:
                return text
            self.say("输入无效，请输入菜单中给出的编号。")

    def _ask_int(self, prompt, allow_blank=False):
        while True:
            text = self.ask(prompt)
            if allow_blank and text == "":
                return None
            if text.isdigit():
                return int(text)
            self.say("输入无效，请输入数字编号。")

    # ----- lifecycle -----
    def run(self):
        self.say("=== 棋类对战与数据统计系统 ===")
        self._check_recovery()
        try:
            while True:
                self._print_main_menu()
                choice = self._ask_choice("请选择功能编号: ", ["1", "2", "3", "4", "5", "c"])
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    self.say("感谢使用，再见！")
                    break
                elif choice == "c":
                    self.system_config()
        except EOFError:
            self.say("\n检测到输入结束，系统退出。")
        finally:
            self.shutdown()

    def shutdown(self):
        if self.active_game is not None and not self.active_game.finished:
            self.active_game.suspend()
        self.active_game = None
        if self.db is not None:
            self.db.close()
            self.db = None

    def _print_main_menu(self):
        self.say("")
        self.say("========== 主菜单 ==========")
        self.say("  1. 开始新对局")
        self.say("  2. 继续对局")
        self.say("  3. 查看历史数据")
        self.say("  4. 数据分析中心")
        self.say("  5. 退出系统")
        self.say("  (输入 c 进入系统配置)")

    def _check_recovery(self):
        info = self.config.get_unfinished()
        if info is None:
            return
        game_id, game_type = info
        record = self.db.get_game(game_id)
        if record is None or record["status"] != "unfinished":
            self.config.clear_unfinished()
            return
        label = GAME_TYPE_LABELS.get(game_type, game_type)
        self.say(f"检测到上次未完成的{label}对局（编号 {game_id}），可选择『继续对局』进行恢复。")

    # ----- players -----
    def _create_player_interactive(self):
        name = self.ask("请输入新玩家名称（1-20 字符，不可重复）: ")
        player = self.player_manager.create_player(name)
        if player is None:
            self.say("创建失败：名称为空、过长或已存在。")
            return None
        self.say(f"已创建玩家 {player.name}（编号 {player.player_id}）。")
        return player

    def _select_player(self, label, exclude=None):
        while True:
            players = self.player_manager.list_players()
            self.say(f"--- 选择{label} ---")
            if not players:
                self.say("  (暂无玩家，请先创建)")
            for p in players:
                self.say(f"  {p.player_id}. {p.name}")
            self.say("  n. 新建玩家    0. 取消")
            text = self.ask("请输入玩家编号: ").lower()
            if text == "0":
                return None
            if text == "n":
                created = self._create_player_interactive()
                if created is None:
                    continue
                text = str(created.player_id)
            if text.isdigit():
                player = self.player_manager.get_player(int(text))
                if player is None:
                    self.say("未找到该玩家编号。")
                    continue
                if exclude is not None and player.player_id == exclude:
                    self.say("两名玩家不能相同。")
                    continue
                return player
            self.say("输入无效，请输入玩家编号。")

    # ----- battles -----
    def _run_game(self, game):
        self.active_game = game
        try:
            outcome = game.start(self._input, self._output)
        except Exception as exc:  # keep data safe on unexpected failures
            game.suspend()
            outcome = "suspended"
            self.say(f"对局异常中断，已保存当前进度：{exc}")
        self.active_game = None if game.finished else game
        if outcome == "suspended":
            self.say("对局已保存，可通过『继续对局』恢复。")
        else:
            self.say("对局结束。")

    def start_new_battle(self):
        self.say("请选择对局类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._ask_choice("请输入编号: ", ["0", "1", "2"])
        if choice == "0":
            return
        player1 = self._select_player("玩家一")
        if player1 is None:
            return
        player2 = self._select_player("玩家二", exclude=player1.player_id)
        if player2 is None:
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self._run_game(game)

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            self.say("没有未完成的对局。")
            return
        self.say("--- 未完成的对局 ---")
        for rec in unfinished:
            self.say(f"  编号 {rec['game_id']}  {GAME_TYPE_LABELS.get(rec['game_type'])}  "
                     f"{rec['player1_name']} vs {rec['player2_name']}  "
                     f"已走 {rec['total_moves']} 手  开始于 {_fmt_time(rec['start_time'])}")
        game_id = self._ask_int("请输入要继续的对局编号（回车返回）: ", allow_blank=True)
        if game_id is None:
            return
        record = next((r for r in unfinished if r["game_id"] == game_id), None)
        if record is None:
            self.say("未找到该未完成对局。")
            return
        p1 = self.player_manager.get_player(record["player1_id"])
        p2 = self.player_manager.get_player(record["player2_id"])
        if p1 is None or p2 is None:
            self.say("对局玩家数据缺失，无法恢复。")
            return
        game = GAME_CLASSES[record["game_type"]](p1, p2, self.db, self.config)
        try:
            game.restore(record, self.db.get_moves(game_id))
        except ValueError as exc:
            self.say(f"对局数据损坏，无法恢复：{exc}")
            return
        self.say(f"已恢复对局 {game_id}，共 {len(game.moves)} 手。")
        self._run_game(game)

    # ----- history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            self.say("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.player_manager.list_players()}
        self.say("--- 历史对局 ---")
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] is not None else (
                "和棋" if g["status"] == "finished" else "-")
            self.say(f"{g['game_id']:>4}  {GAME_TYPE_LABELS.get(g['game_type'])}  "
                     f"{g['player1_name']} vs {g['player2_name']}  "
                     f"开始:{_fmt_time(g['start_time'])}  结束:{_fmt_time(g['end_time'])}  "
                     f"步数:{g['total_moves']}  胜者:{winner}  状态:{g['status']}")
        choice = self.ask("输入对局编号查看详情（回车返回）: ")
        if choice == "":
            return
        if not choice.isdigit():
            self.say("输入无效。")
            return
        record = self.db.get_game(int(choice))
        if record is None:
            self.say("未找到该对局。")
            return
        self.say(f"对局编号: {record['game_id']}")
        self.say(f"类型: {GAME_TYPE_LABELS.get(record['game_type'])}")
        self.say(f"玩家: {record['player1_name']} vs {record['player2_name']}")
        self.say(f"开始时间: {_fmt_time(record['start_time'])}")
        self.say(f"结束时间: {_fmt_time(record['end_time'])}")
        self.say(f"总步数: {record['total_moves']}")
        self.say(f"结果: {record['result'] or '-'}  状态: {record['status']}")
        self.say(f"关键步序: {record['key_moves'] or '-'}")
        self.say("操作日志:")
        for log in self.db.get_operation_logs(record["game_id"]):
            self.say(f"  {_fmt_time(log['timestamp'])}  {log['operation']}  {log['detail']}")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            self.say("--- 数据分析中心 ---")
            self.say("  1. 七日对局活跃排行")
            self.say("  2. 胜率统计")
            self.say("  3. 开局序列与热力图")
            self.say("  4. 导出分析结果(CSV)")
            self.say("  0. 返回")
            choice = self._ask_choice("请选择: ", ["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_opening()
            elif choice == "4":
                self._export_csv()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.say("近7日暂无对局记录。")
            return
        self.say("--- 近7日对局频次排行 ---")
        for idx, (name, count) in enumerate(ranking, 1):
            self.say(f"  {idx}. {name}  {count} 场")

    def _ask_game_type_scope(self):
        self.say("统计范围: 1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._ask_choice("请选择: ", ["1", "2", "3"])
        return {"1": None, "2": "gomoku", "3": "xiangqi"}[choice]

    def _show_win_rate(self):
        pid = self._ask_int("请输入玩家编号: ")
        player = self.player_manager.get_player(pid)
        if player is None:
            self.say("未找到该玩家。")
            return
        game_type = self._ask_game_type_scope()
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        self.say(f"{player.name} 总胜率: {rate:.1%}")
        self.say("细分统计: 1. 按周  2. 按月  3. 按对手等级  0. 跳过")
        choice = self._ask_choice("请选择: ", ["0", "1", "2", "3"])
        if choice in ("1", "2"):
            period = "weekly" if choice == "1" else "monthly"
            rows = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            if not rows:
                self.say("暂无数据。")
            for label, wins, total, rate in rows:
                self.say(f"  {label}: {wins}/{total} 胜率 {rate:.1%}")
        elif choice == "3":
            levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
            if not levels:
                self.say("暂无数据。")
            for level, (wins, total, rate) in levels.items():
                self.say(f"  对手{level}: {wins}/{total} 胜率 {rate:.1%}")

    def _show_opening(self):
        self.say("请选择对局类型：1. 五子棋  2. 中国象棋")
        choice = self._ask_choice("请输入编号: ", ["1", "2"])
        game_type = "gomoku" if choice == "1" else "xiangqi"
        patterns = self.analytics.get_frequent_sequences(game_type)
        if not patterns:
            self.say("暂无足够的已完成对局用于序列挖掘。")
        else:
            self.say("--- 高频开局序列 (前10名) ---")
            for pattern, support in patterns[:10]:
                self.say(f"  {' -> '.join(pattern)}  (支持度 {support})")
        matrix = self.analytics.get_opening_heatmap(game_type)
        self.say(self.analytics.render_heatmap(matrix, game_type))

    def _export_csv(self):
        default = "boardgame_data/analysis_export.csv"
        path = self.ask(f"导出路径（回车默认 {default}）: ") or default
        try:
            self.analytics.export_csv(path)
        except OSError as exc:
            self.say(f"导出失败：{exc}")
            return
        self.say(f"分析结果已导出到 {path}")

    # ----- system configuration -----
    def system_config(self):
        while True:
            self.say("--- 系统配置 ---")
            self.say("  1. 玩家管理")
            self.say("  2. 棋盘显示样式切换")
            self.say("  3. 清空全部数据")
            self.say("  0. 返回")
            choice = self._ask_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._player_management()
            elif choice == "2":
                self._style_switch()
            elif choice == "3":
                self._clear_all_data()

    def _player_management(self):
        while True:
            players = self.player_manager.list_players()
            self.say("--- 玩家管理 ---")
            for p in players:
                self.say(f"  {p.player_id}. {p.name}")
            if not players:
                self.say("  (暂无玩家)")
            self.say("  1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._ask_choice("请选择: ", ["0", "1", "2"])
            if choice == "0":
                return
            if choice == "1":
                self._create_player_interactive()
            else:
                pid = self._ask_int("请输入要删除的玩家编号: ")
                if self.player_manager.delete_player(pid):
                    self.say("玩家已删除（历史对局记录保留）。")
                else:
                    self.say("未找到该玩家。")

    def _style_switch(self):
        self.say(f"当前显示样式: {STYLE_LABELS.get(self.config.board_style)}")
        self.say("1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)  0. 返回")
        choice = self._ask_choice("请选择: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        style = STYLE_CHOICES[choice]
        if self.config.set_board_style(style) and style in BOARD_STYLES:
            self.say(f"已切换为{STYLE_LABELS[style]}模式。")

    def _clear_all_data(self):
        answer = self.ask("此操作将删除所有玩家与对局数据并恢复默认配置，输入 YES 确认: ")
        if answer != "YES":
            self.say("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        self.say("所有数据已清空，系统已恢复默认状态。")
