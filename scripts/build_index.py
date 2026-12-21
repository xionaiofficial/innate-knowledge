#!/usr/bin/env python3
"""يبني فهرس المعرفة الفطرية من sources/ ويطلع موقع ثابت جاهز للنشر على GitHub Pages.

الاستخدام:
    python scripts/build_index.py            # بيطلع في _site/
    python scripts/build_index.py --out dist

صيغ الملفات المدعومة جوه sources/ (أي عمق): .jsonl و .json (قائمة) و .csv
كل مدخل فيه: term (اختياري)، text (إجباري)، source (اختياري، الافتراضي اسم الملف).
"""
import argparse
import csv
import json
import re
import shutil
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DOCS_PER_SHARD = 100     # عدد المداخل في كل ملف docs
KEY_LEN = 2              # شاردز البحث بأول حرفين من الكلمة
MIN_TOKEN_LEN = 2
MAX_DF_RATIO = 0.05      # الكلمة اللي في أكتر من 5% من المداخل بتتشال (زي كلمات الوصل)
MIN_MAX_DF = 50
WARN_BYTES = 250 * 1024  # تحذير لو شارد كبر عن كده

_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_ALEF = re.compile(r"[أإآٱ]")
_NON_WORD = re.compile(r"[\W_]+")


def normalize(text):
    """لازم يطابق worker/normalize.js بالظبط."""
    text = str(text).lower()
    text = _DIACRITICS.sub("", text)
    text = _ALEF.sub("ا", text)
    text = text.replace("ة", "ه").replace("ى", "ي")
    return _NON_WORD.sub(" ", text).strip()


def hex_key(key):
    return "_".join(f"{ord(c):04x}" for c in key)


def read_rows(path):
    ext = path.suffix.lower()
    if ext == ".jsonl":
        with path.open(encoding="utf-8-sig") as f:
            for n, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as e:
                    print(f"  ! {path.name} سطر {n}: JSON غلط ({e.msg})", file=sys.stderr)
    elif ext == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, list):
            yield from data
    elif ext == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            yield from csv.DictReader(f)


def collect(sources_dir):
    docs = []
    for path in sorted(sources_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".jsonl", ".json", ".csv"}:
            continue
        count = 0
        try:
            for row in read_rows(path):
                if not isinstance(row, dict):
                    continue
                text = str(row.get("text") or "").strip()
                if not text:
                    continue
                docs.append(
                    {
                        "t": str(row.get("term") or "").strip(),
                        "x": text,
                        "s": str(row.get("source") or path.stem).strip(),
                    }
                )
                count += 1
        except Exception as e:  # ملف واحد بايظ ما يوقفش الباقي
            print(f"  ! {path.name}: {e}", file=sys.stderr)
        print(f"  {path.relative_to(sources_dir)}: {count} مدخل")
    return docs


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    path.write_text(raw, encoding="utf-8")
    size = len(raw.encode("utf-8"))
    if size > WARN_BYTES:
        print(f"  ! {path.name} حجمه {size // 1024} KB (أكبر من {WARN_BYTES // 1024} KB)")


