"""Outlook COM safety guard.

Routes every send / read through a policy gate enforcing:

  Send allowlist
  --------------
    Only ``ssingh@manchesterglobal.com`` may receive a ``Send()``.
    Any To/CC/BCC entry not on the allowlist causes safe_send() to raise
    OutlookGuardError BEFORE the email leaves Outlook. Update
    ``ALLOWED_RECIPIENTS`` below if the policy ever broadens.

  Read denylist (defence-in-depth)
  --------------------------------
    1. Folder names containing "Fund Performance", "NAV", "LP Comms", etc.
       are skipped wholesale.
    2. Senders matching fund-admin patterns (fundadmin@, performance@,
       @northerntrust.com, @citco.com, ...) are dropped.
    3. Subjects matching NAV / monthly performance / capital call /
       distribution notice / LP letter patterns are dropped.

  Audit log
  ---------
    Every Send() (allowed or blocked) and every denied read is appended to
    ``.claude/outlook_audit.log`` at the repo root.

  Why
  ---
    Outlook COM has no Entra app-level access control: scripts run as the
    user with full UI rights. Until/unless we move to Graph + a registered
    enterprise app (Mail.Read-only scope + Application Access Policy
    scoping out Fund Performance folders), this guard is the only thing
    standing between an automated script and an accidental external send
    or unintended fund-performance read.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

import win32com.client


ALLOWED_RECIPIENTS = frozenset({"ssingh@manchesterglobal.com"})

FOLDER_NAME_DENY: tuple[str, ...] = (
    "fund performance",
    "nav",
    "lp comms",
    "lp communications",
    "lp letters",
    "investor relations",
    "fund administration",
    "fund admin",
    "capital accounts",
)

SENDER_DENY_PATTERNS: tuple[re.Pattern, ...] = tuple(
    re.compile(p, re.IGNORECASE) for p in (
        r"\bfundadmin@",
        r"\bfund[-_.]admin@",
        r"^performance@",
        r"^nav@",
        r"@northerntrust\.com\b",
        r"@citco\.com\b",
        r"@apexgroup\.com\b",
        r"@ssctech\.com\b",
        r"@umb\.com\b",
        r"@gen2fund\.com\b",
        r"@alterdomus\.com\b",
    )
)

SUBJECT_DENY_PATTERNS: tuple[re.Pattern, ...] = tuple(
    re.compile(p, re.IGNORECASE) for p in (
        r"\bNAV\b",
        r"\bmonthly\s+performance\b",
        r"\bquarterly\s+performance\b",
        r"\bcapital\s+call\b",
        r"\bcapital\s+account\b",
        r"\bdistribution\s+notice\b",
        r"\bfund\s+performance\b",
        r"\bperformance\s+(?:update|report|statement|summary)\b",
        r"\bLP\s+(?:report|letter|update|statement)\b",
        r"\binvestor\s+(?:letter|statement|update|report)\b",
    )
)

_REPO_ROOT = Path(__file__).resolve().parents[1]
_AUDIT_LOG = _REPO_ROOT / ".claude" / "outlook_audit.log"


class OutlookGuardError(RuntimeError):
    """Raised when an Outlook COM action violates the guard policy."""


def _audit(action: str, detail: str) -> None:
    try:
        _AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with _AUDIT_LOG.open("a", encoding="utf-8") as f:
            f.write(f"[{ts}] {action}\t{detail}\n")
    except Exception:
        pass


_RECIP_SEP_RE = re.compile(r"[;,]")
_ANGLE_RE     = re.compile(r"<([^>]+)>")


def _split_recipients(field_value: str) -> list[str]:
    if not field_value:
        return []
    parts = _RECIP_SEP_RE.split(field_value)
    return [p.strip() for p in parts if p.strip()]


def _extract_email(recipient_token: str) -> str:
    m = _ANGLE_RE.search(recipient_token)
    return (m.group(1) if m else recipient_token).strip().lower()


def _rejected_for_field(label: str, value: str) -> list[str]:
    rejected = []
    for token in _split_recipients(value):
        addr = _extract_email(token)
        if addr and addr not in ALLOWED_RECIPIENTS:
            rejected.append(f"{label}={token!r}")
    return rejected


def safe_send(mail_item) -> None:
    """Verify every recipient is on the allowlist, then ``mail_item.Send()``.

    Raises ``OutlookGuardError`` (before sending) if any To/CC/BCC entry is
    not on the allowlist. Always audits the attempt.
    """
    rejected: list[str] = []
    rejected += _rejected_for_field("To",  getattr(mail_item, "To",  "") or "")
    rejected += _rejected_for_field("CC",  getattr(mail_item, "CC",  "") or "")
    rejected += _rejected_for_field("BCC", getattr(mail_item, "BCC", "") or "")
    subject = (getattr(mail_item, "Subject", "") or "")[:160]

    if rejected:
        _audit("BLOCK_send", f"subject={subject!r} rejected={rejected}")
        raise OutlookGuardError(
            "safe_send refused: non-allowlisted recipient(s): "
            f"{rejected}. Allowlist={sorted(ALLOWED_RECIPIENTS)}. "
            f"Subject={subject!r}. "
            "If you intended this, either change the recipient or update "
            "lib/outlook_guard.ALLOWED_RECIPIENTS."
        )

    _audit("ALLOW_send", f"to={mail_item.To!r} subject={subject!r}")
    mail_item.Send()


def safe_display(mail_item) -> None:
    """Open the mail as a draft (``mail_item.Display()``) instead of sending.

    Display() bypasses OMG and never silently transmits, so no recipient
    check is needed — but we still audit it.
    """
    subject = (getattr(mail_item, "Subject", "") or "")[:160]
    _audit("display", f"to={getattr(mail_item, 'To', '')!r} subject={subject!r}")
    mail_item.Display()


def is_folder_denied(folder_name: str) -> bool:
    n = (folder_name or "").lower()
    return any(d in n for d in FOLDER_NAME_DENY)


def is_sender_denied(sender_email: str) -> bool:
    if not sender_email:
        return False
    return any(p.search(sender_email) for p in SENDER_DENY_PATTERNS)


def is_subject_denied(subject: str) -> bool:
    if not subject:
        return False
    return any(p.search(subject) for p in SUBJECT_DENY_PATTERNS)


def is_item_allowed(item) -> bool:
    """Return True if a MAPI MailItem passes the read denylist (sender + subject)."""
    try:
        sender = getattr(item, "SenderEmailAddress", "") or ""
        subject = getattr(item, "Subject", "") or ""
    except Exception:
        return False
    if is_sender_denied(sender):
        _audit("BLOCK_read", f"reason=sender sender={sender!r} subject={subject[:120]!r}")
        return False
    if is_subject_denied(subject):
        _audit("BLOCK_read", f"reason=subject sender={sender!r} subject={subject[:120]!r}")
        return False
    return True


def safe_iter_folder(folder, *, recurse: bool = False):
    """Yield MAPI items from ``folder``, skipping items the denylist rejects.

    If ``recurse=True``, descend into subfolders, skipping any subfolder
    whose name is on the folder denylist.
    """
    try:
        folder_name = getattr(folder, "Name", "") or ""
    except Exception:
        folder_name = ""
    if is_folder_denied(folder_name):
        _audit("SKIP_folder", f"name={folder_name!r}")
        return
    try:
        items = folder.Items
    except Exception as e:
        _audit("ERROR_iter", f"folder={folder_name!r} err={e!r}")
        return
    for item in items:
        if is_item_allowed(item):
            yield item
    if recurse:
        try:
            subs = folder.Folders
        except Exception:
            return
        for sub in subs:
            yield from safe_iter_folder(sub, recurse=True)


def safe_get_item_by_id(namespace, entry_id: str):
    """Fetch a MAPI item by EntryID, applying the read denylist.

    Returns None (and audits) if the item is denied or cannot be opened.
    """
    if not entry_id:
        return None
    try:
        item = namespace.GetItemFromID(entry_id)
    except Exception as e:
        _audit("ERROR_GetItemFromID", f"entry={entry_id[:24]!r} err={e!r}")
        return None
    if not is_item_allowed(item):
        return None
    return item


def get_outlook():
    """Return an Outlook Application Dispatch handle."""
    return win32com.client.Dispatch("Outlook.Application")


def get_namespace():
    return get_outlook().GetNamespace("MAPI")


__all__ = [
    "OutlookGuardError",
    "ALLOWED_RECIPIENTS",
    "FOLDER_NAME_DENY",
    "SENDER_DENY_PATTERNS",
    "SUBJECT_DENY_PATTERNS",
    "safe_send",
    "safe_display",
    "safe_iter_folder",
    "safe_get_item_by_id",
    "is_folder_denied",
    "is_sender_denied",
    "is_subject_denied",
    "is_item_allowed",
    "get_outlook",
    "get_namespace",
]
