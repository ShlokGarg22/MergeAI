from langchain_openai import AzureChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from agents.state import AgentState
import os

def get_sql_llm():
    return AzureChatOpenAI(
        azure_deployment=os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME", "gpt-4o"),
        api_version="2024-12-01-preview",
        temperature=0
    )

def sql_node(state: AgentState) -> dict:
    llm = get_sql_llm()
    schema_info = state.get("schema_info", {})
    query = state.get("query", "")
    errors = state.get("validation_errors", [])
    chat_history = state.get("chat_history", [])
    
    history_str = "No prior history in this session."
    if chat_history:
        history_str = "\n".join([f"{msg['role'].capitalize()}: {msg['content']}" for msg in chat_history])
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", "You are a top-tier PostgreSQL Data Architect. Based on the provided database schemas: {schema}\n\n"
         "Previous Chat History for Context (Use this to understand follow-up questions referencing 'it', 'them', or previous data results):\n{history}\n\n"
         "Write a valid PostgreSQL query to answer the user's request.\n"
         "### CRITICAL PIPELINE RULES (FAILURE TO FOLLOW WILL BREAK THE SYSTEM):\n"
         "1. **IDENTIFIERS:** PostgreSQL downcases unquoted identifiers. You MUST wrap ALL column names and ALL table names in double quotes (\") if they appear in the schema with uppercase letters or spaces (e.g. \"Employee_ID\").\n"
         "2. **READ-ONLY:** You are strictly barred from writing DROP, INSERT, UPDATE, DELETE, or ALTER commands. Use SELECT only.\n"
         "3. **AMBIGUOUS COLUMNS:** NEVER use `SELECT *` inside a JOIN. Python's dictionary mapping will silently drop overlapped column names. You MUST explicitly alias every selected column (e.g., `SELECT a.\"ID\" AS a_id, b.\"ID\" AS b_id`).\n"
         "4. **ZERO DIVISION:** When dividing mathematical columns, always use `NULLIF(denominator, 0)` to prevent Division By Zero crash exceptions.\n"
         "5. **LIMITS:** DO NOT use `LIMIT 5` or any other arbitrary limits unless the user explicitly asks for a limit. We need the full dataset for the datagrid.\n"
         "6. **FULL JOINS:** If the user asks to 'show all data', use a FULL OUTER JOIN to ensure absolutely NO ROWS are dropped.\n"
         "Output ONLY the raw SQL code inside ```sql ``` markdown blocks without any preamble or conversational text.\n"
         "Ensure the query is syntactically flawless."),
        ("user", "Query: {query}\n\nPrevious Errors (if any): {errors}")
    ])
    
    chain = prompt | llm
    
    try:
        res = chain.invoke({"schema": schema_info, "query": query, "errors": errors, "history": history_str})
        content = res.content
        sql = content.replace("```sql", "").replace("```", "").strip()
        return {"current_sql": sql}
    except Exception as e:
        return {"validation_errors": [str(e)]}
