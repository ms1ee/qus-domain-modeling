"""Command line lobby: main menu, battle management, history, analytics and system configuration."""
import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES, MAX_PLAYER_PROFILES, ConfigManager

DEFAULT_DB_PATH = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "board_games.db"))
MAIN_MENU = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
STATE_UNFINISHED = "lastUnfinishedBattleId"
STATE_EXIT_TIME = "lastExitTime"


def _fmt_time(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


class Lobby:
    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=None, input_func=input, output=print):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager(config_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self._input = input_func
        self._output = output

    # ----- basic helpers -----
    def say(self, text=""):
        self._output(text)

    def ask(self, prompt):
        """Read a line; returns None on end of input."""
        try:
            return self._input(prompt).strip()
        except EOFError:
            return None

    def read_choice(self, prompt, low, high):
        """Read an integer in [low, high]; returns None on end of input."""
        while True:
            text = self.ask(prompt)
            if text is None:
                return None
            if text.isdigit() and low <= int(text) <= high:
                return int(text)
            self.say(f"输入无效，请输入 {low}-{high} 之间的数字。")

    def _name_map(self):
        return dict(self.db.query("SELECT player_id, name FROM players"))

    def _unfinished_id(self):
        value = self.db.get_system_value(STATE_UNFINISHED)
        if value and value.isdigit():
            record = self.db.get_game(int(value))
            if record is not None and record[9] == "in_progress":
                return int(value)
        return None

    # ----- main loop -----
    def run(self):
        try:
            self.say("=============================================")
            self.say("   棋类对战与数据统计系统 (命令行版)")
            self.say("=============================================")
            unfinished = self._unfinished_id()
            if unfinished is not None:
                self.say(f"检测到未完成的对局(编号 {unfinished})，可选择【继续对局】恢复。")
            while True:
                self._show_main_menu()
                text = self.ask("请选择功能编号: ")
                if text is None:
                    break
                if text.lower() == "c":
                    self.system_config_menu()
                    continue
                if not text.isdigit() or not 1 <= int(text) <= len(MAIN_MENU):
                    self.say("输入无效，请输入 1-5 之间的数字（或 c 进入系统配置）。")
                    continue
                choice = int(text)
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analytics_menu()
                else:
                    self.say("感谢使用，再见！")
                    break
        finally:
            self.shutdown()

    def shutdown(self):
        try:
            self.db.set_system_value(STATE_EXIT_TIME, str(time.time()))
        finally:
            self.db.close()

    def _show_main_menu(self):
        self.say("\n========== 主菜单 ==========")
        for idx, item in enumerate(MAIN_MENU, 1):
            self.say(f"  {idx}. {item}")
        self.say("  (输入 c 进入系统配置)")

    # ----- battles -----
    def start_new_battle(self):
        self.say("选择对局类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self.read_choice("请输入选择: ", 0, 2)
        if not choice:
            return
        first = self.select_player("请选择先手玩家（红方/黑方/执黑）:")
        if first is None:
            return
        second = self.select_player("请选择后手玩家:", exclude=first)
        if second is None:
            return
        if choice == 1:
            game = GomokuGame(first, second, self.db, self.config, output=self._output)
        else:
            game = XiangqiGame(first, second, self.db, self.config, output=self._output)
        self._run_game(game)

    def continue_battle(self):
        game_id = self._unfinished_id()
        if game_id is not None:
            record = self.db.get_game(game_id)
        else:
            unfinished = self.db.list_games(status="in_progress")
            if not unfinished:
                self.say("没有未完成的对局。")
                return
            self.say("未完成的对局:")
            for idx, rec in enumerate(unfinished, 1):
                self.say(self._history_line(rec, self._name_map()).replace(
                    f"{rec[0]:>5}", f"{idx:>5}", 1))
            choice = self.read_choice("请选择要继续的对局编号(0返回): ", 0, len(unfinished))
            if not choice:
                return
            record = unfinished[choice - 1]
        if record is None:
            self.say("未找到对局记录。")
            return
        self._resume(record)

    def _resume(self, record):
        game_id, game_type, p1_id, p2_id, start_time = record[0], record[1], record[2], record[3], record[4]
        move_sequence = record[8] or ""
        player1 = self.players.get_player(p1_id)
        player2 = self.players.get_player(p2_id)
        if player1 is None or player2 is None:
            self.say("对局玩家已被删除，无法恢复该对局。")
            return
        game_cls = GomokuGame if game_type == "gomoku" else XiangqiGame
        game = game_cls(player1, player2, self.db, self.config, output=self._output)
        try:
            game.attach_record(game_id, start_time, move_sequence.split())
        except ValueError as exc:
            self.say(f"对局数据异常，无法恢复: {exc}")
            return
        self.say(f"已恢复对局 {game_id}（{GAME_NAMES.get(game_type, game_type)}），已进行 {len(game.moves)} 手。")
        self._run_game(game)

    def _run_game(self, game):
        try:
            game.play(input_func=self._input)
        except Exception as exc:  # abnormal exit: progress is cached and recoverable
            self.say(f"对局异常中断: {exc}")
            if game.status == "in_progress":
                try:
                    game.save_progress()
                except Exception:
                    pass
        finally:
            if game.game_id is not None:
                if game.status == "in_progress":
                    self.db.set_system_value(STATE_UNFINISHED, str(game.game_id))
                    self.say("对局已保存，可通过【继续对局】恢复。")
                elif self.db.get_system_value(STATE_UNFINISHED) == str(game.game_id):
                    self.db.set_system_value(STATE_UNFINISHED, "")

    # ----- players -----
    def select_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            self.say(title)
            if not players:
                self.say("  (暂无玩家)")
            for idx, player in enumerate(players, 1):
                self.say(f"  {idx}. {player.name} (ID {player.player_id})")
            self.say("  n. 新建玩家    0. 返回")
            text = self.ask("请输入选择: ")
            if text is None or text == "0":
                return None
            if text.lower() == "n":
                created = self.create_player_interactive()
                if created is not None:
                    return created
                continue
            if text.isdigit() and 1 <= int(text) <= len(players):
                player = players[int(text) - 1]
                if exclude is not None and player.player_id == exclude.player_id:
                    self.say("两名玩家不能相同，请重新选择。")
                    continue
                return player
            self.say("输入无效，请重新选择。")

    def create_player_interactive(self):
        if self.players.count_players() >= MAX_PLAYER_PROFILES:
            self.say(f"玩家数量已达上限({MAX_PLAYER_PROFILES})，请先删除玩家。")
            return None
        name = self.ask("请输入新玩家名称(1-20个字符): ")
        if not name:
            self.say("名称不能为空。")
            return None
        player = self.players.create_player(name)
        if player is None:
            self.say("创建失败：名称已存在或格式不合法。")
        else:
            self.say(f"玩家 {player.name} 创建成功。")
        return player

    # ----- history -----
    def _history_line(self, rec, names):
        game_id, game_type = rec[0], rec[1]
        p1 = names.get(rec[2], "未知")
        p2 = names.get(rec[3], "未知")
        return (f"{game_id:>5} {GAME_NAMES.get(game_type, game_type):<6} "
                f"{p1} vs {p2}  开始:{_fmt_time(rec[4])}  手数:{rec[7]}  "
                f"结果:{self._describe_result(rec, names)}")

    @staticmethod
    def _describe_result(rec, names):
        if rec[9] != "finished":
            return "进行中/未完成"
        if rec[6] is None:
            text = "和棋"
        else:
            text = f"{names.get(rec[6], '未知')} 获胜"
        if rec[10]:
            text += "(认输)"
        return text

    def view_history(self):
        games = self.db.list_games()
        if not games:
            self.say("暂无历史对局记录。")
            return
        names = self._name_map()
        self.say("---------- 历史对局 ----------")
        for rec in games:
            self.say(self._history_line(rec, names))
        game_id = self.ask("输入对局编号查看详情(0返回): ")
        if not game_id or not game_id.isdigit() or int(game_id) == 0:
            return
        rec = self.db.get_game(int(game_id))
        if rec is None:
            self.say("未找到该对局。")
            return
        self.say(f"对局 {rec[0]} 完整走法: {rec[8] or '(无)'}")
        self.say(f"状态: {rec[9]}  结束时间: {_fmt_time(rec[5])}")
        for op, ts, detail in self.db.get_operation_logs(rec[0]):
            self.say(f"  [{_fmt_time(ts)}] {op}: {detail}")

    # ----- analytics -----
    def _choose_game_type(self, include_all):
        """Returns (cancelled, game_type); game_type None means all games."""
        self.say("选择对局类型: 1. 五子棋  2. 中国象棋  " + ("0. 全部" if include_all else "0. 返回"))
        choice = self.read_choice("请输入选择: ", 0, 2)
        if choice is None:
            return True, None
        if choice == 0:
            return (not include_all), None
        return False, ("gomoku" if choice == 1 else "xiangqi")

    def analytics_menu(self):
        while True:
            self.say("\n========== 数据分析中心 ==========")
            self.say("  1. 近7日对局频率排名")
            self.say("  2. 胜率统计")
            self.say("  3. 开局热力图")
            self.say("  4. 高频走法序列挖掘")
            self.say("  5. 导出分析结果为CSV")
            self.say("  0. 返回主菜单")
            choice = self.read_choice("请选择: ", 0, 5)
            if not choice:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                cancelled, game_type = self._choose_game_type(include_all=False)
                if not cancelled:
                    self.say(self.analytics.get_opening_heatmap(game_type or "gomoku"))
            elif choice == 4:
                cancelled, game_type = self._choose_game_type(include_all=True)
                if not cancelled:
                    self._show_sequences(game_type)
            elif choice == 5:
                self._export_csv()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.say("暂无玩家数据。")
            return
        self.say("近7日对局频率排名（滑动窗口统计）:")
        for rank, (name, count) in enumerate(ranking, 1):
            self.say(f"  第{rank}名  {name}: {count} 局")

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            self.say("暂无玩家数据。")
            return
        player = self.select_player("选择要统计的玩家:")
        if player is None:
            return
        cancelled, game_type = self._choose_game_type(include_all=True)
        if cancelled:
            return
        label = GAME_NAMES.get(game_type, "全部对局")
        self.say(f"[{player.name}] {label} 总胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        for period in ("weekly", "monthly"):
            stats = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            title = "周" if period == "weekly" else "月"
            self.say(f"  按{title}统计:")
            if not stats:
                self.say("    (无数据)")
            for key, rate in stats.items():
                self.say(f"    {key}: {rate:.2%}")
        self.say("  按对手等级统计:")
        by_level = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        if not by_level:
            self.say("    (无数据)")
        for level, rate in by_level.items():
            self.say(f"    对手等级 {level}: {rate:.2%}")

    def _show_sequences(self, game_type):
        patterns = self.analytics.get_sequence_patterns(game_type)
        if not patterns:
            self.say("暂无满足支持度阈值的高频走法序列。")
            return
        self.say("高频开局走法序列（序列 | 支持度 | 长度）:")
        for sequence, support, length in patterns:
            self.say(f"  {sequence} | {support} | {length}")

    def _export_csv(self):
        default_path = os.path.join(os.path.dirname(DEFAULT_DB_PATH), "analysis_export.csv")
        path = self.ask(f"导出文件路径(默认 {default_path}): ")
        if path is None:
            return
        path = path or default_path
        try:
            self.analytics.export_csv(path)
            self.say(f"分析结果已导出至: {path}")
        except OSError as exc:
            self.say(f"导出失败: {exc}")

    # ----- system configuration -----
    def system_config_menu(self):
        while True:
            self.say("\n========== 系统配置 ==========")
            self.say(f"  1. 切换棋盘显示风格 (当前: {STYLE_NAMES.get(self.config.display_style, '标准')})")
            self.say("  2. 玩家管理")
            self.say("  3. 清空所有数据并恢复默认状态")
            self.say("  0. 返回主菜单")
            choice = self.read_choice("请选择: ", 0, 3)
            if not choice:
                return
            if choice == 1:
                self._change_display_style()
            elif choice == 2:
                self._player_management()
            elif choice == 3:
                confirm = self.ask("确认清空所有数据? 请输入 YES 确认: ")
                if confirm == "YES":
                    self.db.clear_all_data()
                    self.config.reset()
                    self.say("系统数据已清空，已恢复默认状态。")
                else:
                    self.say("已取消清空操作。")

    def _change_display_style(self):
        self.say("1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self.read_choice("请选择显示风格: ", 0, 3)
        if not choice:
            return
        style = list(DISPLAY_STYLES)[choice - 1]
        self.config.display_style = style
        self.say(f"显示风格已切换为: {STYLE_NAMES[style]}")

    def _player_management(self):
        while True:
            players = self.players.list_players()
            self.say(f"当前玩家({len(players)}/{MAX_PLAYER_PROFILES}):")
            for idx, player in enumerate(players, 1):
                self.say(f"  {idx}. {player.name} (ID {player.player_id})")
            self.say("  1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self.read_choice("请选择: ", 0, 2)
            if not choice:
                return
            if choice == 1:
                self.create_player_interactive()
            elif choice == 2:
                if not players:
                    self.say("暂无可删除的玩家。")
                    continue
                idx = self.read_choice("请输入要删除的玩家编号(0返回): ", 0, len(players))
                if not idx:
                    continue
                target = players[idx - 1]
                confirm = self.ask(f"确认删除玩家 {target.name}? (y/n): ")
                if confirm and confirm.lower() == "y":
                    self.players.delete_player(target.player_id)
                    self.say(f"玩家 {target.name} 已删除。")
