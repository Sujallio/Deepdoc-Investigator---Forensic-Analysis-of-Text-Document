# 📊 System Architecture: Batch Processing

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        USER INTERFACE (Streamlit)                            │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────────────────┐     ┌──────────────────────────┐             │
│  │  Upload Original PDFs    │     │  Upload Modified PDFs    │             │
│  │  (Multi-file uploader)   │     │  (Multi-file uploader)   │             │
│  │                          │     │                          │             │
│  │  • doc1.pdf              │     │  • doc1_mod.pdf          │             │
│  │  • doc2.pdf              │     │  • doc2_mod.pdf          │             │
│  │  • doc3.pdf              │     │  • doc3_mod.pdf          │             │
│  │  • doc4.pdf              │     │  • doc4_mod.pdf          │             │
│  │  • doc5.pdf              │     │  • doc5_mod.pdf          │             │
│  └──────────────────────────┘     └──────────────────────────┘             │
│                                                                              │
│                    ┌────────────────────────────┐                           │
│                    │  🚀 Compare All Documents  │                           │
│                    └────────────────────────────┘                           │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         BATCH PROCESSING ENGINE                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  1. CREATE PAIRS                                                             │
│     pairs = zip(originals, modifieds)                                       │
│     → [(doc1, doc1_mod), (doc2, doc2_mod), ..., (doc5, doc5_mod)]          │
│                                                                              │
│  2. PROCESS LOOP (for each pair)                                            │
│     ┌────────────────────────────────────────────────────────────┐          │
│     │  Progress: ████████░░░░░░░░░░ 2/5 (40%)                   │          │
│     │  Processing: doc2.pdf ↔ doc2_mod.pdf                       │          │
│     └────────────────────────────────────────────────────────────┘          │
│                                                                              │
│     For Pair i:                                                              │
│       a. Create unique directory: vectorstores/<session>/<pair_uuid>/       │
│       b. Save original.pdf                                                   │
│       c. Extract text → pages[]                                              │
│       d. Chunk text → chunks[]                                               │
│       e. Build embeddings → vectors                                          │
│       f. Create FAISS index → faiss_index                                    │
│       g. Save modified.pdf                                                   │
│       h. Extract modified text                                               │
│       i. Compare PDFs (RAG + diff)                                           │
│       j. Extract numerical changes                                           │
│       k. Generate AI summary (Gemini)                                        │
│       l. Store result in batch_results[]                                     │
│                                                                              │
│  3. AGGREGATE RESULTS                                                        │
│     Build summary tables from batch_results[]                                │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                            ANALYSIS MODULES                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌────────────────────────┐  ┌────────────────────────┐                    │
│  │   Text Extraction      │  │   Text Comparison      │                    │
│  │   (extractor.py)       │  │   (compare.py)         │                    │
│  │                        │  │                        │                    │
│  │  • PyMuPDF             │  │  • Cosine similarity   │                    │
│  │  • Page-by-page text   │  │  • difflib opcodes     │                    │
│  │  • Chunking strategy   │  │  • HTML diff rendering │                    │
│  └────────────────────────┘  └────────────────────────┘                    │
│                                                                              │
│  ┌────────────────────────┐  ┌────────────────────────┐                    │
│  │   Vector Store         │  │   Numerical Detection  │                    │
│  │   (vectorstore.py)     │  │   (app.py)             │                    │
│  │                        │  │                        │                    │
│  │  • FAISS indexing      │  │  • Regex patterns      │                    │
│  │  • sentence-transform. │  │  • Currency, %, dates  │                    │
│  │  • Embeddings cache    │  │  • Old → New pairing   │                    │
│  └────────────────────────┘  └────────────────────────┘                    │
│                                                                              │
│  ┌────────────────────────┐  ┌────────────────────────┐                    │
│  │   AI Summary           │  │   Image Comparison     │                    │
│  │   (app.py)             │  │   (compare.py)         │                    │
│  │                        │  │                        │                    │
│  │  • Gemini Pro API      │  │  • SSIM algorithm      │                    │
│  │  • Context window      │  │  • Heatmap overlay     │                    │
│  │  • Error handling      │  │  • Morphology ops      │                    │
│  └────────────────────────┘  └────────────────────────┘                    │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          RESULTS PRESENTATION                                │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓  │
│  ┃  📊 TEXT CHANGES SUMMARY TABLE                                        ┃  │
│  ┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫  │
│  ┃  Document Pair          │ Changes │ Description                       ┃  │
│  ┃  doc1 ↔ doc1_mod        │    8    │ 12.5% changed across 2 pages      ┃  │
│  ┃  doc2 ↔ doc2_mod        │   15    │ 23.7% changed across 5 pages      ┃  │
│  ┃  doc3 ↔ doc3_mod        │    3    │ 5.2% changed across 1 page        ┃  │
│  ┃  doc4 ↔ doc4_mod        │   22    │ 34.1% changed across 8 pages      ┃  │
│  ┃  doc5 ↔ doc5_mod        │    6    │ 9.8% changed across 2 pages       ┃  │
│  ┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛  │
│                                                                              │
│  ┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓  │
│  ┃  🔢 NUMERICAL CHANGES SUMMARY TABLE                                   ┃  │
│  ┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫  │
│  ┃  Document Pair          │ Changes │ Old → New                         ┃  │
│  ┃  doc1 ↔ doc1_mod        │    2    │ $1,250.00 → $1,450.00             ┃  │
│  ┃                         │         │ 15% → 18%                         ┃  │
│  ┃  doc2 ↔ doc2_mod        │    4    │ 30 days → 45 days                 ┃  │
│  ┃                         │         │ $50,000 → $75,000                 ┃  │
│  ┃                         │         │ ... and 2 more                    ┃  │
│  ┃  doc3 ↔ doc3_mod        │    1    │ 847 → 952                         ┃  │
│  ┃  doc4 ↔ doc4_mod        │    7    │ $2,345.67 → $2,890.12             ┃  │
│  ┃                         │         │ ... and 6 more                    ┃  │
│  ┃  doc5 ↔ doc5_mod        │    0    │ No numerical changes              ┃  │
│  ┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛  │
│                                                                              │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │  ▼ Pair 1: doc1.pdf ↔ doc1_mod.pdf                 [Expand ▼]        │  │
│  │     📊 Metrics: 12.5% changed, 8 text changes, 2 numerical changes    │  │
│  │     🤖 AI Summary: "Invoice amount increased from $1,250 to..."       │  │
│  │     📈 Per-page similarity table                                      │  │
│  │     📝 Detailed text diffs                                            │  │
│  │     🔢 Numerical changes detail                                       │  │
│  │     📥 Download Report                                                │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                              │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │  ▶ Pair 2: doc2.pdf ↔ doc2_mod.pdf                 [Expand ▶]        │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                              │
│  ... (pairs 3-5 collapsed)                                                  │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Data Flow Diagram

