"""扫雷界面层：pygame 渲染与鼠标 / 键盘交互。

本模块只读取 Game 的状态并绘制，不实现任何游戏规则；
规则全部位于 src/game 中，便于单独测试。
"""

import array
import io
import math
import os
import wave
from pathlib import Path

import pygame

from src.game import CellState, Game, GameState, ScoreStore

# ---------------- 难度与布局常量 ----------------
# (名称, 行, 列, 雷数)
DIFFICULTIES = (
    ("初级", 10, 10, 15),
    ("中级", 16, 16, 40),
    ("高级", 16, 30, 99),
)
DEFAULT_LEVEL = 0

CELL_SIZE_MAX = 40       # 单格最大边长（像素），大盘面会自动缩小
MAX_BOARD_WIDTH = 960    # 棋盘最大宽度，避免高级难度超出屏幕
MAX_BOARD_HEIGHT = 520   # 棋盘最大高度，保证窗口高度留在屏幕内
MARGIN = 12              # 窗口四周留白
HEADER_HEIGHT = 64       # 顶部状态栏高度
GAP = 10                 # 区块间距
DIFF_BAR_TOP_GAP = 8     # 状态栏与难度栏间距
DIFF_BUTTON_WIDTH = 84   # 难度按钮宽度
DIFF_BUTTON_HEIGHT = 30  # 难度按钮高度
DIFF_BUTTON_GAP = 8      # 难度按钮间距
FOOTER_HEIGHT = 46       # 底部两行提示区高度
FACE_SIZE = 48           # 笑脸按钮边长
DOUBLE_CLICK_MS = 350    # 双击判定阈值（毫秒）

# 配色
COLOR_BG = (237, 241, 246)
COLOR_PANEL = (255, 255, 255)
COLOR_BORDER = (211, 219, 229)
COLOR_TEXT = (31, 41, 55)
COLOR_MUTED = (122, 134, 150)
COLOR_COUNTER_BG = (32, 37, 45)
COLOR_COUNTER_TEXT = (255, 99, 99)

COLOR_COVERED = (175, 190, 206)
COLOR_COVERED_BORDER = (144, 161, 180)
COLOR_REVEALED = (231, 236, 242)
COLOR_MINE_BG = (244, 190, 190)
COLOR_MINE = (38, 42, 50)
COLOR_FLAG = (214, 60, 60)
COLOR_WRONG = (205, 48, 48)
COLOR_FACE = (255, 255, 255)
COLOR_WIN = (34, 139, 88)
COLOR_ACCENT = (59, 130, 246)
COLOR_OVERLAY = (20, 28, 40, 150)

NUMBER_COLORS = {
    1: (40, 96, 190),
    2: (46, 125, 82),
    3: (196, 72, 63),
    4: (88, 72, 152),
    5: (158, 96, 48),
    6: (88, 114, 146),
    7: (56, 60, 68),
    8: (118, 128, 140),
}


def _enable_dpi_awareness() -> None:
    """Windows 高 DPI 下按物理像素渲染，避免系统缩放把文字拉糊。

    非 Windows 或调用失败时静默跳过。
    """
    try:
        import ctypes
    except ImportError:
        return
    if not hasattr(ctypes, "windll"):
        return

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # 按显示器 DPI 感知
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def _load_font(size: int, bold: bool = False, mono: bool = False) -> pygame.font.Font:
    """从系统字体文件加载字体。

    直接指定字体文件而不使用 SysFont：pygame 2.6 的 SysFont 在部分
    Windows 环境枚举字体注册表时会报错。中文优先微软雅黑 / 黑体。
    """
    font_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    if mono:
        candidates = ("consolab.ttf", "consola.ttf", "cour.ttf", "msyhbd.ttc", "msyh.ttc")
    elif bold:
        candidates = ("msyhbd.ttc", "msyh.ttc", "simhei.ttf", "arialbd.ttf", "arial.ttf")
    else:
        candidates = ("msyh.ttc", "simhei.ttf", "segoeui.ttf", "arial.ttf")

    for name in candidates:
        path = font_dir / name
        if path.exists():
            return pygame.font.Font(str(path), size)

    # 兜底：pygame 内置字体（无中文字形，仅保证不崩溃）
    return pygame.font.Font(None, size)


