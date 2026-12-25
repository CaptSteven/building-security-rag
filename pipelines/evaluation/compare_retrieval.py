"""Re-run keyword and sparse retrieval over the same frozen draft questions."""
import argparse
import hashlib
import json
from pathlib import Path

from security_rag.config import PROJECT_ROOT as ROOT, settings
from security_rag.library import SearchBody, search, summary

PILOT = "pilot_20261129_v2"
CASES = ROOT / "data/metadata/evaluation" / PILOT / "cases.jsonl"
SOURCES = [
    "backend/src/security_rag/library.py", "backend/src/security_rag/retrieval.py",
    "database/sqlite/retrieval_schema.sql", "pipelines/retrieval.py",
    "pipelines/evaluation/compare_retrieval.py",
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluate(case, mode):
    result = search(SearchBody(question=case["question"], mode=mode, text_source="cleaned", top_k=5))
    page_rank = span_rank = None
    hits = []
    for rank, hit in enumerate(result["evidence"], 1):
        hits.append({k: hit[k] for k in ("run_id", "asset_id", "page", "start", "end", "page_sha256")})
        for ref in case["references"]:
            if (hit["run_id"], hit["asset_id"], hit["page"]) != (
                ref["source_run_id"], ref["asset_id"], ref["page"]
            ):
                continue
            if hit["page_sha256"] != ref["cleaned_page_sha256"] or hit["sha256"] != ref["raw_pdf_sha256"]:
                raise ValueError(f"引用和资料库版本不一致 {case['id']}")
            page_rank = page_rank or rank
            if hit["start"] <= ref["start"] and ref["end"] <= hit["end"]:
                start = ref["start"] - hit["start"]
                if hit["content"][start:start+len(ref["quote"])] != ref["quote"]:
                    raise ValueError(f"引用与页内偏移不匹配 {case['id']}")
                span_rank = span_rank or rank
    return dict(page_rank=page_rank, span_rank=span_rank, generation_blocked=result["generation_blocked"], hits=hits)


def compare():
    baseline = json.loads((ROOT / "reports/evaluation" / PILOT / "baseline-summary.json").read_text())
    if digest(CASES) != baseline["cases_sha256"] or digest(settings().library_database) != baseline["library_sha256"]:
        raise ValueError("评测题或资料库已变化，请建立新的对照批次")
    info = summary()
    cases = [json.loads(line) for line in CASES.read_text().splitlines()]
    modes = ("keyword", "hybrid")
    rows = []
    for case in cases:
        row = {k: case[k] for k in ("id", "kind", "split", "question")}
        row.update({mode: evaluate(case, mode) for mode in modes})
        rows.append(row)
    positive = [r for r in rows if r["kind"] == "supported"]
    negative = [r for r in rows if r["kind"] != "supported"]
    metrics = {}
    for mode in modes:
        metrics[mode] = dict(
            page_hits=sum(bool(r[mode]["page_rank"]) for r in positive),
            span_hits=sum(bool(r[mode]["span_rank"]) for r in positive),
            mrr_at_5=round(sum(1/r[mode]["page_rank"] for r in positive if r[mode]["page_rank"]) / len(positive), 4),
            negative_with_candidates=sum(bool(r[mode]["hits"]) for r in negative),
            negative_blocked_by_rule=sum(r[mode]["generation_blocked"] for r in negative),
            positive_blocked_by_rule=sum(r[mode]["generation_blocked"] for r in positive),
        )
    return dict(
        pilot=PILOT, cases_sha256=digest(CASES), index=info["search_index"],
        source_sha256={p: digest(ROOT / p) for p in SOURCES},
        limitations="Development questions inspected during tuning. No independent test, human approval or generation.",
        source_documents=info["documents"], cleaned_pages=info["clean_pages"],
        positive=len(positive), negative=len(negative), top_k=5, metrics=metrics,
    ), rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", help="Save a new comparison under reports/evaluation/")
    args = parser.parse_args()
    report, rows = compare()
    if args.run_id:
        if not args.run_id.isidentifier() or not args.run_id.isascii():
            parser.error("Use a new alphanumeric run ID with underscores")
        folder = ROOT / "reports/evaluation" / args.run_id
        folder.mkdir(exist_ok=False)
        (folder / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        (folder / "results.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
    print(json.dumps(report, indent=2, ensure_ascii=False))
