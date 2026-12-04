from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import parse_user_id
from app.services.detector import Detector, YOLODetector

_detector: Detector | None = None
_bearer = HTTPBearer(auto_error=False)


def get_detector() -> Detector:
    global _detector
    if _detector is None:
        _detector = YOLODetector()
    return _detector


def set_detector(detector: Detector) -> None:
    global _detector
    _detector = detector


def detector_from_app(request: Request) -> Detector:
    return getattr(request.app.state, "detector", get_detector())


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")
    user_id = parse_user_id(credentials.credentials)
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
    return user


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User | None:
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    user_id = parse_user_id(credentials.credentials)
    if user_id is None:
        return None
    return db.get(User, user_id)
