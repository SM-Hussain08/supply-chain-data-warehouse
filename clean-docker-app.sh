#!/bin/bash

echo "=== Stopping Streamlit Dashboard ==="
if [ -f streamlit.pid ]; then
    PID=$(cat streamlit.pid)
    kill $PID 2>/dev/null || true
    rm -f streamlit.pid
fi
pkill -f "streamlit run dashboard/app.py" || true
rm -f streamlit.log

echo "=== Stopping Docker Stack & Purging Volumes ==="
docker compose down -v --remove-orphans

echo "=== Cleaning Up Generated Logs and Artifacts ==="
sudo rm -rf ./airflow/logs/*

echo "=== Running clean_data.sh ==="
if [ -f "./clean_data.sh" ]; then
    chmod +x clean_data.sh
    ./clean_data.sh
else
    echo "Warning: clean_data.sh not found, skipping."
fi

echo "=== Clean process complete. All containers, volumes, logs, and data reset. ==="