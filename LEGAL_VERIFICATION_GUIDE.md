# 🛂 Legal Document Verification System

## Overview
A comprehensive **rule-based** document verification system that compares two documents (original vs suspected forged) without using any machine learning models.

## Features Implemented ✅

### 1. **QR Code Extraction & Decoding**
- Uses `pyzbar` to decode QR codes from Aadhaar/PAN cards
- **5-stage enhanced detection**:
  1. Original image
  2. Grayscale conversion
  3. Adaptive thresholding
  4. Bilateral filtering
  5. Image sharpening
- High-resolution PDF conversion (3x zoom) for better QR detection
- Extracts all embedded Aadhaar details from QR XML

### 2. **Digital Signature Verification**
- Verifies Aadhaar QR code XML structure
- Validates UID format (12 digits)
- Checks required fields (uid, name, dob, gender)
- Detects signature elements in XML
- *Note: Full cryptographic verification requires UIDAI public certificates*

### 3. **OCR Text Extraction**
- Uses `pytesseract` to extract visible text from documents
- Compares OCR text with QR data to detect inconsistencies
- Works on PDF and image formats

### 4. **QR vs OCR Consistency Check** 🔍
- **Critical forgery detection method**
- Compares QR extracted data with OCR text
- Checks: Name, UID, DOB, Gender
- Flags inconsistencies (e.g., QR says "John" but OCR shows "Jane")
- Calculates consistency score (0-100%)

### 5. **Error Level Analysis (ELA)** 🔬
- Detects image tampering through JPEG compression artifacts
- Highlights edited/manipulated regions
- Calculates tampering score (0-100)
- High score indicates significant photo editing

### 6. **Structural Similarity Index (SSIM)** 📊
- Pixel-level structural comparison between documents
- Returns similarity percentage and difference map
- Low similarity = major visual changes detected

### 7. **File Metadata Analysis** 📋
- Extracts: File size, SHA256 hash, creation/modification timestamps
- PDF metadata: Author, creator, producer, software used
- Compares file hashes (identical = same file, different = modified)
- Detects suspicious metadata patterns

### 8. **Rule-Based Verdict System** ⚖️
**100% Rule-Based - No Machine Learning**

**Weighted Scoring Algorithm:**
- QR Code Match: **35% weight**
- QR-OCR Consistency: **25% weight**
- Visual Similarity (SSIM): **20% weight**
- ELA Tampering Score: **20% weight**

**Four Verdict Levels:**
1. **ORIGINAL** - Forgery score < 15%
   - All checks passed with high confidence
2. **LIKELY ORIGINAL** - Forgery score 15-35%
   - Minor inconsistencies (scan quality, compression)
3. **SUSPICIOUS** - Forgery score 35-60%
   - Multiple inconsistencies, requires manual review
4. **FORGED** - Forgery score > 60%
   - Significant tampering detected

