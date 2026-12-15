"""Source-integrity checks and human assessments, not semantic verification."""
import hashlib
import json
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import store, vectorstore

router = APIRouter(prefix="/reviews", tags=["evidence reviews"])
DISCLAIMER = "Analyst assessed. Source matching does not prove a claim is true."
ASSESSMENTS = ("supported", "inference", "evidence_needed", "contradicted")


def require_engagement(eid):
    if not store.get_engagement(eid):
        raise HTTPException(404, "Engagement not found")


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sources(eid):
    result = vectorstore._user_docs.get(where={"engagement_id": eid})
    return [{"id": key, "filename": meta["filename"],
             "chunk_index": meta["chunk_index"], "text": text,
             "fingerprint": digest(text)}
            for key, meta, text in zip(result["ids"], result["metadatas"], result["documents"])]


def messages(eid):
    with store._conn() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT id, content, created_at FROM chat_messages "
            "WHERE engagement_id=? AND role='assistant' ORDER BY id DESC LIMIT 500", (eid,))]


class ReviewInput(BaseModel):
    message_id: int
    claim: str = Field(min_length=1, max_length=8000)
    status: str
    source_id: str = Field(default="", max_length=500)
    fingerprint: str = Field(default="", max_length=64)
    excerpt: str = Field(default="", max_length=16000)
    note: str = Field(min_length=1, max_length=8000)
    evidence_gap: str = Field(default="", max_length=8000)


@router.get("/{eid}/context")
def context(eid: str):
    require_engagement(eid)
    return {"messages": messages(eid), "sources": sources(eid), "disclaimer": DISCLAIMER}


def annotated_reviews(eid):
    current = {s["id"]: s for s in sources(eid)}
    with store._conn() as conn:
        # Integrity checks must not depend on the recent-answer picker limit.
        rows = conn.execute("""
            SELECT r.payload, m.content FROM evidence_reviews r
            LEFT JOIN chat_messages m ON m.id = json_extract(r.payload, '$.message_id')
                AND m.engagement_id = r.engagement_id AND m.role = 'assistant'
            WHERE r.engagement_id = ?
        """, (eid,)).fetchall()
    result = []
    for row in rows:
        review = json.loads(row["payload"])
        review.setdefault("evidence_gap", "")
        source = current.get(review["source_id"])
        review["source_check"] = (
            "not_attached" if not review["source_id"] else
            "missing" if source is None else
            "changed" if source["fingerprint"] != review["fingerprint"] else "matched")
        review["message_check"] = (
            "matched" if row["content"] == review["original_answer"]
            else "missing_or_changed")
        review["review_needed"] = review["source_check"] != "matched" or review["message_check"] != "matched"
        result.append(review)
    return sorted(result, key=lambda r: r["created_at"])


@router.get("/{eid}")
def list_reviews(eid: str):
    require_engagement(eid)
    return {"reviews": annotated_reviews(eid), "disclaimer": DISCLAIMER}


@router.post("/{eid}")
def create_review(eid: str, req: ReviewInput):
    require_engagement(eid)
    if req.status not in ASSESSMENTS:
        raise HTTPException(400, "Invalid analyst assessment")
    original = next((m for m in messages(eid) if m["id"] == req.message_id), None)
    if not original or not req.claim.strip() or req.claim not in original["content"]:
        raise HTTPException(400, "Claim must be an exact excerpt of this engagement's saved assistant answer")
    if not req.note.strip():
        raise HTTPException(400, "An analyst note is required")
    source = next((s for s in sources(eid) if s["id"] == req.source_id), None)
    if req.source_id:
        if not source:
            raise HTTPException(400, "Source does not belong to this engagement or is missing")
        if req.fingerprint != source["fingerprint"]:
            raise HTTPException(409, "Source changed; reload the review context")
        if not req.excerpt.strip() or req.excerpt not in source["text"]:
            raise HTTPException(400, "Evidence must be an exact excerpt of the selected source")
    elif req.status in ("supported", "contradicted") or req.excerpt or req.fingerprint:
        raise HTTPException(400, "Supported and contradicted assessments require matching source evidence")
    review = req.model_dump()
    review["evidence_gap"] = req.evidence_gap.strip()
    review.update(id=uuid.uuid4().hex, engagement_id=eid, created_at=store._now(),
                  original_answer=original["content"],
                  filename=source["filename"] if source else None,
                  chunk_index=source["chunk_index"] if source else None)
    with store._conn() as conn:
        conn.execute("INSERT INTO evidence_reviews VALUES (?,?,?)",
                     (review["id"], eid, json.dumps(review, ensure_ascii=True)))
    return review


@router.delete("/{eid}/{review_id}")
def delete_review(eid: str, review_id: str):
    require_engagement(eid)
    with store._conn() as conn:
        cur = conn.execute("DELETE FROM evidence_reviews WHERE id=? AND engagement_id=?", (review_id, eid))
        if not cur.rowcount:
            raise HTTPException(404, "Review not found")
    return {"deleted": review_id}


@router.get("/{eid}/export/{fmt}")
def export_reviews(eid: str, fmt: str):
    require_engagement(eid)
    if fmt not in ("json", "md"):
        raise HTTPException(400, "Export format must be json or md")
    reviews = annotated_reviews(eid)
    from .timeline import snapshot, markdown as timeline_markdown
    timeline_data = snapshot(eid)
    summary = {status: sum(r["status"] == status for r in reviews) for status in ASSESSMENTS}
    summary["integrity_review_needed"] = sum(r["review_needed"] for r in reviews)
    if fmt == "json":
        content = json.dumps({"schema_version": 3, "engagement_id": eid, "disclaimer": DISCLAIMER,
                              "summary": summary, "reviews": reviews, "timeline": timeline_data}, indent=2, ensure_ascii=True)
        media = "application/json"
    else:
        def safe(value):
            # Indented code blocks keep multiline source and answer content literal.
            text = str(value if value is not None and value != "" else "Not recorded")
            return "\n".join("    " + line for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
        lines = ["# Evidence-reviewed handover", "", DISCLAIMER,
                 "Original AI answers are preserved. Review labels are human judgements.", "",
                 "## Assessment summary", "",
                 *(f"- {key.replace('_', ' ').capitalize()}: {count}" for key, count in summary.items()), ""]
        originals = {}
        for r in reviews:
            originals[(r["message_id"], r["original_answer"])] = None
            lines += ["## Review " + r["id"], "",
                      "\n\n".join(f"{label}:\n\n{safe(r[key])}" for label, key in (
                          ("Engagement ID", "engagement_id"), ("Message ID", "message_id"),
                          ("Claim", "claim"), ("Analyst assessment", "status"),
                          ("Source", "filename"), ("Chunk", "chunk_index"), ("Source ID", "source_id"),
                          ("Source SHA-256", "fingerprint"), ("Evidence gap", "evidence_gap"),
                          ("Evidence", "excerpt"), ("Source check", "source_check"),
                          ("Message check", "message_check"), ("Integrity review needed", "review_needed"),
                          ("Analyst note / next action", "note"), ("Created", "created_at"))), ""]
        if originals:
            lines += ["## Original assistant answers (unverified)", ""]
            for mid, answer in originals:
                lines += [f"### Answer #{mid}", "", safe(answer), ""]
        content = "\n".join(lines) + '\n\n' + timeline_markdown(timeline_data)
        media = "text/markdown"
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="evidence-handover.{fmt}"'})