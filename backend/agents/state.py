import operator
from typing import Annotated, TypedDict, List, Dict, Any

class AgentState(TypedDict):
    user_id: str
    query: str
    chat_history: List[Dict[str, str]]
    active_tables: List[str]
    cross_query_enabled: bool
    schema_info: Dict[str, Any]
    current_sql: str
    sql_result: List[Dict[str, Any]]
    chart_config: Dict[str, Any]
    validation_errors: List[str]
    retry_count: int
    final_answer: str
