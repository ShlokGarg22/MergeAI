from agents.state import AgentState
from database import get_engine
from sqlalchemy import text
from decimal import Decimal
from datetime import date, datetime
import re

# Maximum rows to prevent memory exhaustion
MAX_RESULT_ROWS = 10000

def validator_node(state: AgentState) -> dict:
    sql = state.get("current_sql", "")
    retry_count = state.get("retry_count", 0)
    existing_errors = state.get("validation_errors", [])
    active_targets = state.get("active_tables", [])
    user_id = state.get("user_id", "anon")
    main_target = active_targets[0] if active_targets else ""

    if re.search(r'\b(DROP|DELETE|UPDATE|INSERT|ALTER|GRANT|REVOKE|TRUNCATE)\b', sql, re.IGNORECASE):
        return {
            "validation_errors": ["Security Violation: Query attempted to modify the database. Only SELECT statements are permitted."],
            "retry_count": retry_count + 1
        }

    if not sql:
        if existing_errors:
            return {"validation_errors": existing_errors, "retry_count": retry_count + 1}
        return {"validation_errors": ["No SQL generated"], "retry_count": retry_count + 1}

    try:
        use_engine = get_engine(main_target, user_id)
        with use_engine.connect() as conn:
            result = conn.execute(text(sql))

            # Safely serialize Decimals and Datetimes from PostgreSQL
            # Limit rows to prevent memory exhaustion
            parsed_rows = []
            row_count = 0
            truncated = False

            for row in result:
                if row_count >= MAX_RESULT_ROWS:
                    truncated = True
                    break  # Stop before memory explodes

                row_dict = dict(row._mapping)
                for key, value in row_dict.items():
                    if isinstance(value, Decimal):
                        row_dict[key] = float(value)
                    elif isinstance(value, (datetime, date)):
                        row_dict[key] = value.isoformat()
                parsed_rows.append(row_dict)
                row_count += 1

            rows = parsed_rows

        if not rows and retry_count < 3:
            return {
                "validation_errors": ["Query returned 0 rows. Please verify join conditions or filters."],
                "retry_count": retry_count + 1
            }

        result_dict = {"sql_result": rows, "validation_errors": []}

        # Warn user if results were truncated
        if truncated:
            result_dict["validation_errors"] = [f"Results truncated to {MAX_RESULT_ROWS} rows. Add filters or LIMIT to your query for complete data."]

        return result_dict
    except Exception as e:
        return {
            "validation_errors": [str(e)],
            "retry_count": retry_count + 1
        }