```
┌──────────────┐
│  User        │
│  Uploads     │
│  5 Original  │───┐
│  5 Modified  │   │
└──────────────┘   │
                   ▼
              ┌─────────────────┐
              │  Batch Pairing  │
              │  zip(orig, mod) │
              └─────────────────┘
                   │
                   ▼
         ┌─────────────────────────┐
         │   Process Each Pair     │
         │   (Loop with progress)  │
         └─────────────────────────┘
                   │
         ┌─────────┴─────────┬─────────────┬──────────────┐
         ▼                   ▼             ▼              ▼
    ┌────────┐         ┌──────────┐   ┌─────────┐   ┌─────────┐
    │Extract │         │ Build    │   │Compare  │   │Extract  │
    │ Text   │────────▶│ Vector   │──▶│ PDFs    │──▶│Numerical│
    │        │         │ Store    │   │         │   │ Changes │
    └────────┘         └──────────┘   └─────────┘   └─────────┘
                                           │              │
                                           ▼              ▼
                                      ┌─────────┐   ┌─────────┐
                                      │Generate │   │ Store   │
                                      │   AI    │──▶│Results  │
                                      │Summary  │   │         │
                                      └─────────┘   └─────────┘
                                                         │
                                                         ▼
                                              ┌──────────────────┐
                                              │ Aggregate All    │
                                              │ Results          │
                                              └──────────────────┘
                                                         │
                                                         ▼
                                              ┌──────────────────┐
                                              │ Build Summary    │
                                              │ Tables           │
                                              └──────────────────┘
                                                         │
                                                         ▼
                                              ┌──────────────────┐
                                              │ Display Results  │
                                              │ • Tables         │
                                              │ • Expandable     │
                                              │   Details        │
                                              └──────────────────┘
```

## Session State Structure

```python
st.session_state = {
    'session_id': 'abc-123-def-456',  # UUID for this session
    
    'batch_results': [
        {
            'pair_index': 1,
            'original_name': 'doc1.pdf',
            'modified_name': 'doc1_mod.pdf',
            'report': {
                'overall_percent_changed': 12.5,
                'page_similarities': [...],
                'diffs': [...]
            },
            'numerical_changes': [
                {'old_value': '$1,250.00', 'new_value': '$1,450.00', 'type': 'currency'},
                {'old_value': '15%', 'new_value': '18%', 'type': 'percentage'}
            ],
            'text_changes_count': 8,
            'llm_summary': 'The invoice amount was increased...',
            'orig_full_text': '...',
            'mod_full_text': '...'
        },
        # ... more pairs
    ]
}
```

## File System Structure

```
workspace/
├── app.py                          # Main application (479 lines)
├── extractor.py                    # Text extraction utilities
├── vectorstore.py                  # FAISS operations
├── compare.py                      # Comparison algorithms
├── requirements.txt                # Dependencies
├── README.md                       # User documentation
├── IMPLEMENTATION_SUMMARY.md       # Technical documentation
├── MIGRATION_GUIDE.md              # Migration instructions
└── vectorstores/                   # Session data
    └── <session_id>/               # One per session
        ├── <pair_1_uuid>/          # Isolated per pair
        │   ├── faiss_index         # Vector index
        │   ├── meta.pkl            # Chunk metadata
        │   ├── original.pdf        # Original document
        │   └── modified.pdf        # Modified document
        ├── <pair_2_uuid>/
        │   └── ...
        └── <pair_N_uuid>/
            └── ...
```

