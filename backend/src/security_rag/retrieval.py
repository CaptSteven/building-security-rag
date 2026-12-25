"""Sparse page vectors and traceable excerpts for the local SQLite catalog."""
import hashlib
import math
import re
import sqlite3
from collections import Counter
from functools import lru_cache
from pathlib import Path

VERSION = "page-tfidf-v2"
TOKEN = re.compile(r"[a-zA-Z0-9]+(?:[.-][a-zA-Z0-9]+)*|[\u4e00-\u9fff]+")
STOP = set("a an and are as at be by can did do does for from had has have how i in is it its "
           "many much of on or per support supports than that the these this to up was what "
           "when where which with would".split())
# These are search hints only. Neither the stored page nor the citation is translated.
HINTS = {
    "供电": "power supply poe", "电源": "power supply", "功率": "power consumption",
    "功耗": "power consumption", "电压": "voltage vdc", "电流": "current ma",
    "电池": "battery", "备用": "backup auxiliary", "以太网": "ethernet",
    "接线": "wiring connector", "端子": "terminal connector", "继电器": "relay",
    "读卡": "reader readers osdp wiegand", "扇门": "door doors controller",
    "门禁": "door access controller", "门锁": "lock", "开门": "door unlock",
    "协议": "protocols networkprotocols", "防护": "rating protection ip66",
    "温度": "temperature operating", "湿度": "humidity", "重量": "weight",
    "尺寸": "dimensions", "安装": "installation mounting", "高度": "height",
    "镜头": "lens", "焦距": "lens focal mm", "光圈": "iris aperture",
    "分辨率": "resolution resolutions hdtv", "像素": "mp megapixel hdtv",
    "视场角": "field view", "视角": "field view", "视野": "field view",
    "水平": "horizontal", "垂直": "vertical", "红外": "ir infrared illumination",
    "夜视": "ir night", "照明": "illumination", "帧率": "frame fps",
    "摄像": "camera", "视频": "video", "音频": "audio", "全双工": "duplex",
    "对讲": "intercom", "麦克风": "microphone", "扬声器": "speaker",
    "报警": "alarm", "探测": "detection", "距离": "range distance",
    "灵敏度": "sensitivity", "覆盖": "coverage area", "防拆": "tamper",
    "顶盖": "cover", "存储": "storage", "固件": "firmware", "兼容": "compatibility compatible",
    "价格": "price pricing", "售价": "price pricing", "成交价": "price pricing",
}
FUSED = re.compile(r"installation|fullduplex|duplex|wiegand|onvif|osdp|poe|ethernet|resolution|"
                   r"illumination|sensitivity|temperature|detection|reader|voltage|protocols")


def tokens(text):
    for match in TOKEN.finditer(text):
        word = match.group().lower()
        if word[0] >= "\u4e00":
            yield from (word[i:i+2] for i in range(len(word)-1))
        elif len(word) > 1 and word not in STOP:
            yield word
            if "-" in word:
                yield from (part for part in word.split("-") if len(part) > 1 and part not in STOP)
            elif len(word) >= 8:
                # PDF extraction sometimes removes the spaces in an entire line.
                yield from (part for part in FUSED.findall(word) if part != word)


def unit_vector(counts, idf):
    weights = {word: (1 + math.log(count)) * idf[word]
               for word, count in counts.items() if word in idf}
    norm = math.sqrt(sum(w * w for w in weights.values()))
    return {word: w / norm for word, w in weights.items()}


def index_path(library: Path) -> Path:
    return library.with_suffix(".tfidf.sqlite3")


@lru_cache(maxsize=4)
def _sha(path, inode, size, modified):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def file_digest(path):
    stat = path.stat()
    return _sha(path, stat.st_ino, stat.st_size, stat.st_mtime_ns)


def attach_index(db, library):
    """Never serve stale postings after a library restore, upgrade or rebuild."""
    library = library.resolve()
    index = index_path(library)
    if not index.is_file():
        return None
    try:
        db.execute("ATTACH DATABASE ? AS sparse", (f"{index.as_uri()}?mode=ro",))
        info = dict(db.execute("SELECT * FROM sparse.metadata").fetchone())
        if info.get("version") == VERSION and info.get("library_sha256") == file_digest(library):
            db.execute("""SELECT p.page_id,t.idf FROM sparse.postings p JOIN sparse.terms t USING(term)
                        JOIN sparse.indexed_pages USING(page_id) LIMIT 1""")
            return info
    except (OSError, sqlite3.Error, TypeError):
        pass
    return None


