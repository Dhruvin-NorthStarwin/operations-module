from fastapi import APIRouter

router = APIRouter()

@router.get("/health")
def health():
    return {"status": "healthy", "service": "operations"}

@router.get("/")
def root():
    return {"service": "operations", "mode": "local", "version": "0.1.0"}
