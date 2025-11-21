#!/bin/bash

# RAG Project Activation Script for macOS/Linux
# This script activates the virtual environment and starts the Streamlit app

echo "🚀 Starting RAG Document Investigator..."
echo "📁 Project Directory: $(pwd)"

# Navigate to project directory
cd "$(dirname "$0")"

# Check if virtual environment exists
if [ ! -d ".venv" ]; then
    echo "❌ Virtual environment not found. Please run setup first."
    echo "Run: python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements_macos.txt"
    exit 1
fi

# Activate virtual environment
echo "🔧 Activating virtual environment..."
source .venv/bin/activate

# Check if dependencies are installed
if ! python -c "import streamlit" 2>/dev/null; then
    echo "📦 Installing dependencies..."
    pip install -r requirements_macos.txt
fi

# Set environment variable if needed (optional)
# export GEMINI_API_KEY="your-api-key-here"

echo "🌟 Starting Streamlit application..."
echo "📱 Your app will be available at: http://localhost:8501"
echo "🛑 Press Ctrl+C to stop the application"

# Start the Streamlit app
streamlit run app.py
