from datetime import datetime
from enum import Enum
from typing import Optional, List
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from pydantic import BaseModel, EmailStr
from database import Base

# --- Enums ---
class UserRole(str, Enum):
    """Available user roles."""
    DEFENDANT = "Defendant"
    PLAINTIFF = "Plaintiff"
    JUROR = "Juror"
    JUDGE = "Judge"

class Verdict(str, Enum):
    """Available jury verdicts."""
    GUILTY = "Guilty"
    NOT_GUILTY = "Not Guilty"

# --- 1. SQLAlchemy Database Models (DB Schema) ---

class DBUser(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    role = Column(String, nullable=False, default=UserRole.JUROR.value)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    cases = relationship("DBCase", back_populates="uploader")
    votes = relationship("DBVote", back_populates="juror")

class DBCase(Base):
    __tablename__ = "cases"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    argument_text = Column(String, nullable=False)
    evidence_url = Column(String, nullable=True) # URL to S3/local file
    uploader_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    uploader_role = Column(String, nullable=False) # Defendant or Plaintiff
    
    is_approved = Column(Boolean, default=False)
    is_rejected = Column(Boolean, default=False)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    uploader = relationship("DBUser", back_populates="cases")
    votes = relationship("DBVote", back_populates="case", cascade="all, delete")

class DBVote(Base):
    __tablename__ = "votes"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    juror_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    verdict = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Constraint: A juror can only vote once per case
    __table_args__ = (UniqueConstraint('case_id', 'juror_id', name='_case_juror_uc'),)
    
    case = relationship("DBCase", back_populates="votes")
    juror = relationship("DBUser", back_populates="votes")

# --- 2. Pydantic Schemas (Request/Response Models) ---

# --- Authentication Schemas ---
class UserBase(BaseModel):
    username: str

class UserCreate(UserBase):
    password: str
    role: UserRole = UserRole.JUROR

class UserInDB(UserBase):
    id: int
    role: UserRole
    created_at: datetime

    class Config:
        orm_mode = True

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class TokenData(BaseModel):
    user_id: int
    role: UserRole

# --- Case Schemas ---
class CaseBase(BaseModel):
    title: str
    argument_text: str

class CaseCreate(CaseBase):
    # Evidence URL will be handled in the router function via file upload
    pass

class CaseInDB(CaseBase):
    id: int
    uploader_id: int
    uploader_role: UserRole
    is_approved: bool
    is_rejected: bool
    evidence_url: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        orm_mode = True

class CaseEdit(BaseModel):
    title: Optional[str] = None
    argument_text: Optional[str] = None

# --- Jury Schemas ---
class VoteCreate(BaseModel):
    verdict: Verdict

class VoteResult(BaseModel):
    verdict: Verdict
    count: int

class VerdictTally(BaseModel):
    case_id: int
    results: List[VoteResult]