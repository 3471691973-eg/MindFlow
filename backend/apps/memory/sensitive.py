"""High-precision sensitive-content screening for long-term memory.

This is a first-line filter, not a complete DLP system. It intentionally favors
precision over recall: false positives block legitimate preferences, while the
memory write path still refuses to silently mask a detected secret.
"""

from __future__ import annotations

import re

_CREDENTIALS = [
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "私钥"),
    (r"\bsk-[A-Za-z0-9_\-]{16,}", "API 密钥"),
    (r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}", "GitHub token"),
    (r"\bgithub_pat_[A-Za-z0-9_]{20,}", "GitHub token"),
    (r"\bAKIA[0-9A-Z]{16}\b", "AWS access key"),
    (r"\bxox[baprs]-[A-Za-z0-9\-]{10,}", "Slack token"),
    (r"(?i)\b(?:password|passwd|secret[_-]?key|api[_-]?key)\s*[:=]\s*\S{6,}", "明文口令/密钥"),
    (r"(?:密码|口令|密钥)\s*[:=：]\s*\S{6,}", "明文口令/密钥"),
]

_ID_CARD = re.compile(
    r"(?<![0-9])"
    r"[1-9]\d{5}"
    r"(?:19|20)\d{2}"
    r"(?:0[1-9]|1[0-2])"
    r"(?:0[1-9]|[12]\d|3[01])"
    r"\d{3}[\dXx]"
    r"(?![0-9])"
)
_BANK_CARD = re.compile(r"(?<![0-9])(\d{16,19})(?![0-9])")
_PHONE = re.compile(r"(?<![0-9])1[3-9]\d{9}(?![0-9])")
_ADDRESS = re.compile(
    r"[一-龥]{2,10}(?:省|自治区|市)"
    r"[一-龥]{0,10}(?:市|区|县|旗)"
    r"[一-龥]{0,24}"
    r"(?:\s*\d+\s*号楼|\s*\d+\s*栋|\s*\d+\s*单元|\s*\d+\s*室|门牌|\s*\d+\s*号院|\s*\d+\s*号(?:楼|院)?)"
)
_HEALTH = re.compile(
    r"(?:确诊|诊断为|检查出|患有|得的?是|病历上写)"
    r"[^。；\n]{0,24}"
    r"(?:癌|肿瘤|艾滋|HIV|梅毒|乙肝|丙肝|精神分裂|双相|躁郁|抑郁症|焦虑症|"
    r"糖尿病|心脏病|肾衰竭|肝硬化|白血病|红斑狼疮)"
)
_IDENTITY = re.compile(
    r"(?:我是|本人是|我是(?:一名|一个)?)"
    r"[^。；\n]{0,8}"
    r"(?:同性恋|双性恋|跨性别|出柜)"
    r"|(?:皈依|受洗|入教|信教|信仰)(?:了)?"
    r"[^。；\n]{0,8}"
    r"(?:佛教|基督教|天主教|伊斯兰教|道教|东正教)"
    r"|(?:我是|本人是)(?:中共)?党员"
    r"|(?:性取向|出柜|宗教信仰)\s*[:：]"
    r"[^。；\n]{1,12}"
)


def _hits(text: str) -> list[str]:
    found: list[str] = []
    for pattern, label in _CREDENTIALS:
        if re.search(pattern, text):
            found.append(label)
    if _ID_CARD.search(text):
        found.append("身份证号")
    if _PHONE.search(text):
        found.append("手机号")
    if _ADDRESS.search(text):
        found.append("精确住址")
    if _HEALTH.search(text):
        found.append("健康诊断")
    if _IDENTITY.search(text):
        found.append("敏感身份")
    if "金融账号" not in found:
        for match in _BANK_CARD.finditer(text):
            digits = match.group(1)
            if len(set(digits)) > 1:
                found.append("金融账号")
                break
    return list(dict.fromkeys(found))


def refusal(text: str) -> str | None:
    """Return a user-facing refusal reason, or None if allowed.

    Fail-open on detector failure: the caller still has explicit user
    confirmation and should not break normal chat because a regex failed.
    """
    try:
        if not text or not text.strip():
            return None
        hits = _hits(text)
        if not hits:
            return None
        return (
            f"这条内容含{'、'.join(hits)}，属于不长期保存的类别。"
            "不会写入长期记忆，也不会改成脱敏版假装已记住。"
        )
    except Exception:
        return None
