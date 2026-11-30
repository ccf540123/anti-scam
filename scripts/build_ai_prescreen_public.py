"""把 AI 輔助預篩 JSONL 收成審查頁用的靜態 JSON。

這支程式只讀檔、寫檔。不會連線 Supabase，也不會改 ptt_review_answers。
公開的 GitHub Pages 會直接提供產出的 JSON，所以只留審查時要看的欄位，
並遮蔽電話、帳號、LINE ID 與人名。

用法：
  python scripts/build_ai_prescreen_public.py --input path/to/ai_prescreen.jsonl
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.import_ptt_candidates_to_review import canonicalize_url
from scripts.pii_patterns import redact

DEFAULT_STAGE1 = ROOT / "docs" / "review" / "items.csv"
DEFAULT_STAGE2 = ROOT / "docs" / "review" / "stage2_items.csv"
DEFAULT_OUTPUT = ROOT / "docs" / "review" / "ai_prescreen.json"

PUBLIC_FIELDS = (
    "evidence_level",
    "incident_outcome",
    "author_vs_third_party",
    "scam_type",
    "evidence_quotes",
    "triage_bucket",
    "rationale",
)

# 審查頁不能從這份檔案把 AI 結果塞進人工答案。
FORBIDDEN_PUBLIC_KEYS = {
    "title",
    "url",
    "article_url",
    "content",
    "content_relevant",
    "url_relevant",
    "keywords",
    "human_notes",
    "human_review_status",
    "reviewer",
    "review_status",
    "annotator",
    "title_contains_pii",
    "batch",
    "label_version",
}

NOTICE = "AI 預審建議（非人工審查）。只供審查頁顯示，不可寫入 ptt_review_answers，也不會自動選取或儲存人工答案。"

# 單姓 + 男/女。這些兩字不是人名。
_GENDER_BLOCK = {
    "美女",
    "宅男",
    "父女",
    "母女",
    "子女",
    "兒女",
    "男女",
    "女友",
    "男友",
    "女生",
    "男生",
    "女人",
    "男人",
    "少女",
    "惡女",
    "小女",
    "工女",
    "陸女",
    "國女",
    "名女",
    "問女",
    "免女",
    "個男",
    "科男",
    "依女",
    "戀女",
    "生女",
    "女星",
    "八女",
}

# 常見姓氏。只用在「姓 + 男/女」這種新聞簡稱，例如林男、黃女。
_SURNAMES = set(
    "趙錢孫李周吳鄭王馮陳褚衛蔣沈韓楊朱秦尤許何呂施張孔曹嚴華金魏陶姜"
    "戚謝鄒喻柏水竇章雲蘇潘葛奚范彭郎魯韋昌馬苗鳳花方俞任袁柳唐羅薛伍"
    "余米貝姚孟顧平黃和穆蕭尹邵湛汪祁毛禹狄明臧計伏成戴談宋茅龐熊紀舒"
    "屈項祝董梁杜阮藍閔席季麻強賈路婁危江童顏郭梅盛林刁鍾徐邱駱高夏蔡"
    "田樊胡凌霍虞萬支柯昝管盧莫經房裘繆干解應宗丁宣鄧郁單杭洪包諸左石"
    "崔吉鈕龔程嵇邢滑裴陸榮翁荀羊於惠甄加封芮羿儲靳汲邴糜松井段富巫烏"
    "焦巴弓牧隗山谷車侯宓蓬全郗班仰秋仲伊宮寧仇欒暴甘鈄厲戎祖武符劉景"
    "詹束龍葉幸司韶郜黎薊薄印宿白懷蒲邰從鄂索咸籍賴卓藺屠蒙池喬陰鬱胥"
    "能蒼雙聞莘黨翟譚貢勞逄姬申扶堵冉宰酈雍卻璩桑桂濮牛壽通邊扈燕冀浦"
    "尚農溫別莊晏柴瞿閻充慕連茹習宦艾魚容向古易慎戈廖庾終暨居衡步都耿"
    "滿弘匡國文寇廣祿闕東歐殳沃利蔚越夔隆師鞏聶晁勾敖融冷訾辛闞那簡饒"
    "空曾毋沙乜養鞠須豐巢關蒯相查后荊紅游竺權逯蓋益桓公"
)

_JOURNALIST = re.compile(
    r"記者(?:[\u4e00-\u9fff]{2,4}[、，,])*[\u4e00-\u9fff]{2,4}"
    r"(?=[／/]|報導|編譯|台北|高雄|基隆|綜合|即時|龍崎|宜蘭|中壢|特派|[0-9])"
)
_PRE_JOURNALIST = re.compile(r"[\u4e00-\u9fff]{2,4}(?=｜[^\n｜]{0,24}記者)")
_SURNAME_MARK = re.compile(r"([\u4e00-\u9fff])姓")
_HONORIFIC = re.compile(r"(?<![客服])[\u4e00-\u9fff](?:先生|小姐|女士)")
_ELDER = re.compile(r"[\u4e00-\u9fff]翁")
_GENDER = re.compile(r"[\u4e00-\u9fff][男女]")
_GENDER_PREV_SKIP = set("大中外全南北東西韓日美英台港")
_PLUS_PHONE = re.compile(r"[+＋]\d{6,15}")
_DANGLING_PLUS = re.compile(r"[+＋]\s*\[PHONE\]")

_FIELD_PII_PATTERNS = (
    ("mobile", re.compile(r"(?<!\d)09\d{8}(?!\d)")),
    ("mobile_split", re.compile(r"(?<!\d)09\d{2}[-\s.]?\d{3}[-\s.]?\d{3}(?!\d)")),
    ("plus886", re.compile(r"[+＋]886")),
    ("intl_plus", re.compile(r"[+＋]\d{7,}")),
    ("landline_glued", re.compile(r"(?<!\d)0[2-8]\d{7,9}(?!\d)")),
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("national_id", re.compile(r"(?<![A-Za-z0-9])[A-Za-z][12]\d{8}(?!\d)")),
    (
        "line_id",
        re.compile(
            r"(?i)(?:line\s*id|line\s*帳號|微信號|wechat\s*id|telegram\s*id|tg\s*id)"
            r"\s*[:：]?\s*[A-Za-z][A-Za-z0-9._-]{2,}"
        ),
    ),
    ("account", re.compile(r"(?<!\d)\d{13,16}(?!\d)")),
    ("my_name", re.compile(r"我叫[\u4e00-\u9fff]{2,4}")),
    ("journalist_name", _JOURNALIST),
    ("pre_journalist", _PRE_JOURNALIST),
)


def _replace_honorific(match: re.Match[str]) -> str:
    """只遮蔽「單姓 + 先生／小姐／女士」，例如林小姐、錢先生。客服小姐保留。"""
    if match.group(0)[0] not in _SURNAMES:
        return match.group(0)
    return "[NAME]"


def _replace_surname(match: re.Match[str]) -> str:
    """只遮蔽「單姓 + 姓」，例如劉姓。姓名、姓氏這兩個詞保留。"""
    following = match.string[match.end() : match.end() + 1]
    if following in {"名", "氏"}:
        return match.group(0)
    if match.group(1) not in _SURNAMES:
        return match.group(0)
    return "[NAME]"


def _replace_elder(match: re.Match[str]) -> str:
    text = match.group(0)
    if text in {"老翁", "富翁", "主人"} or text[0] not in _SURNAMES:
        return text
    return "[NAME]"


def _replace_gender(match: re.Match[str]) -> str:
    text = match.group(0)
    if text in _GENDER_BLOCK or text[0] not in _SURNAMES:
        return text
    if match.start() > 0 and match.string[match.start() - 1] in _GENDER_PREV_SKIP:
        return text
    return "[NAME]"


def redact_prescreen_text(text: str) -> str:
    """遮蔽預審文字裡的電話、帳號、LINE ID 與人名。"""
    output = "" if text is None else str(text)
    output = _JOURNALIST.sub("記者[NAME]", output)
    output = _PRE_JOURNALIST.sub("[NAME]", output)
    output = _SURNAME_MARK.sub(_replace_surname, output)
    output = _HONORIFIC.sub(_replace_honorific, output)
    output = _ELDER.sub(_replace_elder, output)
    output = _GENDER.sub(_replace_gender, output)
    output = redact(output)
    output = _PLUS_PHONE.sub("[PHONE]", output)
    output = _DANGLING_PLUS.sub("[PHONE]", output)
    return output


def public_suggestion(raw: dict) -> dict:
    """只留審查頁要顯示的欄位。標題不放進公開檔，避免個資標題外流。"""
    quotes = []
    for quote in raw.get("evidence_quotes") or []:
        cleaned = redact_prescreen_text(quote).strip()
        if cleaned:
            quotes.append(cleaned)
    suggestion = {
        "evidence_level": str(raw.get("evidence_level") or ""),
        "incident_outcome": str(raw.get("incident_outcome") or ""),
        "author_vs_third_party": str(raw.get("author_vs_third_party") or ""),
        "scam_type": redact_prescreen_text(raw.get("scam_type") or ""),
        "evidence_quotes": quotes,
        "triage_bucket": str(raw.get("triage_bucket") or ""),
        "rationale": redact_prescreen_text(raw.get("rationale") or ""),
    }
    unknown = set(suggestion) - set(PUBLIC_FIELDS)
    leaked = set(suggestion) & FORBIDDEN_PUBLIC_KEYS
    if unknown or leaked:
        raise RuntimeError(f"預審公開欄位不對: {unknown or leaked}")
    return suggestion


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def load_items(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _index_items(rows: list[dict]) -> tuple[dict[str, dict], dict[str, list[str]]]:
    by_id: dict[str, dict] = {}
    by_url: dict[str, list[str]] = {}
    for row in rows:
        review_id = str(row.get("review_id") or "").strip()
        if not review_id:
            continue
        by_id[review_id] = row
        url = canonicalize_url(row.get("article_url") or row.get("url") or "")
        if url:
            by_url.setdefault(url, []).append(review_id)
    return by_id, by_url


def match_suggestions(
    ai_rows: list[dict],
    stage1: list[dict],
    stage2: list[dict],
) -> tuple[dict[str, dict], dict]:
    """用 review_id 對應審查文章。同一網址若在另一階段，也掛上同一則建議。

    第一階段編號是 ptt_ + 網址 SHA1 前 12 碼。
    第二階段是同一套雜湊，前綴改成 ptt2_。
    """
    stage1_ids, stage1_urls = _index_items(stage1)
    stage2_ids, stage2_urls = _index_items(stage2)
    known_ids = set(stage1_ids) | set(stage2_ids)

    suggestions: dict[str, dict] = {}
    unmatched: list[str] = []
    stage1_direct = 0
    stage2_direct = 0
    stage1_via_url = 0
    stage2_via_url = 0

    for raw in ai_rows:
        review_id = str(raw.get("review_id") or "").strip()
        suggestion = public_suggestion(raw)
        attached = False
        if review_id in known_ids:
            suggestions[review_id] = suggestion
            attached = True
            if review_id in stage1_ids:
                stage1_direct += 1
            if review_id in stage2_ids:
                stage2_direct += 1

        url = canonicalize_url(str(raw.get("url") or raw.get("article_url") or ""))
        related = []
        if url:
            related.extend(stage1_urls.get(url) or [])
            related.extend(stage2_urls.get(url) or [])
        for other_id in related:
            if other_id == review_id or other_id in suggestions:
                continue
            suggestions[other_id] = suggestion
            attached = True
            if other_id in stage1_ids:
                stage1_via_url += 1
            if other_id in stage2_ids:
                stage2_via_url += 1
        if not attached:
            unmatched.append(review_id or url or "(空白)")

    triage_counts = Counter(str(raw.get("triage_bucket") or "") for raw in ai_rows)
    report = {
        "source_count": len(ai_rows),
        "matched_by_review_id": stage1_direct + stage2_direct,
        "unmatched_source_rows": len(unmatched),
        "unmatched_review_ids": unmatched,
        "stage1_direct": stage1_direct,
        "stage2_direct": stage2_direct,
        "stage1_via_url": stage1_via_url,
        "stage2_via_url": stage2_via_url,
        "stage1_articles": len(stage1_ids),
        "stage2_articles": len(stage2_ids),
        "stage1_with_suggestion": sum(1 for rid in stage1_ids if rid in suggestions),
        "stage2_with_suggestion": sum(1 for rid in stage2_ids if rid in suggestions),
        "suggestion_keys": len(suggestions),
        "triage_counts": dict(triage_counts),
    }
    return suggestions, report


def published_texts(suggestion: dict) -> list[str]:
    texts = [
        str(suggestion.get("scam_type") or ""),
        str(suggestion.get("rationale") or ""),
    ]
    for quote in suggestion.get("evidence_quotes") or []:
        texts.append(str(quote))
    return texts


def find_pii_issues(suggestions: dict[str, dict]) -> list[str]:
    """只檢查會公開的文字，不把 review_id 的十六進位編號當成電話。"""
    issues = []
    for review_id, suggestion in suggestions.items():
        if set(suggestion) - set(PUBLIC_FIELDS):
            issues.append(f"{review_id} 有多餘欄位")
        leaked = set(suggestion) & FORBIDDEN_PUBLIC_KEYS
        if leaked:
            issues.append(f"{review_id} 含禁止欄位 {sorted(leaked)}")
        blob = "\n".join(published_texts(suggestion))
        for name, pattern in _FIELD_PII_PATTERNS:
            found = pattern.search(blob)
            if found:
                issues.append(f"{review_id} {name}: {found.group(0)}")
        for match in _SURNAME_MARK.finditer(blob):
            following = match.string[match.end() : match.end() + 1]
            if following in {"名", "氏"} or match.group(1) not in _SURNAMES:
                continue
            issues.append(f"{review_id} 未遮蔽姓氏: {match.group(0)}")
    return issues


def build_payload(ai_rows: list[dict], stage1: list[dict], stage2: list[dict]) -> dict:
    suggestions, report = match_suggestions(ai_rows, stage1, stage2)
    issues = find_pii_issues(suggestions)
    if issues:
        preview = "\n".join(issues[:20])
        raise RuntimeError(f"公開 JSON 仍有個資樣式:\n{preview}")
    return {
        "notice": NOTICE,
        "source_count": report["source_count"],
        "matched_by_review_id": report["matched_by_review_id"],
        "unmatched_source_rows": report["unmatched_source_rows"],
        "stage1_direct": report["stage1_direct"],
        "stage2_direct": report["stage2_direct"],
        "stage1_via_url": report["stage1_via_url"],
        "stage2_via_url": report["stage2_via_url"],
        "triage_counts": report["triage_counts"],
        "suggestions": dict(sorted(suggestions.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="產生審查頁用的 AI 預審 JSON")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--stage1", type=Path, default=DEFAULT_STAGE1)
    parser.add_argument("--stage2", type=Path, default=DEFAULT_STAGE2)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    ai_rows = load_jsonl(args.input)
    stage1 = load_items(args.stage1)
    stage2 = load_items(args.stage2)
    payload = build_payload(ai_rows, stage1, stage2)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    summary = {key: payload[key] for key in payload if key != "suggestions"}
    summary["suggestion_keys"] = len(payload["suggestions"])
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
