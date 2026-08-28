#!/bin/bash
set -e

echo "=== Preparing Environment & Fixing Permissions ==="
mkdir -p ./airflow/dags ./airflow/logs ./airflow/plugins

sudo chown -R $(id -u):0 ./airflow
chmod -R 775 ./airflow

echo "=== Starting Docker Stack ==="
docker compose up -d

echo "=== Waiting for Airflow Webserver to be ready... ==="
until [ "$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8080/health 2>/dev/null)" -eq 200 ]; do
    printf "."
    sleep 3
done
echo ""
echo "Airflow Webserver is live!"

echo "=== Launching Streamlit Dashboard ==="
if [ -d "venv" ]; then
    source venv/bin/activate
fi

nohup streamlit run dashboard/app.py --server.port 8501 > streamlit.log 2>&1 &
echo $! > streamlit.pid

echo "=================================================="
echo "          Services Successfully Started!          "
echo "=================================================="
echo "Airflow UI:          http://localhost:8080"
echo "Streamlit Dashboard: http://localhost:8501"
echo "=================================================="