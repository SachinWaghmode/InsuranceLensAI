from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import declarative_base, relationship


Base = declarative_base()


def utcnow() -> datetime:
    return datetime.utcnow()


class Business(Base):
    __tablename__ = "businesses"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)
    business_type = Column(String(50), nullable=True)
    claims_history_status = Column(String(20), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    operations = relationship("Operations", back_populates="business", uselist=False, cascade="all, delete-orphan")
    location = relationship("Location", back_populates="business", uselist=False, cascade="all, delete-orphan")
    employees = relationship("Employees", back_populates="business", uselist=False, cascade="all, delete-orphan")
    claims = relationship("Claim", back_populates="business", cascade="all, delete-orphan")
    lease_requirement = relationship(
        "LeaseRequirement",
        back_populates="business",
        uselist=False,
        cascade="all, delete-orphan",
    )
    documents = relationship("Document", back_populates="business", cascade="all, delete-orphan")
    scoring_results = relationship("ScoringResult", back_populates="business", cascade="all, delete-orphan")
    tasks = relationship("Task", back_populates="business", cascade="all, delete-orphan")
    message_logs = relationship("MessageLog", back_populates="business", cascade="all, delete-orphan")


class Operations(Base):
    __tablename__ = "operations"

    business_id = Column(Integer, ForeignKey("businesses.id"), primary_key=True)
    cooking_type = Column(String(50), nullable=True)
    alcohol = Column(String(20), nullable=True)
    alcohol_hours_start = Column(String(20), nullable=True)
    alcohol_hours_end = Column(String(20), nullable=True)
    delivery_type = Column(String(50), nullable=True)

    business = relationship("Business", back_populates="operations")


class Location(Base):
    __tablename__ = "locations"

    business_id = Column(Integer, ForeignKey("businesses.id"), primary_key=True)
    address = Column(String(255), nullable=True)
    city = Column(String(100), nullable=True)
    state = Column(String(10), nullable=True)
    zip = Column(String(20), nullable=True)
    year_built = Column(String(20), nullable=True)
    sprinklers = Column(String(20), nullable=True)
    hood_suppression = Column(String(30), nullable=True)
    alarms = Column(String(20), nullable=True)
    occupancy = Column(String(30), nullable=True)

    business = relationship("Business", back_populates="location")


class Employees(Base):
    __tablename__ = "employees"

    business_id = Column(Integer, ForeignKey("businesses.id"), primary_key=True)
    employee_count = Column(Integer, nullable=True)
    full_time_count = Column(Integer, nullable=True)
    part_time_count = Column(Integer, nullable=True)
    seasonal = Column(String(20), nullable=True)

    business = relationship("Business", back_populates="employees")


class Claim(Base):
    __tablename__ = "claims"

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id"), nullable=False, index=True)
    claim_type = Column(String(50), nullable=False)
    description = Column(Text, nullable=True)
    approx_date = Column(String(30), nullable=True)
    estimated_cost = Column(Float, nullable=True)

    business = relationship("Business", back_populates="claims")


class LeaseRequirement(Base):
    __tablename__ = "lease_requirements"

    business_id = Column(Integer, ForeignKey("businesses.id"), primary_key=True)
    gl_limit_each_occ = Column(String(50), nullable=True)
    gl_aggregate = Column(String(50), nullable=True)
    additional_insured = Column(String(20), nullable=True)
    waiver_subro = Column(String(20), nullable=True)
    primary_noncontrib = Column(String(20), nullable=True)
    cancellation_notice_days = Column(Integer, nullable=True)
    confidence_json = Column(JSON, default=dict, nullable=False)

    business = relationship("Business", back_populates="lease_requirement")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id"), nullable=False, index=True)
    doc_type = Column(String(30), nullable=False)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    uploaded_at = Column(DateTime, default=utcnow, nullable=False)
    extracted_text_optional = Column(Text, nullable=True)

    business = relationship("Business", back_populates="documents")


class ScoringResult(Base):
    __tablename__ = "scoring_results"

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id"), nullable=False, index=True)
    overall_score = Column(Integer, nullable=False)
    gl_score = Column(Integer, nullable=False)
    property_score = Column(Integer, nullable=False)
    wc_score = Column(Integer, nullable=False)
    lease_score = Column(Integer, nullable=False)
    blockers_json = Column(JSON, default=list, nullable=False)
    fixplan_json = Column(JSON, default=list, nullable=False)
    statuses_json = Column(JSON, default=dict, nullable=False)
    rule_hits_json = Column(JSON, default=dict, nullable=False)
    computed_at = Column(DateTime, default=utcnow, nullable=False)

    business = relationship("Business", back_populates="scoring_results")


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    category = Column(String(50), nullable=False)
    status = Column(String(20), default="open", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    business = relationship("Business", back_populates="tasks")


class MessageLog(Base):
    __tablename__ = "message_logs"

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id"), nullable=False, index=True)
    role = Column(String(20), nullable=False)
    message = Column(Text, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    business = relationship("Business", back_populates="message_logs")
