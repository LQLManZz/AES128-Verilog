"""Scene 2: 1 Gbps 2-way Stresstest comparing RISC-V (4 Cores @600MHz) vs RISC-V + IP Core @125MHz.

2-column Projector Dark layout (1472 x 504):
- Left (58%): 2 large racing bars (`RISC-V (4 Cores @600MHz)` and `RISC-V + IP Core @125MHz`) + concise summary pill.
- Right (42%): Top `CPU 4 NHÂN` (C0..C3 live `/proc/stat`) + Bottom `THÔNG SỐ THỰC`
  (`Băng thông 2 chiều`, `Trễ p95`, `Tổng %CPU`, `Tag GCM` as `pass/total (xx%)`).
- Key V opens the full-size 3-frame synchronized Zoom/Pan pop-up (`race_viewer.show_popup`).
"""

from pathlib import Path
import threading
import time
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw

from .. import run_log
from ..camera_view import (_BACKGROUND, _BAD, _CARD, _DIVIDER, _GOOD, _MUTED, _SURFACE, _TEXT, _WARN, load_font)
from . import race_client, race_viewer, shell

_LANE_NAMES = ("RISC-V (4 Cores @600MHz)", "RISC-V + IP Core @125MHz")
_LANE_COLORS = ((246, 130, 59), (94, 197, 34))  # BGR for #3B82F6 and #22C55E
_BAR_H = 44
_LABEL_FONT = 20
_METRIC_FONT = 26
_RADIUS = 6
_LEFT_RATIO = 0.58


