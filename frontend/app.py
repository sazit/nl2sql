"""
Streamlit chat UI for the NL2SQL system.
Connects to the FastAPI backend and displays results in a conversational interface.
"""
import streamlit as st
import httpx
import uuid
import pandas as pd

API_URL = "http://localhost:8000"

st.set_page_config(page_title="NL2SQL Chat", page_icon="🔍", layout="wide")
st.title("NL2SQL Chat")
st.caption("Ask questions about your database in plain English.")

# Session state
if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())
if "messages" not in st.session_state:
    st.session_state.messages = []
if "show_sql" not in st.session_state:
    st.session_state.show_sql = True

# Sidebar
with st.sidebar:
    st.header("Settings")
    st.session_state.show_sql = st.toggle("Show generated SQL", value=True)

    if st.button("Clear conversation"):
        st.session_state.messages = []
        st.session_state.session_id = str(uuid.uuid4())
        st.rerun()

    st.divider()
    st.markdown("**Example questions:**")
    examples = [
        "How many customers do we have?",
        "Show top 10 products by revenue",
        "What were the sales last month?",
        "List all orders from New York",
    ]
    for ex in examples:
        if st.button(ex, key=f"ex_{ex}"):
            st.session_state.messages.append({"role": "user", "content": ex})
            st.rerun()

# Display message history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if "sql" in msg and msg["sql"] and st.session_state.show_sql:
            with st.expander("Generated SQL"):
                st.code(msg["sql"], language="sql")
        if "dataframe" in msg and msg["dataframe"] is not None:
            st.dataframe(msg["dataframe"], use_container_width=True)

# Chat input
if prompt := st.chat_input("Ask a question about your data..."):
    st.session_state.messages.append({"role": "user", "content": prompt})

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                response = httpx.post(
                    f"{API_URL}/chat",
                    json={
                        "message": prompt,
                        "session_id": st.session_state.session_id,
                    },
                    timeout=60.0,
                )
                response.raise_for_status()
                data = response.json()

                st.markdown(data["message"])

                sql = data.get("sql")
                if sql and st.session_state.show_sql:
                    with st.expander("Generated SQL"):
                        st.code(sql, language="sql")

                result = data.get("result")
                df = None
                if result and result.get("success") and result.get("rows"):
                    df = pd.DataFrame(result["rows"], columns=result["columns"])
                    st.dataframe(df, use_container_width=True)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": data["message"],
                    "sql": sql,
                    "dataframe": df,
                })

            except httpx.ConnectError:
                error_msg = "Could not connect to the API server. Make sure it is running on port 8000."
                st.error(error_msg)
                st.session_state.messages.append({"role": "assistant", "content": error_msg})
            except httpx.HTTPStatusError as e:
                error_msg = f"API error: {e.response.status_code}"
                st.error(error_msg)
                st.session_state.messages.append({"role": "assistant", "content": error_msg})
            except Exception as e:
                error_msg = "Something went wrong. Please try again."
                st.error(error_msg)
                st.session_state.messages.append({"role": "assistant", "content": error_msg})
