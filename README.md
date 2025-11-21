# 📄 Bulk PDF Document Comparison & Forensic Analysis Tool

A sophisticated document forensics system for **batch comparison** of PDF documents with AI-powered analysis.

## 🌟 New Features

### Batch Processing
- Upload **multiple original PDFs (5+)** simultaneously
- Upload **multiple modified PDFs (5+)** simultaneously
- Automatic sequential pairing (1st ↔ 1st, 2nd ↔ 2nd, etc.)
- Real-time progress tracking

### Professional Reporting
- **Text Changes Summary Table** - Overview of all modifications
- **Numerical Changes Summary Table** - Tracks currency, percentages, dates, numbers
- **Expandable detail views** for each document pair
- **Individual AI summaries** (powered by Gemini)
- Visual diff highlighting (deletions in red, insertions in green)

### What This App Does

- Upload original PDFs, extract text (per page), chunk and build FAISS vector stores
- Upload modified PDFs and compare them to originals using semantic similarity
- Detect text changes, numerical alterations, and generate comprehensive reports
- Image comparison tool with SSIM-based heatmap overlay

Requirements
- Python 3.8+
- On Windows PowerShell, install packages from `requirements.txt`.

## 🚀 Quick Start (PowerShell)

```powershell
# Create virtual environment and install dependencies
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Set Gemini API key (optional, for AI summaries)
$env:GEMINI_API_KEY="your-api-key-here"

# Run the app
streamlit run app.py
```

Or use the automated installer script:

```powershell
.\install_deps.ps1
```

## 📖 How to Use

### Batch Document Comparison

1. **Upload Original PDFs** - Click "Upload multiple original PDFs" and select 5+ files
2. **Upload Modified PDFs** - Click "Upload multiple modified PDFs" and select the same number
3. **Compare All** - Click "🚀 Compare All Documents" button
4. **View Results**:
   - Text Changes Summary table
   - Numerical Changes Summary table
   - Expand individual pairs for detailed analysis
   - Download JSON reports

### Image Forensics

1. Expand "🖼️ Image Forgery Detector (SSIM)" section
2. Upload original and modified images
3. Adjust sensitivity threshold
4. View heatmap overlay and difference mask

Note: On Windows, packages that require native compilation (faiss, hnswlib) may fail without the Microsoft C++ Build Tools. If you see build errors, either install the Build Tools or use WSL (recommended) for a smoother experience.

Notes
- This is a local, offline tool. For large PDFs you'll want more robust chunking and storage.
- Forgery detection here is a heuristic based on per-page semantic similarity and textual diffs; it's not a cryptographic forgery detector.
