"""Application shell: main menu, battle orchestration, history, analytics and configuration screens."""
import time

from data.database import DatabaseManager, GAME_TYPES
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, BOARD_STYLES

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑模式", "standard": "标准模式", "expanded": "扩展模式"}
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class App:
    """Top-level interactive application."""

    def __init__(self, input_func=input, output_func=print, db_path=None, config=None):
        self.ask = input_func
        self.say = output_func
        self.config = config or ConfigManager()
        self.db = DatabaseManager(db_path or self.config.get_db_path())
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------ main loop
    def run(self):
        try:
            self._check_recovery()
            while True:
                self._show_main_menu()
                choice = self.ask("请输入功能编号(1-5)，输入 c 进入系统配置: ").strip().lower()
                if choice == "1":
                    self.new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analytics_menu()
                elif choice == "5":
                    self.say("感谢使用，系统已退出。")
                    break
                elif choice == "c":
                    self.config_menu()
                else:
                    self.say("输入错误：请输入 1-5 之间的数字。")
        except (KeyboardInterrupt, EOFError):
            self.say("\n系统已退出。")
        finally:
            self.db.close()

    def _show_main_menu(self):
        self.say("")
        self.say("===== 棋类对战与数据统计系统 =====")
        self.say("1. 开始新对局")
        self.say("2. 继续对局")
        self.say("3. 查看历史数据")
        self.say("4. 数据分析中心")
        self.say("5. 退出系统")

    def _check_recovery(self):
        state = self.config.load_unfinished_game()
        if state:
            name = GAME_NAMES.get(state.get("game_type"), "未知类型")
            self.say(f"检测到未完成的{name}对局（ID: {state.get('game_id')}），可选择“继续对局”恢复。")

    # ------------------------------------------------------------------ battles
    def new_battle(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        p1 = self._select_player("请输入玩家1的ID或新玩家名称（0 返回）: ")
        if p1 is None:
            return
        p2 = self._select_player("请输入玩家2的ID或新玩家名称（0 返回）: ", exclude=p1)
        if p2 is None:
            return
        if self.config.load_unfinished_game():
            answer = self.ask("已有暂存对局，开始新对局将覆盖它，是否继续？(y/n): ").strip().lower()
            if answer != "y":
                self.say("已取消开始新对局。")
                return
            self.config.clear_unfinished_game()
        game = GAME_CLASSES[game_type](p1, p2, self.db, self.config)
        self._play(game)

    def continue_battle(self):
        state = self.config.load_unfinished_game()
        if not state:
            self.say("没有可继续的未完成对局。")
            return
        game = self._restore_game(state)
        if game is None:
            self.config.clear_unfinished_game()
            self.say("暂存的对局数据无法恢复，已清除暂存记录。")
            return
        self.say(f"已恢复{GAME_NAMES.get(state.get('game_type'), '')}对局，共 {len(game.move_history)} 手。")
        self._play(game)

    def _restore_game(self, state):
        p1 = self.players.get_player(state.get("player1_id"))
        p2 = self.players.get_player(state.get("player2_id"))
        cls = GAME_CLASSES.get(state.get("game_type"))
        if p1 is None or p2 is None or cls is None:
            return None
        game = cls(p1, p2, self.db, self.config)
        try:
            game.restore(state)
        except (ValueError, KeyError):
            return None
        return game

    def _play(self, game):
        result = game.run(input_func=self.ask, output_func=self.say)
        if result == "finished":
            self.say("对局已结束，数据已保存。")
        else:
            self.say("对局已暂存，可通过“继续对局”恢复。")

    def _choose_game_type(self):
        while True:
            self.say("请选择对局类型：1. 五子棋  2. 中国象棋  0. 返回")
            choice = self.ask("> ").strip()
            if choice == "0":
                return None
            if choice == "1":
                return "gomoku"
            if choice == "2":
                return "xiangqi"
            self.say("输入错误：请输入 0、1 或 2。")

    def _select_player(self, prompt, exclude=None):
        while True:
            text = self.ask(prompt).strip()
            if text == "0":
                return None
            if not text:
                self.say("输入不能为空，请重新输入。")
                continue
            if text.isdigit():
                player = self.players.get_player(int(text))
                if player is None:
                    self.say("未找到该ID的玩家，请重新输入。")
                    continue
            else:
                player = self.players.get_player_by_name(text) or self.players.create_player(text)
                if player is None:
                    self.say("创建玩家失败（名称无效或过长）。")
                    continue
            if exclude is not None and exclude.player_id == player.player_id:
                self.say("两名玩家不能相同，请重新输入。")
                continue
            return player

    # ------------------------------------------------------------------ history
    def view_history(self):
        games = self.db.list_games()
        if not games:
            self.say("暂无历史对局记录。")
            return
        self.say("---------------- 历史对局 ----------------")
        for g in games:
            winner = g.get("winner_name") or "-"
            self.say(
                f"[ID {g['game_id']}] 类型: {GAME_NAMES.get(g['game_type'], g['game_type'])} | "
                f"玩家: {g.get('player1_name')} vs {g.get('player2_name')} | "
                f"开始: {_fmt_time(g['start_time'])} | 结束: {_fmt_time(g['end_time'])} | "
                f"总步数: {g['total_moves']} | 胜者: {winner} | 状态: {g['status']}"
            )
            self.say(f"    关键走法序列: {g['move_sequence'] or '-'}")

    # ------------------------------------------------------------------ analytics
    def analytics_menu(self):
        while True:
            self.say("")
            self.say("----- 数据分析中心 -----")
            self.say("1. 7日对局频次排行")
            self.say("2. 胜率统计")
            self.say("3. 开局序列模式挖掘与热力图")
            self.say("4. 导出分析结果(CSV)")
            self.say("0. 返回主菜单")
            choice = self.ask("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_patterns()
            elif choice == "4":
                path = self.ask("请输入导出文件路径（默认 analysis_report.csv）: ").strip() or "analysis_report.csv"
                try:
                    count = self.analytics.export_report_csv(path, days=7)
                    self.say(f"导出成功，共 {count} 条记录，文件: {path}")
                except OSError as exc:
                    self.say(f"导出失败: {exc}")
            else:
                self.say("输入错误：请输入菜单中的编号。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        if not ranking:
            self.say("最近7天暂无对局数据。")
            return
        self.say("最近7天对局频次排行：")
        for i, (name, count) in enumerate(ranking, 1):
            self.say(f"{i}. {name} - {count} 局")

    def _show_win_rate(self):
        text = self.ask("请输入玩家ID: ").strip()
        if not text.isdigit() or self.players.get_player(int(text)) is None:
            self.say("玩家ID无效。")
            return
        pid = int(text)
        gt = self.ask("请输入对局类型 gomoku/xiangqi（留空表示全部）: ").strip().lower() or None
        if gt is not None and gt not in GAME_TYPES:
            self.say("对局类型无效。")
            return
        self.say(f"总胜率: {self.analytics.get_win_rate(pid, gt):.2%}")
        for period in ("weekly", "monthly"):
            stats = self.analytics.get_win_rate_by_period(pid, period, gt)
            label = "周" if period == "weekly" else "月"
            if not stats:
                self.say(f"按{label}统计: 暂无数据")
                continue
            self.say(f"按{label}统计:")
            for key, rate in stats.items():
                self.say(f"  {key}: {rate:.2%}")
        levels = self.analytics.get_win_rate_by_opponent_level(pid, gt)
        if levels:
            self.say("按对手水平统计:")
            for level, rate in levels.items():
                self.say(f"  {level}: {rate:.2%}")
        else:
            self.say("按对手水平统计: 暂无数据")

    def _show_patterns(self):
        patterns = self.analytics.get_opening_patterns(opening_moves=6, min_support=2, max_length=4)
        if patterns:
            self.say("高频开局序列模式（序列, 支持对局数）：")
            for pattern, support in patterns:
                self.say(f"  {' -> '.join(pattern)}  ({support})")
        else:
            self.say("暂无满足最小支持度的开局序列模式。")
        grid = self.analytics.get_opening_heatmap(opening_moves=10)
        self.say(self.analytics.render_heatmap(grid))

    # ------------------------------------------------------------------ configuration
    def config_menu(self):
        while True:
            self.say("")
            self.say("----- 系统配置 -----")
            self.say("1. 玩家管理")
            self.say("2. 棋盘显示样式切换")
            self.say("3. 清空全部数据")
            self.say("0. 返回主菜单")
            choice = self.ask("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._player_menu()
            elif choice == "2":
                self._style_menu()
            elif choice == "3":
                self._clear_all_data()
            else:
                self.say("输入错误：请输入菜单中的编号。")

    def _player_menu(self):
        while True:
            players = self.players.list_players()
            self.say("当前玩家：" + (", ".join(f"[{p.player_id}]{p.name}" for p in players) or "无"))
            self.say("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self.ask("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                name = self.ask("请输入玩家名称: ").strip()
                player = self.players.create_player(name)
                if player is None:
                    self.say("创建失败：名称为空、过长或已存在。")
                else:
                    self.say(f"创建成功，玩家ID: {player.player_id}")
            elif choice == "2":
                text = self.ask("请输入要删除的玩家ID: ").strip()
                if text.isdigit() and self.players.delete_player(int(text)):
                    self.say("删除成功。")
                else:
                    self.say("删除失败：玩家不存在或已有对局记录。")
            else:
                self.say("输入错误：请输入 0、1 或 2。")

    def _style_menu(self):
        self.say("棋盘样式：1. 紧凑模式  2. 标准模式  3. 扩展模式  0. 返回")
        choice = self.ask("请选择: ").strip()
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice == "0":
            return
        if choice in mapping and self.config.set_board_style(mapping[choice]):
            self.say(f"已切换为{STYLE_NAMES[mapping[choice]]}。")
        else:
            self.say("输入错误：请输入 0-3 之间的数字。")

    def _clear_all_data(self):
        confirm = self.ask("此操作将清空所有对局与玩家数据，输入 CLEAR 确认: ").strip()
        if confirm != "CLEAR":
            self.say("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_default()
        self.say("所有数据已清空，系统已恢复默认状态。")
