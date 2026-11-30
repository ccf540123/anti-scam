"""AI 預審建議只供顯示：不進人工答案，公開 JSON 也不留個資樣式。"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

from scripts.build_ai_prescreen_public import (  # noqa: E402
    FORBIDDEN_PUBLIC_KEYS,
    PUBLIC_FIELDS,
    find_pii_issues,
    load_items,
    match_suggestions,
    public_suggestion,
    redact_prescreen_text,
)
from scripts.import_ptt_candidates_to_review import canonicalize_url  # noqa: E402

PHONE_DIGITS = (
    "422351209",
    "0225487754",
    "0800700365",
    "0422341902",
    "0226962716",
    "886934089379",
    "0422912715",
    "0225193828",
    "886918135343",
    "0287127699",
)

JOURNALIST_NAMES = (
    "阮南輝",
    "張淑娟",
    "邱金蘭",
    "陳依旻",
    "游明煌",
    "羅翊宬",
    "黃名璽",
    "楊政郡",
    "王英傑",
    "錢利忠",
    "吳門鍵",
    "廖雅欣",
    "何膶榮",
    "游文寶",
    "王宏舜",
    "陳金章",
    "廖炳棋",
)


def _sample_row(**overrides) -> dict:
    row = {
        "review_id": "ptt_sample",
        "title": "[電話] +422351209假冒警察騙取個人資料",
        "title_contains_pii": "yes",
        "url": "https://www.ptt.cc/bbs/Bunco/M.1.html",
        "content_relevant": "yes",
        "human_review_status": "pending",
        "evidence_level": "suspected_case",
        "incident_outcome": "attempted",
        "author_vs_third_party": "author_firsthand",
        "scam_type": "假冒檢警",
        "evidence_quotes": ["我叫王小明", "我的 LINE ID: cool_cat", "匯款帳號 1234567890123"],
        "triage_bucket": "priority_human_verify",
        "rationale": "記者阮南輝／即時報導，劉姓老婦與林小姐未匯款",
        "annotator": "Grok Bot AI 輔助預篩（非人工審查結果）",
        "batch": "batch1",
    }
    row.update(overrides)
    return row


def test_redacts_phone_line_account_and_names():
    redacted = [
        ("假冒 +422351209 警察", "422351209", "[PHONE]"),
        ("電話 0912-345-678", "0912345678", "[PHONE]"),
        ("我的 LINE ID: cool_cat", "cool_cat", "[CHAT_ID]"),
        ("匯款帳號 1234567890123", "1234567890123", "[ACCOUNT]"),
        ("記者阮南輝／即時報導", "阮南輝", "記者[NAME]"),
        ("劉姓老婦報案", "劉姓", "[NAME]"),
        ("當初林小姐按到網購", "林小姐", "[NAME]"),
        ("向蔡翁借款", "蔡翁", "[NAME]"),
        ("我叫王小明，請匯款", "王小明", "[NAME]"),
    ]
    for original, secret, marker in redacted:
        cleaned = redact_prescreen_text(original)
        assert secret not in cleaned
        assert marker in cleaned

    kept = redact_prescreen_text("沒想到客服小姐一接起來，信件含姓名與地址")
    assert "客服小姐" in kept
    assert "姓名" in kept


def test_public_record_drops_title_and_human_answer_fields():
    suggestion = public_suggestion(_sample_row())
    assert set(suggestion) == set(PUBLIC_FIELDS)
    assert not (set(suggestion) & FORBIDDEN_PUBLIC_KEYS)
    blob = json.dumps(suggestion, ensure_ascii=False)
    assert "422351209" not in blob
    assert "王小明" not in blob
    assert "cool_cat" not in blob
    assert "1234567890123" not in blob
    assert "阮南輝" not in blob
    assert suggestion["evidence_level"] == "suspected_case"
    assert "content_relevant" not in suggestion


def test_url_fallback_attaches_same_article_on_the_other_stage():
    stage1 = [
        {
            "review_id": "ptt_aaaaaaaaaaaa",
            "article_url": "https://www.ptt.cc/bbs/Bunco/M.1.html",
        }
    ]
    stage2 = [
        {
            "review_id": "ptt2_bbbbbbbbbbbb",
            "article_url": "https://www.ptt.cc/bbs/Bunco/M.1.html/",
        }
    ]
    matched, report = match_suggestions([_sample_row(review_id="ptt_aaaaaaaaaaaa")], stage1, stage2)
    assert report["matched_by_review_id"] == 1
    assert report["unmatched_source_rows"] == 0
    assert report["stage2_via_url"] == 1
    assert set(matched) == {"ptt_aaaaaaaaaaaa", "ptt2_bbbbbbbbbbbb"}
    assert matched["ptt_aaaaaaaaaaaa"] == matched["ptt2_bbbbbbbbbbbb"]
    blob = json.dumps(matched, ensure_ascii=False)
    assert "content_relevant" not in blob
    assert "王小明" not in blob


def test_unmatched_ai_row_is_not_invented_onto_an_article():
    stage1 = [
        {
            "review_id": "ptt_other",
            "article_url": "https://www.ptt.cc/bbs/Bunco/M.8.html",
        }
    ]
    matched, report = match_suggestions(
        [_sample_row(review_id="ptt_missing", url="https://www.ptt.cc/bbs/Bunco/M.9.html")],
        stage1,
        [],
    )
    assert matched == {}
    assert report["unmatched_review_ids"] == ["ptt_missing"]


def test_committed_json_matches_review_pages_and_has_no_raw_pii():
    payload = json.loads((ROOT / "docs" / "review" / "ai_prescreen.json").read_text(encoding="utf-8"))
    stage1 = load_items(ROOT / "docs" / "review" / "items.csv")
    stage2 = load_items(ROOT / "docs" / "review" / "stage2_items.csv")
    suggestions = payload["suggestions"]

    assert "非人工審查" in payload["notice"]
    assert "ptt_review_answers" in payload["notice"]
    assert payload["source_count"] == 957
    assert payload["matched_by_review_id"] == 957
    assert payload["unmatched_source_rows"] == 0
    assert payload["stage1_direct"] == 849
    assert payload["stage2_direct"] == 108
    assert payload["stage1_via_url"] == 0
    assert payload["stage2_via_url"] == 7
    assert payload["triage_counts"]["priority_human_verify"] == 267
    assert sum(payload["triage_counts"].values()) == 957

    stage1_ids = {row["review_id"] for row in stage1}
    stage2_ids = {row["review_id"] for row in stage2}
    assert set(suggestions) <= stage1_ids | stage2_ids
    assert find_pii_issues(suggestions) == []

    stage1_keys = [key for key in suggestions if key.startswith("ptt_") and not key.startswith("ptt2_")]
    stage2_keys = [key for key in suggestions if key.startswith("ptt2_")]
    assert len(stage1_keys) == 849
    assert len(stage2_keys) == 115
    copied = [key for key in stage2_keys if "ptt_" + key[len("ptt2_") :] in suggestions]
    assert len(copied) == 7

    stage1_by_url = {canonicalize_url(row["article_url"]): row["review_id"] for row in stage1}
    for key in copied:
        stage2_row = next(row for row in stage2 if row["review_id"] == key)
        twin = stage1_by_url[canonicalize_url(stage2_row["article_url"])]
        assert twin in suggestions
        assert suggestions[key] == suggestions[twin]

    missing_stage1 = stage1_ids - set(suggestions)
    missing_stage2 = stage2_ids - set(suggestions)
    assert len(missing_stage1) == 341
    assert missing_stage2 == {"ptt2_0652bc7ab10a"}
    missing_url = next(
        canonicalize_url(row["article_url"])
        for row in stage2
        if row["review_id"] == "ptt2_0652bc7ab10a"
    )
    assert stage1_by_url[missing_url] in missing_stage1

    raw_file = (ROOT / "docs" / "review" / "ai_prescreen.json").read_text(encoding="utf-8")
    for digits in PHONE_DIGITS:
        assert digits not in raw_file
    for name in JOURNALIST_NAMES:
        assert name not in raw_file
    for suggestion in suggestions.values():
        assert set(suggestion) == set(PUBLIC_FIELDS)
        assert "content_relevant" not in suggestion
        assert "human_review_status" not in suggestion


def _function_body(source: str, name: str) -> str:
    marker = f"function {name}("
    start = source.find(marker)
    assert start != -1, name
    brace = source.find("{", start)
    depth = 0
    for index in range(brace, len(source)):
        char = source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[brace : index + 1]
    raise AssertionError(name)


def test_review_page_does_not_autofill_or_save_ai_suggestions():
    app = (ROOT / "docs" / "review" / "app.js").read_text(encoding="utf-8")
    ai_script = (ROOT / "docs" / "review" / "ai_prescreen.js").read_text(encoding="utf-8")
    html = (ROOT / "docs" / "review" / "index.html").read_text(encoding="utf-8")

    for forbidden in (
        "ptt_review_answers",
        "upsert",
        "setChoice",
        "supabase",
        ".value",
        "content_relevant",
        "url_relevant",
        "keywordsInput",
        "innerHTML",
    ):
        assert forbidden not in ai_script
    assert "createElement" in ai_script
    assert "textContent" in ai_script
    assert "AI 預審建議（非人工審查）" in ai_script
    assert "無 AI 建議" in ai_script

    progress = _function_body(app, "updateProgress")
    assert "visibleIndexes" not in progress
    assert "items.length" in progress
    assert "items.filter(isFilled)" in progress
    assert "AiPrescreen" not in progress

    for name in ("saveCurrent", "collectForm", "mergeItems"):
        body = _function_body(app, name)
        assert "AiPrescreen" not in body
        assert "triage_bucket" not in body
        assert "evidence_level" not in body
        assert "evidence_quotes" not in body

    render = _function_body(app, "render")
    assert "AiPrescreen.show" in render
    assert 'setChoice("content_relevant", item.content_relevant' in render
    assert 'setChoice("url_relevant", item.url_relevant' in render

    assert "ai_prescreen.js" in html
    assert "AI 預審建議（非人工審查）" in html
    grids = re.findall(r'<div class="choice-grid".*?</div>', html, re.S)
    assert len(grids) >= 3
    for grid in grids:
        assert "active" not in grid

    subprocess.check_call(["node", "--check", str(ROOT / "docs" / "review" / "app.js")])
    subprocess.check_call(["node", "--check", str(ROOT / "docs" / "review" / "ai_prescreen.js")])
