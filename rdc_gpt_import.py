"""User-reviewed metadata import only. No browser session or provider credentials."""
from rdc_connections import normalize_email

HEADER = "RDC-CONNECTIONS-V1"
MAX_ROWS = 100


def parse_connection_list(text):
    if not isinstance(text, str) or len(text) > 30000:
        raise ValueError("导入内容过长或格式无效。")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines and lines[0] == HEADER:
        lines.pop(0)
    if not 1 <= len(lines) <= MAX_ROWS:
        raise ValueError("请提供 1–100 个账号，每行一个邮箱。")
    result = []
    for line in lines:
        value = normalize_email(line)
        # Reject pasted URLs, JSON, tokens, display names, control characters.
        local, domain = value.rsplit("@", 1)
        if (not local.isascii() or not domain.isascii()
                or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789.!#$%&'*+-/=?^_`{|}~" for c in local)
                or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789.-" for c in domain)
                or any(c in local for c in "/=<>")
                or any(not part or part.startswith("-") or part.endswith("-") for part in domain.split("."))
                or local.startswith(".") or local.endswith(".") or ".." in local):
            raise ValueError("只接受邮箱，每行一个；不要粘贴令牌、网页源码或其他内容。")
        if value not in result:
            result.append(value)
    return result


def _known(known_emails):
    known = set()
    for value in known_emails:
        try:
            known.add(normalize_email(value))
        except ValueError:
            continue
    return known


def preview_connection_list(text, known_emails, records):
    known = _known(known_emails)
    return [{"email": e, "registered": e in known, "previous_state": records.snapshot(e)["state"]}
            for e in parse_connection_list(text)]


def apply_connection_list(text, known_emails, register, records, label, confirmed):
    """Never changes device credentials, OAuth connections, or operational account.
    Each new local metadata row must be registered before a record is saved.
    """
    emails = parse_connection_list(text)
    if confirmed is not True:
        raise ValueError("请先确认列表仅包含当前 GPT 中已连接的 RDC 账号。")
    if not isinstance(label, str) or not 1 <= len(label.strip()) <= 64 or any(ord(c) < 32 for c in label):
        raise ValueError("请填写 GPT 账号或工作区的显示备注（1–64 字）。")
    known = _known(known_emails)
    added = []
    for email in emails:
        if email in known:
            continue
        result = register(email)
        if not result.get("ok"):
            # Registration affects only local metadata. Do not falsely record verification.
            raise ValueError("部分本地邮箱登记失败；已登记的邮箱可安全保留，重新预览后再试。")
        added.append(email)
    records.import_confirmed(emails, label.strip(), confirmed=True)
    return {"ok": True, "count": len(emails), "registered": len(added)}
