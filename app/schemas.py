from typing import Any
from pydantic import BaseModel, Field

class CompIn(BaseModel):
    id: str = Field(min_length=1, max_length=120); name: str = Field(min_length=1, max_length=200); kind: str = Field(min_length=1, max_length=40); criticality: int = Field(1, ge=1, le=5); process: str = Field("", max_length=120)

class EdgeIn(BaseModel):
    src: str; dst: str; rel: str

class SnapIn(BaseModel):
    component_id: str = Field(min_length=1, max_length=120); env: str = Field(min_length=1, max_length=40); version: str = ""; config: dict[str, Any] = {}

class ImportIn(BaseModel):
    components: list[CompIn] = []; edges: list[EdgeIn] = []; snapshots: list[SnapIn] = []

class ScanIn(BaseModel):
    base_env: str = "dev"; target_env: str = "prod"

class LoginIn(BaseModel):
    username: str; password: str

class UserIn(LoginIn):
    role: str = "viewer"
