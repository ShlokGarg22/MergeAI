import os
import threading
from sqlalchemy import create_engine, inspect, Table, Column, String, MetaData, text, Text, DateTime, func, ForeignKey
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL or DATABASE_URL.strip() == "":
    DATABASE_URL = "sqlite:///./mergeai.db"

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

# Base engine for local app state and CSVs
# Add pool_pre_ping=True and pool_recycle for Serverless NeonDB/PostgreSQL timeout survival
engine = create_engine(
    DATABASE_URL, 
    connect_args=connect_args,
    pool_pre_ping=True,
    pool_recycle=300
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Thread-safe cache for external database engines to prevent memory leaks
_engine_cache: dict = {}
_engine_cache_lock = threading.Lock()

# DB Connections Metadata
metadata = MetaData()
connections_table = Table(
    'db_connections', metadata,
    Column('name', String, primary_key=True),
    Column('user_id', String, primary_key=True, nullable=False, default="anon"),
    Column('connection_string', String, nullable=False),
)
# Rebuild the schema to support the composite key
sessions_table = Table(
    'chat_sessions', metadata,
    Column('id', String, primary_key=True),
    Column('user_id', String, nullable=False),
    Column('title', String, nullable=False),
    Column('table_names', String, nullable=True),  # Comma-separated list of tables
    Column('created_at', DateTime, nullable=False)
)

messages_table = Table(
    'chat_messages', metadata,
    Column('id', String, primary_key=True),
    Column('session_id', String, ForeignKey('chat_sessions.id'), nullable=False),
    Column('role', String, nullable=False),
    Column('content', String, nullable=False),
    Column('sql', Text, nullable=True),
    Column('data', Text, nullable=True),
    Column('chart_config', Text, nullable=True),  # Store chart configuration as JSON
    Column('created_at', DateTime, nullable=False)
)

metadata.create_all(engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_engine(target_name: str = None, user_id: str = "anon"):
    """Get database engine, with caching for external databases to prevent memory leaks."""
    user_id = user_id.lower()
    if not target_name:
        return engine

    # Check cache first (thread-safe)
    cache_key = f"{user_id}:{target_name}"
    with _engine_cache_lock:
        if cache_key in _engine_cache:
            return _engine_cache[cache_key]

    # Look up connection string from DB
    with engine.connect() as conn:
        from sqlalchemy import and_
        res = conn.execute(connections_table.select().where(
            and_(connections_table.c.name == target_name, connections_table.c.user_id == user_id)
        )).first()
        if res:
            try:
                # Create and cache external engine
                # SQLite needs special handling - use NullPool to avoid threading issues
                is_sqlite = res.connection_string.startswith("sqlite")
                if is_sqlite:
                    ext_connect_args = {"check_same_thread": False}
                    new_engine = create_engine(
                        res.connection_string,
                        connect_args=ext_connect_args,
                        poolclass=NullPool  # SQLite doesn't handle connection pooling well
                    )
                else:
                    # PostgreSQL/MySQL - use connection pooling
                    new_engine = create_engine(
                        res.connection_string,
                        pool_pre_ping=True,
                        pool_recycle=300,
                        pool_size=5,
                        max_overflow=10
                    )
                # Store in cache (thread-safe)
                with _engine_cache_lock:
                    # Double-check another thread didn't create it while we were working
                    if cache_key not in _engine_cache:
                        _engine_cache[cache_key] = new_engine
                    else:
                        # Another thread created it, dispose ours and use theirs
                        new_engine.dispose()
                    return _engine_cache[cache_key]
            except Exception as e:
                print(f"Failed to create external engine: {e}")
    return engine

def save_connection(name: str, connection_string: str, user_id: str = "anon"):
    user_id = user_id.lower()

    # Invalidate cached engine if connection string is being updated
    cache_key = f"{user_id}:{name}"
    with _engine_cache_lock:
        if cache_key in _engine_cache:
            try:
                _engine_cache[cache_key].dispose()
            except Exception:
                pass
            del _engine_cache[cache_key]

    with engine.begin() as conn:
        from sqlalchemy import and_
        cond = and_(connections_table.c.name == name, connections_table.c.user_id == user_id)
        res = conn.execute(connections_table.select().where(cond)).first()
        if res:
            conn.execute(connections_table.update().where(cond).values(connection_string=connection_string))
        else:
            conn.execute(connections_table.insert().values(name=name, connection_string=connection_string, user_id=user_id))

def get_saved_connections(user_id: str = "anon"):
    user_id = user_id.lower()
    with engine.connect() as conn:
        res = conn.execute(connections_table.select().where(connections_table.c.user_id == user_id))
        return [{"name": r.name, "connection_string": r.connection_string} for r in res]

import uuid

def create_session(user_id: str, title: str, table_names: list = None):
    session_id = str(uuid.uuid4())
    tables_str = ",".join(table_names) if table_names else ""
    with engine.begin() as conn:
        conn.execute(sessions_table.insert().values(
            id=session_id, user_id=user_id.lower(), title=title, table_names=tables_str, created_at=func.now()
        ))
    return session_id

def get_user_sessions(user_id: str):
    with engine.connect() as conn:
        res = conn.execute(
            sessions_table.select()
            .where(sessions_table.c.user_id == user_id.lower())
            .order_by(sessions_table.c.created_at.desc())
        )
        return [{
            "id": r.id,
            "title": r.title,
            "table_names": r.table_names.split(",") if r.table_names else [],
            "created_at": r.created_at.isoformat()
        } for r in res]

def save_message(session_id: str, role: str, content: str, sql: str = None, data: str = None, chart_config: str = None):
    msg_id = str(uuid.uuid4())
    with engine.begin() as conn:
        conn.execute(messages_table.insert().values(
            id=msg_id, session_id=session_id, role=role, content=content, sql=sql, data=data, chart_config=chart_config, created_at=func.now()
        ))

def get_session_messages(session_id: str, user_id: str):
    with engine.connect() as conn:
        session = conn.execute(sessions_table.select().where(sessions_table.c.id == session_id, sessions_table.c.user_id == user_id.lower())).first()
        if not session:
            raise Exception("Session not found or unauthorized")
            
        res = conn.execute(
            messages_table.select()
            .where(messages_table.c.session_id == session_id)
            .order_by(messages_table.c.created_at.asc())
        )
        return [{"id": r.id, "role": r.role, "content": r.content, "sql": r.sql, "data": r.data, "chart_config": r.chart_config, "created_at": r.created_at.isoformat()} for r in res]

def get_table_schema(table_name: str, target_name: str = None, user_id: str = "anon"):
    user_id = user_id.lower()
    use_engine = get_engine(target_name, user_id)
    try:
        inspector = inspect(use_engine)
        if not inspector.has_table(table_name):
            return None
    except Exception:
        # If connect string is bad, fallback empty
        return None

    columns = inspector.get_columns(table_name)
    schema_info = {
        "table_name": table_name,
        "columns": []
    }
    for column in columns:
        schema_info["columns"].append({
            "name": column.get("name"),
            "type": str(column.get("type")),
            "primary_key": column.get("primary_key", False)
        })
    schema_info["sample_rows"] = []
    
    with use_engine.connect() as conn:
        try:
            res = conn.execute(text(f'SELECT * FROM "{table_name}" LIMIT 3'))
            schema_info["sample_rows"] = [dict(row._mapping) for row in res]
        except Exception:
            schema_info["sample_rows"] = []
            
    return schema_info

def get_all_table_schemas(target_name: str = None, user_id: str = "anon"):
    user_id = user_id.lower()
    use_engine = get_engine(target_name, user_id)
    try:
        inspector = inspect(use_engine)
    except Exception:
        return {}
    schemas = {}
    
    # Restrict to first 10 tables to avoid token limit overflow on massive enterprise DBs
    table_names = inspector.get_table_names()[:10]
    for table_name in table_names:
        schemas[table_name] = get_table_schema(table_name, target_name, user_id)
    return schemas
