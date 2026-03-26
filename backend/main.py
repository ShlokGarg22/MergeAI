from fastapi import FastAPI, UploadFile, File, HTTPException, Header
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import json
from sqlalchemy.orm import Session
from sqlalchemy import text, inspect
from typing import List, Dict, Any, Optional
import os
import shutil
import uuid

from database import engine, get_db, save_connection, get_saved_connections, create_session, get_user_sessions, save_message, get_session_messages
from agents.schema_agent import extract_schema_info
from agents.workflow import app_graph
from pydantic import BaseModel

app = FastAPI(title="DataMind Backend")

# Setup CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

class QueryRequest(BaseModel):
    query: str
    table_names: List[str]
    cross_query_enabled: bool = False
    session_id: Optional[str] = None

class DBConnectionRequest(BaseModel):
    name: str
    connection_string: str

@app.get("/")
def read_root():
    return {"status": "ok", "message": "DataMind API is running."}

@app.post("/upload")
async def upload_files(files: List[UploadFile] = File(...), x_user_id: str = Header("anon")):
    x_user_id = x_user_id.lower()
    
    inspector = inspect(engine)
    existing_tables = inspector.get_table_names()
    
    results = []
    for file in files:
        # Sanitize filename to prevent path traversal attacks
        original_filename = os.path.basename(file.filename)  # Strip any directory components
        base_name = os.path.splitext(original_filename)[0].lower().replace(" ", "_")
        table_name = f"{x_user_id}_{base_name}"

        # Use UUID + user_id to prevent file collision between concurrent uploads
        unique_id = uuid.uuid4().hex[:8]
        # Get extension safely
        _, ext = os.path.splitext(original_filename)
        safe_filename = f"{x_user_id}_{unique_id}{ext}"
        file_path = os.path.join(UPLOAD_DIR, safe_filename)

        try:
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)

            import pandas as pd
            # Read new data based on file extension
            if ext.lower() == '.csv':
                new_df = pd.read_csv(file_path)
            elif ext.lower() == '.xlsx':
                new_df = pd.read_excel(file_path)
            else:
                new_df = pd.DataFrame()

            # Check for exact duplicate data to avoid redundant DB overwrites
            if table_name in existing_tables:
                try:
                    old_df = pd.read_sql_table(table_name, engine)
                    if new_df.equals(old_df):
                        results.append({"filename": file.filename, "error": f"Table '{base_name}' has exactly the same data. Skipped overwrite to save resources."})
                        continue
                except Exception:
                    pass # If it fails to read old table, just proceed to overwrite

            # extract_schema_info internally calls to_sql(if_exists='replace') and does NOT use LLMs.
            schema_info = extract_schema_info(file_path, table_name)
            results.append({"filename": file.filename, "table": base_name, "schema": schema_info})
        except Exception as e:
            results.append({"filename": file.filename, "error": str(e)})
        finally:
            # Always clean up temp file, even on error
            # Wrap in try/except to avoid masking the original exception
            try:
                if os.path.exists(file_path):
                    os.remove(file_path)
            except OSError:
                pass  # File cleanup failed, but don't mask original error
            
    return {"results": results}

@app.get("/preview/{table_name}")
def preview_table(table_name: str, x_user_id: str = Header("anon"), limit: int = 50):
    x_user_id = x_user_id.lower()
    try:
        # Check if it's an external connection first
        saved_connections = [c['name'] for c in get_saved_connections(x_user_id)]
        if table_name in saved_connections:
            # External DB connection - use as-is
            full_table_name = table_name
        else:
            # Local table - add user prefix if not already present
            if table_name.startswith(f"{x_user_id}_"):
                full_table_name = table_name
            else:
                full_table_name = f"{x_user_id}_{table_name}"

        # Sanitize table name to prevent SQL injection
        import re
        if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', full_table_name):
            raise HTTPException(status_code=400, detail="Invalid table name")

        with engine.connect() as conn:
            # Get total row count
            count_result = conn.execute(text(f'SELECT COUNT(*) as cnt FROM "{full_table_name}"'))
            total_rows = count_result.scalar()

            # Get preview data
            result = conn.execute(text(f'SELECT * FROM "{full_table_name}" LIMIT {min(limit, 100)}'))
            preview = [dict(row._mapping) for row in result]

            # Get column info
            inspector = inspect(engine)
            columns = inspector.get_columns(full_table_name)

            # Build column stats
            col_stats = []
            for c in columns:
                col_name = c["name"]
                col_type = str(c["type"])

                # Get null count
                null_result = conn.execute(text(f'SELECT COUNT(*) FROM "{full_table_name}" WHERE "{col_name}" IS NULL'))
                null_count = null_result.scalar()

                # Get unique count (sample for performance)
                unique_result = conn.execute(text(f'SELECT COUNT(DISTINCT "{col_name}") FROM "{full_table_name}"'))
                unique_count = unique_result.scalar()

                stat = {
                    "name": col_name,
                    "type": col_type,
                    "null_count": null_count,
                    "null_percent": round((null_count / total_rows * 100), 1) if total_rows > 0 else 0,
                    "unique_count": unique_count
                }

                # For numeric columns, get min/max
                if "INT" in col_type.upper() or "FLOAT" in col_type.upper() or "NUMERIC" in col_type.upper() or "REAL" in col_type.upper():
                    try:
                        minmax_result = conn.execute(text(f'SELECT MIN("{col_name}"), MAX("{col_name}") FROM "{full_table_name}"'))
                        minmax = minmax_result.fetchone()
                        stat["min"] = float(minmax[0]) if minmax[0] is not None else None
                        stat["max"] = float(minmax[1]) if minmax[1] is not None else None
                    except:
                        pass

                col_stats.append(stat)

        return {
            "table": table_name,
            "total_rows": total_rows,
            "preview": preview,
            "columns": col_stats
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))