## Technology Stack

```
┌─────────────────────────────────────────────────────────┐
│                    PRESENTATION LAYER                    │
│  • Streamlit (UI framework)                             │
│  • Pandas (data tables)                                 │
│  • Pillow (image display)                               │
└─────────────────────────────────────────────────────────┘
                         │
┌─────────────────────────────────────────────────────────┐
│                   APPLICATION LAYER                      │
│  • Custom batch processing logic                        │
│  • Numerical change detection (regex)                   │
│  • Session state management                             │
│  • Progress tracking                                    │
└─────────────────────────────────────────────────────────┘
                         │
┌─────────────────────────────────────────────────────────┐
│                     SERVICE LAYER                        │
│  • PDF text extraction (PyMuPDF)                        │
│  • Text comparison (difflib)                            │
│  • Image comparison (SSIM)                              │
│  • AI summaries (Gemini API)                            │
└─────────────────────────────────────────────────────────┘
                         │
┌─────────────────────────────────────────────────────────┐
│                      DATA LAYER                          │
│  • FAISS (vector indexing)                              │
│  • sentence-transformers (embeddings)                   │
│  • File system (PDF storage)                            │
│  • Pickle (metadata serialization)                      │
└─────────────────────────────────────────────────────────┘
```

## Performance Characteristics

| Operation | Time (per pair) | Scalability |
|-----------|----------------|-------------|
| PDF Upload | < 1 sec | Linear O(n) |
| Text Extraction | 1-5 sec | Linear O(pages) |
| Embeddings | 2-10 sec | Linear O(chunks) |
| Vector Store Build | 1-3 sec | Log O(n) |
| Text Comparison | 1-5 sec | Linear O(pages) |
| Numerical Detection | < 1 sec | Linear O(text length) |
| AI Summary (API) | 2-5 sec | Network dependent |
| **Total per pair** | **10-30 sec** | **Linear O(pairs)** |

**Example**: 5 pairs × 20 sec/pair = ~100 seconds (~1.5 minutes)

## Security & Privacy

```
┌────────────────────────────────────────────────────────┐
│  USER DATA FLOW                                        │
├────────────────────────────────────────────────────────┤
│                                                        │
│  PDFs uploaded ──────────────┐                        │
│                               │                        │
│                               ▼                        │
│                    ┌─────────────────┐                │
│                    │  LOCAL STORAGE  │                │
│                    │  (vectorstores/)│                │
│                    └─────────────────┘                │
│                               │                        │
│                               ▼                        │
│                    ┌─────────────────┐                │
│                    │  LOCAL PROCESS  │                │
│                    │  • Extract      │                │
│                    │  • Embed        │                │
│                    │  • Compare      │                │
│                    └─────────────────┘                │
│                               │                        │
│                               ├──────────────┐         │
│                               │              │         │
│                               ▼              ▼         │
│                    ┌─────────────┐   ┌──────────────┐ │
│                    │  Results    │   │  Text Snippet│ │
│                    │  (Local)    │   │  to Gemini   │ │
│                    └─────────────┘   │  (Internet)  │ │
│                                      └──────────────┘ │
│                                                        │
│  ⚠️ INTERNET ONLY FOR:                                │
│     • AI summaries (first 1000 chars sent to Gemini) │
│     • Optional, can be disabled                       │
│                                                        │
│  ✅ STAYS LOCAL:                                      │
│     • Full PDF content                                │
│     • Vector embeddings                               │
│     • Comparison results                              │
│     • Numerical changes                               │
│                                                        │
└────────────────────────────────────────────────────────┘
```

---

**This architecture enables:**
- ✅ Scalable batch processing
- ✅ Isolated pair processing (no interference)
- ✅ Real-time progress tracking
- ✅ Comprehensive analysis (text + numerical + AI)
- ✅ Professional presentation (tables + details)
- ✅ Privacy-first design (mostly local processing)

## Conclusion

A privacy-preserving, explainable, production-ready document forensics system that detects critical tampering and produces audit-ready reports across Aadhaar, PAN, and Passport documents. This system leverages advanced technologies such as FAISS for vector indexing, sentence-transformers for embedding generation, and Gemini for AI-powered summaries. By combining text extraction, numerical change detection, and image comparison, it ensures a comprehensive analysis of document authenticity. The architecture is designed for scalability, enabling batch processing of multiple document pairs with real-time progress tracking. Furthermore, the system prioritizes user privacy by performing most operations locally, with minimal reliance on external APIs. This makes it suitable for sensitive applications in legal, financial, and governmental domains, where data security and accuracy are paramount.
