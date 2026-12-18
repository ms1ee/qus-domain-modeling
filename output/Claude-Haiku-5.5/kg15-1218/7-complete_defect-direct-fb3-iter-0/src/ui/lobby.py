"""Command line lobby: main menu, battle selection, history, analysis and system configuration."""

import time

from data.analytics import AnalyticsCenter, render_heatmap
from game.base import BaseGame
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, BOARD_STYLE_NAMES

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
RESULT_LABELS = {"win": "胜负已分", "draw": "和棋", "unfinished": "未完成"}


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class Lobby:
    def __init__(self, db_manager, config_manager, input_func=input, output_func=print):
        self.db = db_manager
        self.config = config_manager
        self.input = input_func
        self.output = output_func
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    def say(self, text=""):
        self.output(text)

    def ask(self, prompt):
        return (self.input(prompt) or "").strip()

    # ----- main menu -----
    def run(self):
        self.say("=" * 44)
        self.say("        棋类对战与数据统计系统")
        self.say("=" * 44)
        unfinished = self.db.list_games(status="unfinished")
        if unfinished:
            self.say(f"检测到 {len(unfinished)} 局未完成的对局，可选择 [2] 继续对局。")
        while True:
            self._print_main_menu()
            choice = self.ask("请输入选项编号: ")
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
                return
            elif choice.lower() == "c":
                self.config_center()
            else:
                self.say("输入错误：请输入 1-5 之间的数字（输入 c 进入系统配置）。")

    def _print_main_menu(self):
        self.say("")
        self.say("主菜单")
        self.say("  1. 开始新对局 (Start New Battle)")
        self.say("  2. 继续对局 (Continue Battle)")
        self.say("  3. 查看历史数据 (View Historical Data)")
        self.say("  4. 数据分析中心 (Data Analysis Center)")
        self.say("  5. 退出系统 (Exit System)")
        self.say("  c. 系统配置 (System Configuration)")

    # ----- battles -----
    def _build_game(self, game_type, player1, player2):
        return GAME_CLASSES[game_type](player1, player2, self.db, self.config)

    def _run_game(self, game):
        result = game.run(self.input, self.output)
        if result == "suspended":
            self.say("对局已暂存，可在主菜单选择 [2] 继续对局。")

    def _choose_game_type(self):
        self.say("")
        self.say("请选择棋类:")
        self.say("  1. 五子棋")
        self.say("  2. 中国象棋")
        while True:
            choice = self.ask("输入编号（回车取消）: ")
            if not choice:
                return None
            if choice == "1":
                return "gomoku"
            if choice == "2":
                return "xiangqi"
            self.say("输入无效，请输入 1 或 2。")

    def _choose_player(self, prompt, exclude_id=None):
        while True:
            players = self.players.list_players()
            self.say("")
            self.say(prompt)
            if players:
                for player in players:
                    self.say(f"  [{player.player_id}] {player.name}")
            else:
                self.say("  (暂无玩家)")
            text = self.ask("输入玩家ID选择；输入 n 新建玩家；回车取消: ")
            if not text:
                return None
            if text.lower() == "n":
                name = self.ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self.say("创建失败：名称不能为空、不能超过20个字符且不能重复。")
                    continue
                self.say(f"已创建玩家 {player.name} (ID {player.player_id})")
                return player
            if text.isdigit():
                player = self.players.get_player(int(text))
                if player is None:
                    self.say("该玩家ID不存在，请重新输入。")
                    continue
                if player.player_id == exclude_id:
                    self.say("两位玩家不能是同一人，请重新选择。")
                    continue
                return player
            self.say("输入无效，请输入玩家ID或 n。")

    def start_new_battle(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        first = self._choose_player("请选择玩家一（先手）")
        if first is None:
            return
        second = self._choose_player("请选择玩家二", exclude_id=first.player_id)
        if second is None:
            return
        game = self._build_game(game_type, first, second)
        self.say(f"对局开始：{GAME_LABELS[game_type]}  {first.name} vs {second.name}")
        self._run_game(game)

    def continue_battle(self):
        records = self.db.list_games(status="unfinished")
        if not records:
            self.say("没有未完成的对局。")
            return
        names = self._player_names()
        self.say("")
        self.say("未完成的对局:")
        for rec in records:
            self.say(
                f"  [{rec['game_id']}] {GAME_LABELS.get(rec['game_type'], rec['game_type'])} "
                f"{names.get(rec['player1_id'], '?')} vs {names.get(rec['player2_id'], '?')} "
                f"开始于 {format_time(rec['start_time'])} 已走 {rec['total_moves']} 手"
            )
        text = self.ask("请选择要继续的对局编号（回车取消）: ")
        if not text:
            return
        record = next((r for r in records if str(r["game_id"]) == text), None)
        if record is None:
            self.say("输入无效：没有该编号的未完成对局。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            self.say("对局玩家数据缺失，无法恢复该对局。")
            return
        game = self._build_game(record["game_type"], player1, player2)
        tokens = BaseGame.deserialize_moves(record["move_sequence"])
        try:
            game.restore(record["game_id"], tokens)
        except ValueError as exc:
            self.say(f"对局数据损坏，无法恢复: {exc}")
            return
        self.say(f"已恢复对局 [{record['game_id']}]，共 {len(tokens)} 手。")
        self._run_game(game)

    # ----- history -----
    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def view_history(self):
        games = self.db.list_games()
        if not games:
            self.say("暂无历史对局数据。")
            return
        names = self._player_names()
        self.say("")
        self.say("历史对局列表:")
        self.say(f"{'ID':>4}  {'类型':<8}{'玩家1':<12}{'玩家2':<12}{'开始时间':<18}"
                 f"{'结束时间':<18}{'步数':>6}  结果")
        for g in games:
            if g["winner_id"] is not None:
                result = f"胜者: {names.get(g['winner_id'], '?')}"
            else:
                result = RESULT_LABELS.get(g["result"], g["result"])
            self.say(
                f"{g['game_id']:>4}  {GAME_LABELS.get(g['game_type'], g['game_type']):<8}"
                f"{names.get(g['player1_id'], '?'):<12}{names.get(g['player2_id'], '?'):<12}"
                f"{format_time(g['start_time']):<18}{format_time(g['end_time']):<18}"
                f"{g['total_moves']:>6}  {result}"
            )

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            self.say("")
            self.say("数据分析中心")
            self.say("  1. 7日对战频率排行")
            self.say("  2. 玩家胜率统计（按棋类）")
            self.say("  3. 玩家胜率统计（按周/月）")
            self.say("  4. 玩家胜率统计（按对手等级）")
            self.say("  5. 高频开局走法序列")
            self.say("  6. 开局热力图")
            self.say("  7. 导出分析结果 (CSV)")
            self.say("  0. 返回主菜单")
            choice = self.ask("请输入选项编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_period_win_rates()
            elif choice == "4":
                self._show_level_win_rates()
            elif choice == "5":
                self._show_opening_patterns()
            elif choice == "6":
                self._show_heatmap()
            elif choice == "7":
                self._export_csv()
            else:
                self.say("输入错误：请输入 0-7 之间的数字。")

    def _choose_stat_player(self):
        players = self.players.list_players()
        if not players:
            self.say("暂无玩家。")
            return None
        self.say("玩家列表:")
        for player in players:
            self.say(f"  [{player.player_id}] {player.name}")
        text = self.ask("请输入玩家ID（回车取消）: ")
        if not text:
            return None
        player = self.players.get_player(int(text)) if text.isdigit() else None
        if player is None:
            self.say("玩家ID无效。")
        return player

    def _choose_game_type_optional(self):
        self.say("棋类: 1. 五子棋  2. 中国象棋  0. 全部")
        choice = self.ask("请选择: ")
        return {"1": "gomoku", "2": "xiangqi"}.get(choice)

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.say("最近7天没有对战记录。")
            return
        self.say("最近7天对战频率排行:")
        for rank, (name, count) in enumerate(ranking, 1):
            self.say(f"  {rank:>2}. {name:<14} {count} 局")

    def _show_win_rates(self):
        player = self._choose_stat_player()
        if player is None:
            return
        self.say(f"{player.name} 的胜率:")
        self.say(f"  全部: {self.analytics.get_win_rate(player.player_id):.2%}")
        self.say(f"  五子棋: {self.analytics.get_win_rate(player.player_id, 'gomoku'):.2%}")
        self.say(f"  中国象棋: {self.analytics.get_win_rate(player.player_id, 'xiangqi'):.2%}")

    def _show_period_win_rates(self):
        player = self._choose_stat_player()
        if player is None:
            return
        period = self.ask("统计周期: 1. 每周  2. 每月: ")
        period_name = {"1": "weekly", "2": "monthly"}.get(period)
        if period_name is None:
            self.say("输入无效。")
            return
        rows = self.analytics.get_win_rate_by_period(player.player_id, period_name)
        if not rows:
            self.say("该玩家暂无已完成的对局。")
            return
        for label, games, rate in rows:
            self.say(f"  {label}: {games} 局, 胜率 {rate:.2%}")

    def _show_level_win_rates(self):
        player = self._choose_stat_player()
        if player is None:
            return
        labels = {"novice": "新手对手", "intermediate": "中级对手", "expert": "高手对手"}
        result = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        for level, info in result.items():
            self.say(f"  {labels[level]}: {info['games']} 局, 胜率 {info['win_rate']:.2%}")

    def _show_opening_patterns(self):
        game_type = self.ask("棋类: 1. 五子棋  2. 中国象棋: ")
        mapping = {"1": "gomoku", "2": "xiangqi"}
        if game_type not in mapping:
            self.say("输入无效。")
            return
        patterns = self.analytics.get_opening_patterns(mapping[game_type])
        if not patterns:
            self.say("未发现满足支持度阈值的高频开局序列。")
            return
        self.say("高频开局序列（前15项）:")
        for pattern, support in patterns[:15]:
            self.say(f"  {' -> '.join(pattern)}  (出现 {support} 次)")

    def _show_heatmap(self):
        game_type = self.ask("棋类: 1. 五子棋  2. 中国象棋: ")
        mapping = {"1": "gomoku", "2": "xiangqi"}
        if game_type not in mapping:
            self.say("输入无效。")
            return
        grid = self.analytics.get_opening_heatmap(mapping[game_type])
        self.say(render_heatmap(mapping[game_type], grid))

    def _export_csv(self):
        path = self.ask("请输入导出文件路径（默认 battle_report.csv）: ") or "battle_report.csv"
        try:
            count = self.analytics.export_csv(path, days=7)
        except OSError as exc:
            self.say(f"导出失败: {exc}")
            return
        self.say(f"已导出 {count} 行数据到 {path}")

    # ----- system configuration -----
    def config_center(self):
        while True:
            style = BOARD_STYLE_NAMES.get(self.config.board_style, self.config.board_style)
            self.say("")
            self.say("系统配置")
            self.say(f"  1. 切换棋盘显示样式（当前: {style}）")
            self.say("  2. 玩家管理")
            self.say("  3. 清空所有数据（恢复默认状态）")
            self.say("  0. 返回主菜单")
            choice = self.ask("请输入选项编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._switch_style()
            elif choice == "2":
                self._manage_players()
            elif choice == "3":
                self._clear_all()
            else:
                self.say("输入错误：请输入 0-3 之间的数字。")

    def _switch_style(self):
        self.say("棋盘显示样式:")
        for index, style in enumerate(BOARD_STYLES, 1):
            self.say(f"  {index}. {BOARD_STYLE_NAMES[style]}")
        choice = self.ask("请选择: ")
        if choice.isdigit() and 1 <= int(choice) <= len(BOARD_STYLES):
            self.config.board_style = BOARD_STYLES[int(choice) - 1]
            self.say("棋盘显示样式已切换。")
        else:
            self.say("输入无效。")

    def _manage_players(self):
        while True:
            self.say("玩家管理")
            self.say("  1. 查看玩家")
            self.say("  2. 创建玩家")
            self.say("  3. 删除玩家")
            self.say("  0. 返回")
            choice = self.ask("请输入选项编号: ")
            if choice == "0":
                return
            if choice == "1":
                players = self.players.list_players()
                if not players:
                    self.say("暂无玩家。")
                for player in players:
                    self.say(f"  [{player.player_id}] {player.name}")
            elif choice == "2":
                name = self.ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self.say("创建失败：名称不能为空、不能超过20个字符且不能重复。")
                else:
                    self.say(f"已创建玩家 {player.name} (ID {player.player_id})")
            elif choice == "3":
                text = self.ask("请输入要删除的玩家ID: ")
                if text.isdigit() and self.players.delete_player(int(text)):
                    self.say("玩家已删除。")
                else:
                    self.say("删除失败：玩家ID不存在或输入无效。")
            else:
                self.say("输入错误：请输入 0-3 之间的数字。")

    def _clear_all(self):
        confirm = self.ask("此操作将删除所有对局与玩家数据并恢复默认设置，请输入 YES 确认: ")
        if confirm != "YES":
            self.say("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        self.say("所有数据已清空，系统已恢复默认状态。")