### 9. **Comprehensive Reporting** 📄
- Confidence score with detailed reasoning
- Forgery indicators (what's wrong)
- Authenticity indicators (what's correct)
- All verification checks performed
- Extracted QR/MRZ data comparison
- Downloadable JSON report with timestamp

## Supported Documents
- ✅ **Aadhaar Card** (PDF/Image) - QR code verification
- ✅ **PAN Card** (PDF/Image) - QR code verification
- ✅ **Passport** (PDF/Image) - MRZ (Machine Readable Zone) extraction

## How It Works

### Document Upload
1. Upload original document
2. Upload suspected forged copy
3. Click "🔍 Verify Documents"

### Verification Process
```
Step 1: Document Type Detection
  ↓
Step 2: QR Code Extraction (with 5 preprocessing techniques)
  ↓
Step 3: Digital Signature Verification
  ↓
Step 4: QR Data Comparison (Original vs Modified)
  ↓
Step 5: OCR Text Extraction
  ↓
Step 6: QR vs OCR Consistency Check
  ↓
Step 7: Error Level Analysis (ELA)
  ↓
Step 8: Structural Similarity (SSIM)
  ↓
Step 9: File Metadata Analysis
  ↓
Step 10: Final Verdict Calculation (Weighted Scoring)
```

### Output Display
- **Main Verdict**: Color-coded (🟢 Original / 🟡 Likely Original / 🟠 Suspicious / 🔴 Forged)
- **Key Metrics**: Confidence, Forgery Score, Checks Performed
- **Detailed Scores**: QR Match, QR-OCR Consistency, Visual Similarity
- **Indicators**: Forgery indicators (red) and Authenticity indicators (green)
- **Expandable Sections**:
  - QR Code Field Mismatches
  - QR vs OCR Consistency
  - ELA Results
  - SSIM Analysis
  - Digital Signature
  - Metadata Comparison
  - Extracted Data

## Technical Stack
```python
# Core Libraries
- opencv-python (cv2) - Image processing
- pyzbar - QR code decoding
- pytesseract - OCR text extraction
- PyMuPDF (fitz) - PDF to image conversion
- scikit-image - SSIM calculation
- Pillow (PIL) - Image manipulation

# Rule-Based Logic
- No ML models, no training required
- Pure algorithmic verification
- Explainable results
```

## Prerequisites

### 1. Python Packages
All packages in `requirements.txt`:
```
opencv-python
pyzbar
pytesseract
PyMuPDF
scikit-image
Pillow
numpy
```

### 2. Tesseract OCR Installation ⚙️
**Required for OCR text extraction**

**Windows Installation:**
1. Download from: https://github.com/UB-Mannheim/tesseract/wiki
2. Install to: `C:\Program Files\Tesseract-OCR`
3. The code will automatically detect it

**Verification:**
```powershell
# Check if Tesseract is installed
Test-Path "C:\Program Files\Tesseract-OCR\tesseract.exe"

# Check version
& "C:\Program Files\Tesseract-OCR\tesseract.exe" --version
```

## Usage Instructions

### Running the App
```bash
streamlit run app.py
```

### Using Legal Document Verification (Tab 2)
1. Navigate to **"🛂 Legal Document Verification"** tab
2. Upload **Original Document** (Aadhaar/PAN/Passport PDF or image)
3. Upload **Modified/Suspected Document**
4. Click **"🔍 Verify Documents"**
5. Wait for comprehensive analysis (10-30 seconds)
6. Review detailed results
7. Download JSON report if needed

## Example Results

### Original Document Detected
```
Verdict: 🟢 ORIGINAL
Confidence: 98.5%
Forgery Score: 1.5/100

✅ Authenticity Indicators:
- QR codes match perfectly
- QR and OCR data consistent (100%)
- High visual similarity (99.2%)
- Low ELA score suggests minimal tampering
- Identical file hashes
```

### Forged Document Detected
```
Verdict: 🔴 FORGED
Confidence: 15.3%
Forgery Score: 84.7/100

🚨 Forgery Indicators:
- QR data mismatch: 45%
- QR and OCR data inconsistent (23%)
- Name mismatch - QR: Rajesh Kumar, OCR: Suresh Kumar
- UID mismatch - QR: 1234..., OCR: 5678...
- High ELA score indicates tampering (67.2)
- Low visual similarity (42%)
- Different file hashes
```

## Key Advantages

### ✅ No Machine Learning
- No training data required
- No model bias or overfitting
- Works immediately out-of-the-box

### ✅ Explainable Results
- Clear reasoning for every verdict
- Shows exactly what checks failed/passed
- Transparent scoring system

### ✅ Multiple Verification Methods
- QR validation (primary)
- OCR comparison (critical)
- Visual analysis (ELA, SSIM)
- Metadata forensics
- Digital signature structure

### ✅ PDF & Image Support
- Handles both formats seamlessly
- High-resolution conversion for QR detection
- Automatic preprocessing

### ✅ Comprehensive Output
- Detailed breakdown of all checks
- Confidence scores for each method
- Downloadable forensic reports
- Visual indicators (color-coded)

## Limitations

### Tesseract Dependency
- OCR requires Tesseract installation
- Without it: QR-OCR consistency checks won't work
- Other checks (QR, ELA, SSIM, metadata) still functional

### QR Code Quality
- Requires clear, readable QR codes
- Very low resolution or damaged QR codes may fail
- Enhanced preprocessing helps but has limits

### Digital Signature Verification
- Checks XML structure only
- Full cryptographic verification needs UIDAI public certificates
- Not implemented in current version

### Document Types
- Currently supports: Aadhaar, PAN, Passport
- Other documents need additional parsers

## Future Enhancements
- [ ] Full cryptographic signature verification with UIDAI certificates
- [ ] Support for more document types (Driving License, Voter ID)
- [ ] Batch verification (multiple documents at once)
- [ ] Advanced ELA visualization with heatmaps
- [ ] PDF report generation (currently JSON only)
- [ ] History tracking of verified documents

## Troubleshooting

### "Tesseract not found" Error
**Solution:** Install Tesseract from https://github.com/UB-Mannheim/tesseract/wiki

### "QR codes found: 0"
**Possible causes:**
1. QR code too small/blurry
2. PDF resolution too low
3. QR code damaged/corrupted

**Solutions:**
- Rescan document at higher resolution
- Ensure QR code is clear and visible
- Try uploading as PNG/JPG instead of PDF

### "Document type: UNKNOWN"
**Possible causes:**
1. No QR code detected
2. OCR text doesn't match known document patterns

**Solutions:**
- Verify document contains QR code
- Check document is Aadhaar/PAN/Passport
- Ensure image is clear and properly oriented

## Support

For issues or questions:
1. Check debug output in terminal/console
2. Verify Tesseract is installed
3. Check file formats (PDF/PNG/JPG)
4. Review error messages in Streamlit UI

---

**Built with:** Python, OpenCV, Tesseract OCR, pyzbar, scikit-image
**Type:** Rule-Based Verification (No ML)
**Status:** Production Ready ✅
