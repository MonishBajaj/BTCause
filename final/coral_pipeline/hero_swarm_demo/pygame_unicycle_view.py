"""Optional Pygame top-down view of the unicycle trail (human glance + export)."""

from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from unicycle_plant import Pose2D

WaypointLike = Union[Pose2D, Tuple[str, Pose2D], Dict[str, Any], Any]


def _as_named_pose(wp: WaypointLike) -> Tuple[str, Pose2D]:
    if isinstance(wp, Pose2D):
        return ("", wp)
    if isinstance(wp, tuple) and len(wp) == 2:
        return str(wp[0]), wp[1]
    if isinstance(wp, dict):
        pose = wp.get("pose", wp)
        name = str(wp.get("name") or wp.get("label") or "")
        if isinstance(pose, Pose2D):
            return name, pose
        return name, Pose2D(
            float(pose.get("x", 0.0)),
            float(pose.get("y", 0.0)),
            float(pose.get("theta", 0.0)),
        )
    # WaypointCheck-like
    name = str(getattr(wp, "name", "") or "")
    pose = getattr(wp, "pose", None)
    if isinstance(pose, Pose2D):
        return name, pose
    raise TypeError(f"unsupported waypoint type: {type(wp)!r}")


class PygameUnicycleView:
    """Draw robot pose + trail. No-op construction if pygame missing / headless fail."""

    def __init__(
        self,
        *,
        width: int = 720,
        height: int = 720,
        meters_span: float = 1.2,
        title: str = "UGV kinematic dry-run",
        record_dir: Optional[Path] = None,
        record_every_n: int = 2,
    ) -> None:
        self.enabled = False
        self.width = width
        self.height = height
        self.meters_span = meters_span
        self.title = title
        self._screen = None
        self._clock = None
        self._pygame = None
        self._font = None
        self._font_sm = None
        self._frame_idx = 0
        self._draw_count = 0
        self.record_dir = Path(record_dir) if record_dir is not None else None
        self.record_every_n = max(1, int(record_every_n))
        self.saved_frames: List[Path] = []
        try:
            if not os.environ.get("DISPLAY") and not os.environ.get(
                "SDL_VIDEODRIVER"
            ):
                os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
            import pygame

            pygame.init()
            self._pygame = pygame
            self._screen = pygame.display.set_mode((width, height))
            pygame.display.set_caption(title)
            self._clock = pygame.time.Clock()
            self._font = pygame.font.SysFont("dejavusans", 22)
            self._font_sm = pygame.font.SysFont("dejavusans", 16)
            self.enabled = True
            if self.record_dir is not None:
                self.record_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:  # noqa: BLE001
            self.enabled = False
            self._error = str(exc)

    def _world_to_pix(self, x: float, y: float) -> Tuple[int, int]:
        # Center world origin; +x right, +y up on screen.
        scale = min(self.width, self.height) / self.meters_span
        px = int(self.width / 2 + x * scale)
        py = int(self.height / 2 - y * scale)
        return px, py

    def _blit_label(
        self, text: str, xy: Tuple[int, int], color: Tuple[int, int, int]
    ) -> None:
        if self._font_sm is None or self._screen is None or self._pygame is None:
            return
        surf = self._font_sm.render(text, True, color)
        self._screen.blit(surf, (xy[0] + 10, xy[1] - 10))

    def draw(
        self,
        pose: Pose2D,
        trail: Sequence[Pose2D],
        *,
        expected: Optional[Pose2D] = None,
        waypoints: Optional[Sequence[WaypointLike]] = None,
        status_line: Optional[str] = None,
        force_record: bool = False,
    ) -> None:
        if not self.enabled or self._pygame is None or self._screen is None:
            return
        pg = self._pygame
        for event in pg.event.get():
            if event.type == pg.QUIT:
                self.enabled = False
                return
        self._screen.fill((24, 28, 36))
        # axes
        mid = self._world_to_pix(0.0, 0.0)
        pg.draw.line(
            self._screen, (60, 60, 70), (0, mid[1]), (self.width, mid[1]), 1
        )
        pg.draw.line(
            self._screen, (60, 60, 70), (mid[0], 0), (mid[0], self.height), 1
        )
        # start marker
        pg.draw.circle(self._screen, (200, 200, 210), mid, 7)
        self._blit_label("START", mid, (200, 200, 210))

        if len(trail) >= 2:
            pts = [self._world_to_pix(p.x, p.y) for p in trail]
            pg.draw.lines(self._screen, (120, 180, 255), False, pts, 3)

        named: List[Tuple[str, Pose2D]] = []
        if waypoints:
            for wp in waypoints:
                named.append(_as_named_pose(wp))

        # Distinct colors for A / B / C
        palette = {
            "checkpoint_A": (80, 220, 140),
            "A": (80, 220, 140),
            "checkpoint_B": (80, 180, 255),
            "B": (80, 180, 255),
            "checkpoint_C": (255, 200, 80),
            "C": (255, 200, 80),
        }
        for name, wp in named:
            short = name.replace("checkpoint_", "") if name else "?"
            color = palette.get(name) or palette.get(short) or (90, 200, 120)
            pix = self._world_to_pix(wp.x, wp.y)
            # outer ring = expected checkpoint
            pg.draw.circle(self._screen, color, pix, 14, 2)
            pg.draw.circle(self._screen, color, pix, 4)
            # heading tick on expected pose
            tip = self._world_to_pix(
                wp.x + 0.06 * math.cos(wp.theta),
                wp.y + 0.06 * math.sin(wp.theta),
            )
            pg.draw.line(self._screen, color, pix, tip, 2)
            label = short if short in {"A", "B", "C"} else (name or "WP")
            self._blit_label(f"expected {label}", pix, color)

        if expected is not None:
            ep = self._world_to_pix(expected.x, expected.y)
            pg.draw.circle(self._screen, (255, 160, 60), ep, 18, 1)

        # robot wedge
        tip = self._world_to_pix(
            pose.x + 0.08 * math.cos(pose.theta),
            pose.y + 0.08 * math.sin(pose.theta),
        )
        body = self._world_to_pix(pose.x, pose.y)
        pg.draw.circle(self._screen, (240, 240, 250), body, 10)
        pg.draw.line(self._screen, (255, 90, 90), body, tip, 3)
        self._blit_label("robot", (body[0], body[1] + 8), (240, 240, 250))

        # title / status banner
        if self._font is not None:
            banner = self._font.render(self.title, True, (230, 230, 240))
            self._screen.blit(banner, (16, 12))
        if status_line and self._font_sm is not None:
            st = self._font_sm.render(status_line, True, (180, 190, 200))
            self._screen.blit(st, (16, 40))

        # legend
        if self._font_sm is not None:
            legend = [
                ("trail", (120, 180, 255)),
                ("expected A", (80, 220, 140)),
                ("expected B", (80, 180, 255)),
                ("expected C", (255, 200, 80)),
                ("robot", (240, 240, 250)),
            ]
            y0 = self.height - 20 * len(legend) - 12
            for i, (lab, col) in enumerate(legend):
                y = y0 + i * 20
                pg.draw.circle(self._screen, col, (24, y + 6), 5)
                self._screen.blit(
                    self._font_sm.render(lab, True, (200, 200, 210)), (36, y)
                )

        pg.display.flip()
        if self._clock is not None:
            self._clock.tick(30)

        self._draw_count += 1
        if self.record_dir is not None and (
            force_record or (self._draw_count % self.record_every_n == 0)
        ):
            self.save_frame()

    def save_frame(self, path: Optional[Path] = None) -> Optional[Path]:
        if not self.enabled or self._pygame is None or self._screen is None:
            return None
        if path is None:
            if self.record_dir is None:
                return None
            path = self.record_dir / f"frame_{self._frame_idx:05d}.png"
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._pygame.image.save(self._screen, str(path))
        self.saved_frames.append(path)
        self._frame_idx += 1
        return path

    def close(self) -> None:
        if self._pygame is not None and self.enabled:
            try:
                self._pygame.quit()
            except Exception:  # noqa: BLE001
                pass
        self.enabled = False