@app.get("/schema")
def get_schema(x_user_id: str = Header("anon")):
    x_user_id = x_user_id.lower()
    inspector = inspect(engine)
    tables = {}
    for table_name in inspector.get_table_names():
        if table_name.startswith(f"{x_user_id}_"):
            columns = inspector.get_columns(table_name)
            # Remove prefix for UI
            clean_name = table_name.replace(f"{x_user_id}_", "", 1)
            tables[clean_name] = [{"name": c["name"], "type": str(c["type"])} for c in columns]
    return {"schema": tables}
@app.get("/sessions")
def get_sessions(x_user_id: str = Header("anon")):
    return {"sessions": get_user_sessions(x_user_id)}

@app.get("/sessions/{session_id}/messages")
def get_messages(session_id: str, x_user_id: str = Header("anon")):
    try:
        return {"messages": get_session_messages(session_id, x_user_id)}
    except Exception as e:
        raise HTTPException(status_code=403, detail=str(e))

@app.post("/query")
async def process_query(req: QueryRequest, x_user_id: str = Header("anon")):
    x_user_id = x_user_id.lower()
    async def event_generator():
        # Reconstruct actual table name mapping securely for multiple tables
        actual_tables = []
        for tbl in req.table_names:
            is_external = tbl in [c['name'] for c in get_saved_connections(x_user_id)]
            actual_tables.append(tbl if is_external or tbl.startswith(f"{x_user_id}_") else f"{x_user_id}_{tbl}")

        # If more than 1 table selected, cross-query is intrinsically enabled via string comma
        is_cross = len(actual_tables) > 1 or req.cross_query_enabled

        session_id = req.session_id
        if not session_id:
            title = req.query[:50] + "..." if len(req.query) > 50 else req.query
            session_id = create_session(x_user_id, title, req.table_names)

        chat_history = []
        if session_id:
            try:
                history = get_session_messages(session_id, x_user_id)
                chat_history = [{"role": m["role"], "content": m["content"]} for m in history]
            except Exception:
                pass

        initial_state = {
            "user_id": x_user_id,
            "query": req.query,
            "chat_history": chat_history,
            "active_tables": actual_tables,
            "cross_query_enabled": is_cross,
            "schema_info": {},
            "current_sql": "",
            "sql_result": [],
            "chart_config": None,
            "validation_errors": [],
            "retry_count": 0,
            "final_answer": ""
        }
        
        # Merge dicts safely across iterations since stream_mode="updates" only returns deltas
        current_cumulative_state = initial_state.copy()
        try:
            for event in app_graph.stream(initial_state, stream_mode="updates"):
                node_name = list(event.keys())[0]
                node_delta = event[node_name]
                current_cumulative_state.update(node_delta)
                yield f"data: {json.dumps({'type': 'progress', 'node': node_name})}\n\n"
            # Dump historical stream
            try:
                save_message(session_id, "user", req.query)
                save_message(
                    session_id,
                    "assistant",
                    "Here is your data.",
                    sql=current_cumulative_state.get('current_sql', ''),
                    data=json.dumps(current_cumulative_state.get('sql_result', [])),
                    chart_config=json.dumps(current_cumulative_state.get('chart_config')) if current_cumulative_state.get('chart_config') else None
                )
            except Exception as e:
                print(f"Error saving message: {e}")
                
            yield f"data: {json.dumps({'type': 'final', 'query': req.query, 'generated_sql': current_cumulative_state.get('current_sql'), 'result': current_cumulative_state.get('sql_result', []), 'chartConfig': current_cumulative_state.get('chart_config', None), 'errors': current_cumulative_state.get('validation_errors', []), 'session_id': session_id})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.delete("/file/{table_name}")
def delete_file(table_name: str, x_user_id: str = Header("anon")):
    x_user_id = x_user_id.lower()
    try:
        # Reconstruct internal name
        actual_table = table_name
        is_external = actual_table in [c['name'] for c in get_saved_connections(x_user_id)]
        if not is_external and not actual_table.startswith(f"{x_user_id}_"):
            actual_table = f"{x_user_id}_{table_name}"
            
        with engine.begin() as conn:
            conn.execute(text(f'DROP TABLE IF EXISTS "{actual_table}"'))
        return {"message": f"Table {table_name} deleted successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/connect_db")
def connect_db(req: DBConnectionRequest, x_user_id: str = Header("anon")):
    x_user_id = x_user_id.lower()
    try:
        # First, test the connection to ensure it works
        from sqlalchemy import create_engine, inspect
        test_engine = create_engine(
            req.connection_string,
            pool_timeout=5,  # Quick timeout for testing
            pool_recycle=300
        )

        # Try to connect and get basic info
        with test_engine.connect() as test_conn:
            inspector = inspect(test_engine)
            tables = inspector.get_table_names()
            print(f"✅ Connection successful! Found {len(tables)} tables in database")

        test_engine.dispose()

        # If connection test passed, save it
        save_connection(req.name, req.connection_string, x_user_id)
        return {
            "message": "Database connected successfully",
            "name": req.name,
            "table_count": len(tables),
            "sample_tables": tables[:5] if tables else []  # Show first 5 tables
        }
    except Exception as e:
        error_msg = str(e)
        print(f"❌ Database connection failed: {error_msg}")
        raise HTTPException(status_code=400, detail=f"Connection failed: {error_msg}")

@app.get("/connections")
def get_connections(x_user_id: str = Header("anon")):
    x_user_id = x_user_id.lower()
    try:
        return {"connections": get_saved_connections(x_user_id)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