def query_features(question, models):
    # Treat a catalog model as a whole token. M1065-LW is not M1065-L.
    identifiers = {word for model in models for word in model.lower().split()
                   if any(c.isdigit() for c in word) and not word.startswith("family-")}
    words = [m.group().lower() for m in TOKEN.finditer(question)]
    requested = identifiers.intersection(words)
    # Resolve common slash notation (e.g. XX-20NB/NBR) only against known model codes.
    for stem, suffix in re.findall(r"([a-z0-9]+-[a-z0-9]+)/([a-z]+)\b", question.lower()):
        expanded = re.sub("[a-z]+$", "", stem) + suffix
        if expanded in identifiers:
            requested.add(expanded)
            words = [w for w in words if w not in (stem, suffix)]
    hints = {name: values for name, values in HINTS.items() if name in question}
    # Ignore question boilerplate when translating a domain term to English.
    counts = Counter(tokens(" ".join(word for word in words if word not in requested
                                   and not (requested and word in ("axis", "optex"))
                                   and not (hints and word[0] >= "\u4e00"))))
    for term in ("是否", "支持", "多少", "什么", "哪些", "可以", "如何", "设备"):
        counts.pop(term, None)
    counts.update(word for values in hints.values() for word in values.split())
    for name in hints:
        counts.update(tokens(name))
    return requested, hints, dict(counts.most_common(96))


def ranked_pages(db, question, scope, args, limit):
    models = [row[0] for row in db.execute("SELECT DISTINCT model FROM downloaded_pdfs WHERE model IS NOT NULL")]
    requested, hints, counts = query_features(question, models)
    # Avoid answering about other products when an absent model is paired with a common term.
    unknown = {word for word in counts if re.fullmatch(r"[a-z]{1,6}\d{4,}(?:-[a-z0-9]+)*", word)
               and not word.startswith(("ieee", "iso", "rfc", "en", "iec"))
               and not any(code.startswith(word + "-") for code in requested)}
    placeholders = ",".join("?" for _ in counts) or "NULL"
    idf = dict(db.execute(f"SELECT term,idf FROM sparse.terms WHERE term IN ({placeholders})", list(counts)))
    query = unit_vector(counts, idf)
    # A sparse dot product of L2-normalized vectors equals cosine similarity.
    scores = Counter()
    matches = Counter()
    for term, page_id, weight in db.execute(
        f"SELECT term,page_id,weight FROM sparse.postings WHERE term IN ({placeholders})", list(counts)
    ):
        scores[page_id] += query[term] * weight
        matches[page_id] += 1

    ranking = []
    single = sum(m.group().lower() in requested for m in TOKEN.finditer(question)) == 1
    explicit_mk2 = single and re.search(r"mk\s*(?:ii|2)(?![a-z0-9])", question, re.I)
    exclude_mk2 = bool(re.search(r"(?:不带|非|without)\s*mk\s*(?:ii|2)(?![a-z0-9])", question, re.I))
    for row in db.execute("""
        SELECT p.rowid, p.page, a.run_id, a.asset_id, a.kind, d.model
        FROM cleaned_pages p JOIN assets a USING(run_id,asset_id)
        JOIN devices d ON d.run_id=a.run_id AND d.device_id=a.device_id WHERE """ + scope, args):
        model = (row["model"] or "").lower().split()
        if unknown:
            continue
        if requested and not requested.intersection(model):
            continue
        if requested and explicit_mk2 and (("mk" in model and "ii" in model) == exclude_mk2):
            continue
        cosine = scores[row["rowid"]]
        # A model-only question can use the catalog even if the PDF broke the identifier across lines.
        if not cosine and not (requested and not hints and not query and
                               not any(word.isascii() for word in counts)):
            continue
        coverage = matches[row["rowid"]] / max(1, len(query))
        score = cosine + 0.12 * coverage
        if requested and row["kind"] == "datasheet":
            score += 0.08
        ranking.append((-score, row["run_id"], row["asset_id"], row["page"], row["rowid"]))
    hits = [(pk, -score, scores[pk]) for score, _, _, _, pk in sorted(ranking)[:limit]]
    return hits, query, {"model_terms": sorted(requested), "unknown_models": sorted(unknown), "translations": hints,
                         "query_terms": sorted(query)}


def excerpt(text, query, size=1300):
    """Choose a high-coverage contiguous window. Offsets refer to the exact page string."""
    if len(text) <= size or not query:
        return 0, text[:size]
    hits = [(m.start(), m.end(), w) for m in TOKEN.finditer(text)
            for w in sorted(set(tokens(m.group())).intersection(query))]
    # Center the excerpt on a tight group of distinct terms, not a distant page header.
    seen = Counter()
    left = 0
    weight = 0
    best = (0, 0)
    start = 0
    for end, (_, stop, term) in enumerate(hits):
        seen[term] += 1
        if seen[term] == 1:
            weight += query[term]
        while left <= end and stop - hits[left][0] > min(420, size):
            old = hits[left][2]
            seen[old] -= 1
            if not seen[old]:
                weight -= query[old]
            left += 1
        if left <= end:
            first = hits[left][0]
            value = (round(weight, 10), first - stop)
            if value > best:
                best = value
                start = max(0, min(len(text)-size, (first + stop - size)//2))
    return start, text[start:start+size]
