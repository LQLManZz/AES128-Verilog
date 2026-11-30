"""Before the window opens on the kit: three NIST vectors through the link, and what to do when they fail.

The hints come from the kit runs of 03/11 and 06/11/2026 (116 runs on the hardware): every run that failed,
failed at the first LOAD_KEY, in one of the ways below. Catching them here means the audience never sees them.
"""

import time

from .. import framing, run_log, selftest

# (text in the error, what to do). Order matters: the first match wins.
HINTS = (
    ("ERR_LEN_MISMATCH", "Kit đang chạy bitstream AES-256, showcase dùng key 16 B. Nạp aes128_uart_12m_top rồi chạy lại."),
    ("received 0 bytes", "Kit không trả lời. Kiểm tra: đã nạp bitstream chưa, đúng cổng chưa (bỏ -p để tự tìm kênh D "
                         "của kit), rồi bấm reset trên kit."),
    ("could not open port", "Không mở được cổng. Cắm lại USB hoặc bỏ -p để tự tìm: số COM đổi giữa các lần cắm "
                            "(log cũ có COM1, COM12, COM16, COM20)."),
    ("No serial/COM ports", "Máy không thấy cổng nối tiếp nào. Cắm USB của kit (cổng UART, kênh D)."),
)


def explain(error: BaseException, joint: str = "\n    → ") -> str:
    """The error, plus what to do when it is one already met on the kit."""
    text = str(error)
    for needle, hint in HINTS:
        if needle in text and hint not in text:
            return f"{text}{joint}{hint}"
    return text


def check(channel) -> str:
    """Runs the AES-128 vectors; returns a one-line summary or raises the error, explained."""
    started = time.perf_counter()
    try:
        for vector in selftest.vectors_for(16):
            reply = framing.split_rx(channel.exchange(selftest.packets_of(vector), "preflight").responses)[0]
            good = reply.tag == vector["expected_tag"] and reply.data == vector["expected_ct"]
            if vector["mode"] == "DEC":
                good = good and bool(reply.verified)
            if not good:
                raise ValueError(f"{vector['name']}: IP trả tag {reply.tag.hex()}, NIST là {vector['expected_tag'].hex()}. "
                                 f"Bitstream trên kit không phải bản đã kiểm: nạp lại aes128_uart_12m_top.")
    except (OSError, TimeoutError, ValueError) as error:
        run_log.error("preflight", error)
        kind = TimeoutError if isinstance(error, TimeoutError) else OSError if isinstance(error, OSError) else ValueError
        raise kind(explain(error)) from error
    summary = f"tự kiểm 3 vector NIST AES-128 PASS, {(time.perf_counter() - started) * 1e3:.1f} ms"
    run_log.info("preflight", summary)
    return summary
