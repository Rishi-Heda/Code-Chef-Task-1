import uvicorn
import os
import errno
from fastapi import FastAPI
from database import engine, Base
from models import DBUser, DBCase, DBVote # Import models to register them with Base
from routers import auth_router, case_router, jury_router

# --- Database Initialization ---
def create_db_and_tables():
    """Creates all tables defined in models.py if they don't exist."""
    print("Creating database tables...")
    Base.metadata.create_all(bind=engine)
    print("Database tables created/checked.")

def setup_local_storage():
    """Ensures the local 'evidence' directory exists for file uploads."""
    try:
        os.makedirs("evidence")
        print("Created 'evidence/' directory for local storage.")
    except OSError as e:
        if e.errno != errno.EEXIST:
            raise

# --- FastAPI Application ---
app = FastAPI(
    title="Chef's Court of Justice API",
    description="Backend for argument submission, review, and jury voting.",
    version="1.0.0"
)

# --- Startup Events ---
@app.on_event("startup")
async def startup_event():
    create_db_and_tables()
    setup_local_storage()

# --- Include Routers ---
app.include_router(auth_router.router)
app.include_router(case_router.router)
app.include_router(jury_router.router)

@app.get("/")
def read_root():
    return {"message": "Welcome to the Chef's Court of Justice API"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)