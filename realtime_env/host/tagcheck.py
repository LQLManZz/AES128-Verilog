"""Every tag next to the tag it should equal, for the log: PASS alone does not show what was compared.

Encrypt: the tag from the IP beside the tag the software model computes from the same key, IV, AAD
and data. Decrypt: the tag the IP computed beside TAG-REF, the tag from encryption, then the IP's
own VERIFY and the host's comparison. Does nothing when no run log is open.
"""

from typing import List, Optional, Sequence

from . import framing, gcm_model, run_log

ENCRYPT_HEADER = f"{'chunk':<8} {'IV':<24} {'AAD':<5} {'TAG (IP)':<32} {'TAG-REF (model)':<32} SO SÁNH"
DECRYPT_HEADER = f"{'chunk':<8} {'TAG-REF (lúc mã hoá)':<32} {'TAG (IP tính)':<32} {'VERIFY (IP)':<11} SO SÁNH"


def _verdict(same: bool) -> str:
    return "KHỚP" if same else "LỆCH"


def encrypt_rows(key: bytes, messages: Sequence[framing.Message], replies: Sequence[framing.Reply],
                 label: str = "") -> List[str]:
    rows = []
    for index, (message, reply) in enumerate(zip(messages, replies)):
        reference = gcm_model.run_message(key, message.iv, message.aad, message.data)[1]
        aad = f"{len(message.aad)} B" if message.aad else "-"
        rows.append(f"{label}{index:<{max(8 - len(label), 1)}} {message.iv.hex():<24} {aad:<5} {reply.tag.hex():<32} "
                    f"{reference.hex():<32} {_verdict(reply.tag == reference)}")
    return rows


def decrypt_rows(tag_refs: Sequence[bytes], replies: Sequence[framing.Reply], label: str = "") -> List[str]:
    rows = []
    for index, (want, reply) in enumerate(zip(tag_refs, replies)):
        verify = "PASS" if reply.verified else "FAIL"
        rows.append(f"{label}{index:<{max(8 - len(label), 1)}} {want.hex():<32} {reply.tag.hex():<32} {verify:<11} "
                    f"{_verdict(reply.tag == want)}")
    return rows


def log_encrypt(title: str, key: bytes, messages: Sequence[framing.Message], replies: Sequence[framing.Reply],
                label: str = "", header: bool = True) -> None:
    if run_log.active() is None:
        return
    rows = encrypt_rows(key, messages, replies, label)
    _log(title, ENCRYPT_HEADER if header else None, rows)


def log_decrypt(title: str, tag_refs: Sequence[bytes], replies: Sequence[framing.Reply], label: str = "",
                header: bool = True) -> None:
    if run_log.active() is None:
        return
    _log(title, DECRYPT_HEADER if header else None, decrypt_rows(tag_refs, replies, label))


def _log(title: str, header: Optional[str], rows: List[str]) -> None:
    mismatched = sum(row.endswith("LỆCH") for row in rows)
    run_log.event("tags", f"{title}: {len(rows)} chunk, {len(rows) - mismatched} khớp, {mismatched} lệch")
    run_log.table(header, rows)
