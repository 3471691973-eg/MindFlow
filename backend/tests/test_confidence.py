"""Pure unit tests for deterministic confidence scoring (no database)."""

from apps.memory.services.candidates import parse_candidates
from apps.memory.services.confidence import score, score_candidate


def test_explicit_self_statement_scores_high():
    value = score(
        text="用户偏好结论先行的回答",
        category="preference",
        basis="explicit",
        scope="self",
        evidence="我喜欢结论先行的回答",
        source_content="我喜欢结论先行的回答",
    )
    assert value >= 0.85


def test_inferred_statement_scores_lower():
    explicit = score(
        text="用户喜欢咖啡",
        category="preference",
        basis="explicit",
        scope="self",
        evidence="我喜欢咖啡",
        source_content="我喜欢咖啡",
    )
    inferred = score(
        text="用户喜欢咖啡",
        category="preference",
        basis="inferred",
        scope="self",
        evidence="我喜欢咖啡",
        source_content="我喜欢咖啡",
    )
    assert inferred < explicit
    assert 0.60 <= inferred < 0.85


def test_transient_statement_falls_below_pending():
    value = score(
        text="用户今天去了超市",
        category="preference",
        basis="inferred",
        scope="self",
        evidence="我今天去了超市",
        source_content="我今天去了超市",
    )
    assert value < 0.60


def test_pure_third_person_is_capped_low():
    value = score(
        text="他的技术栈很强",
        category="stack",
        basis="inferred",
        scope="other",
        evidence="他的技术栈很强",
        source_content="他的技术栈很强",
    )
    assert value <= 0.45


def test_other_person_possessive_is_pending_at_most():
    value = score(
        text="用户朋友的咖啡店很好",
        category="people",
        basis="explicit",
        scope="self",
        evidence="我朋友的咖啡店很好",
        source_content="我朋友的咖啡店很好",
    )
    assert value <= 0.79
    assert value >= 0.60


def test_explicit_directive_raises_score():
    without = score(
        text="用户想学吉他",
        category="goals",
        basis="inferred",
        scope="self",
        evidence="我想学吉他",
        source_content="我想学吉他",
    )
    with_directive = score(
        text="用户想学吉他",
        category="goals",
        basis="inferred",
        scope="self",
        evidence="我想学吉他",
        source_content="记住我想学吉他",
    )
    assert with_directive > without


def test_hypothetical_is_capped_low():
    value = score(
        text="用户以后可能会学习 Rust",
        category="goals",
        basis="explicit",
        scope="self",
        evidence="如果我以后学 Rust",
        source_content="如果我以后学 Rust，可能会用它写 CLI 工具",
    )
    assert value <= 0.45


def test_conflict_penalty_is_applied():
    normal = score(
        text="用户使用 Django 开发",
        category="stack",
        basis="explicit",
        scope="self",
        evidence="我用 Django 开发",
        source_content="我用 Django 开发",
    )
    conflicted = score(
        text="用户使用 Django 开发",
        category="stack",
        basis="explicit",
        scope="self",
        evidence="我用 Django 开发",
        source_content="我用 Django 开发",
        conflict=True,
    )
    assert conflicted < normal


def test_parse_candidates_bounds_untrusted_output():
    parsed = parse_candidates(
        [
            {
                "category": "invalid",
                "text": "非法分类",
            },
            {
                "category": "preference",
                "text": "用户喜欢咖啡",
                "keywords": ["咖啡", "饮品"],
                "importance": 99,
                "evidence": "我喜欢咖啡",
                "basis": "explicit",
                "scope": "self",
            },
        ]
    )
    assert len(parsed) == 1
    assert parsed[0]["category"] == "preference"
    assert parsed[0]["importance"] == 5
    assert 2 <= len(parsed[0]["keywords"]) <= 5


def test_score_candidate_uses_inferred_scope():
    candidate = {
        "category": "stack",
        "text": "他的技术栈很强",
        "evidence": "他的技术栈很强",
        "basis": "inferred",
    }
    assert score_candidate(candidate, source_content="他的技术栈很强") <= 0.45
