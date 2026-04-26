from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterable

from sqlalchemy import case, create_engine, select
from sqlalchemy.orm import joinedload, sessionmaker

from .models import (
    Base,
    Business,
    Claim,
    Document,
    Employees,
    LeaseRequirement,
    Location,
    MessageLog,
    Operations,
    ScoringResult,
    Task,
)


ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "app.db"


engine = create_engine(
    f"sqlite:///{DB_PATH.as_posix()}",
    connect_args={"check_same_thread": False},
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)


@contextmanager
def get_session():
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def touch_business(session, business_id: int) -> None:
    business = session.get(Business, business_id)
    if business:
        business.updated_at = datetime.utcnow()
        session.flush()


def _get_or_create_operations(session, business_id: int) -> Operations:
    operations = session.get(Operations, business_id)
    if operations is None:
        operations = Operations(business_id=business_id)
        session.add(operations)
        session.flush()
    return operations


def _get_or_create_location(session, business_id: int) -> Location:
    location = session.get(Location, business_id)
    if location is None:
        location = Location(business_id=business_id, state="CA")
        session.add(location)
        session.flush()
    return location


def _get_or_create_employees(session, business_id: int) -> Employees:
    employees = session.get(Employees, business_id)
    if employees is None:
        employees = Employees(business_id=business_id)
        session.add(employees)
        session.flush()
    return employees


def create_business(session, name: str, business_type: str | None = None) -> Business:
    business = Business(name=name.strip(), business_type=business_type)
    session.add(business)
    session.flush()
    session.add_all(
        [
            Operations(business_id=business.id),
            Location(business_id=business.id, state="CA"),
            Employees(business_id=business.id),
        ]
    )
    session.flush()
    return business


def update_business_core(session, business_id: int, **fields) -> Business:
    business = session.get(Business, business_id)
    if business is None:
        raise ValueError("Business not found")
    for key, value in fields.items():
        if hasattr(business, key):
            setattr(business, key, value)
    touch_business(session, business_id)
    session.flush()
    return business


def list_businesses(session) -> list[Business]:
    statement = select(Business).order_by(Business.updated_at.desc(), Business.name.asc())
    return list(session.execute(statement).scalars().all())


def get_business(session, business_id: int) -> Business | None:
    return session.get(Business, business_id)


def get_business_with_related(session, business_id: int) -> Business | None:
    statement = (
        select(Business)
        .options(
            joinedload(Business.operations),
            joinedload(Business.location),
            joinedload(Business.employees),
            joinedload(Business.claims),
            joinedload(Business.lease_requirement),
            joinedload(Business.documents),
            joinedload(Business.scoring_results),
            joinedload(Business.tasks),
            joinedload(Business.message_logs),
        )
        .where(Business.id == business_id)
    )
    return session.execute(statement).unique().scalar_one_or_none()


def upsert_operations(session, business_id: int, **fields) -> Operations:
    operations = _get_or_create_operations(session, business_id)
    for key, value in fields.items():
        if hasattr(operations, key):
            setattr(operations, key, value)
    touch_business(session, business_id)
    session.flush()
    return operations


def upsert_location(session, business_id: int, **fields) -> Location:
    location = _get_or_create_location(session, business_id)
    for key, value in fields.items():
        if hasattr(location, key):
            setattr(location, key, value)
    touch_business(session, business_id)
    session.flush()
    return location


def upsert_employees(session, business_id: int, **fields) -> Employees:
    employees = _get_or_create_employees(session, business_id)
    for key, value in fields.items():
        if hasattr(employees, key):
            setattr(employees, key, value)
    touch_business(session, business_id)
    session.flush()
    return employees


def replace_claims(session, business_id: int, claims_history_status: str | None, claims: Iterable[dict]) -> None:
    business = session.get(Business, business_id)
    if business is None:
        raise ValueError("Business not found")
    business.claims_history_status = claims_history_status
    session.query(Claim).filter(Claim.business_id == business_id).delete()
    for claim in claims:
        session.add(
            Claim(
                business_id=business_id,
                claim_type=claim.get("claim_type", "other"),
                description=claim.get("description"),
                approx_date=claim.get("approx_date"),
                estimated_cost=claim.get("estimated_cost"),
            )
        )
    touch_business(session, business_id)
    session.flush()


