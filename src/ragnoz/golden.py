from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from ragnoz.schemas import GoldenItem, format_validation_error


def _normalize_quote(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", value, flags=re.UNICODE).split())


def _fuzzy_found(quote: str, page: str, threshold: float) -> bool:
    words, haystack = quote.split(), page.split()
    # Ucuz üst sınır (ortak harf sayısı) eşiği geçemezse pahalı ratio() hesaplanmaz; sonuç değişmez.
    bound = SequenceMatcher(None, "", quote)
    for extra in (0, max(1, len(words) // 4)):
        width = len(words) + extra
        for start in range(max(1, len(haystack) - width + 1)):
            candidate = " ".join(haystack[start : start + width])
            bound.set_seq1(candidate)
            if (bound.real_quick_ratio() >= threshold and bound.quick_ratio() >= threshold
                    and SequenceMatcher(None, quote, candidate).ratio() >= threshold):
                return True
    return False


def load_golden(path: str | Path) -> list[GoldenItem]:
    source = Path(path)
    text = source.read_text(encoding="utf-8-sig")
    if source.suffix.lower() in {".jsonl", ".ndjson"}:
        items: list[GoldenItem] = []
        for line_no, line in enumerate(text.split("\n"), 1):
            if not line.strip():
                continue
            try:
                items.append(GoldenItem.model_validate(json.loads(line)))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{source.name} satır {line_no}: geçersiz JSON: {exc.msg}") from exc
            except ValidationError as exc:
                raise ValueError(f"{source.name} satır {line_no}: {format_validation_error(exc)}") from exc
        return items
    raw: Any = yaml.safe_load(text)
    if isinstance(raw, dict):
        raw = raw.get("items", raw.get("questions"))
    if not isinstance(raw, list):
        raise ValueError(f"{source.name}: altın seti bir kayıt listesi veya items alanı içermeli.")  # noqa: TRY004 - girdi hatası
    records: list[GoldenItem] = []
    for number, row in enumerate(raw, 1):
        try:
            records.append(GoldenItem.model_validate(row))
        except ValidationError as exc:
            raise ValueError(f"{source.name} kayıt {number}: {format_validation_error(exc)}") from exc
    return records


def golden_hash(items: list[GoldenItem]) -> str:
    payload = [item.model_dump(mode="json", exclude_none=True) for item in items]
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_golden(
    items: list[GoldenItem], corpus: dict[str, str] | None = None, fuzzy_threshold: float = 0.88
) -> list[str]:
    issues: list[str] = []
    seen: set[str] = set()
    pages: dict[str, str] = {}
    for item in items:
        if item.id in seen:
            issues.append(f"{item.id}: yinelenen ID")
        seen.add(item.id)
        if item.expected_behavior == "answer" and not item.expected_answer and not item.expected_values:
            issues.append(f"{item.id}: answer davranışı için expected_answer/expected_values eksik")
        if item.expected_behavior == "clarify" and not item.clarify_options:
            issues.append(f"{item.id}: clarify davranışı için clarify_options boş")
        for evidence in item.evidence:
            if corpus is None:
                continue
            page = corpus.get(evidence.doc_id)
            if page is None:
                issues.append(f"{item.id}: korpusta olmayan doc_id: {evidence.doc_id}")
                continue
            if evidence.quote:
                quote = _normalize_quote(evidence.quote)
                if evidence.doc_id not in pages:
                    pages[evidence.doc_id] = _normalize_quote(page)
                if quote not in pages[evidence.doc_id] and not _fuzzy_found(quote, pages[evidence.doc_id], fuzzy_threshold):
                    issues.append(f"{item.id}: kanıt alıntısı bulunamadı (eşik {fuzzy_threshold:.2f})")
            if evidence.page is None and evidence.char_start is None and evidence.quote is None:
                issues.append(f"{item.id}: kanıtın sayfa/aralık/alinti konumu belirtilmemiş")
    return issues


def load_corpus_json(path: str | Path) -> dict[str, str]:
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if isinstance(raw, dict):
        return {str(k): str(v) for k, v in raw.items()}
    return {str(p.get("doc_id", p.get("pageid", p.get("id")))): str(p.get("text", p.get("extract", ""))) for p in raw}
