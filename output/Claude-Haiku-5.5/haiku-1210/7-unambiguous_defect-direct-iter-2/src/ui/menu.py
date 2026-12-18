"""Command line menus: main menu, battle flows, history, analysis and system configuration."""
from __future__ import annotations

import os
import time
from typing import List, Optional, Tuple

from data.analytics import AnalyticsCenter, OPENING_LENGTH
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def _fmt_time(ts) -> str:
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(int(ts)))


class MainMenu:
    """Top-level interactive controller for the whole application."""

    def __init__(self, db_manager, config_manager, player_manager: PlayerManager,
                 analytics: AnalyticsCenter, input_func=input, output_func=print) -> None:
        self.db = db_manager
        self.config = config_manager
        self.player_manager = player_manager
        self.analytics = analytics
        self.input_func = input_func
        self.output_func = output_func

    # ----------------------------------------------------------- primitives
    def say(self, message: str = "") -> None:
        self.output_func(message)

    def ask(self, prompt: str) -> str:
        return (self.input_func(prompt) or "").strip()

    def choose(self, title: str, options: List[Tuple[str, str]]) -> Optional[str]:
        self.say(title)
        for key, label in options:
            self.say(f"  {key}. {label}")
        answer = self.ask("请输入编号: ")
        if answer in {key for key, _ in options}:
            return answer
        self.say("输入无效，请输入列表中的编号。")
        return None

    # ------------------------------------------------------------ main loop
    def run(self) -> None:
        self.recover_interrupted_games()
        while True:
            self.show_main_menu()
            choice = self.ask("请输入功能编号: ")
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
                self.system_config()
            else:
                self.say("输入无效：请输入 1-5 之间的数字（或输入 c 进入系统配置）。")

    def show_main_menu(self) -> None:
        self.say("")
        self.say("=" * 50)
        self.say("      棋类对战与数据统计系统 / Board Game Battle System")
        self.say("=" * 50)
        self.say("  1. Start New Battle      开始新对局")
        self.say("  2. Continue Battle       继续对局")
        self.say("  3. View Historical Data  查看历史数据")
        self.say("  4. Data Analysis Center  数据分析中心")
        self.say("  5. Exit System           退出系统")
        self.say("  (输入 c 进入系统配置 / enter c for System Configuration)")

    # ---------------------------------------------------------- persistence
    def recover_interrupted_games(self) -> None:
        """Marks games left 'ongoing' by an abnormal exit as interrupted, using the move log."""
        state = self.config.load_battle_state()
        active_id = state.get("game_id") if state else None
        for row in self.db.list_ongoing_games():
            if row["game_id"] == active_id:
                continue
            moves = self.db.get_move_logs(row["game_id"])
            self.db.interrupt_game(row["game_id"], int(time.time()), len(moves), ";".join(moves))
            self.say(f"检测到异常中断的对局 #{row['game_id']}，已恢复 {len(moves)} 步记录并标记为中断。")

    def _interrupt_saved_battle(self) -> None:
        state = self.config.load_battle_state()
        if not state or state.get("game_id") is None:
            return
        moves = [str(m) for m in state.get("moves", [])]
        self.db.interrupt_game(state["game_id"], int(time.time()), len(moves), ";".join(moves))
        self.config.clear_battle_state()
        self.say(f"原未完成对局 #{state['game_id']} 已标记为中断。")

    # --------------------------------------------------------------- battles
    def select_player(self, title: str, exclude_id: Optional[int] = None) -> Optional[Player]:
        while True:
            players = self.player_manager.list_players()
            self.say(title)
            if not players:
                self.say("  (暂无玩家)")
            for player in players:
                self.say(f"  {player.player_id}. {player.name}")
            self.say("  n. 新建玩家    0. 返回")
            answer = self.ask("请输入玩家编号: ")
            if answer == "0":
                return None
            if answer.lower() == "n":
                player = self._create_player_interactive()
                if player is not None:
                    return player
                continue
            if answer.isdigit():
                target = int(answer)
                matched = [p for p in players if p.player_id == target]
                if not matched:
                    self.say("该编号不存在，请重新选择。")
                    continue
                if exclude_id is not None and target == exclude_id:
                    self.say("不能选择同一玩家作为对手，请重新选择。")
                    continue
                return matched[0]
            self.say("输入无效，请输入玩家编号、n 或 0。")

    def _create_player_interactive(self) -> Optional[Player]:
        name = self.ask("请输入新玩家名称(最多12个字符): ")
        player = self.player_manager.create_player(name)
        if player is None:
            self.say("创建失败：名称为空或过长、名称已存在，或玩家数量已达上限(20)。")
            return None
        self.say(f"玩家 {player.name} 创建成功 (编号 {player.player_id})。")
        return player

    def start_new_battle(self) -> None:
        choice = self.choose("请选择对局类型:", [("1", "五子棋 Gomoku"),
                                                ("2", "中国象棋 Xiangqi"),
                                                ("0", "返回")])
        if choice in (None, "0"):
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self.select_player("请选择玩家一（五子棋黑方 / 象棋红方，先手）:")
        if player1 is None:
            return
        player2 = self.select_player("请选择玩家二:", exclude_id=player1.player_id)
        if player2 is None:
            return
        self._interrupt_saved_battle()
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self.say(f"开始{GAME_LABELS[game_type]}对局: {player1.name} vs {player2.name}")
        self.play(game)

    def continue_battle(self) -> None:
        state = self.config.load_battle_state()
        if not state:
            self.say("当前没有未完成的对局。")
            return
        game_type = state.get("game_type")
        player1 = self.player_manager.get_player(state.get("player1_id"))
        player2 = self.player_manager.get_player(state.get("player2_id"))
        if game_type not in GAME_CLASSES or player1 is None or player2 is None:
            self.say("无法恢复对局：对局玩家信息缺失，已清除暂存记录。")
            self.config.clear_battle_state()
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.restore(state)
        self.say(f"已恢复{GAME_LABELS[game_type]}对局 #{game.game_id}，共 {len(game.moves)} 步。")
        self.play(game)

    def play(self, game) -> None:
        game.run(input_func=self.input_func, output_func=self.output_func)
        if game.finished:
            self.say("对局已结束并写入历史记录。")
        else:
            self.say("对局未结束，已保存到“继续对局”。")

    # --------------------------------------------------------------- history
    def view_history(self) -> None:
        games = self.db.list_games()
        if not games:
            self.say("暂无历史对局记录。")
            return
        names = self.db.get_player_names()
        self.say(f"{'ID':>4} {'类型':<8} {'玩家一':<10} {'玩家二':<10} {'开始时间':<17} "
                 f"{'结束时间':<17} {'步数':>5} {'胜者':<10} {'状态':<12}")
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] is not None else "-"
            self.say(f"{g['game_id']:>4} {GAME_LABELS.get(g['game_type'], g['game_type']):<8} "
                     f"{names.get(g['player1_id'], '?'):<10} {names.get(g['player2_id'], '?'):<10} "
                     f"{_fmt_time(g['start_time']):<17} {_fmt_time(g['end_time']):<17} "
                     f"{g['total_moves']:>5} {winner:<10} {g['status']:<12}")
        answer = self.ask("输入对局ID查看走法详情(回车返回): ")
        if not answer:
            return
        if not answer.isdigit():
            self.say("请输入数字形式的对局ID。")
            return
        game = self.db.get_game(int(answer))
        if game is None:
            self.say("未找到该对局。")
            return
        self.say(f"对局 #{game['game_id']} ({GAME_LABELS.get(game['game_type'], '')}) "
                 f"状态: {game['status']}, 总步数: {game['total_moves']}")
        moves = [m for m in game["move_sequence"].split(";") if m]
        for i in range(0, len(moves), 10):
            chunk = moves[i:i + 10]
            self.say("  " + "  ".join(f"{i + j + 1}.{m}" for j, m in enumerate(chunk)))

    # -------------------------------------------------------------- analysis
    def analysis_center(self) -> None:
        while True:
            choice = self.choose("=== 数据分析中心 ===", [
                ("1", "7日对局频次排名 (Activity Ranking)"),
                ("2", "胜率统计 (Win Rate)"),
                ("3", "对局行为分析: 高频走法 & 开局热力图"),
                ("4", "导出分析结果 (CSV)"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return
            if choice == "1":
                self.show_activity_ranking()
            elif choice == "2":
                self.show_win_rates()
            elif choice == "3":
                self.show_behavior_analysis()
            elif choice == "4":
                self.export_report()

    def show_activity_ranking(self) -> None:
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.say("近7天内暂无对局记录。")
            return
        self.say("近7天对局频次排名:")
        for i, (name, count) in enumerate(ranking, 1):
            self.say(f"  {i:>2}. {name:<12} {count} 场")

    def show_win_rates(self) -> None:
        player = self.select_player("请选择要统计胜率的玩家:")
        if player is None:
            return
        self.say(f"玩家 {player.name} 胜率统计:")
        for label, game_type in (("全部", None), ("五子棋", "gomoku"), ("中国象棋", "xiangqi")):
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            self.say(f"  {label}: {rate * 100:.1f}%")
        period = self.choose("按时间段统计:", [("1", "按周 weekly"), ("2", "按月 monthly"),
                                               ("0", "跳过")])
        if period in ("1", "2"):
            name = "weekly" if period == "1" else "monthly"
            rows = self.analytics.get_win_rate_by_period(player.player_id, name)
            if not rows:
                self.say("  暂无已完成对局。")
            for label, games, wins, rate in rows:
                self.say(f"  {label}: {wins}/{games} 胜 ({rate * 100:.1f}%)")
        self.say("按对手等级统计 (新手<5场, 进阶<15场, 高手>=15场):")
        for level, (games, wins, rate) in self.analytics.get_win_rate_by_opponent_level(
                player.player_id).items():
            self.say(f"  {level}: {wins}/{games} 胜 ({rate * 100:.1f}%)")

    def show_behavior_analysis(self) -> None:
        choice = self.choose("选择对局类型:", [("1", "五子棋"), ("2", "中国象棋"), ("0", "返回")])
        if choice in (None, "0"):
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        patterns = self.analytics.mine_frequent_sequences(game_type, min_support=2, max_len=4)
        if not patterns:
            self.say("暂无足够的已完成对局用于序列挖掘。")
        else:
            self.say(f"高频走法序列 (前{OPENING_LENGTH}手, 支持度>=2):")
            for pattern, support in patterns:
                self.say(f"  {' -> '.join(pattern):<30} 支持度 {support}")
        if game_type == "gomoku":
            self.say(self.analytics.render_heatmap(self.analytics.build_opening_heatmap()))

    def export_report(self) -> None:
        default_path = os.path.join(self.config.config_dir, "analysis_report.csv")
        path = self.ask(f"导出路径(回车使用默认 {default_path}): ") or default_path
        try:
            self.analytics.export_csv(path)
        except OSError as exc:
            self.say(f"导出失败: {exc}")
            return
        self.say(f"分析结果已导出到: {path}")

    # ------------------------------------------------------- system config
    def system_config(self) -> None:
        while True:
            choice = self.choose("=== 系统配置 ===", [
                ("1", "玩家管理"),
                ("2", "棋盘显示样式切换"),
                ("3", "清空全部系统数据"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return
            if choice == "1":
                self.manage_players()
            elif choice == "2":
                self.switch_display_style()
            elif choice == "3":
                self.clear_all_data()

    def manage_players(self) -> None:
        while True:
            players = self.player_manager.list_players()
            self.say(f"当前玩家 ({len(players)}/20):")
            for p in players:
                self.say(f"  {p.player_id}. {p.name}")
            choice = self.choose("玩家管理:", [("1", "创建玩家"), ("2", "删除玩家"), ("0", "返回")])
            if choice in (None, "0"):
                return
            if choice == "1":
                self._create_player_interactive()
            elif choice == "2":
                answer = self.ask("请输入要删除的玩家编号: ")
                if answer.isdigit() and self.player_manager.delete_player(int(answer)):
                    self.say("玩家已删除。")
                else:
                    self.say("删除失败：编号不存在。")

    def switch_display_style(self) -> None:
        current = self.config.get_display_style()
        self.say(f"当前棋盘显示样式: {STYLE_LABELS.get(current, current)}")
        choice = self.choose("选择棋盘显示样式:", [
            ("1", "紧凑 compact"), ("2", "标准 standard"), ("3", "扩展 expanded"), ("0", "返回"),
        ])
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice in mapping and mapping[choice] in DISPLAY_STYLES:
            self.config.set_display_style(mapping[choice])
            self.say(f"棋盘显示样式已切换为: {STYLE_LABELS[mapping[choice]]}")

    def clear_all_data(self) -> None:
        answer = self.ask("此操作将清空所有玩家、对局、日志与未完成对局，输入 YES 确认: ")
        if answer != "YES":
            self.say("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        self.say("系统数据已清空，恢复为默认状态。")
