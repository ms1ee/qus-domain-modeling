"""Command line application: main menu, battle flow, history, analysis and configuration."""
import os

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, ConfigManager
from utils.formatting import format_timestamp

DB_ENV_VAR = "BOARD_GAME_DB"
MENU_ITEMS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
EXPORT_DIR = "exports"


def default_db_path():
    env_path = os.environ.get(DB_ENV_VAR)
    if env_path:
        return env_path
    return os.path.join(os.path.expanduser("~"), ".board_game_system", "battles.db")


def parse_menu_choice(raw, maximum):
    """Return an int in [1, maximum] for valid numeric input, otherwise None."""
    text = raw.strip()
    if not text.isdigit():
        return None
    value = int(text)
    if 1 <= value <= maximum:
        return value
    return None


class App:
    def __init__(self, db_path=None, config_path=None, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self.db = DatabaseManager(db_path or default_db_path())
        self.config = ConfigManager(config_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- io helpers ----------------------------------------------------
    def _ask(self, prompt):
        return self._input(prompt).strip()

    def _say(self, text=""):
        self._print(text)

    # ----- main loop -----------------------------------------------------
    def run(self):
        try:
            self._report_recovery()
            while True:
                self._show_main_menu()
                raw = self._ask("请选择功能编号 (1-5，输入 c 进入系统配置): ")
                if raw.lower() == "c":
                    self._system_config_menu()
                    continue
                choice = parse_menu_choice(raw, len(MENU_ITEMS))
                if choice is None:
                    self._say("输入无效，请输入 1 到 5 之间的数字。")
                    continue
                if choice == 1:
                    self._start_new_battle()
                elif choice == 2:
                    self._continue_battle()
                elif choice == 3:
                    self._view_history()
                elif choice == 4:
                    self._analysis_menu()
                else:
                    self._say("感谢使用，再见！")
                    break
        except (EOFError, KeyboardInterrupt):
            self._say("\n检测到中断，系统已退出。")
        finally:
            self.db.close()

    def _show_main_menu(self):
        self._say("\n==============================")
        self._say("  棋类对战与数据统计系统")
        self._say("==============================")
        for index, item in enumerate(MENU_ITEMS, 1):
            self._say(f"  {index}. {item}")
        self._say("------------------------------")

    def _report_recovery(self):
        """Report battles that were unfinished when the system last exited."""
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            self.config.set_unfinished_game_id(None)
            return
        self._say(f"检测到 {len(unfinished)} 个未完成的对局（上次退出时记录）。")
        for game in unfinished:
            self._say(f"  #{game['game_id']} {GAME_NAMES.get(game['game_type'], game['game_type'])}"
                      f"  {game['player1_name']} vs {game['player2_name']}  已走 {game['total_moves']} 手")
        self._say("可通过“继续对局”恢复。")

    # ----- battles -------------------------------------------------------
    def _select_player(self, title, exclude_id=None):
        candidates = [p for p in self.players.list_players() if p.player_id != exclude_id]
        if not candidates:
            self._say("没有可选的玩家。")
            return None
        self._say(title)
        for index, player in enumerate(candidates, 1):
            self._say(f"  {index}. {player.name}")
        self._say("  0. 取消")
        raw = self._ask("请输入玩家编号: ")
        if raw == "0":
            return None
        choice = parse_menu_choice(raw, len(candidates))
        if choice is None:
            self._say("输入无效，已取消。")
            return None
        return candidates[choice - 1]

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        if game_type == "xiangqi":
            return XiangqiGame(player1, player2, self.db, self.config)
        raise ValueError(f"unsupported game type: {game_type}")

    def _start_new_battle(self):
        self._say("\n=== 开始新对局 ===")
        self._say("  1. 五子棋（15×15，先手执黑子）")
        self._say("  2. 中国象棋（9×10，先手执红方）")
        self._say("  0. 返回")
        raw = self._ask("请选择游戏类型: ")
        if raw == "0":
            return
        if raw not in ("1", "2"):
            self._say("输入无效，请输入 0、1 或 2。")
            return
        game_type = "gomoku" if raw == "1" else "xiangqi"
        if len(self.players.list_players()) < 2:
            self._say("玩家数量不足，请先通过系统配置创建至少两名玩家。")
            return
        player1 = self._select_player("请选择第一位玩家:")
        if player1 is None:
            return
        player2 = self._select_player("请选择第二位玩家:", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.start()
        self._say(f"对局 #{game.game_id} 已创建。")
        self._play(game)

    def _continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            self._say("没有未完成的对局。")
            return
        self._say("\n=== 未完成的对局 ===")
        for index, game in enumerate(unfinished, 1):
            self._say(f"  {index}. #{game['game_id']} {GAME_NAMES.get(game['game_type'])}  "
                      f"{game['player1_name']} vs {game['player2_name']}  "
                      f"已走 {game['total_moves']} 手  开始于 {format_timestamp(game['start_time'])}")
        self._say("  0. 返回")
        raw = self._ask("请选择要继续的对局: ")
        if raw == "0":
            return
        choice = parse_menu_choice(raw, len(unfinished))
        if choice is None:
            self._say("输入无效，已返回。")
            return
        record = unfinished[choice - 1]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            self._say("对局中的玩家数据缺失，无法恢复该对局。")
            return
        game = self._create_game(record["game_type"], player1, player2)
        tokens = record["move_sequence"].split() if record["move_sequence"] else []
        try:
            game.restore(record["game_id"], tokens, record["start_time"])
        except ValueError as exc:
            self._say(f"恢复失败: {exc}")
            return
        self._say(f"已恢复对局 #{record['game_id']}。")
        self._play(game)

    def _play(self, game):
        is_xiangqi = game.GAME_TYPE == "xiangqi"
        help_text = "输入走法，u 撤销上一步，f 认输，s 保存并返回"
        if is_xiangqi:
            help_text += "，t 获取提示（仅残局阶段）"
        if game.GAME_TYPE == "gomoku":
            help_text += "（坐标示例: H8）"
        else:
            help_text += "（示例: b9c7，列a-i 行0-9）"
        try:
            while not game.finished:
                self._say("")
                self._say(game.render())
                self._say(help_text)
                raw = self._ask(f"{game.current_player().name} 请走棋> ")
                command = raw.lower()
                if command == "":
                    continue
                if command == "s":
                    game.save_progress()
                    self._say(f"对局 #{game.game_id} 已保存，可通过“继续对局”恢复。")
                    return
                if command == "u":
                    ok, message = game.undo_last_move()
                elif command == "f":
                    ok, message = game.forfeit(game.current_index)
                elif command == "t" and is_xiangqi:
                    self._show_tip(game)
                    continue
                else:
                    ok, message = game.submit_move(raw)
                self._say(message)
            self._say("")
            self._say(game.render())
            self._say(self._result_text(game))
        except (EOFError, KeyboardInterrupt):
            game.save_progress()
            raise

    def _show_tip(self, game):
        if not game.tip_available():
            self._say("提示仅在残局阶段提供（棋子总数不超过 10 枚）。")
            return
        tip = game.get_tip()
        if tip is None:
            self._say("当前没有可用的提示。")
            return
        self._say(tip.tip_text)

    @staticmethod
    def _result_text(game):
        if game.winner is None:
            return "对局结束：和棋。"
        return f"对局结束：{game.winner.name} 获胜。"

    # ----- history -------------------------------------------------------
    def _view_history(self):
        records = self.db.query_games()
        if not records:
            self._say("暂无历史对局记录。")
            return
        self._say("\n=== 历史对局记录 ===")
        for game in records:
            p1 = game["player1_name"] or "未知玩家"
            p2 = game["player2_name"] or "未知玩家"
            if game["status"] != "finished":
                outcome = "进行中"
            elif game["winner_id"] is None:
                outcome = "和棋"
            elif game["winner_id"] == game["player1_id"]:
                outcome = f"{p1} 胜"
            else:
                outcome = f"{p2} 胜"
            self._say(f"#{game['game_id']}  {GAME_NAMES.get(game['game_type'], game['game_type'])}  "
                      f"{p1} vs {p2}")
            self._say(f"    开始: {format_timestamp(game['start_time'])}  "
                      f"结束: {format_timestamp(game['end_time'])}  "
                      f"总手数: {game['total_moves']}  结果: {outcome}  状态: {game['status']}")
            key_moves = " ".join(game["move_sequence"].split()[:12]) if game["move_sequence"] else "-"
            self._say(f"    关键走法: {key_moves}")

    # ----- analysis ------------------------------------------------------
    def _analysis_menu(self):
        while True:
            self._say("\n=== 数据分析中心 ===")
            self._say("  1. 近7日对局频次排行")
            self._say("  2. 胜率统计")
            self._say("  3. 开局热力图与高频走法")
            self._say("  4. 导出 CSV")
            self._say("  0. 返回")
            raw = self._ask("请选择: ")
            if raw == "0":
                return
            if raw == "1":
                self._show_activity()
            elif raw == "2":
                self._show_win_rates()
            elif raw == "3":
                self._show_openings()
            elif raw == "4":
                self._export_menu()
            else:
                self._say("输入无效，请输入 0 到 4 之间的数字。")

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        self._say("排名  玩家            近7日对局数")
        for index, (name, count) in enumerate(ranking, 1):
            self._say(f"{index:>4}  {name:<14}  {count}")

    def _show_win_rates(self):
        rows = self.analytics.win_rate_statistics()
        if not rows:
            self._say("暂无已完成的对局数据。")
            return
        self._say("玩家            游戏    周期     对手等级  对局数  胜率")
        for row in rows:
            self._say(f"{row['player_name']:<14}  {row['game_type']:<7} {row['period']:<8} "
                      f"{str(row['opponent_level']):<8}  {row['battle_count']:<6}  {row['win_rate']:.2%}")

    def _show_openings(self):
        self._say("  1. 五子棋  2. 中国象棋")
        raw = self._ask("请选择游戏类型: ")
        if raw not in ("1", "2"):
            self._say("输入无效。")
            return
        game_type = "gomoku" if raw == "1" else "xiangqi"
        self._say(self.analytics.render_opening_heatmap(game_type))
        patterns = self.analytics.get_frequent_sequences(game_type)
        self._say("\n高频开局走法序列（前 10 条）:")
        if not patterns:
            self._say("  暂无满足最小支持度的序列。")
        for sequence, support in patterns[:10]:
            self._say(f"  {sequence}  (出现 {support} 局)")

    def _export_menu(self):
        self._say("  1. 近7日对局频次排行")
        self._say("  2. 胜率统计")
        self._say("  3. 对局记录")
        self._say("  4. 高频走法序列")
        self._say("  0. 返回")
        raw = self._ask("请选择导出内容: ")
        if raw == "0":
            return
        if raw not in ("1", "2", "3", "4"):
            self._say("输入无效。")
            return
        default_name = {"1": "activity_ranking", "2": "win_rates",
                        "3": "battle_records", "4": "sequence_patterns"}[raw]
        path = self._ask(f"输出路径（回车默认 {EXPORT_DIR}/{default_name}.csv）: ")
        if not path:
            path = os.path.join(EXPORT_DIR, f"{default_name}.csv")
        try:
            if raw == "1":
                self.analytics.export_activity_ranking(path)
            elif raw == "2":
                self.analytics.export_win_rates(path)
            elif raw == "3":
                self.analytics.export_battle_records(path)
            else:
                game_type = self._ask("游戏类型 (gomoku/xiangqi): ")
                if game_type not in ("gomoku", "xiangqi"):
                    self._say("游戏类型无效。")
                    return
                self.analytics.export_sequence_patterns(path, game_type)
        except OSError as exc:
            self._say(f"导出失败: {exc}")
            return
        self._say(f"已导出到 {path}")

    # ----- system configuration -----------------------------------------
    def _system_config_menu(self):
        while True:
            style = STYLE_NAMES.get(self.config.get_board_style(), "标准")
            self._say("\n=== 系统配置 ===")
            self._say(f"  1. 切换棋盘显示样式（当前: {style}）")
            self._say("  2. 创建玩家（最多 10 名）")
            self._say("  3. 删除玩家")
            self._say("  4. 查看玩家列表")
            self._say("  5. 清空全部数据并恢复默认设置")
            self._say("  0. 返回")
            raw = self._ask("请选择: ")
            if raw == "0":
                return
            if raw == "1":
                self._change_board_style()
            elif raw == "2":
                self._create_player()
            elif raw == "3":
                self._delete_player()
            elif raw == "4":
                self._list_players()
            elif raw == "5":
                self._clear_all_data()
            else:
                self._say("输入无效，请输入 0 到 5 之间的数字。")

    def _change_board_style(self):
        self._say("  1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)")
        style = STYLE_CHOICES.get(self._ask("请选择显示样式: "))
        if style not in BOARD_STYLES:
            self._say("输入无效，样式未改变。")
            return
        self.config.set_board_style(style)
        self._say(f"棋盘显示样式已切换为 {STYLE_NAMES[style]}。")

    def _create_player(self):
        name = self._ask("请输入玩家名称（1-20 个字符）: ")
        player = self.players.create_player(name)
        if player is None:
            self._say("创建失败：名称无效、已存在，或已达到 10 名玩家上限。")
            return
        self._say(f"玩家 {player.name} 创建成功。")

    def _list_players(self):
        players = self.players.list_players()
        if not players:
            self._say("暂无玩家。")
            return
        for player in players:
            self._say(f"  {player.player_id}. {player.name}  (等级 {player.level}, "
                      f"创建于 {format_timestamp(player.created_at)})")

    def _delete_player(self):
        players = self.players.list_players()
        if not players:
            self._say("暂无玩家。")
            return
        for index, player in enumerate(players, 1):
            self._say(f"  {index}. {player.name}")
        self._say("  0. 取消")
        raw = self._ask("请选择要删除的玩家编号: ")
        if raw == "0":
            return
        choice = parse_menu_choice(raw, len(players))
        if choice is None:
            self._say("输入无效，已取消。")
            return
        target = players[choice - 1]
        if self.players.delete_player(target.player_id):
            self._say(f"玩家 {target.name} 已删除。")
        else:
            self._say("删除失败。")

    def _clear_all_data(self):
        answer = self._ask("此操作将清空全部对局与玩家数据，输入 YES 确认: ")
        if answer != "YES":
            self._say("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self._say("系统数据已清空，设置已恢复为默认状态。")
