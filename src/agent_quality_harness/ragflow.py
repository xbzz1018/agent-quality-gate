"""Document recall over paired RAGFlow retrieval responses, in original chunk order."""

from statistics import fmean
from typing import Annotated, Any

from pydantic import BaseModel, Field, TypeAdapter, ValidationError

Identifier = Annotated[str, Field(pattern=r"^\S+$")]


class Chunk(BaseModel):
    document_id: Identifier


class RetrievalData(BaseModel):
    chunks: list[Chunk]


class Retrieval(BaseModel):
    code: int = Field(ge=0, le=0)
    data: RetrievalData

    def score(self, expected: set[str], k: int) -> tuple[dict[str, Any], set[str]]:
        hits = set()
        first_rank = None
        for rank, chunk in enumerate(self.data.chunks[:k], start=1):
            if chunk.document_id in expected:
                hits.add(chunk.document_id)
                if first_rank is None:
                    first_rank = rank
        return {"recall": len(hits) / len(expected), "first_rank": first_rank}, hits


class RetrievalCase(BaseModel):
    case_id: Identifier
    expected_document_ids: list[Identifier] = Field(min_length=1)
    baseline: Retrieval
    candidate: Retrieval


_CASES = TypeAdapter(Annotated[list[RetrievalCase], Field(min_length=1)])


def compare_retrieval(raw: object, k: int) -> dict[str, Any]:
    return compare_cutoffs(raw, [k])[0]


def compare_cutoffs(raw: object, cutoffs: list[int]) -> list[dict[str, Any]]:
    if not cutoffs or min(cutoffs) < 1:
        raise ValueError("--k must be positive")
    try:
        cases = _CASES.validate_python(raw, strict=True)
    except ValidationError as exc:
        # Raw responses can contain document text. Report only the field and failed check.
        error = exc.errors(include_input=False)[0]
        location = ".".join(map(str, error["loc"])) or "root"
        raise ValueError(f"invalid cases at {location}: {error['msg']}") from None

    seen = set()
    for index, case in enumerate(cases):
        if case.case_id in seen:
            raise ValueError(f"duplicate case_id at index {index}")
        seen.add(case.case_id)

    unique = dict.fromkeys(cutoffs)
    return [_report(cases, k, include_ranking=len(unique) > 1) for k in unique]


def _report(cases: list[RetrievalCase], k: int, *, include_ranking: bool) -> dict[str, Any]:
    rows = []
    for case in cases:
        expected = set(case.expected_document_ids)
        baseline, before = case.baseline.score(expected, k)
        candidate, after = case.candidate.score(expected, k)
        rows.append({
            "case_id": case.case_id,
            "baseline": baseline,
            "candidate": candidate,
            "lost": sorted(before - after),
            "gained": sorted(after - before),
        })
    report: dict[str, Any] = {
        "k": k,
        "mean_recall": {
            side: fmean(row[side]["recall"] for row in rows) for side in ("baseline", "candidate")
        },
        "cases": rows,
    }
    if include_ranking:
        report["hit_rate"] = {}
        report["mrr"] = {}
        for side in ("baseline", "candidate"):
            ranks = [row[side]["first_rank"] for row in rows]
            report["hit_rate"][side] = fmean(rank is not None for rank in ranks)
            report["mrr"][side] = fmean(1 / rank if rank else 0 for rank in ranks)
    return report