def _vn(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def _fmt_ms(ms: float) -> str:
    return f"{_vn(ms, 2)} ms" if ms < 1.0 else f"{_vn(ms, 1)} ms"


def _blend_bg(base: Tuple[int, int, int], accent: Tuple[int, int, int], alpha: float) -> Tuple[int, int, int]:
    return tuple(round(base[i] * (1.0 - alpha) + accent[i] * alpha) for i in range(3))


class RaceScene:
    key = "2"
    title = "Stresstest"
    short_title = "Stresstest"
    hints = "Space: Chạy · X: Dừng · D: 1/2 chiều · V: Xem ảnh · S/M/L: Cỡ · 1-2: Cảnh · Q: Thoát"

    def __init__(
        self,
        soc_host: str,
        race_port: int = race_client.DEFAULT_PORT,
        sim: Optional[str] = None,
        race_file: Optional[Path] = None,
        local_bind: Optional[str] = None,
    ):
        self._soc_host = soc_host
        self._race_port = race_port
        self._sim = sim
        self._race_file = Path(race_file) if race_file is not None else None
        self._local_bind = local_bind
        self.size_mib = 256
        self.oneway = False
        self._payload: Optional[race_client.RacePayload] = None

        self._lock = threading.Lock()
        self._version = 0
        self._cached_ver = -1
        self._cached_img: Optional[np.ndarray] = None

        self._stop_event = threading.Event()
        self._worker: Optional[threading.Thread] = None
        self.is_running = False
        self._active_lane = -1
        self._live: List[Optional[race_client.LiveProgress]] = [None, None]
        self.results: List[Optional[race_client.StageResult]] = [None, None]
        self._cpu: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
        self.last_error = ""

        self._f_sec = load_font(13, bold=True)
        self._f_label = load_font(_LABEL_FONT, bold=True)
        self._f_metric = load_font(_METRIC_FONT, bold=True, mono=True)
        self._f_time = load_font(18, mono=True)
        self._f_bar = load_font(16, bold=True, mono=True)
        self._f_pill = load_font(16, bold=True)
        self._f_row = load_font(14, bold=True)
        self._f_mono = load_font(14, bold=True, mono=True)
        self._f_mono15 = load_font(15, bold=True, mono=True)
        self._f_small = load_font(12, bold=True)

    def _bump(self) -> None:
        self._version += 1

    def _ensure_payload(self) -> race_client.RacePayload:
        if self._payload is None:
            self._payload = race_client.load_race_payload(self._race_file, self.size_mib)
        return self._payload

    def start(self) -> None:
        self._stop_event = threading.Event()
        if self._sim is None and self._race_file is not None and self._payload is None:
            try:
                self._ensure_payload()
            except (OSError, ValueError) as exc:
                self.last_error = f"Không đọc được file: {exc}"
        with self._lock:
            self._bump()

    def has_verification_failure(self) -> bool:
        return any(r is not None and (r.tag_fail > 0 or r.byte_errors > 0) for r in self.results)

    def stop(self) -> None:
        self._stop_event.set()
        worker = self._worker
        if worker is not None and worker.is_alive():
            worker.join(timeout=2.0)
        self._worker = None
        with self._lock:
            self.is_running = False
            self._active_lane = -1
            self._bump()

    def on_key(self, key: str) -> Optional[str]:
        if key in (" ", "r"):
            if self._sim is not None:
                return "Stresstest cần Kit FPGA qua LAN 1 Gbps (bỏ --sim)"
            if self.is_running:
                return "Đang chạy stresstest..."
            self._start_race()
            return "Bắt đầu Stresstest 2 chặng..."
        if key == "x":
            if not self.is_running:
                return "Chưa có chặng nào đang chạy"
            self._stop_event.set()
            return "Đang dừng..."
        if key == "d":
            if self.is_running:
                return "Dừng trước khi đổi chế độ (phím X)"
            with self._lock:
                self.oneway = not self.oneway
                self._live = [None, None]
                self.results = [None, None]
                self.last_error = ""
                self._bump()
            return "Chế độ: 1 chiều (chỉ mã hoá)" if self.oneway else "Chế độ: 2 chiều (mã hoá + giải mã)"
        if key in race_client.SIZE_PRESETS_MIB:
            if self.is_running:
                return "Dừng trước khi đổi cỡ (phím X)"
            if self._race_file is not None:
                return "Đang dùng --race-file cố định"
            new_size = race_client.SIZE_PRESETS_MIB[key]
            if new_size != self.size_mib:
                self.size_mib = new_size
                self._payload = None
                with self._lock:
                    self._live = [None, None]
                    self.results = [None, None]
                    self.last_error = ""
                    self._bump()
            return f"Cỡ dữ liệu: {self.size_mib * 1.048576:.0f} MB"
        if key == "v":
            ip_res = self.results[1]
            if ip_res is None:
                return "Chưa có kết quả IP Core để xem (bấm Space)"
            if ip_res.oneway:
                return "Chế độ 1 chiều không trả ảnh về (bấm D để về 2 chiều)"
            pl = self._payload
            race_viewer.show_popup(
                pl.orig_bgr if pl is not None else None,
                ip_res.cipher_sample,
                ip_res.decrypted_bgr,
                ip_res.tag_pass,
                ip_res.total_chunks,
                ip_res.byte_errors,
                pl.label if pl is not None else f"{self.size_mib * 1.048576:.0f} MB",
            )
            return None
        return None

    def _start_race(self) -> None:
        stop_ev = threading.Event()
        self._stop_event = stop_ev
        with self._lock:
            self.is_running = True
            self._active_lane = 0
            self._live = [None, None]
            self.results = [None, None]
            self._cpu = (0.0, 0.0, 0.0, 0.0)
            self.last_error = ""
            self._bump()
        self._worker = threading.Thread(target=self._run_worker, args=(stop_ev,), name="race-runner", daemon=True)
        self._worker.start()

    def _run_worker(self, stop_ev: threading.Event) -> None:
        try:
            payload = self._ensure_payload()
            if stop_ev.is_set():
                raise race_client.RaceAborted()
            key, iv, from_trng = race_client.fetch_key_iv(self._soc_host)
            stages = ((0, race_client.MODE_SW4, False), (1, race_client.MODE_IP, True))
            for idx, mode, capture in stages:
                if stop_ev.is_set():
                    raise race_client.RaceAborted()
                with self._lock:
                    self._active_lane = idx
                    self._bump()

                def on_prog(prog: race_client.LiveProgress, lane_idx=idx) -> None:
                    with self._lock:
                        self._live[lane_idx] = prog
                        self._cpu = prog.cpu_live
                        self._bump()

                stage_iv = race_client.make_iv(iv, idx * (payload.num_chunks + 1))
                oneway = self.oneway
                res = race_client.run_stage(
                    self._soc_host, self._race_port, self._local_bind, mode,
                    payload, key, stage_iv, stop_ev, on_prog,
                    capture_proof=capture,
                    oneway=oneway,
                )
                with self._lock:
                    self.results[idx] = res
                    self._cpu = res.cpu_avg
                    self._bump()
                avg_cpu = sum(res.cpu_avg) / 4.0
                dir_tag = "1ch" if oneway else "2ch"
                run_log.event(
                    "race",
                    f"{_LANE_NAMES[idx]}: {res.total_bytes / 1e6:.1f} MB, {res.elapsed_s:.2f} s, "
                    f"{res.speed_mbps:.2f} MB/s ({res.bw_2way_mbps:.0f} Mbps {dir_tag}), p95 {res.p95_ms:.2f} ms, "
                    f"CPU {avg_cpu:.0f}%, tag {res.tag_pass}/{res.total_chunks}, "
                    f"err {res.byte_errors}, key={'TRNG' if from_trng else 'urandom'}",
                )
        except race_client.RaceAborted:
            with self._lock:
                self.last_error = "Đã dừng theo yêu cầu"
                self._bump()
        except Exception as exc:
            with self._lock:
                self.last_error = str(exc)
                self._bump()
            run_log.event("race", f"error: {exc}")
        finally:
            with self._lock:
                self.is_running = False
                self._active_lane = -1
                self._bump()

    def compose(self) -> np.ndarray:
        with self._lock:
            if self._cached_img is not None and self._cached_ver == self._version:
                return self._cached_img
            ver = self._version
            is_running = self.is_running
            active = self._active_lane
            live = list(self._live)
            results = list(self.results)
            cpu = self._cpu
            err = self.last_error
            payload = self._payload
            oneway = self.oneway

        if self._sim is not None:
            img = self._render_sim_guard()
        else:
            img = self._render_board(is_running, active, live, results, cpu, err, payload, oneway)

        with self._lock:
            self._cached_ver = ver
            self._cached_img = img
        return img

    def _render_sim_guard(self) -> np.ndarray:
        W, H = shell.WIDTH, shell.SCENE_HEIGHT
        layer = Image.fromarray(np.full((H, W, 3), _BACKGROUND, dtype=np.uint8))
        draw = ImageDraw.Draw(layer)
        draw.rounded_rectangle((14, 14, W - 15, H - 15), radius=_RADIUS, fill=_CARD, outline=_DIVIDER)
        draw.text((W // 2, H // 2 - 22), "Stresstest cần Kit FPGA qua LAN 1 Gbps",
                  font=load_font(26, bold=True), fill=_WARN, anchor="mm")
        draw.text((W // 2, H // 2 + 18), f"Bỏ --sim và bật /root/soc_server/race_server tại {self._soc_host}:{self._race_port}",
                  font=load_font(15, mono=True), fill=_MUTED, anchor="mm")
        return np.asarray(layer).copy()

    def _render_board(
        self,
        is_running: bool,
        active: int,
        live: List[Optional[race_client.LiveProgress]],
        results: List[Optional[race_client.StageResult]],
        cpu: Tuple[float, float, float, float],
        err: str,
        payload: Optional[race_client.RacePayload],
        oneway: bool,
    ) -> np.ndarray:
        W, H = shell.WIDTH, shell.SCENE_HEIGHT
        layer = Image.fromarray(np.full((H, W, 3), _BACKGROUND, dtype=np.uint8))
        draw = ImageDraw.Draw(layer)

        pad_outer = 14
        gap = 12
        left_w = int((W - 2 * pad_outer - gap) * _LEFT_RATIO)
        right_x = pad_outer + left_w + gap
        right_w = W - right_x - pad_outer
        y0, y1 = 12, H - 12
        body_h = y1 - y0

        self._draw_lanes_card(draw, pad_outer, y0, left_w, body_h, active, live, results, err, payload, oneway)
        cpu_h = int(body_h * 0.48)
        self._draw_cpu_card(draw, right_x, y0, right_w, cpu_h, active, results, cpu)
        self._draw_telemetry_card(draw, right_x, y0 + cpu_h + 10, right_w, body_h - cpu_h - 10, live, results, payload, oneway)
        return np.asarray(layer).copy()

    def _draw_lanes_card(self, draw, x, y, w, h, active, live, results, err, payload, oneway) -> None:
        draw.rounded_rectangle((x, y, x + w - 1, y + h - 1), radius=_RADIUS, fill=_CARD, outline=_DIVIDER)
        pad = 20
        if payload is not None:
            head = f"AES-128-GCM · {payload.label}"
        else:
            head = f"AES-128-GCM · {self.size_mib * 1.048576:.0f} MB"
        draw.text((x + pad, y + 20), head, font=self._f_sec, fill=_MUTED, anchor="lm")
        mode_txt = "1 CHIỀU · MÃ HOÁ" if oneway else "2 CHIỀU · TX+RX"
        mode_col = _WARN if oneway else _MUTED
        mw = int(draw.textlength(mode_txt, font=self._f_small))
        bx1 = x + w - pad
        bx0 = bx1 - mw - 16
        draw.rounded_rectangle((bx0, y + 10, bx1, y + 30), radius=4,
                               fill=_blend_bg(_CARD, mode_col, 0.16 if oneway else 0.08),
                               outline=_blend_bg(_CARD, mode_col, 0.55 if oneway else 0.30))
        draw.text(((bx0 + bx1) // 2, y + 20), mode_txt, font=self._f_small, fill=mode_col, anchor="mm")

        show_summary = results[0] is not None and results[1] is not None
        bottom_h = 46 if (show_summary or err) else 0
        area_top = y + 40
        area_h = h - 52 - bottom_h
        row_h = area_h // 2
        bh = min(_BAR_H, max(24, row_h - 46))

        for i in range(2):
            ry = area_top + row_h * i
            res = results[i]
            prog = live[i]
            is_active = active == i
            is_done = res is not None
            pct = 1.0 if is_done else (prog.done_chunks / prog.total_chunks if prog and prog.total_chunks else 0.0)
            col = _LANE_COLORS[i]

            if is_active or (i == 1 and is_done):
                bg_hi = _blend_bg(_CARD, col, 0.10)
                bd_hi = _blend_bg(_CARD, col, 0.48)
                draw.rounded_rectangle((x + 10, ry + 4, x + w - 11, ry + row_h - 5),
                                       radius=_RADIUS, fill=bg_hi, outline=bd_hi)

            header_y = ry + max(26, int((row_h - bh) * 0.34))
            draw.text((x + pad, header_y), _LANE_NAMES[i], font=self._f_label,
                      fill=_TEXT if (pct > 0 or is_active) else _MUTED, anchor="lm")

            if res is not None or prog is not None:
                spd = res.speed_mbps if res is not None else prog.speed_mbps
                el = res.elapsed_s if res is not None else prog.elapsed_s
                time_txt = f" · {_vn(el, 1)} s"
                tw = draw.textlength(time_txt, font=self._f_time)
                draw.text((x + w - pad, header_y + 2), time_txt, font=self._f_time, fill=_MUTED, anchor="rm")
                draw.text((x + w - pad - tw, header_y), f"{_vn(spd, 2)} MB/s", font=self._f_metric,
                          fill=col if (i == 1 and is_done) else _TEXT, anchor="rm")
            else:
                draw.text((x + w - pad, header_y), "—", font=self._f_time, fill=_MUTED, anchor="rm")

            bar_y = header_y + 24
            bar_w = w - 2 * pad
            draw.rounded_rectangle((x + pad, bar_y, x + pad + bar_w, bar_y + bh),
                                   radius=min(_RADIUS, bh // 2), fill=_SURFACE, outline=_DIVIDER)
            if pct > 0.005:
                fw = max(12, int(bar_w * pct))
                draw.rounded_rectangle((x + pad, bar_y, x + pad + fw, bar_y + bh),
                                       radius=min(_RADIUS, bh // 2), fill=col)
                if fw > 62:
                    draw.text((x + pad + fw - 12, bar_y + bh // 2), f"{round(pct * 100)}%",
                              font=self._f_bar, fill=_BACKGROUND, anchor="rm")

        if err:
            sy = y + h - bottom_h - 6
            draw.rounded_rectangle((x + pad, sy, x + w - pad, sy + 38), radius=_RADIUS,
                                   fill=_blend_bg(_CARD, _BAD, 0.16), outline=_BAD)
            short_err = err if len(err) <= 82 else err[:79] + "..."
            draw.text((x + w // 2, sy + 19), short_err, font=self._f_row, fill=_BAD, anchor="mm")
        elif show_summary:
            sy = y + h - bottom_h - 6
            r0, r1 = results[0], results[1]
            failed = r0.tag_fail > 0 or r1.tag_fail > 0 or r1.byte_errors > 0
            if failed:
                draw.rounded_rectangle((x + pad, sy, x + w - pad, sy + 38), radius=_RADIUS,
                                       fill=_blend_bg(_CARD, _BAD, 0.16), outline=_BAD)
                txt = f"✗ LỖI XÁC THỰC · Tag lỗi: {r0.tag_fail + r1.tag_fail} · Lệch {r1.byte_errors} byte"
                draw.text((x + w // 2, sy + 19), txt, font=self._f_pill, fill=_BAD, anchor="mm")
            else:
                ratio = r1.speed_mbps / max(r0.speed_mbps, 1e-6)
                gain = round((ratio - 1.0) * 100)
                c0 = round(sum(r0.cpu_avg) / 4.0)
                c1 = round(sum(r1.cpu_avg) / 4.0)
                col_ip = _LANE_COLORS[1]
                draw.rounded_rectangle((x + pad, sy, x + w - pad, sy + 38), radius=_RADIUS,
                                       fill=_blend_bg(_CARD, col_ip, 0.14), outline=_blend_bg(_CARD, col_ip, 0.55))
                sign = "+" if gain >= 0 else ""
                txt = f"IP Core: ×{_vn(ratio, 2)} ({sign}{gain}%)  ·  CPU {c1}% vs {c0}%"
                draw.text((x + w // 2, sy + 19), txt, font=self._f_pill, fill=col_ip, anchor="mm")

    def _draw_cpu_card(self, draw, x, y, w, h, active, results, cpu) -> None:
        draw.rounded_rectangle((x, y, x + w - 1, y + h - 1), radius=_RADIUS, fill=_CARD, outline=_DIVIDER)
        pad = 16
        tag = "4 lõi" if active == 0 else ("IP Core" if (active == 1 or results[1] is not None) else "Nghỉ")
        draw.text((x + pad, y + 18), f"CPU 4 NHÂN · {tag}", font=self._f_sec, fill=_MUTED, anchor="lm")

        avg = round(sum(cpu) / 4.0)
        avg_col = _BAD if avg > 80 else (_WARN if avg > 50 else _GOOD)
        draw.text((x + w - pad, y + 18), f"{avg}%", font=self._f_mono15, fill=avg_col, anchor="rm")

        top = y + 36
        row_h = (h - 46) / 4.0
        bh = max(12, min(20, int(row_h - 8)))
        bx = x + pad + 36
        bw = w - 2 * pad - 36 - 48
        for i in range(4):
            cy = int(top + row_h * i + row_h / 2)
            v = max(0.0, min(100.0, float(cpu[i])))
            draw.text((x + pad, cy), f"C{i}", font=self._f_mono, fill=_TEXT, anchor="lm")
            draw.rounded_rectangle((bx, cy - bh // 2, bx + bw, cy + bh // 2),
                                   radius=4, fill=_SURFACE, outline=_DIVIDER)
            col = _BAD if v >= 90 else (_WARN if v >= 50 else _GOOD)
            if v > 0.5:
                fw = max(4, int(bw * v / 100.0))
                draw.rounded_rectangle((bx, cy - bh // 2, bx + fw, cy + bh // 2), radius=4, fill=col)
            draw.text((x + w - pad, cy), f"{round(v)}%", font=self._f_mono,
                      fill=_BAD if v >= 90 else _TEXT, anchor="rm")

    def _draw_telemetry_card(self, draw, x, y, w, h, live, results, payload, oneway) -> None:
        draw.rounded_rectangle((x, y, x + w - 1, y + h - 1), radius=_RADIUS, fill=_CARD, outline=_DIVIDER)
        pad = 16
        draw.text((x + pad, y + 18), "THÔNG SỐ THỰC", font=self._f_sec, fill=_MUTED, anchor="lm")

        col2_x = x + w - pad
        col1_x = col2_x - 165
        draw.text((col1_x, y + 18), "4 lõi", font=self._f_small, fill=_LANE_COLORS[0], anchor="rm")
        draw.text((col2_x, y + 18), "IP Core", font=self._f_small, fill=_LANE_COLORS[1], anchor="rm")
        draw.line((x + pad, y + 32, x + w - pad, y + 32), fill=_DIVIDER)

        def vals(idx: int):
            res = results[idx]
            prog = live[idx]
            if res is not None:
                pct = race_viewer.gcm_pct(res.tag_pass, res.total_chunks)
                return (
                    f"{round(res.bw_2way_mbps)} Mbps",
                    _fmt_ms(res.p95_ms),
                    f"{round(sum(res.cpu_avg) / 4.0)}%",
                    f"{res.tag_pass}/{res.total_chunks} ({pct}%)",
                    res.tag_fail > 0 or res.byte_errors > 0,
                )
            if prog is not None:
                pct = race_viewer.gcm_pct(prog.tag_pass, prog.total_chunks)
                return (
                    f"{round(prog.bw_2way_mbps)} Mbps",
                    _fmt_ms(prog.p95_ms),
                    f"{round(prog.cpu_avg)}%",
                    f"{prog.tag_pass}/{prog.total_chunks} ({pct}%)",
                    prog.tag_fail > 0,
                )
            return ("—", "—", "—", "—", False)

        v0 = vals(0)
        v1 = vals(1)
        bw_label = "Băng thông 1 chiều" if oneway else "Băng thông 2 chiều"
        rows = (
            (bw_label, v0[0], v1[0], False, False),
            ("Trễ p95", v0[1], v1[1], False, False),
            ("Tổng %CPU", v0[2], v1[2], True, False),
            ("Tag GCM", v0[3], v1[3], v0[4], v1[4]),
        )
        top = y + 38
        row_h = (h - 46) / len(rows)
        for r_idx, (name, a, b, bad_a, bad_b) in enumerate(rows):
            cy = int(top + row_h * r_idx + row_h / 2)
            draw.text((x + pad, cy), name, font=self._f_row, fill=_TEXT, anchor="lm")
            ca = _BAD if (bad_a and a != "—") else (_TEXT if a != "—" else _MUTED)
            cb = _BAD if (bad_b and b != "—") else (_LANE_COLORS[1] if b != "—" else _MUTED)
            draw.text((col1_x, cy), a, font=self._f_mono15, fill=ca, anchor="rm")
            draw.text((col2_x, cy), b, font=self._f_mono15, fill=cb, anchor="rm")
