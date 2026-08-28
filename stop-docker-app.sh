#!/bin/bash

echo "=== Stopping Streamlit Dashboard ==="
if [ -f streamlit.pid ]; then
    PID=$(cat streamlit.pid)
    if kill -0 $PID 2>/dev/null; then
        kill $PID
        echo "Streamlit (PID: $PID) stopped."
    else
        echo "Streamlit process not running."
    fi
    rm -f streamlit.pid
else
    pkill -f "streamlit run dashboard/app.py" || true
    echo "Streamlit stopped."
fi

echo "=== Stopping Docker Stack ==="
docker compose down

echo "=== Application stopped successfully. ==="