"""Command line lobby: main menu, battles, history, analysis and configuration."""
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLE_NAMES, ConfigManager

DEFAULT_DB_PATH = "boardgame.db"
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
LEVEL_LABELS = {"novice": "新手(<5局)", "intermediate": "中级(5-19局)", "expert": "高手(≥20局)"}
DISPLAY_STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}


class ExitSystem(Exception):
    """Raised when input stream ends and the system must exit."""


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class GameLobby:
    MAIN_MENU = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")

    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=None,
                 input_func=input, output_func=print):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager(config_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self._in_raw = input_func
        self._say = output_func

    # ----- input helpers -----
    def _input(self, prompt=""):
        try:
            return (self._in_raw(prompt) or "").strip()
        except (EOFError, KeyboardInterrupt):
            raise ExitSystem()

    def _input_index(self, count):
        """Ask for a 1-based number; returns 0-based index or None (back/invalid)."""
        text = self._input("请输入编号(0返回): ")
        if not text.isdigit():
            self._say("输入无效，请输入数字编号。")
            return None
        number = int(text)
        if number == 0:
            return None
        if not 1 <= number <= count:
            self._say("编号超出范围。")
            return None
        return number - 1

    def _player_map(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    def close(self):
        self.db.close()

    # ----- main loop -----
    def run(self):
        try:
            self._say("欢迎使用棋类对战与数据统计系统")
            self._report_recovery()
            while True:
                self._show_main_menu()
                choice = self._input("请选择功能编号: ")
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
                    break
                elif choice.lower() == "c":
                    self.system_config()
                else:
                    self._say("输入无效，请输入 1-5 之间的数字。")
        except ExitSystem:
            self._say("\n输入已结束，系统退出。")
        finally:
            self.close()

    def _show_main_menu(self):
        self._say("\n========== 棋类对战与数据统计系统 ==========")
        for index, label in enumerate(self.MAIN_MENU, 1):
            self._say(f"  {index}. {label}")
        self._say("  (输入 c 进入系统配置)")

    def _report_recovery(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            return
        self._say(f"检测到 {len(unfinished)} 局未完成的对局，可通过“继续对局”恢复。")
        last = self.config.get_last_exit_state()
        if last:
            self._say(f"上次退出时未完成的对局编号: {last.get('game_id')}")
        for row in unfinished:
            cache = self.db.get_cache(row["game_id"])
            if cache:
                self._say(f"  对局 {row['game_id']} 已缓存至第 {cache['last_flushed_move']} 手")

    # ----- battles -----
    def _play(self, game):
        result = game.run(self._in_raw, self._say)
        if result == "suspended":
            self.config.set_last_exit_state({"game_id": game.game_id,
                                             "game_type": game.GAME_TYPE})
        else:
            last = self.config.get_last_exit_state()
            if last and last.get("game_id") == game.game_id:
                self.config.set_last_exit_state(None)

    def _choose_player(self, title, players):
        self._say(title)
        for index, player in enumerate(players, 1):
            self._say(f"  {index}. {player.name} ({player.player_id})")
        index = self._input_index(len(players))
        return players[index] if index is not None else None

    def start_new_battle(self):
        self._say("请选择游戏类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._input("请输入编号: ")
        if choice == "0":
            return
        if choice not in ("1", "2"):
            self._say("输入无效，请输入 0-2 之间的数字。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        players = self.players.list_players()
        if len(players) < 2:
            self._say("玩家数量不足两名，请先在“系统配置 -> 玩家管理”中创建玩家。")
            return
        player1 = self._choose_player("请选择玩家1（先手）:", players)
        if player1 is None:
            return
        others = [p for p in players if p.player_id != player1.player_id]
        player2 = self._choose_player("请选择玩家2:", others)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self._play(game)

    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            self._say("当前没有未完成的对局。")
            return
        names = self._player_map()
        for index, row in enumerate(rows, 1):
            self._say(f"  {index}. [{GAME_LABELS.get(row['game_type'])}] 编号{row['game_id']} "
                      f"{names.get(row['player1_id'], row['player1_id'])} vs "
                      f"{names.get(row['player2_id'], row['player2_id'])} "
                      f"已走 {row['total_moves']} 手 开始于 {_fmt_time(row['start_time'])}")
        index = self._input_index(len(rows))
        if index is None:
            return
        row = rows[index]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            self._say("对局玩家信息已缺失，无法恢复该对局。")
            return
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        try:
            game.resume(row)
        except ValueError as exc:
            self._say(f"对局数据恢复失败: {exc}")
            return
        self._say(f"已恢复对局 {row['game_id']}，共 {len(game.moves)} 手。")
        self._play(game)

    # ----- history -----
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            self._say("暂无历史对局记录。")
            return
        names = self._player_map()
        self._say(f"{'编号':>4} {'类型':<8} {'玩家1':<12} {'玩家2':<12} {'开始时间':<19} "
                  f"{'步数':>4} 结果")
        for row in rows:
            if row["status"] == "finished":
                winner = names.get(row["winner_id"], row["winner_id"]) if row["winner_id"] else "和棋/无胜者"
                result = f"胜者: {winner}"
            else:
                result = "进行中"
            self._say(f"{row['game_id']:>4} {GAME_LABELS.get(row['game_type'], ''):<8} "
                      f"{names.get(row['player1_id'], row['player1_id']):<12} "
                      f"{names.get(row['player2_id'], row['player2_id']):<12} "
                      f"{_fmt_time(row['start_time']):<19} {row['total_moves']:>4} {result}")
            if row["key_move_sequence"]:
                self._say(f"      关键走法: {row['key_move_sequence']}")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            self._say("\n----- 数据分析中心 -----")
            self._say("  1. 活跃度排行(近7日)")
            self._say("  2. 胜率统计")
            self._say("  3. 开局分析(热力图与高频走法)")
            self._say("  4. 导出分析结果(CSV)")
            self._say("  0. 返回")
            choice = self._input("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_opening()
            elif choice == "4":
                self._export()
            else:
                self._say("输入无效，请输入 0-4 之间的数字。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self._say("近7日暂无对战记录。")
            return
        for index, (name, count) in enumerate(ranking, 1):
            self._say(f"  第{index}名: {name}  近7日对局数 {count}")

    def _show_win_rates(self):
        players = self.players.list_players()
        player_id = None
        if players:
            self._say("请选择玩家（0 为全部玩家）:")
            for index, player in enumerate(players, 1):
                self._say(f"  {index}. {player.name}")
            text = self._input("请输入编号: ")
            if not text.isdigit() or int(text) > len(players):
                self._say("输入无效。")
                return
            if int(text) > 0:
                player_id = players[int(text) - 1].player_id
        text = self._input("游戏类型 1.五子棋 2.中国象棋 0.全部: ")
        if text not in ("0", "1", "2"):
            self._say("输入无效。")
            return
        game_type = {"1": "gomoku", "2": "xiangqi"}.get(text)
        text = self._input("统计周期 1.按周 2.按月: ")
        if text not in ("1", "2"):
            self._say("输入无效。")
            return
        period = "weekly" if text == "1" else "monthly"
        if player_id is not None:
            self._say(f"该玩家总胜率: {self.analytics.get_win_rate(player_id, game_type):.1%}")
        stats = self.analytics.get_win_rate_statistics(player_id, game_type, period)
        if not stats:
            self._say("暂无符合条件的已完成对局。")
            return
        self._say(f"{'周期':<10} {'游戏':<8} {'对手水平':<14} {'对局':>4} {'胜':>4} {'胜率':>8}")
        for s in stats:
            self._say(f"{s['period']:<10} {GAME_LABELS.get(s['game_type'], ''):<8} "
                      f"{LEVEL_LABELS.get(s['opponent_level'], ''):<14} {s['games']:>4} "
                      f"{s['wins']:>4} {s['win_rate']:>8.1%}")

    def _show_opening(self):
        text = self._input("请选择游戏类型 1.五子棋 2.中国象棋: ")
        if text not in ("1", "2"):
            self._say("输入无效。")
            return
        game_type = "gomoku" if text == "1" else "xiangqi"
        patterns = self.analytics.get_frequent_sequences(game_type)
        if patterns:
            self._say("高频开局走法序列:")
            for sequence, support in patterns:
                self._say(f"  {sequence}  (出现于 {support} 局)")
        else:
            self._say("暂无足够的高频开局序列。")
        self._say(self.analytics.render_opening_heatmap(game_type))

    def _export(self):
        self._say("导出内容: 1.活跃度排行 2.胜率统计 3.开局高频序列 0.返回")
        choice = self._input("请选择: ")
        if choice not in ("1", "2", "3"):
            return
        path = self._input("请输入导出文件路径(默认 analysis_export.csv): ") or "analysis_export.csv"
        try:
            if choice == "1":
                self.analytics.export_activity_csv(path)
            elif choice == "2":
                self.analytics.export_win_rate_csv(path)
            else:
                text = self._input("游戏类型 1.五子棋 2.中国象棋: ")
                game_type = {"1": "gomoku", "2": "xiangqi"}.get(text)
                if game_type is None:
                    self._say("输入无效。")
                    return
                self.analytics.export_sequence_csv(path, game_type)
        except OSError as exc:
            self._say(f"导出失败: {exc}")
            return
        self._say(f"分析结果已导出到 {path}")

    # ----- system configuration -----
    def system_config(self):
        while True:
            self._say("\n----- 系统配置 -----")
            self._say("  1. 玩家管理")
            self._say("  2. 显示风格设置")
            self._say("  3. 清空全部数据")
            self._say("  0. 返回")
            choice = self._input("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self._player_management()
            elif choice == "2":
                self._display_style()
            elif choice == "3":
                self._clear_all()
            else:
                self._say("输入无效，请输入 0-3 之间的数字。")

    def _player_management(self):
        while True:
            self._say("  1. 查看玩家  2. 创建玩家  3. 删除玩家  0. 返回")
            choice = self._input("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                players = self.players.list_players()
                if not players:
                    self._say("暂无玩家。")
                for player in players:
                    self._say(f"  {player.name}  ID: {player.player_id}  "
                              f"创建于 {_fmt_time(player.created_at)}")
            elif choice == "2":
                name = self._input("请输入玩家名称(1-20个字符，不可重复): ")
                player = self.players.create_player(name)
                if player is None:
                    self._say("创建失败: 名称为空、过长或已存在。")
                else:
                    self._say(f"玩家创建成功: {player.name} (ID: {player.player_id})")
            elif choice == "3":
                players = self.players.list_players()
                if not players:
                    self._say("暂无玩家。")
                    continue
                for index, player in enumerate(players, 1):
                    self._say(f"  {index}. {player.name} ({player.player_id})")
                index = self._input_index(len(players))
                if index is None:
                    continue
                if self.players.delete_player(players[index].player_id):
                    self._say("玩家已删除。")
                else:
                    self._say("删除失败。")
            else:
                self._say("输入无效。")

    def _display_style(self):
        current = self.config.get_display_style()
        self._say(f"当前显示风格: {DISPLAY_STYLE_NAMES.get(current, current)}")
        self._say("  1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self._input("请选择: ")
        if choice == "0":
            return
        style = DISPLAY_STYLE_CHOICES.get(choice)
        if style is None:
            self._say("输入无效。")
            return
        if self.config.set_display_style(style):
            self._say(f"显示风格已切换为: {DISPLAY_STYLE_NAMES[style]}")
        else:
            self._say("保存失败。")

    def _clear_all(self):
        confirm = self._input("此操作将清空全部对战数据与玩家信息并恢复默认设置，输入 YES 确认: ")
        if confirm != "YES":
            self._say("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        self._say("系统数据已清空，已恢复默认设置。")
