from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Annotated, List

from models import VoteCreate, VerdictTally, VoteResult, DBCase, DBVote, Verdict, UserRole
from database import get_db
from auth import ALLOW_JUROR, ALLOW_ALL

router = APIRouter(prefix="/jury", tags=["Jury Voting"])

@router.post("/vote/{case_id}", status_code=status.HTTP_201_CREATED)
def vote_on_case(
    case_id: int, 
    vote_in: VoteCreate, 
    user: ALLOW_JUROR, 
    db: Session = Depends(get_db)
):
    """POST /jury/vote/:caseId - Jurors vote once per case (Juror)."""
    
    # 1. Check if the case exists and is approved for voting
    case = db.query(DBCase).filter(
        DBCase.id == case_id, 
        DBCase.is_approved == True
    ).first()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found or not yet approved for voting.")
        
    # 2. Check if the juror has already voted (Brownie Point: Jurors vote once per case)
    existing_vote = db.query(DBVote).filter(
        DBVote.case_id == case_id,
        DBVote.juror_id == user.id
    ).first()
    if existing_vote:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail=f"Juror {user.username} has already voted on case {case_id}."
        )

    # 3. Record the vote
    new_vote = DBVote(
        case_id=case_id,
        juror_id=user.id,
        verdict=vote_in.verdict.value
    )
    db.add(new_vote)
    db.commit()
    
    return {"message": "Vote successfully recorded"}

@router.get("/results/{case_id}", response_model=VerdictTally)
def get_vote_results(
    case_id: int, 
    user: ALLOW_ALL, 
    db: Session = Depends(get_db)
):
    """GET /jury/results/:caseId - View total vote results (Judge/Juror)."""
    
    # Check if the case exists at all
    case = db.query(DBCase).filter(DBCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
        
    # Tally the votes
    vote_tally = db.query(
        DBVote.verdict, 
        func.count(DBVote.verdict)
    ).filter(
        DBVote.case_id == case_id
    ).group_by(DBVote.verdict).all()
    
    results = [VoteResult(verdict=Verdict(v), count=c) for v, c in vote_tally]
    
    return VerdictTally(case_id=case_id, results=results)