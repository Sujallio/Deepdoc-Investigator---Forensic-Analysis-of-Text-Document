# 🔄 Migration Guide: Single → Batch Processing

## Quick Start

If you were using the old single-pair version, here's what you need to know:

### Installing New Dependencies

```powershell
# Activate your virtual environment
.\.venv\Scripts\Activate.ps1

# Install new packages
pip install pandas google-generativeai opencv-python faiss-cpu PyMuPDF

# Or reinstall everything
pip install -r requirements.txt
```

### Setting Up Gemini API (Optional)

```powershell
# Get API key from: https://makersuite.google.com/app/apikey
$env:GEMINI_API_KEY="your-api-key-here"
```

**Note**: AI summaries are optional. The app works without the API key, you just won't get LLM-generated summaries.

---

## What Changed for Users

### Old Workflow
1. Upload 1 original PDF
2. Click "Extract & Save Original"
3. Upload 1 modified PDF
4. Click "Compare with Original"
5. View results
6. Repeat for next pair

**Time**: ~2-3 minutes per document pair

### New Workflow
1. Upload 5+ original PDFs at once
2. Upload 5+ modified PDFs at once
3. Click "Compare All Documents"
4. View summary tables
5. Expand specific pairs for details

**Time**: ~1-3 minutes for 5 document pairs (bulk processing)

---

## Key Differences

| Feature | Old | New |
|---------|-----|-----|
| Upload method | Single file, one at a time | Multi-file, batch upload |
| Processing | Manual, per pair | Automatic, batch processing |
| Results view | Immediate, all details | Summary tables + expandable details |
| Numerical tracking | ❌ Not available | ✅ Full detection |
| AI summaries | ❌ Not available | ✅ Per-pair summaries |
| Progress tracking | None | Real-time progress bar |

---

## Backward Compatibility

### ✅ Still Works:
- Image comparison tool (unchanged)
- RAG/vector store process (unchanged)
- Text diff algorithm (unchanged)
- SSIM image analysis (unchanged)

### ⚠️ Changed:
- UI layout (multi-file uploaders)
- Results display (summary tables first)
- File handling (batch processing)

### ❌ Removed:
- Step-by-step "Extract & Save" buttons
- Preview of extracted text before comparison
- These were removed to streamline batch processing

---

## How to Use Single-Pair Mode

If you only want to compare 1 pair of documents:

1. Upload just 1 original PDF
2. Upload just 1 modified PDF
3. Click "Compare All Documents"
4. Expand the single result

**It works the same way!** The batch system handles 1 pair just as well as 5+ pairs.

---

## File Organization

### Old Structure
```
vectorstores/
  <session_id>/
    faiss_index
    meta.pkl
    original.pdf
    modified.pdf
```

### New Structure
```
vectorstores/
  <session_id>/
    <pair_1_uuid>/
      faiss_index
      meta.pkl
      original.pdf
      modified.pdf
    <pair_2_uuid>/
      faiss_index
      meta.pkl
      original.pdf
      modified.pdf
    ...
```

Each pair gets its own isolated directory. This prevents conflicts when processing multiple pairs.

---

## Troubleshooting Migration

### Issue: "No module named 'pandas'"
```powershell
pip install pandas
```

### Issue: "No module named 'google.generativeai'"
```powershell
pip install google-generativeai
```

### Issue: Old session data causing errors
```powershell
# Clear old vectorstores
Remove-Item -Recurse -Force "c:\Users\sujal\Desktop\rag project\rag image projecgt\vectorstores\*"
```

Or use the "Reset Session" button in the app.

### Issue: GEMINI_API_KEY warnings
- Either set the API key (see above)
- Or ignore the warning (app still works)

---

## Testing Your Migration

### Test 1: Single Pair (Old Behavior)
1. Upload 1 original PDF
2. Upload 1 modified PDF
3. Compare
4. Should work exactly like before

### Test 2: Multiple Pairs (New Feature)
1. Upload 3 original PDFs
2. Upload 3 modified PDFs
3. Compare
4. Should see summary tables + 3 expandable sections

### Test 3: Numerical Detection (New Feature)
1. Create PDF with `$1,000.00`
2. Modify to `$1,500.00`
3. Compare
4. Should see numerical change in table

---

## FAQ

**Q: Do I need to change my workflow?**
A: No! You can still compare 1 pair at a time. Just upload 1 file in each uploader.

**Q: Will my old vectorstores work?**
A: No. The new version uses a different directory structure. Start fresh.

**Q: Is the RAG process different?**
A: No! It's exactly the same, just runs multiple times (once per pair).

**Q: Do I need the Gemini API?**
A: No, it's optional. You'll get a warning but all other features work.

**Q: Can I compare different numbers of files?**
A: No, you must upload equal numbers of original and modified PDFs.

**Q: What's the maximum number of pairs I can process?**
A: No hard limit, but performance degrades with very large batches (10+ pairs). Recommend 5-10 pairs per session.

---

## Rollback (If Needed)

If you want to go back to the old version:

```powershell
# Restore old app.py from git
git checkout HEAD~1 app.py

# Or manually download the old version
```

But we don't think you'll want to! The new version is better in every way. 😊

---

**Need Help?**
- Check `IMPLEMENTATION_SUMMARY.md` for technical details
- Review updated `README.md` for usage guide
- Open an issue on the repository

**Happy migrating!** 🚀