def upsert_lease_requirement(session, business_id: int, **fields) -> LeaseRequirement:
    lease_requirement = session.get(LeaseRequirement, business_id)
    if lease_requirement is None:
        lease_requirement = LeaseRequirement(business_id=business_id)
        session.add(lease_requirement)
        session.flush()
    for key, value in fields.items():
        if hasattr(lease_requirement, key):
            setattr(lease_requirement, key, value)
    touch_business(session, business_id)
    session.flush()
    return lease_requirement


def add_document(
    session,
    business_id: int,
    doc_type: str,
    filename: str,
    file_path: str,
    extracted_text_optional: str | None = None,
) -> Document:
    document = Document(
        business_id=business_id,
        doc_type=doc_type,
        filename=filename,
        file_path=file_path,
        extracted_text_optional=extracted_text_optional,
    )
    session.add(document)
    touch_business(session, business_id)
    session.flush()
    return document


def list_documents(session, business_id: int, doc_type: str | None = None) -> list[Document]:
    statement = select(Document).where(Document.business_id == business_id)
    if doc_type:
        statement = statement.where(Document.doc_type == doc_type)
    statement = statement.order_by(Document.uploaded_at.desc())
    return list(session.execute(statement).scalars().all())


def save_scoring_result(session, business_id: int, scoring_payload: dict) -> ScoringResult:
    result = ScoringResult(
        business_id=business_id,
        overall_score=scoring_payload["overall_score"],
        gl_score=scoring_payload["subscores"]["gl_score"],
        property_score=scoring_payload["subscores"]["property_score"],
        wc_score=scoring_payload["subscores"]["wc_score"],
        lease_score=scoring_payload["subscores"]["lease_score"],
        blockers_json=scoring_payload["blockers"],
        fixplan_json=scoring_payload["fix_plan"],
        statuses_json=scoring_payload["statuses"],
        rule_hits_json=scoring_payload.get("rule_hits", {}),
    )
    session.add(result)
    touch_business(session, business_id)
    session.flush()
    return result


def get_latest_scoring_result(session, business_id: int) -> ScoringResult | None:
    statement = (
        select(ScoringResult)
        .where(ScoringResult.business_id == business_id)
        .order_by(ScoringResult.computed_at.desc())
    )
    return session.execute(statement).scalars().first()


def sync_tasks_from_fix_plan(session, business_id: int, fix_plan: list[dict]) -> list[Task]:
    existing_tasks = list_tasks(session, business_id)
    existing_by_title = {task.title: task for task in existing_tasks}
    for item in fix_plan:
        title = item["action"]
        if title in existing_by_title:
            continue
        session.add(
            Task(
                business_id=business_id,
                title=title,
                category=item.get("category", "general"),
                status="open",
            )
        )
    touch_business(session, business_id)
    session.flush()
    return list_tasks(session, business_id)


def list_tasks(session, business_id: int) -> list[Task]:
    status_order = case((Task.status == "open", 0), else_=1)
    statement = (
        select(Task)
        .where(Task.business_id == business_id)
        .order_by(status_order, Task.created_at.asc(), Task.title.asc())
    )
    return list(session.execute(statement).scalars().all())


def update_task_status(session, task_id: int, status: str) -> Task | None:
    task = session.get(Task, task_id)
    if task is None:
        return None
    task.status = status
    task.updated_at = datetime.utcnow()
    touch_business(session, task.business_id)
    session.flush()
    return task


def add_message_log(session, business_id: int, role: str, message: str) -> MessageLog:
    log = MessageLog(business_id=business_id, role=role, message=message.strip())
    session.add(log)
    touch_business(session, business_id)
    session.flush()
    return log


def list_messages(session, business_id: int) -> list[MessageLog]:
    statement = (
        select(MessageLog)
        .where(MessageLog.business_id == business_id)
        .order_by(MessageLog.created_at.desc())
    )
    return list(session.execute(statement).scalars().all())
