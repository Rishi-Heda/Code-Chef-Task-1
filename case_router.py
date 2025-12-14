from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import Annotated, List, Optional
import shutil
import uuid

from models import CaseInDB, DBCase, CaseEdit, CaseCreate, DBUser, UserRole
from database import get_db
from auth import ALLOW_DEF_PL, ALLOW_JUDGE, ALLOW_ALL, ALLOW_JUROR

router = APIRouter(prefix="/case", tags=["Case Management"])

# --- Helper Function for File Upload ---
# NOTE: For production, this should upload to S3, Azure Blob, or similar.
# For simplicity, we save files locally to a 'evidence/' folder (must be created).
async def save_upload_file_local(upload_file: UploadFile) -> str:
    """Saves the uploaded file locally and returns the unique URL/path."""
    if not upload_file.filename:
        return ""
        
    # Generate a unique filename to prevent collisions and overwrite
    file_extension = upload_file.filename.split('.')[-1]
    unique_filename = f"{uuid.uuid4()}.{file_extension}"
    file_path = f"evidence/{unique_filename}"
    
    try:
        with open(file_path, "wb") as buffer:
            # Use shutil.copyfileobj with UploadFile.file (a SpooledTemporaryFile)
            # which is the standard file-like object
            shutil.copyfileobj(upload_file.file, buffer)
    except Exception as e:
        print(f"File save error: {e}")
        raise HTTPException(status_code=500, detail="Failed to save evidence file.")
        
    return f"/evidence/{unique_filename}" # Return a path/URL

@router.post("/submit", response_model=CaseInDB, status_code=status.HTTP_201_CREATED)
async def submit_case(
    user: ALLOW_DEF_PL,
    db: Session = Depends(get_db),
    title: str = Form(...),
    argument_text: str = Form(...),
    evidence_file: Optional[UploadFile] = File(None),
):
    """POST /case/submit - Upload argument + evidence (Defendant/Plaintiff)."""
    
    # 1. Handle file upload first
    evidence_url = None
    if evidence_file:
        evidence_url = await save_upload_file_local(evidence_file)
        
    # 2. Create the case
    new_case = DBCase(
        title=title,
        argument_text=argument_text,
        evidence_url=evidence_url,
        uploader_id=user.id,
        uploader_role=user.role,
        is_approved=False, # Mandatory: Judge approval is FALSE by default
        is_rejected=False
    )
    
    db.add(new_case)
    db.commit()
    db.refresh(new_case)
    return new_case

@router.get("/all", response_model=List[CaseInDB])
def get_all_submissions(user: ALLOW_ALL, db: Session = Depends(get_db)):
    """GET /case/all - View all submissions (access restricted by role)."""
    
    query = db.query(DBCase)
    
    # Jurors only see approved cases (Brownie Point: Judge approval mandatory)
    if user.role == UserRole.JUROR:
        query = query.filter(DBCase.is_approved == True)
        
    return query.order_by(DBCase.created_at.desc()).all()

@router.get("/by-name/{username}", response_model=List[CaseInDB])
def filter_submissions_by_name(
    username: str, 
    user: ALLOW_JUROR, 
    db: Session = Depends(get_db)
):
    """GET /case/by-name/:name - Filter approved submissions by defendant/plaintiff (Juror)."""
    
    # 1. Find the Uploader's ID
    uploader = db.query(DBUser).filter(DBUser.username == username).first()
    if not uploader:
        return []

    # 2. Filter by uploader ID and approved status
    cases = db.query(DBCase).filter(
        DBCase.uploader_id == uploader.id,
        DBCase.is_approved == True # Jurors only see approved cases
    ).order_by(DBCase.created_at.desc()).all()
    
    return cases

@router.patch("/edit/{case_id}", response_model=CaseInDB)
def edit_submission(
    case_id: int, 
    case_in: CaseEdit, 
    user: ALLOW_JUDGE, 
    db: Session = Depends(get_db)
):
    """PATCH /case/edit/:id - Edit a submission (Judge)."""
    case = db.query(DBCase).filter(DBCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
        
    update_data = case_in.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(case, key, value)
        
    db.commit()
    db.refresh(case)
    return case

@router.delete("/delete/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_submission(
    case_id: int, 
    user: ALLOW_JUDGE, 
    db: Session = Depends(get_db)
):
    """DELETE /case/delete/:id - Delete a submission (Judge)."""
    case = db.query(DBCase).filter(DBCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
        
    # Deleting the case will also cascade-delete all associated votes (DBVote)
    db.delete(case)
    db.commit()
    return

# --- Judge Approval Endpoints (Brownie Points) ---

def update_approval_status(case_id: int, db: Session, approve: bool):
    """Helper function to set approval/rejection status."""
    case = db.query(DBCase).filter(DBCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
        
    case.is_approved = approve
    case.is_rejected = not approve
    
    db.commit()
    db.refresh(case)
    return case

@router.patch("/approve/{case_id}", response_model=CaseInDB)
def approve_submission(
    case_id: int, 
    user: ALLOW_JUDGE, 
    db: Session = Depends(get_db)
):
    """PATCH /case/approve/:id - Approve a submission (Judge)."""
    return update_approval_status(case_id, db, approve=True)

@router.patch("/reject/{case_id}", response_model=CaseInDB)
def reject_submission(
    case_id: int, 
    user: ALLOW_JUDGE, 
    db: Session = Depends(get_db)
):
    """PATCH /case/reject/:id - Reject a submission (Judge)."""
    return update_approval_status(case_id, db, approve=False)