def _tone_wav(freq: float, duration_ms: int, volume: float = 0.3, rate: int = 22050) -> io.BytesIO:
    """合成一段带淡入淡出的正弦波 WAV，返回内存文件对象。"""
    frames = max(1, rate * duration_ms // 1000)
    fade = max(1, rate // 250)  # 约 4ms 的淡入淡出，避免爆音
    samples = array.array("h")
    for i in range(frames):
        envelope = min(1.0, i / fade, (frames - 1 - i) / fade)
        value = int(volume * 32767 * math.sin(2 * math.pi * freq * i / rate) * envelope)
        samples.append(value)

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(samples.tobytes())
    buffer.seek(0)
    return buffer


class SoundKit:
    """合成并播放提示音；没有音频设备时自动静默，不影响游戏。"""

    def __init__(self) -> None:
        self.enabled = False
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
            self.reveal = pygame.mixer.Sound(file=_tone_wav(880, 24, 0.16))
            self.flag = pygame.mixer.Sound(file=_tone_wav(620, 30, 0.18))
            self.win = pygame.mixer.Sound(file=_tone_wav(1318, 120, 0.22))
            self.lose = pygame.mixer.Sound(file=_tone_wav(196, 180, 0.25))
            self.enabled = True
        except (pygame.error, OSError, ValueError):
            self.enabled = False

    def play(self, name: str) -> None:
        """播放指定音效；未启用时静默。"""
        if self.enabled:
            getattr(self, name).play()


class Timer:
    """游戏计时器：首次揭开后开始，分出胜负时定格。"""

    def __init__(self) -> None:
        self._started_at: int | None = None
        self._stopped_at: int | None = None

    @property
    def running(self) -> bool:
        """是否正在计时。"""
        return self._started_at is not None and self._stopped_at is None

    def start(self, now_ms: int) -> None:
        """首次揭开时调用；重复调用不会重置起点。"""
        if self._started_at is None and self._stopped_at is None:
            self._started_at = now_ms

    def stop(self, now_ms: int) -> None:
        """游戏结束时定格时间。"""
        if self.running:
            self._stopped_at = now_ms

    def reset(self) -> None:
        """重开时清零。"""
        self._started_at = None
        self._stopped_at = None

    def seconds(self, now_ms: int) -> int:
        """已用秒数，上限 999（与三位数字显示匹配）。"""
        if self._started_at is None:
            return 0
        end = self._stopped_at if self._stopped_at is not None else now_ms
        return min(999, max(0, end - self._started_at) // 1000)


class MinesweeperUI:
    """扫雷主界面：持有 Game 与 Timer，负责事件分发和每帧绘制。"""

    def __init__(self, level: int = DEFAULT_LEVEL) -> None:
        _enable_dpi_awareness()
        pygame.init()
        self.clock = pygame.time.Clock()

        self.font_counter = _load_font(24, bold=True, mono=True)
        self.font_label = _load_font(12)
        self.font_number = _load_font(18, bold=True)
        self.font_hint = _load_font(14)
        self.font_small = _load_font(12)

        self.level = level
        self._apply_level()
        self.screen = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption("扫雷 - Python 课程作业")

        self.game = Game(self.rows, self.cols, self.mine_count)
        self.timer = Timer()
        self.sound = SoundKit()
        self.scores = ScoreStore()
        self.running = True

        self.show_scores = False            # 是否显示排行榜面板
        self._last_rank: int | None = None  # 本局胜利的排名，用于页脚文案
        self._last_click_cell: tuple[int, int] | None = None
        self._last_click_ms = 0

    # ---------------- 难度与布局 ----------------

    def _apply_level(self) -> None:
        """按当前难度计算棋盘尺寸、窗口尺寸等布局参数。"""
        self.level_name, self.rows, self.cols, self.mine_count = DIFFICULTIES[self.level]
        # 格子尽量大，同时保证棋盘不超出屏幕
        self.cell_size = min(
            CELL_SIZE_MAX,
            MAX_BOARD_WIDTH // self.cols,
            MAX_BOARD_HEIGHT // self.rows,
        )
        self.board_width = self.cols * self.cell_size
        self.board_height = self.rows * self.cell_size
        self.difficulty_top = MARGIN + HEADER_HEIGHT + DIFF_BAR_TOP_GAP
        self.board_top = self.difficulty_top + DIFF_BUTTON_HEIGHT + GAP
        self.width = MARGIN * 2 + self.board_width
        self.height = self.board_top + self.board_height + FOOTER_HEIGHT

    def set_difficulty(self, index: int) -> None:
        """切换难度：重算布局、重建窗口并重新开局。"""
        if not 0 <= index < len(DIFFICULTIES):
            return
        self.level = index
        self._apply_level()
        self.screen = pygame.display.set_mode((self.width, self.height))
        self.restart()

    def restart(self) -> None:
        """重新开一局：按当前难度重建棋盘并清零计时。"""
        self.game = Game(self.rows, self.cols, self.mine_count)
        self.timer.reset()
        self.show_scores = False
        self._last_rank = None
        self._last_click_cell = None

    # ---------------- 主循环 ----------------

    def run(self) -> None:
        """事件循环：60 FPS，全量重绘。"""
        while self.running:
            for event in pygame.event.get():
                self.handle_event(event)
            self.draw(pygame.time.get_ticks())
            pygame.display.flip()
            self.clock.tick(60)
        pygame.quit()

    def handle_event(self, event: pygame.event.Event) -> None:
        """处理退出、快捷键与鼠标点击。"""
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if self.show_scores:
                    self.show_scores = False
                else:
                    self.running = False
            elif event.key == pygame.K_r:
                self.restart()
            elif event.key == pygame.K_l:
                self.show_scores = not self.show_scores
            elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                self.set_difficulty(event.key - pygame.K_1)
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 1:
                self._on_left_click(event.pos)
            elif event.button == 3:
                self._on_right_click(event.pos)

    # ---------------- 鼠标逻辑 ----------------

    def _on_left_click(self, pos: tuple[int, int]) -> None:
        """左键：关闭排行榜、难度按钮、笑脸重开、单击揭开、双击数字格展开。"""
        if self.show_scores:
            self.show_scores = False
            return

        if self._face_rect().collidepoint(pos):
            self.restart()
            return

        difficulty = self._difficulty_at(pos)
        if difficulty is not None:
            self.set_difficulty(difficulty)
            return

        cell = self._cell_at(pos)
        if cell is None:
            return

        now = pygame.time.get_ticks()
        is_double_click = (
            self._last_click_cell == cell
            and now - self._last_click_ms <= DOUBLE_CLICK_MS
        )

        if is_double_click:
            result = self.game.chord(*cell)
            self._last_click_cell = None
        else:
            result = self.game.reveal(*cell)
            self._last_click_cell = cell
            self._last_click_ms = now

        if self.game.state is GameState.PLAYING:
            self.timer.start(now)           # 首击后开始计时
        if self.game.is_over:
            self.timer.stop(now)            # 胜 / 负立即定格
            if self.game.state is GameState.WON:
                # 胜利时写入排行榜，记下本局名次供页脚展示
                self._last_rank = self.scores.add(self.level, self.timer.seconds(now))
            self.sound.play(
                "lose" if self.game.state is GameState.LOST else "win"
            )
        elif result.revealed:
            self.sound.play("reveal")

    def _on_right_click(self, pos: tuple[int, int]) -> None:
        """右键：在未揭开的格子上插旗 / 取消旗。"""
        if self.show_scores:
            return
        cell = self._cell_at(pos)
        if cell is None:
            return
        if self.game.toggle_flag(*cell):
            self.sound.play("flag")
            self._last_click_cell = None   # 插旗后避免把下一次左键误判为双击

    def _cell_at(self, pos: tuple[int, int]) -> tuple[int, int] | None:
        """像素坐标 -> (行, 列)；点击棋盘外返回 None。"""
        if not self._board_rect().collidepoint(pos):
            return None
        col = (pos[0] - MARGIN) // self.cell_size
        row = (pos[1] - self.board_top) // self.cell_size
        return row, col

    # ---------------- 区域计算 ----------------

    def _board_rect(self) -> pygame.Rect:
        return pygame.Rect(MARGIN, self.board_top, self.board_width, self.board_height)

    def _face_rect(self) -> pygame.Rect:
        """状态栏中间的重开按钮（笑脸）。"""
        return pygame.Rect(
            self.width // 2 - FACE_SIZE // 2,
            MARGIN + (HEADER_HEIGHT - FACE_SIZE) // 2,
            FACE_SIZE,
            FACE_SIZE,
        )

    def _difficulty_rects(self) -> list[pygame.Rect]:
        """难度选择栏的三个按钮，整体水平居中。"""
        total = (
            DIFF_BUTTON_WIDTH * len(DIFFICULTIES)
            + DIFF_BUTTON_GAP * (len(DIFFICULTIES) - 1)
        )
        left = (self.width - total) // 2
        return [
            pygame.Rect(
                left + index * (DIFF_BUTTON_WIDTH + DIFF_BUTTON_GAP),
                self.difficulty_top,
                DIFF_BUTTON_WIDTH,
                DIFF_BUTTON_HEIGHT,
            )
            for index in range(len(DIFFICULTIES))
        ]

    def _difficulty_at(self, pos: tuple[int, int]) -> int | None:
        """点击难度按钮时返回难度下标，否则返回 None。"""
        for index, rect in enumerate(self._difficulty_rects()):
            if rect.collidepoint(pos):
                return index
        return None

    # ---------------- 绘制 ----------------

    def draw(self, now_ms: int) -> None:
        """绘制整帧：背景、状态栏、难度栏、棋盘、底部提示、排行榜。"""
        self.screen.fill(COLOR_BG)
        self._draw_header(now_ms)
        self._draw_difficulty_bar()
        self._draw_board()
        self._draw_footer()
        if self.show_scores:
            self._draw_scores_overlay()

    def _draw_difficulty_bar(self) -> None:
        """难度选择栏：当前难度高亮，其余为白底描边按钮。"""
        for index, rect in enumerate(self._difficulty_rects()):
            active = index == self.level
            pygame.draw.rect(
                self.screen,
                COLOR_ACCENT if active else COLOR_PANEL,
                rect,
                border_radius=15,
            )
            if not active:
                pygame.draw.rect(
                    self.screen, COLOR_BORDER, rect, width=1, border_radius=15
                )
            text = self.font_small.render(
                f"{index + 1} {DIFFICULTIES[index][0]}",
                True,
                (255, 255, 255) if active else COLOR_MUTED,
            )
            self.screen.blit(text, text.get_rect(center=rect.center))

    def _draw_header(self, now_ms: int) -> None:
        """顶部状态栏：剩余雷数 / 重开笑脸 / 计时。"""
        panel = pygame.Rect(MARGIN, MARGIN, self.width - MARGIN * 2, HEADER_HEIGHT)
        pygame.draw.rect(self.screen, COLOR_PANEL, panel, border_radius=10)
        pygame.draw.rect(self.screen, COLOR_BORDER, panel, width=1, border_radius=10)

        box_w, box_h = 110, 52
        box_y = MARGIN + (HEADER_HEIGHT - box_h) // 2

        self._draw_counter(
            pygame.Rect(MARGIN + 10, box_y, box_w, box_h),
            "剩余雷数",
            self.game.remaining_mines,
        )
        self._draw_counter(
            pygame.Rect(self.width - MARGIN - 10 - box_w, box_y, box_w, box_h),
            "用时",
            self.timer.seconds(now_ms),
        )
        self._draw_face(self._face_rect())

    def _draw_counter(self, rect: pygame.Rect, label: str, value: int) -> None:
        """深色数字面板：上方小标签，下方三位补零数字。"""
        pygame.draw.rect(self.screen, COLOR_COUNTER_BG, rect, border_radius=8)

        label_surface = self.font_label.render(label, True, (158, 169, 184))
        self.screen.blit(label_surface, (rect.x + 10, rect.y + 6))

        # 负数显示为 -01 形式，保持三位宽度
        digits = self.font_counter.render(f"{value:03d}", True, COLOR_COUNTER_TEXT)
        self.screen.blit(digits, (rect.right - 10 - digits.get_width(), rect.y + 22))

    def _draw_face(self, rect: pygame.Rect) -> None:
        """笑脸按钮：进行中微笑、胜利戴墨镜、失败 X 眼。"""
        pygame.draw.rect(self.screen, COLOR_FACE, rect, border_radius=10)
        pygame.draw.rect(self.screen, COLOR_BORDER, rect, width=1, border_radius=10)

        cx, cy = rect.center
        eye_dx, eye_y = 9, -7

        if self.game.state is GameState.LOST:
            # X 形眼睛 + 向下的嘴
            for dx in (-eye_dx, eye_dx):
                pygame.draw.line(
                    self.screen, COLOR_TEXT,
                    (cx + dx - 3, eye_y + cy - 3), (cx + dx + 3, eye_y + cy + 3), 2,
                )
                pygame.draw.line(
                    self.screen, COLOR_TEXT,
                    (cx + dx - 3, eye_y + cy + 3), (cx + dx + 3, eye_y + cy - 3), 2,
                )
            pygame.draw.lines(
                self.screen, COLOR_TEXT, False,
                [(cx - 8, cy + 10), (cx, cy + 5), (cx + 8, cy + 10)], 2,
            )
        elif self.game.state is GameState.WON:
            # 墨镜 + 微笑
            pygame.draw.rect(
                self.screen, COLOR_TEXT, pygame.Rect(cx - 17, cy - 11, 14, 8), border_radius=3
            )
            pygame.draw.rect(
                self.screen, COLOR_TEXT, pygame.Rect(cx + 3, cy - 11, 14, 8), border_radius=3
            )
            pygame.draw.line(self.screen, COLOR_TEXT, (cx - 3, cy - 7), (cx + 3, cy - 7), 2)
            pygame.draw.lines(
                self.screen, COLOR_TEXT, False,
                [(cx - 9, cy + 6), (cx, cy + 10), (cx + 9, cy + 6)], 2,
            )
        else:
            # 圆点眼睛 + 微笑
            pygame.draw.circle(self.screen, COLOR_TEXT, (cx - eye_dx, cy + eye_y), 3)
            pygame.draw.circle(self.screen, COLOR_TEXT, (cx + eye_dx, cy + eye_y), 3)
            pygame.draw.lines(
                self.screen, COLOR_TEXT, False,
                [(cx - 9, cy + 6), (cx, cy + 10), (cx + 9, cy + 6)], 2,
            )

    def _draw_board(self) -> None:
        """逐格绘制棋盘。"""
        pygame.draw.rect(self.screen, (205, 213, 223), self._board_rect(), border_radius=8)

        for row in range(self.rows):
            for col in range(self.cols):
                rect = pygame.Rect(
                    MARGIN + col * self.cell_size + 1,
                    self.board_top + row * self.cell_size + 1,
                    self.cell_size - 2,
                    self.cell_size - 2,
                )
                self._draw_cell(rect, row, col)

    def _draw_cell(self, rect: pygame.Rect, row: int, col: int) -> None:
        """按格子状态选择画法：揭开 / 旗子 / 未揭开 / 失败后的雷。"""
        cell = self.game.board.cell(row, col)
        lost = self.game.state is GameState.LOST

        # 失败后：所有地雷都要露出来（踩中的那颗用红底强调）
        if lost and cell.is_mine:
            bg = COLOR_MINE_BG if cell.state is CellState.REVEALED else COLOR_REVEALED
            pygame.draw.rect(self.screen, bg, rect, border_radius=4)
            self._draw_mine(rect)
            return

        if cell.state is CellState.REVEALED:
            pygame.draw.rect(self.screen, COLOR_REVEALED, rect, border_radius=4)
            if cell.adjacent > 0:
                text = self.font_number.render(
                    str(cell.adjacent), True, NUMBER_COLORS[cell.adjacent]
                )
                self.screen.blit(text, text.get_rect(center=rect.center))
            return

        # 未揭开 / 已插旗：凸起的灰色方块
        pygame.draw.rect(self.screen, COLOR_COVERED, rect, border_radius=4)
        pygame.draw.rect(self.screen, COLOR_COVERED_BORDER, rect, width=1, border_radius=4)
        pygame.draw.line(
            self.screen, (214, 224, 234),
            (rect.x + 2, rect.y + 2), (rect.right - 3, rect.y + 2),
        )

        if cell.state is CellState.FLAGGED:
            self._draw_flag(rect)
            # 失败后：插错位置的旗子打叉
            if lost and not cell.is_mine:
                pygame.draw.line(
                    self.screen, COLOR_WRONG,
                    (rect.x + 6, rect.y + 6), (rect.right - 6, rect.bottom - 6), 2,
                )
                pygame.draw.line(
                    self.screen, COLOR_WRONG,
                    (rect.right - 6, rect.y + 6), (rect.x + 6, rect.bottom - 6), 2,
                )

    def _draw_mine(self, rect: pygame.Rect) -> None:
        """画地雷：圆球 + 四个短刺 + 高光。"""
        cx, cy = rect.center
        radius = int(self.cell_size * 0.26)
        pygame.draw.circle(self.screen, COLOR_MINE, (cx, cy), radius)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            start = (cx + dx * radius, cy + dy * radius)
            end = (cx + dx * (radius + 5), cy + dy * (radius + 5))
            pygame.draw.line(self.screen, COLOR_MINE, start, end, 2)
        pygame.draw.circle(
            self.screen, (255, 255, 255),
            (cx - radius // 3, cy - radius // 3), max(2, radius // 3),
        )

    def _draw_flag(self, rect: pygame.Rect) -> None:
        """画旗子：旗杆 + 红色三角 + 底座。"""
        cx, cy = rect.center
        pygame.draw.line(self.screen, (96, 104, 118), (cx, cy + 10), (cx, cy - 10), 2)
        pygame.draw.polygon(
            self.screen, COLOR_FLAG,
            [(cx + 1, cy - 10), (cx + 1, cy - 1), (cx + 10, cy - 6)],
        )
        pygame.draw.rect(
            self.screen, (110, 118, 132), pygame.Rect(cx - 8, cy + 10, 16, 3)
        )

    def _draw_footer(self) -> None:
        """底部提示：结束时显示结果，进行中显示操作说明与当前难度。"""
        footer_top = self.board_top + self.board_height

        if self.game.state is GameState.WON:
            seconds = self.timer.seconds(pygame.time.get_ticks())
            if self._last_rank is None:
                record = "未进前 5"
            elif self._last_rank == 1:
                record = "新纪录"
            else:
                record = f"第 {self._last_rank} 名"
            message = f"胜利！{seconds} 秒 · {record} · 点击笑脸或按 R 再来一局"
            text = self.font_hint.render(message, True, COLOR_WIN)
            self.screen.blit(text, (self.width // 2 - text.get_width() // 2, footer_top + 13))
            return

        if self.game.state is GameState.LOST:
            message = "踩雷了，点击笑脸或按 R 重新开始"
            text = self.font_hint.render(message, True, COLOR_WRONG)
            self.screen.blit(text, (self.width // 2 - text.get_width() // 2, footer_top + 13))
            return

        lines = (
            f"{self.level_name} {self.rows}×{self.cols} / {self.mine_count} 雷 · 左键揭开 · 双击数字展开",
            "右键插旗 · 1/2/3 难度 · L 排行榜 · R 重开 · Esc 退出",
        )
        for index, line in enumerate(lines):
            text = self.font_small.render(line, True, COLOR_MUTED)
            self.screen.blit(
                text,
                (self.width // 2 - text.get_width() // 2, footer_top + 6 + index * 18),
            )

    def _draw_scores_overlay(self) -> None:
        """排行榜浮层：当前难度的前 5 名用时。"""
        veil = pygame.Surface((self.board_width, self.board_height), pygame.SRCALPHA)
        veil.fill(COLOR_OVERLAY)
        self.screen.blit(veil, (MARGIN, self.board_top))

        panel = pygame.Rect(0, 0, 260, 216)
        panel.center = self._board_rect().center
        pygame.draw.rect(self.screen, COLOR_PANEL, panel, border_radius=12)
        pygame.draw.rect(self.screen, COLOR_BORDER, panel, width=1, border_radius=12)

        title = self.font_hint.render(f"{self.level_name} · 前 5 名", True, COLOR_TEXT)
        self.screen.blit(title, (panel.centerx - title.get_width() // 2, panel.y + 14))

        entries = self.scores.top(self.level)
        if entries:
            for index, seconds in enumerate(entries):
                line = self.font_small.render(
                    f"{index + 1}.  {seconds:03d} 秒", True, COLOR_MUTED
                )
                self.screen.blit(line, (panel.x + 40, panel.y + 46 + index * 24))
        else:
            empty = self.font_small.render("暂无记录，赢一局试试", True, COLOR_MUTED)
            self.screen.blit(
                empty, (panel.centerx - empty.get_width() // 2, panel.y + 78)
            )

        hint = self.font_small.render("按 L 或点击任意处关闭", True, COLOR_MUTED)
        self.screen.blit(
            hint, (panel.centerx - hint.get_width() // 2, panel.bottom - 28)
        )
