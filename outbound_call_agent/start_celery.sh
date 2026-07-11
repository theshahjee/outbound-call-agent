#!/bin/bash

# Celery Worker Startup Script
# This script starts the Celery worker with beat scheduler for periodic tasks

# Change to the project directory
cd "$(dirname "$0")"

echo "========================================"
echo "Starting Celery Worker with Beat Scheduler"
echo "========================================"
echo ""
echo "Configuration:"
echo "  Broker: redis://localhost:6379/0"
echo "  Backend: redis://localhost:6379/0"
echo "  Concurrency: 1 worker"
echo "  Beat Schedule: Every 60 seconds"
echo ""
echo "========================================"
echo ""

# Activate virtual environment if it exists
if [ -d "../venv/bin" ]; then
    echo "Activating virtual environment..."
    source ../venv/bin/activate
fi

# Start Celery worker with beat scheduler
# -A: Application (app.jobs.celery)
# worker: Run as worker
# --beat: Enable beat scheduler for periodic tasks
# --loglevel=info: Set log level to info
celery -A app.jobs.celery worker --beat --loglevel=info

echo ""
echo "Celery worker stopped."
