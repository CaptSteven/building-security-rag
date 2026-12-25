"""Build the read-only sparse page index without changing the source catalog."""
import hashlib
import json
import math
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

from security_rag.config import settings
from security_rag.retrieval import VERSION, file_digest, index_path, tokens, unit_vector

SCHEMA = Path(__file__).resolve().parents[1] / "database/sqlite/retrieval_schema.sql"


def build(library: Path) -> dict:
    source = library.resolve()
    target = index_path(source)
    fingerprint = file_digest(source)
    with tempfile.TemporaryDirectory(dir=source.parent) as work:
        temp = Path(work) / target.name
        with closing(sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)) as db, \
                closing(sqlite3.connect(temp)) as out:
            out.execute("PRAGMA foreign_keys=ON")
            out.executescript(SCHEMA.read_text(encoding="utf-8"))
            frequencies = Counter()
            documents = set()
            pages = []
            for page_id, run, asset, text, digest, pdf, original in db.execute("""
                SELECT p.rowid,p.run_id,p.asset_id,p.text,p.text_sha256,p.raw_sha256,a.sha256
                FROM cleaned_pages p JOIN downloaded_pdfs a USING(run_id,asset_id)
                ORDER BY p.rowid
            """):
                if hashlib.sha256(text.encode()).hexdigest() != digest or pdf != original:
                    raise ValueError(f"来源校验失败 {run}/{asset} #{page_id}")
                counts = Counter(tokens(text))
                if counts:
                    pages.append((page_id, counts))
                    frequencies.update(counts.keys())
                    documents.add((run, asset))
            if not pages:
                raise ValueError("没有可索引的清洗文本")
            idf = {word: 1 + math.log((len(pages) + 1) / (count + 1))
                   for word, count in frequencies.items()}
            out.executemany("INSERT INTO terms VALUES (?,?)", idf.items())
            out.executemany("INSERT INTO indexed_pages VALUES (?)", ((pk,) for pk, _ in pages))
            out.executemany("INSERT INTO postings VALUES (?,?,?)", (
                (word, page_id, weight)
                for page_id, counts in pages
                for word, weight in unit_vector(counts, idf).items()
            ))
            info = dict(version=VERSION, library_sha256=fingerprint, documents=len(documents),
                        pages=len(pages), vocabulary=len(idf))
            out.execute("INSERT INTO metadata VALUES (?,?,?,?,?)", tuple(info.values()))
            out.commit()
            if out.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("索引完整性检查失败")
        if file_digest(source) != fingerprint:
            raise ValueError("构建时资料库发生变化，请重新构建")
        temp.replace(target)
    return info


if __name__ == "__main__":
    print(json.dumps(build(settings().library_database), ensure_ascii=False))
