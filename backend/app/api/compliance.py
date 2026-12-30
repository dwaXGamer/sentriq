import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import Db, Tenant, audit, owned, tenant
from app.models import ComplianceAssessment, ComplianceResponse, ControlStatus, now
from app.services.frameworks import DEFAULT, frameworks
from app.services.scoring import score_privacy

router = APIRouter(prefix="/compliance", tags=["Data protection"])


class StartIn(BaseModel):
    framework_id: str = DEFAULT


class Answer(BaseModel):
    control_id: str
    status: ControlStatus
    note: Annotated[str, Field(max_length=2000)] | None = None


class AnswersIn(BaseModel):
    responses: Annotated[list[Answer], Field(max_length=200)]


def view(db, c: ComplianceAssessment) -> dict:
    fw = frameworks()[c.framework_id]
    rows = {r.control_id: r for r in db.scalars(select(ComplianceResponse).where(
        ComplianceResponse.compliance_assessment_id == c.id))}
    return {"id": c.id, "created_at": c.created_at, "completed_at": c.completed_at, "framework": fw,
            "responses": {k: {"status": r.status, "note": r.note} for k, r in rows.items()},
            "score": score_privacy([r.status for r in rows.values()], len(fw["controls"]))}


@router.get("/frameworks")
def list_frameworks(t: Tenant = tenant("read")):
    return list(frameworks().values())


@router.get("/assessments")
def list_(db: Db, t: Tenant = tenant("read")):
    return [view(db, c) for c in db.scalars(select(ComplianceAssessment).where(
        ComplianceAssessment.organisation_id == t.org.id).order_by(ComplianceAssessment.created_at.desc()).limit(20))]


@router.post("/assessments", status_code=201)
def start(body: StartIn, request: Request, db: Db, t: Tenant = tenant("compliance")):
    fw = frameworks().get(body.framework_id)
    if not fw:
        raise HTTPException(404, "Framework not found")
    c = ComplianceAssessment(organisation_id=t.org.id, framework_id=fw["id"], framework_version=fw["version"],
                             created_by=t.user.id)
    db.add(c)
    audit(db, "compliance.started", request, t.user.id, t.org.id, fw["id"])
    db.commit()
    return view(db, c)


@router.get("/assessments/{cid}")
def get(cid: uuid.UUID, db: Db, t: Tenant = tenant("read")):
    return view(db, owned(db, ComplianceAssessment, cid, t))


@router.post("/assessments/{cid}/responses")
def answer(cid: uuid.UUID, body: AnswersIn, request: Request, db: Db, t: Tenant = tenant("compliance")):
    c = owned(db, ComplianceAssessment, cid, t)
    valid = {x["id"] for x in frameworks()[c.framework_id]["controls"]}
    if any(r.control_id not in valid for r in body.responses):
        raise HTTPException(422, "Unknown question")
    rows = {r.control_id: r for r in db.scalars(select(ComplianceResponse).where(
        ComplianceResponse.compliance_assessment_id == c.id).with_for_update())}
    for r in body.responses:
        row = rows.get(r.control_id)
        if not row:
            row = rows[r.control_id] = ComplianceResponse(organisation_id=t.org.id, compliance_assessment_id=c.id,
                                                          control_id=r.control_id)
            db.add(row)
        row.status, row.note, row.updated_by = r.status, r.note, t.user.id
    c.completed_at = (c.completed_at or now()) if len(rows) == len(valid) else None
    audit(db, "compliance.answered", request, t.user.id, t.org.id, count=len(body.responses))
    db.commit()
    return view(db, c)
