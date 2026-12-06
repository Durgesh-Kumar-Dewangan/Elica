import os
from sqlalchemy import create_engine, Column, String, Integer, JSON, DateTime, func
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import declarative_base, sessionmaker

# Local dev: plain uvicorn services do not load .env.development.local, so fill unset variables from it.
_LOCAL_ENV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env.development.local")
if os.path.exists(_LOCAL_ENV):
    for _line in open(_LOCAL_ENV, encoding="utf-8"):
        _key, _, _value = _line.strip().partition("=")
        if _key and _value and not _key.startswith("#") and _key not in os.environ:
            os.environ[_key] = _value.strip().strip('"').strip("'")

from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import declarative_base, sessionmaker
URL = os.getenv("DATABASE_URL") or os.getenv("ERP_DB") or os.getenv("POSTGRES_URL") or os.getenv("POSTGRES_URL_NON_POOLING") or "sqlite:///erp.db"   # explicit DATABASE_URL/ERP_DB first, then Supabase/Postgres, then SQLite
if URL.startswith("postgres://"): URL = URL.replace("postgres://", "postgresql+psycopg2://", 1)
elif URL.startswith("postgresql://"): URL = URL.replace("postgresql://", "postgresql+psycopg2://", 1)
if URL.startswith("postgresql+psycopg2://"): URL = make_url(URL).difference_update_query(["supa"]).render_as_string(hide_password=False)   # Supabase pooler adds `supa`, which libpq rejects
ON_VERCEL = bool(os.getenv("VERCEL"))
if ON_VERCEL and URL.startswith("sqlite"): URL = "sqlite:////tmp/erp.db"   # serverless FS is read-only except /tmp (ephemeral!): set DATABASE_URL
engine = create_engine(URL, pool_pre_ping=True, **({"poolclass": NullPool} if ON_VERCEL and not URL.startswith("sqlite") else {}), connect_args={"check_same_thread": False} if URL.startswith("sqlite") else {})
Session = sessionmaker(engine, expire_on_commit=False)
Base = declarative_base()

class Component(Base):
    __tablename__ = "components"
    id = Column(String, primary_key=True); name = Column(String, nullable=False)
    kind = Column(String, nullable=False); criticality = Column(Integer, default=1); process = Column(String, default="")
class Edge(Base):
    __tablename__ = "edges"
    src = Column(String, primary_key=True); dst = Column(String, primary_key=True); rel = Column(String, primary_key=True)
class Snapshot(Base):
    __tablename__ = "snapshots"
    id = Column(String, primary_key=True)  # component@env
    component_id = Column(String, index=True); env = Column(String, index=True)
    version = Column(String, default=""); config = Column(JSON, default=dict)
class Finding(Base):
    __tablename__ = "findings"
    id = Column(String, primary_key=True); component = Column(String, index=True)
    base_env = Column(String); env = Column(String); key = Column(String)
    expected = Column(JSON); actual = Column(JSON); severity = Column(String); rule = Column(String)
    evidence = Column(String); action = Column(String); status = Column(String, default="open")
class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True, autoincrement=True); finding_id = Column(String, index=True)
    status = Column(String, default="proposed"); proposed = Column(JSON)
    before = Column(JSON); after = Column(JSON); verified = Column(String, default="")
class Audit(Base):
    __tablename__ = "audit"
    id = Column(Integer, primary_key=True, autoincrement=True)
    ts = Column(DateTime, server_default=func.now()); msg = Column(String)
class User(Base):
    __tablename__ = "users"
    username = Column(String, primary_key=True); pw_hash = Column(String, nullable=False); role = Column(String, default="viewer")
class Setting(Base):
    __tablename__ = "settings"
    key = Column(String, primary_key=True); value = Column(JSON)
class Profile(Base):
    __tablename__ = "profiles"
    id = Column(String, primary_key=True)   # Supabase Auth user id
    username = Column(String, unique=True, nullable=False); email = Column(String, default="")
    role = Column(String, default="viewer"); display_name = Column(String, default="")
    byok_provider = Column(String, default=""); byok_key = Column(String, default=""); byok_model = Column(String, default="")
if os.getenv("AUTO_CREATE", "1") == "1": Base.metadata.create_all(engine)   # Docker/Postgres uses Alembic instead
