import pandas as pd
from typing import Dict, Any
from sqlalchemy import inspect
from database import engine, get_table_schema, get_all_table_schemas
from agents.state import AgentState

def extract_schema_info(file_path: str, table_name: str) -> Dict[str, Any]:
    """Reads a CSV/Excel file, loads it into PostgreSQL, and extracts schema metadata."""
    if file_path.endswith('.csv'):
        df = pd.read_csv(file_path)
    elif file_path.endswith('.xlsx'):
        df = pd.read_excel(file_path)
    else:
        raise ValueError("Unsupported file format")
    
    # Save to database
    df.to_sql(table_name, engine, if_exists="replace", index=False)
    
    # Extract basic DB metadata
    inspector = inspect(engine)
    columns = inspector.get_columns(table_name)
    column_info = [{"name": c["name"], "type": str(c["type"])} for c in columns]
    
    schema_info = {
        "table_name": table_name,
        "columns": column_info,
        "row_count": len(df)
    }
    
    return schema_info

def schema_node(state: AgentState) -> dict:
    """LangGraph node for Schema Agent."""
    active_targets = state.get("active_tables", [])
    user_id = state.get("user_id", "anon")
    
    schema_info = {}
    
    for target in active_targets:
        single = get_table_schema(target, target_name=None, user_id=user_id)
        if single is not None:
             schema_info[target] = single
        else:
             cluster_schemas = get_all_table_schemas(target, user_id=user_id)
             schema_info.update(cluster_schemas)
        
    return {"schema_info": schema_info}
