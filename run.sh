#!/bin/bash
echo "=========================================="
echo "          Starting MergeAI 2.0            "
echo "=========================================="

# Check if .env is filled out
if ! grep -q "GROQ_API_KEY=" backend/.env || ! grep -q "AZURE_OPENAI_API_KEY=" backend/.env; then
    echo "⚠️ WARNING: You have missing API keys in backend/.env!"
    echo "Please ensure DATABASE_URL, GROQ, and AZURE_OPENAI keys are filled."
    echo "=========================================="
fi

echo "🚀 Starting FastAPI Backend on Port 8000..."
cd backend
if [ -d "venv" ]; then
    source venv/bin/activate
fi
# Run in background via uvicorn
uvicorn main:app --reload --port 8000 &
BACKEND_PID=$!
cd ..

echo "🚀 Starting Next.js Frontend on Port 3000..."
cd frontend
npm run dev -- -p 3000 &
FRONTEND_PID=$!
cd ..

echo "✅ MergeAI 2.0 is running!"
echo "➡️  Frontend: http://localhost:3000"
echo "➡️  Backend APIs: http://localhost:8000/docs"
echo "Press Ctrl+C to stop both servers."

# Trap sigint to kill background jobs cleanly
trap "kill $BACKEND_PID $FRONTEND_PID" SIGINT
wait
