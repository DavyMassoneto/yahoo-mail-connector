"""Read-only Yahoo IMAP adapter. Callers provide an authorized mail-r access token."""

from contextlib import contextmanager
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from imaplib import IMAP4_SSL
import re
import ssl
from typing import Iterator

HOST = "imap.mail.yahoo.com"
MAX_QUERY_BYTES = 200


@dataclass(frozen=True)
class Message:
    uid: int
    subject: str
    sender: str
    date: str
    text: str = ""


def _search_argument(query: str) -> bytes:
    query_bytes = query.strip().encode("utf-8")
    if not query_bytes or len(query_bytes) > MAX_QUERY_BYTES:
        raise ValueError("Provide a nonempty search of at most 200 UTF-8 bytes.")
    if any(ch < 32 or ch == 127 for ch in query_bytes):
        raise ValueError("Control characters are not allowed.")
    escaped = query_bytes.replace(b"\\", b"\\\\").replace(b'"', b'\\"')
    return b'"' + escaped + b'"'


@contextmanager
def inbox(address: str, access_token: str) -> Iterator[IMAP4_SSL]:
    """Open Yahoo INBOX read-only; never persist or print the token."""
    for value in (address, access_token):
        if not value or any(ord(char) <= 32 or ord(char) == 127 for char in value):
            raise ValueError("Invalid account or credential.")
    auth = (
        f"n,a={address},\x01host={HOST}\x01port=993"
        f"\x01auth=Bearer {access_token}\x01\x01"
    ).encode()
    with IMAP4_SSL(HOST, 993, ssl_context=ssl.create_default_context(), timeout=20) as client:
        client.authenticate("OAUTHBEARER", lambda challenge: None if challenge else auth)
        _select_readonly(client)
        yield client


@contextmanager
def app_password_inbox(address: str, app_password: str) -> Iterator[IMAP4_SSL]:
    """Use a separate Yahoo app password, never a primary account password."""
    if not address or not app_password or any(c in address + app_password for c in "\r\n\0"):
        raise ValueError("Invalid Yahoo account configuration.")
    with IMAP4_SSL(HOST, 993, ssl_context=ssl.create_default_context(), timeout=20) as client:
        client.login(address, app_password)
        _select_readonly(client)
        yield client


def _select_readonly(client: IMAP4_SSL) -> None:
    status, _ = client.select("INBOX", readonly=True)
    if status != "OK":
        raise RuntimeError("Could not open Yahoo inbox.")


def _fetch(client: IMAP4_SSL, uid: int, *, headers_only: bool) -> Message | None:
    if type(uid) is not int or not 1 <= uid <= 2**32 - 1:
        raise ValueError("Invalid message UID.")
    field = "BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE)]" if headers_only else "BODY.PEEK[]<0.262144>"
    status, data = client.uid("FETCH", str(uid), f"(UID {field})")
    if status != "OK":
        raise RuntimeError("Yahoo could not retrieve this message.")
    for part in data:
        if not isinstance(part, tuple):
            continue
        break
    else:
        return None
    message = BytesParser(policy=policy.default).parsebytes(part[1])
    body = None if headers_only else message.get_body(preferencelist=("plain",))
    return Message(uid, str(message["Subject"] or ""), str(message["From"] or ""),
                   str(message["Date"] or ""), body.get_content(errors="replace")[:30000] if body else "")


def search(client: IMAP4_SSL, subject: str, *, limit: int = 10) -> list[Message]:
    """Return newest matching INBOX headers without changing read state."""
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Search limit must be between 1 and 20.")
    argument = _search_argument(subject)
    status, data = client.uid("SEARCH", "CHARSET", "UTF-8", "SUBJECT", argument)
    if status != "OK":
        raise RuntimeError("Yahoo could not search the inbox.")
    hits = data[0] or b""
    if not re.fullmatch(rb"[0-9 ]*", hits):
        raise RuntimeError("Yahoo returned malformed search results.")
    uids = sorted({int(uid) for uid in hits.split()}, reverse=True)[:limit]
    return [message for uid in uids if (message := _fetch(client, uid, headers_only=True))]


def read(client: IMAP4_SSL, uid: int) -> Message | None:
    """Read an INBOX message's plain-text part without marking it read."""
    return _fetch(client, uid, headers_only=False)
