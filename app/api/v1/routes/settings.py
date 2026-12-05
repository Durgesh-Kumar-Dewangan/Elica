import re
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import Session, Setting
from app.repositories import get_rules, log
from app.services import engine as eng
router = APIRouter()
class RulesIn(BaseModel):
    expected: list[str] = []; security: list[str] = []; reset: bool = False
@router.get("/api/v1/settings/rules")
def rules():
    with Session() as db: e, s = get_rules(db)
    return {"expected": sorted(e), "security": sorted(s), "defaults": {"expected": sorted(eng.EXPECTED), "security": sorted(eng.SECURITY)}}
@router.put("/api/v1/settings/rules")
def put_rules(p: RulesIn):
    with Session() as db:
        if p.reset:
            o = db.get(Setting, "rules")
            if o: db.delete(o)
        else:
            for k in p.expected + p.security:
                if not re.fullmatch(r"[\w.\-:]{1,80}", k): raise HTTPException(422, f"invalid key name: {k[:40]}")
            db.merge(Setting(key="rules", value={"expected": p.expected, "security": p.security}))
        log(db, "drift rules reset" if p.reset else "drift rules updated"); db.commit()
    return rules()