def build_index(docs, out):
    index_dir = out / "index"
    if index_dir.exists():
        shutil.rmtree(index_dir)

    n = len(docs)
    for i in range(0, n, DOCS_PER_SHARD):
        write_json(index_dir / "docs" / f"{i // DOCS_PER_SHARD}.json", docs[i : i + DOCS_PER_SHARD])

    terms = defaultdict(list)     # كلمة رئيسية مطبّعة -> ids
    postings = defaultdict(set)   # كلمة -> ids
    for doc_id, d in enumerate(docs):
        nt = normalize(d["t"])
        if nt:
            terms[nt].append(doc_id)
        for tok in set(normalize(f'{d["t"]} {d["x"]}').split()):
            if len(tok) >= MIN_TOKEN_LEN:
                postings[tok].add(doc_id)

    max_df = max(MIN_MAX_DF, int(n * MAX_DF_RATIO))
    search_shards = defaultdict(dict)
    dropped = 0
    for tok, ids in postings.items():
        if len(ids) > max_df:
            dropped += 1
            continue
        search_shards[tok[:KEY_LEN]][tok] = sorted(ids)

    term_shards = defaultdict(dict)
    for nt, ids in terms.items():
        term_shards[nt[:KEY_LEN]][nt] = ids

    for key, data in search_shards.items():
        write_json(index_dir / "search" / f"{hex_key(key)}.json", data)
    for key, data in term_shards.items():
        write_json(index_dir / "terms" / f"{hex_key(key)}.json", data)

    write_json(
        index_dir / "manifest.json",
        {
            "version": 1,
            "n_docs": n,
            "docs_per_shard": DOCS_PER_SHARD,
            "key_len": KEY_LEN,
            "min_token_len": MIN_TOKEN_LEN,
            "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
    )
    print(f"الفهرس: {n} مدخل، {len(term_shards)} شارد كلمات رئيسية، "
          f"{len(search_shards)} شارد بحث، {dropped} كلمة شائعة اتشالت")


def build_replies(out):
    """يدمج كل ملفات replies/*.json (فئة لكل ملف) في ملف واحد ويتأكد إنه سليم."""
    folder = ROOT / "replies"

    def load(path):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            sys.exit(f"{path.name}: JSON غلط (سطر {e.lineno}، عمود {e.colno}): {e.msg}")

    settings_path = folder / "settings.json"
    ignore = load(settings_path).get("ignore", []) if settings_path.exists() else []
    ignore_set = {normalize(w) for w in ignore}

    def strip(text):  # لازم يطابق strip في worker/replies.js
        return " ".join(w for w in normalize(text).split() if w not in ignore_set)

    categories = []
    for path in sorted(folder.glob("*.json")):
        if path.name == "settings.json":
            continue
        data = load(path)
        categories.append((data.get("order", 100), path.name, data))
    categories.sort(key=lambda c: (c[0], c[1]))

    seen_ids, seen_patterns, intents = set(), {}, []
    for _, fname, data in categories:
        for intent in data.get("intents", []):
            iid = intent.get("id")
            if not iid or iid in seen_ids:
                sys.exit(f"{fname}: id ناقص أو مكرر ({iid!r})")
            seen_ids.add(iid)

            patterns = intent.get("patterns") or []
            if not patterns or not all(isinstance(p, str) and strip(p) for p in patterns):
                sys.exit(f"{fname}: النية {iid}: patterns فاضية أو فيها عنصر فاضي")

            responses = intent.get("responses") or {}
            if not isinstance(responses, dict) or not any(responses.get(l) for l in ("ar", "en")):
                sys.exit(f"{fname}: النية {iid}: لازم responses.ar أو responses.en")
            for lang, lst in responses.items():
                ok = isinstance(lst, list) and all(isinstance(r, str) and r.strip() for r in lst)
                if lang not in ("ar", "en") or not ok:
                    sys.exit(f"{fname}: النية {iid}: responses.{lang} لازم تكون قائمة نصوص (ar أو en بس)")

            for p in patterns:
                key = strip(p)
                if key in seen_patterns and seen_patterns[key] != iid:
                    sys.exit(f"{fname}: النمط {p!r} مكرر بين النية {iid} والنية {seen_patterns[key]}")
                seen_patterns[key] = iid

            intents.append(
                {
                    "id": iid,
                    "category": data.get("category", fname[: -len(".json")]),
                    "patterns": patterns,
                    "responses": responses,
                }
            )

    write_json(out / "replies" / "replies.json", {"ignore": ignore, "intents": intents})
    print(f"الردود: {len(intents)} نية من {len(categories)} ملف")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "_site"))
    out = Path(ap.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)

    print("قراءة sources/ ...")
    docs = collect(ROOT / "sources")
    if not docs:
        print("تنبيه: مفيش مداخل في sources/، الفهرس هيطلع فاضي", file=sys.stderr)
    build_index(docs, out)
    build_replies(out)

    (out / ".nojekyll").write_text("")
    (out / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Innate Knowledge</title>'
        "<p>Innate Knowledge index. Nothing to see here.</p>",
        encoding="utf-8",
    )
    print(f"تمام: {out}")


if __name__ == "__main__":
    main()
