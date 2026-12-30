from fastapi import APIRouter, Depends

from app.auth import get_current_user
from app.models import User
from app.rule_engine import load_rules

router = APIRouter(prefix="/api/rules", tags=["Rules"])


@router.get("")
def get_rules(current_user: User = Depends(get_current_user)):
    """Return the active Legal Metrology (Packaged Commodities) Rules, 2011 configuration from rules.json."""
    return load_rules(force_reload=True)
