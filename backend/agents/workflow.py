from langgraph.graph import StateGraph, END
from agents.state import AgentState
from agents.schema_agent import schema_node
from agents.sql_agent import sql_node
from agents.validator_agent import validator_node
from agents.chart_agent import chart_node

def route_validation(state: AgentState):
    errors = state.get("validation_errors", [])
    retry = state.get("retry_count", 0)
    if errors and retry <= 3:
        return "sql_agent"
    return "chart_agent"

workflow = StateGraph(AgentState)

workflow.add_node("schema_agent", schema_node)
workflow.add_node("sql_agent", sql_node)
workflow.add_node("validator_agent", validator_node)
workflow.add_node("chart_agent", chart_node)

workflow.set_entry_point("schema_agent")
workflow.add_edge("schema_agent", "sql_agent")
workflow.add_edge("sql_agent", "validator_agent")
workflow.add_conditional_edges("validator_agent", route_validation)
workflow.add_edge("chart_agent", END)

app_graph = workflow.compile()
