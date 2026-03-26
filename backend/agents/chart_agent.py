import json
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from agents.state import AgentState
import os

def get_chart_llm():
    return ChatGroq(
        model="llama3-70b-8192",
        temperature=0,
        api_key=os.getenv("GROQ_API_KEY")
    )

def chart_node(state: AgentState) -> dict:
    if not state.get("sql_result"):
        return {"chart_config": None}

    query = state.get("query", "").lower()
    columns = list(state.get("sql_result")[0].keys()) if state.get("sql_result") else []

    try:
        llm = get_chart_llm()
        prompt = ChatPromptTemplate.from_messages([
            ("system", "You are an expert data visualization configurator. Based on the user's query and the data columns available ({columns}), output a JSON object configuring the best chart. The JSON MUST have exactly this schema: {{\"type\": \"pie|bar|line|scatter\", \"xLabel\": \"<column_for_x>\", \"yLabel\": \"<column_for_y>\", \"title\": \"<chart title>\"}}. If the data is 1D or does not make sense to chart, return {{\"type\": \"none\"}}."),
            ("user", "Query: {query}")
        ])

        chain = prompt | llm
        res = chain.invoke({"columns": columns, "query": query})
        config = json.loads(res.content)
        return {"chart_config": config}
    except Exception as e:
        print(f"Chart Agent Error: {e}")
        # Fallback: Auto-generate chart based on query keywords and data structure
        if len(columns) >= 2:
            # Try to infer chart type from query
            if "bar" in query or "column" in query:
                chart_type = "bar"
            elif "line" in query or "trend" in query or "time" in query:
                chart_type = "line"
            elif "pie" in query or "distribution" in query:
                chart_type = "pie"
            elif "scatter" in query or "correlation" in query:
                chart_type = "scatter"
            else:
                chart_type = "bar"  # Default to bar chart

            # Guess x and y columns
            x_col = columns[0]  # First column as X
            y_col = None

            # Find a numeric column for Y
            for col in columns[1:]:
                sample_val = state.get("sql_result")[0].get(col)
                if sample_val is not None:
                    try:
                        float(str(sample_val))
                        y_col = col
                        break
                    except:
                        continue

            if y_col:
                fallback_config = {
                    "type": chart_type,
                    "xLabel": x_col,
                    "yLabel": y_col,
                    "title": f"{y_col.title()} by {x_col.title()}"
                }
                print(f"Using fallback chart config: {fallback_config}")
                return {"chart_config": fallback_config}

        return {"chart_config": None}
