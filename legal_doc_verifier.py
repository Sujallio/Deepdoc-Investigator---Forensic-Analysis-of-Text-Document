"""
Legal Document Verification Module
Supports: Aadhaar Card, PAN Card, Passport
Features: QR/MRZ extraction, forgery detection, field comparison
Rule-based verification without ML - uses QR validation, OCR comparison, 
ELA (Error Level Analysis), SSIM, metadata checks, and digital signature verification
"""

import cv2
import numpy as np
from PIL import Image
from pyzbar import pyzbar
import pytesseract
import re
from typing import Dict, List, Tuple, Optional
import json
import fitz  # PyMuPDF
import os
from datetime import datetime
from skimage.metrics import structural_similarity as ssim
import hashlib
import base64

# Configure Tesseract path (Windows)
if os.name == 'nt':  # Windows
    tesseract_paths = [
        r'C:\Program Files\Tesseract-OCR\tesseract.exe',
        r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
        r'C:\Tesseract-OCR\tesseract.exe',
    ]
    for path in tesseract_paths:
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            print(f"[INFO] Tesseract found at: {path}")
            break

# -------------------- PDF HELPER FUNCTIONS --------------------

def pdf_to_image(pdf_path: str, output_path: str = None, zoom: float = 3.0) -> str:
    """
    Convert first page of PDF to high-resolution image for QR detection.
    Higher zoom = better QR code detection (default 3x for maximum quality).
    """
    try:
        print(f"[DEBUG pdf_to_image] Converting: {pdf_path}")
        
        # Open PDF
        doc = fitz.open(pdf_path)
        print(f"[DEBUG pdf_to_image] PDF opened, pages: {len(doc)}")
        
        page = doc[0]  # Get first page
        
        # Render page to image at very high resolution (3x zoom for QR codes)
        mat = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat)
        
        print(f"[DEBUG pdf_to_image] Image size: {pix.width}x{pix.height}")
        
        # Save as PNG
        if output_path is None:
            output_path = pdf_path.replace('.pdf', '_converted.png')
        
        pix.save(output_path)
        doc.close()
        
        print(f"[DEBUG pdf_to_image] Saved to: {output_path}")
        return output_path
    except Exception as e:
        print(f"[DEBUG pdf_to_image] Error: {str(e)}")
        import traceback
        traceback.print_exc()
        raise Exception(f"Error converting PDF to image: {str(e)}")


def is_pdf(file_path: str) -> bool:
    """Check if file is a PDF."""
    return file_path.lower().endswith('.pdf')


# -------------------- QR CODE FUNCTIONS --------------------

def extract_qr_codes(image_path: str) -> List[Dict]:
    """Extract all QR codes from an image or PDF with enhanced detection."""
    try:
        print(f"[DEBUG extract_qr_codes] Input path: {image_path}")
        # Convert PDF to image if needed
        if is_pdf(image_path):
            print(f"[DEBUG extract_qr_codes] Converting PDF to image...")
            image_path = pdf_to_image(image_path)
            print(f"[DEBUG extract_qr_codes] Converted to: {image_path}")
        
        img = cv2.imread(image_path)
        print(f"[DEBUG extract_qr_codes] Image loaded: {img is not None}")
        if img is None:
            return []
        
        results = []
        
        # Try 1: Original image
        qr_codes = pyzbar.decode(img)
        if qr_codes:
            print(f"[DEBUG] Found {len(qr_codes)} QR codes in original image")
            for qr in qr_codes:
                data = qr.data.decode('utf-8', errors='ignore')
                results.append({
                    'type': qr.type,
                    'data': data,
                    'rect': {'left': qr.rect.left, 'top': qr.rect.top, 'width': qr.rect.width, 'height': qr.rect.height},
                    'polygon': [[p.x, p.y] for p in qr.polygon]
                })
            return results
        
        print("[DEBUG] No QR in original, trying preprocessing...")
        
        # Try 2: Grayscale
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        qr_codes = pyzbar.decode(gray)
        if qr_codes:
            print(f"[DEBUG] Found {len(qr_codes)} QR codes in grayscale")
            for qr in qr_codes:
                data = qr.data.decode('utf-8', errors='ignore')
                results.append({
                    'type': qr.type,
                    'data': data,
                    'rect': {'left': qr.rect.left, 'top': qr.rect.top, 'width': qr.rect.width, 'height': qr.rect.height},
                    'polygon': [[p.x, p.y] for p in qr.polygon]
                })
            return results
        
        # Try 3: Adaptive threshold
        thresh = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
                                       cv2.THRESH_BINARY, 11, 2)
        qr_codes = pyzbar.decode(thresh)
        if qr_codes:
            print(f"[DEBUG] Found {len(qr_codes)} QR codes in threshold")
            for qr in qr_codes:
                data = qr.data.decode('utf-8', errors='ignore')
                results.append({
                    'type': qr.type,
                    'data': data,
                    'rect': {'left': qr.rect.left, 'top': qr.rect.top, 'width': qr.rect.width, 'height': qr.rect.height},
                    'polygon': [[p.x, p.y] for p in qr.polygon]
                })
            return results
        
        # Try 4: Bilateral filter (preserves edges)
        filtered = cv2.bilateralFilter(gray, 9, 75, 75)
        qr_codes = pyzbar.decode(filtered)
        if qr_codes:
            print(f"[DEBUG] Found {len(qr_codes)} QR codes after filtering")
            for qr in qr_codes:
                data = qr.data.decode('utf-8', errors='ignore')
                results.append({
                    'type': qr.type,
                    'data': data,
                    'rect': {'left': qr.rect.left, 'top': qr.rect.top, 'width': qr.rect.width, 'height': qr.rect.height},
                    'polygon': [[p.x, p.y] for p in qr.polygon]
                })
            return results
        
        # Try 5: Sharpen image
        kernel = np.array([[-1,-1,-1], [-1,9,-1], [-1,-1,-1]])
        sharpened = cv2.filter2D(gray, -1, kernel)
        qr_codes = pyzbar.decode(sharpened)
        if qr_codes:
            print(f"[DEBUG] Found {len(qr_codes)} QR codes after sharpening")
            for qr in qr_codes:
                data = qr.data.decode('utf-8', errors='ignore')
                results.append({
                    'type': qr.type,
                    'data': data,
                    'rect': {'left': qr.rect.left, 'top': qr.rect.top, 'width': qr.rect.width, 'height': qr.rect.height},
                    'polygon': [[p.x, p.y] for p in qr.polygon]
                })
            return results
        
        print("[DEBUG] No QR codes found after all preprocessing attempts")
        return []
        
    except Exception as e:
        print(f"[ERROR extract_qr_codes] {str(e)}")
        import traceback
        traceback.print_exc()
        return [{'error': str(e)}]


def parse_aadhaar_qr(qr_data: str) -> Dict:
    """Parse Aadhaar QR code data (XML format)."""
    try:
        # Aadhaar QR contains XML-like data
        # Format: <PrintLetterBarcodeData>...</PrintLetterBarcodeData>
        fields = {}
        
        # Common patterns in Aadhaar QR
        patterns = {
            'uid': r'uid="(\d+)"',
            'name': r'name="([^"]+)"',
            'gender': r'gender="([^"]+)"',
            'yob': r'yob="([^"]+)"',
            'dob': r'dob="([^"]+)"',
            'co': r'co="([^"]+)"',  # Care of
            'house': r'house="([^"]+)"',
            'street': r'street="([^"]+)"',
            'lm': r'lm="([^"]+)"',  # Landmark
            'loc': r'loc="([^"]+)"',  # Location
            'vtc': r'vtc="([^"]+)"',  # Village/Town/City
            'po': r'po="([^"]+)"',  # Post Office
            'dist': r'dist="([^"]+)"',  # District
            'state': r'state="([^"]+)"',
            'pc': r'pc="([^"]+)"',  # Pincode
        }
        
        for field, pattern in patterns.items():
            match = re.search(pattern, qr_data, re.IGNORECASE)
            if match:
                fields[field] = match.group(1)
        
        return fields
    except Exception as e:
        return {'error': str(e)}


def parse_pan_qr(qr_data: str) -> Dict:
    """Parse PAN card QR code data."""
    try:
        # PAN QR typically contains: PAN, Name, DOB, Father's Name
        fields = {}
        
        # Try to parse if it's in a structured format
        # PAN QR might be in various formats, common one is comma/pipe separated
        if '|' in qr_data:
            parts = qr_data.split('|')
        elif ',' in qr_data:
            parts = qr_data.split(',')
        else:
            parts = [qr_data]
        
        # Look for PAN number pattern (AAAAA1234A)
        pan_pattern = r'[A-Z]{5}\d{4}[A-Z]'
        for part in parts:
            if re.match(pan_pattern, part.strip()):
                fields['pan'] = part.strip()
                break
        
        # Store raw data for manual inspection
        fields['raw_data'] = qr_data
        
        return fields
    except Exception as e:
        return {'error': str(e)}


# -------------------- OCR FUNCTIONS --------------------

def extract_text_from_image(image_path: str) -> str:
    """Extract text from image or PDF using OCR."""
    try:
        # Convert PDF to image if needed
        if is_pdf(image_path):
            image_path = pdf_to_image(image_path)
        
        img = Image.open(image_path)
        text = pytesseract.image_to_string(img)
        return text
    except Exception as e:
        return f"[OCR Error: {e}]"


def extract_mrz_from_passport(image_path: str) -> Dict:
    """Extract MRZ (Machine Readable Zone) from passport image or PDF."""
    try:
        # Convert PDF to image if needed
        if is_pdf(image_path):
            image_path = pdf_to_image(image_path)
        
        img = cv2.imread(image_path)
        if img is None:
            return {'error': 'Could not load image'}
        
        # Convert to grayscale
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # Get bottom portion of image (MRZ is at bottom)
        h, w = gray.shape
        mrz_region = gray[int(h * 0.7):h, :]
        
        # OCR the MRZ region
        mrz_text = pytesseract.image_to_string(mrz_region, config='--psm 6')
        
        # Parse MRZ lines
        lines = [line.strip() for line in mrz_text.split('\n') if line.strip()]
        
        # Filter for MRZ-like lines (mostly uppercase and special chars)
        mrz_lines = [line for line in lines if len(line) > 30 and line.isupper()]
        
        if len(mrz_lines) >= 2:
            return parse_mrz_lines(mrz_lines)
        else:
            return {'error': 'MRZ not detected', 'raw_text': mrz_text}
            
    except Exception as e:
        return {'error': str(e)}


def parse_mrz_lines(mrz_lines: List[str]) -> Dict:
    """Parse MRZ lines into structured data."""
    try:
        fields = {}
        
        # MRZ format varies by document type
        # Standard passport MRZ has 2 lines of 44 characters each
        
        if len(mrz_lines) >= 2:
            line1 = mrz_lines[0]
            line2 = mrz_lines[1]
            
            # Line 1: Type, Country, Names
            fields['document_type'] = line1[0:2]
            fields['country_code'] = line1[2:5]
            fields['name_section'] = line1[5:44].replace('<', ' ').strip()
            
            # Line 2: Passport number, DOB, Sex, Expiry, etc.
            if len(line2) >= 44:
                fields['passport_number'] = line2[0:9].replace('<', '').strip()
                fields['nationality'] = line2[10:13]
                fields['dob'] = line2[13:19]  # YYMMDD format
                fields['sex'] = line2[20]
                fields['expiry_date'] = line2[21:27]  # YYMMDD format
                
        fields['raw_mrz'] = mrz_lines
        
        return fields
    except Exception as e:
        return {'error': str(e)}


# -------------------- DOCUMENT TYPE DETECTION --------------------

def detect_document_type(image_path: str) -> str:
    """Detect if document is Aadhaar, PAN, or Passport."""
    try:
        print(f"[DEBUG] Detecting document type for: {image_path}")
        print(f"[DEBUG] Is PDF: {is_pdf(image_path)}")
        
        # First, try QR code detection (more reliable)
        qr_codes = extract_qr_codes(image_path)
        print(f"[DEBUG] QR codes found: {len(qr_codes) if qr_codes else 0}")
        print(f"[DEBUG] QR codes data: {qr_codes}")
        
        if qr_codes and len(qr_codes) > 0:
            if 'error' not in qr_codes[0]:
                qr_data = qr_codes[0].get('data', '')
                print(f"[DEBUG] QR data length: {len(qr_data)}")
                print(f"[DEBUG] QR data preview: {qr_data[:100]}...")
                
                qr_data_lower = qr_data.lower()
                
                # Check QR data for Aadhaar signatures
                if 'uid=' in qr_data_lower or 'uidai' in qr_data_lower or 'printletterbarcodedata' in qr_data_lower or '<?xml' in qr_data_lower:
                    print("[DEBUG] Detected as AADHAAR from QR")
                    return 'AADHAAR'
                # Check for PAN patterns in QR
                elif re.search(r'[A-Z]{5}\d{4}[A-Z]', qr_data):
                    print("[DEBUG] Detected as PAN from QR")
                    return 'PAN'
            else:
                print(f"[DEBUG] QR extraction error: {qr_codes[0].get('error')}")
        
        # Fallback to OCR text detection
        print("[DEBUG] Trying OCR text detection...")
        text = extract_text_from_image(image_path)
        print(f"[DEBUG] OCR text length: {len(text)}")
        print(f"[DEBUG] OCR text preview: {text[:200]}...")
        
        text_lower = text.lower()
        
        # More flexible Aadhaar detection
        if any(keyword in text_lower for keyword in ['aadhaar', 'aadhar', 'आधार', 'uidai', 'unique identification', 'government of india']):
            print("[DEBUG] Detected as AADHAAR from OCR")
            return 'AADHAAR'
        elif any(keyword in text_lower for keyword in ['income tax', 'permanent account', 'pan']):
            print("[DEBUG] Detected as PAN from OCR")
            return 'PAN'
        elif any(keyword in text_lower for keyword in ['passport', 'republic of india']):
            print("[DEBUG] Detected as PASSPORT from OCR")
            return 'PASSPORT'
        else:
            print("[DEBUG] Could not detect document type")
            return 'UNKNOWN'
    except Exception as e:
        # If detection fails, return UNKNOWN
        print(f"[DEBUG] Exception in detect_document_type: {str(e)}")
        import traceback
        traceback.print_exc()
        return 'UNKNOWN'


# -------------------- FORGERY DETECTION --------------------

def compare_qr_data(original_qr: Dict, modified_qr: Dict) -> Dict:
    """Compare QR data between original and modified documents."""
    mismatches = []
    match_score = 0
    total_fields = 0
    
    # Get all unique keys
    all_keys = set(list(original_qr.keys()) + list(modified_qr.keys()))
    all_keys.discard('error')
    all_keys.discard('raw_data')
    
    for key in all_keys:
        total_fields += 1
        orig_val = original_qr.get(key, '')
        mod_val = modified_qr.get(key, '')
        
        if orig_val == mod_val:
            match_score += 1
        else:
            mismatches.append({
                'field': key,
                'original': orig_val,
                'modified': mod_val
            })
    
    match_percentage = (match_score / total_fields * 100) if total_fields > 0 else 0
    forgery_percentage = 100 - match_percentage
    
    return {
        'match_percentage': round(match_percentage, 2),
        'forgery_percentage': round(forgery_percentage, 2),
        'mismatches': mismatches,
        'total_fields': total_fields,
        'matched_fields': match_score
    }


def calculate_visual_tampering(orig_image_path: str, mod_image_path: str) -> float:
    """Calculate visual tampering score using image comparison."""
    try:
        from compare import compare_images_ssim
        
        # Use existing SSIM comparison
        result = compare_images_ssim(orig_image_path, mod_image_path, downscale=800, thresh=0.5)
        
        # Return percent changed
        return result.get('percent_changed', 0)
    except Exception as e:
        return 0.0


def generate_forgery_report(doc_type: str, qr_comparison: Dict, visual_tampering: float, 
                           orig_qr_data: Dict, mod_qr_data: Dict) -> Dict:
    """Generate comprehensive forgery detection report."""
    
    # Calculate overall forgery score (weighted)
    qr_weight = 0.7  # QR/MRZ data mismatch is more critical
    visual_weight = 0.3  # Visual tampering is secondary
    
    overall_forgery = (qr_comparison['forgery_percentage'] * qr_weight) + (visual_tampering * visual_weight)
    
    # Determine verdict
    if overall_forgery < 5:
        verdict = "AUTHENTIC ✅"
        risk_level = "LOW"
    elif overall_forgery < 20:
        verdict = "SUSPICIOUS ⚠️"
        risk_level = "MEDIUM"
    else:
        verdict = "FORGED ❌"
        risk_level = "HIGH"
    
    return {
        'document_type': doc_type,
        'overall_forgery_score': round(overall_forgery, 2),
        'verdict': verdict,
        'risk_level': risk_level,
        'qr_mrz_forgery': qr_comparison['forgery_percentage'],
        'visual_tampering': round(visual_tampering, 2),
        'field_mismatches': qr_comparison['mismatches'],
        'total_fields_checked': qr_comparison['total_fields'],
        'original_data': orig_qr_data,
        'modified_data': mod_qr_data
    }


# ==================== ENHANCED VERIFICATION SYSTEM ====================

def extract_file_metadata(file_path: str) -> Dict:
    """Extract file metadata for forensic analysis."""
    try:
        stats = os.stat(file_path)
        metadata = {
            'file_size': stats.st_size,
            'created': datetime.fromtimestamp(stats.st_ctime).isoformat(),
            'modified': datetime.fromtimestamp(stats.st_mtime).isoformat(),
            'accessed': datetime.fromtimestamp(stats.st_atime).isoformat(),
        }
        
        # Calculate file hash
        with open(file_path, 'rb') as f:
            file_hash = hashlib.sha256(f.read()).hexdigest()
        metadata['sha256_hash'] = file_hash
        
        # Extract PDF metadata if PDF
        if is_pdf(file_path):
            try:
                doc = fitz.open(file_path)
                pdf_meta = doc.metadata
                metadata['pdf_metadata'] = {
                    'title': pdf_meta.get('title', ''),
                    'author': pdf_meta.get('author', ''),
                    'subject': pdf_meta.get('subject', ''),
                    'creator': pdf_meta.get('creator', ''),
                    'producer': pdf_meta.get('producer', ''),
                    'creation_date': pdf_meta.get('creationDate', ''),
                    'mod_date': pdf_meta.get('modDate', ''),
                }
                doc.close()
            except:
                pass
        
        return metadata
    except Exception as e:
        return {'error': str(e)}


def perform_ela(image_path: str, quality: int = 90) -> np.ndarray:
    """
    Perform Error Level Analysis (ELA) to detect image tampering.
    Returns ELA difference map highlighting manipulated regions.
    """
    try:
        # Convert PDF to image if needed
        if is_pdf(image_path):
            image_path = pdf_to_image(image_path)
        
        # Load original image
        original = Image.open(image_path).convert('RGB')
        
        # Save as JPEG with specified quality
        import tempfile
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.jpg')
        temp_path = temp_file.name
        temp_file.close()
        
        original.save(temp_path, 'JPEG', quality=quality)
        
        # Load compressed version
        compressed = Image.open(temp_path)
        
        # Calculate pixel-wise difference
        ela_image = np.array(original, dtype=np.float32) - np.array(compressed, dtype=np.float32)
        ela_image = np.abs(ela_image)
        
        # Normalize to 0-255 range
        ela_max = np.max(ela_image)
        if ela_max > 0:
            ela_image = (ela_image / ela_max * 255).astype(np.uint8)
        
        # Cleanup
        os.unlink(temp_path)
        
        return ela_image
    except Exception as e:
        print(f"[ERROR] ELA failed: {e}")
        return None


def calculate_ela_score(ela_image: np.ndarray) -> float:
    """Calculate tampering score from ELA image (0-100, higher = more tampering)."""
    try:
        if ela_image is None:
            return 0.0
        
        # Calculate mean pixel intensity (higher = more tampering)
        mean_intensity = np.mean(ela_image)
        
        # Calculate standard deviation (high variance = inconsistent compression)
        std_intensity = np.std(ela_image)
        
        # Calculate percentage of high-intensity pixels (bright spots indicate edits)
        threshold = 50
        high_intensity_pixels = np.sum(ela_image > threshold)
        total_pixels = ela_image.shape[0] * ela_image.shape[1] * ela_image.shape[2]
        high_intensity_ratio = (high_intensity_pixels / total_pixels) * 100
        
        # Combined score (weighted)
        ela_score = (mean_intensity * 0.4) + (std_intensity * 0.3) + (high_intensity_ratio * 0.3)
        
        # Normalize to 0-100
        ela_score = min(ela_score, 100)
        
        return round(ela_score, 2)
    except Exception as e:
        print(f"[ERROR] ELA score calculation failed: {e}")
        return 0.0


def calculate_ssim_score(original_path: str, modified_path: str) -> Dict:
    """
    Calculate Structural Similarity Index (SSIM) between two images.
    Returns similarity score and difference map.
    """
    try:
        # Convert PDFs to images if needed
        if is_pdf(original_path):
            original_path = pdf_to_image(original_path)
        if is_pdf(modified_path):
            modified_path = pdf_to_image(modified_path)
        
        # Load images
        img1 = cv2.imread(original_path)
        img2 = cv2.imread(modified_path)
        
        if img1 is None or img2 is None:
            return {'error': 'Failed to load images'}
        
        # Resize to same dimensions
        h, w = min(img1.shape[0], img2.shape[0]), min(img1.shape[1], img2.shape[1])
        img1 = cv2.resize(img1, (w, h))
        img2 = cv2.resize(img2, (w, h))
        
        # Convert to grayscale
        gray1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY)
        gray2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY)
        
        # Calculate SSIM
        score, diff = ssim(gray1, gray2, full=True)
        
        # Convert diff to 0-255 range
        diff = (diff * 255).astype(np.uint8)
        
        # Calculate dissimilarity percentage
        dissimilarity = (1 - score) * 100
        
        # Don't include the difference map in JSON (too large and not serializable)
        # It can be visualized separately if needed
        return {
            'ssim_score': round(score, 4),
            'similarity_percentage': round(score * 100, 2),
            'dissimilarity_percentage': round(dissimilarity, 2),
            'difference_map_generated': True  # Flag instead of actual array
        }
    except Exception as e:
        print(f"[ERROR] SSIM calculation failed: {e}")
        return {'error': str(e)}


def verify_aadhaar_digital_signature(qr_data: str) -> Dict:
    """
    Verify Aadhaar QR code digital signature.
    Aadhaar QR contains digitally signed XML data.
    """
    try:
        # Check if QR contains XML (Aadhaar format)
        if '<?xml' not in qr_data.lower():
            return {'verified': False, 'reason': 'Not Aadhaar XML format'}
        
        # Parse XML
        try:
            root = ET.fromstring(qr_data)
        except:
            return {'verified': False, 'reason': 'Invalid XML structure'}
        
        # Check for required Aadhaar elements
        required_fields = ['uid', 'name', 'dob', 'gender']
        found_fields = []
        
        for field in required_fields:
            if root.get(field) or root.find(f'.//{field}') is not None:
                found_fields.append(field)
        
        # Verify structure integrity
        has_uid = root.get('uid') is not None
        has_name = root.get('name') is not None
        
        if not has_uid:
            return {'verified': False, 'reason': 'Missing UID field'}
        
        # Check UID format (12 digits)
        uid = root.get('uid', '')
        if not re.match(r'^\d{12}$', uid):
            return {'verified': False, 'reason': 'Invalid UID format'}
        
        # Aadhaar QR codes have digital signatures (we check structure, not cryptographic verification)
        # Real verification would require UIDAI public certificates
        signature_elements = ['Signature', 'ds:Signature', 'signature']
        has_signature = any(root.find(f'.//{sig}') is not None for sig in signature_elements)
        
        verification_result = {
            'verified': has_uid and has_name,
            'has_signature_element': has_signature,
            'required_fields_found': len(found_fields),
            'required_fields_total': len(required_fields),
            'uid_format_valid': bool(re.match(r'^\d{12}$', uid)),
            'xml_structure_valid': True,
            'note': 'Full cryptographic verification requires UIDAI public certificates'
        }
        
        return verification_result
    except Exception as e:
        return {'verified': False, 'reason': f'Verification error: {str(e)}'}


def compare_qr_with_ocr(qr_data: Dict, ocr_text: str) -> Dict:
    """
    Compare QR code data with OCR extracted text to detect inconsistencies.
    This is a critical forgery detection method.
    """
    try:
        inconsistencies = []
        matches = []
        
        ocr_text_lower = ocr_text.lower()
        
        # Check name
        if 'name' in qr_data:
            qr_name = qr_data['name'].lower()
            if qr_name in ocr_text_lower or any(part in ocr_text_lower for part in qr_name.split()):
                matches.append(f"Name match: {qr_data['name']}")
            else:
                inconsistencies.append(f"Name mismatch - QR: {qr_data['name']}, Not found in OCR")
        
        # Check Aadhaar number (UID)
        if 'uid' in qr_data:
            qr_uid = qr_data['uid']
            # Look for UID in OCR (may have spaces)
            uid_pattern = '\\s*'.join(qr_uid)
            if re.search(uid_pattern, ocr_text.replace(' ', '')):
                matches.append(f"UID match: {qr_uid}")
            else:
                inconsistencies.append(f"UID mismatch - QR: {qr_uid}, Not found in OCR")
        
        # Check DOB
        if 'dob' in qr_data:
            qr_dob = qr_data['dob']
            # Try different date formats
            dob_variants = [
                qr_dob,
                qr_dob.replace('-', '/'),
                qr_dob.replace('-', ' '),
            ]
            if any(variant in ocr_text for variant in dob_variants):
                matches.append(f"DOB match: {qr_dob}")
            else:
                inconsistencies.append(f"DOB mismatch - QR: {qr_dob}, Not found in OCR")
        
        # Check gender
        if 'gender' in qr_data:
            qr_gender = qr_data['gender'].lower()
            gender_keywords = ['male', 'female', 'transgender', 'm', 'f']
            if qr_gender in ocr_text_lower or any(kw in ocr_text_lower for kw in gender_keywords):
                matches.append(f"Gender match: {qr_data['gender']}")
        
        # Calculate consistency score
        total_checks = len(matches) + len(inconsistencies)
        consistency_score = (len(matches) / total_checks * 100) if total_checks > 0 else 0
        
        return {
            'matches': matches,
            'inconsistencies': inconsistencies,
            'consistency_score': round(consistency_score, 2),
            'total_checks': total_checks,
            'verdict': 'CONSISTENT' if consistency_score >= 70 else 'INCONSISTENT'
        }
    except Exception as e:
        return {'error': str(e)}


def comprehensive_document_verification(original_path: str, modified_path: str) -> Dict:
    """
    Comprehensive rule-based document verification system.
    Combines QR verification, OCR comparison, ELA, SSIM, and metadata analysis.
    Returns detailed verdict with confidence score and reasoning.
    """
    print("\n" + "="*60)
    print("COMPREHENSIVE DOCUMENT VERIFICATION SYSTEM")
    print("="*60 + "\n")
    
    verification_report = {
        'timestamp': datetime.now().isoformat(),
        'checks_performed': [],
        'forgery_indicators': [],
        'authenticity_indicators': [],
        'confidence_scores': {},
        'final_verdict': '',
        'confidence_score': 0,
        'reasoning': []
    }
    
    try:
        # ========== STEP 1: DOCUMENT TYPE DETECTION ==========
        print("[STEP 1] Detecting document type...")
        doc_type = detect_document_type(original_path)
        verification_report['document_type'] = doc_type
        verification_report['checks_performed'].append('Document Type Detection')
        print(f"✓ Document Type: {doc_type}\n")
        
        if doc_type == 'UNKNOWN':
            verification_report['final_verdict'] = 'INCONCLUSIVE'
            verification_report['confidence_score'] = 0
            verification_report['reasoning'].append('Could not detect document type')
            return verification_report
        
        # ========== STEP 2: QR CODE EXTRACTION & VERIFICATION ==========
        print("[STEP 2] Extracting and verifying QR codes...")
        orig_qr_codes = extract_qr_codes(original_path)
        mod_qr_codes = extract_qr_codes(modified_path)
        
        orig_qr_data = {}
        mod_qr_data = {}
        
        if orig_qr_codes and len(orig_qr_codes) > 0 and 'error' not in orig_qr_codes[0]:
            if doc_type == 'AADHAAR':
                orig_qr_data = parse_aadhaar_qr(orig_qr_codes[0]['data'])
                print(f"✓ Original Aadhaar QR decoded: {len(orig_qr_data)} fields")
            elif doc_type == 'PAN':
                orig_qr_data = parse_pan_qr(orig_qr_codes[0]['data'])
                print(f"✓ Original PAN QR decoded: {len(orig_qr_data)} fields")
        
        if mod_qr_codes and len(mod_qr_codes) > 0 and 'error' not in mod_qr_codes[0]:
            if doc_type == 'AADHAAR':
                mod_qr_data = parse_aadhaar_qr(mod_qr_codes[0]['data'])
                print(f"✓ Modified Aadhaar QR decoded: {len(mod_qr_data)} fields")
            elif doc_type == 'PAN':
                mod_qr_data = parse_pan_qr(mod_qr_codes[0]['data'])
                print(f"✓ Modified PAN QR decoded: {len(mod_qr_data)} fields")
        
        verification_report['original_qr_data'] = orig_qr_data
        verification_report['modified_qr_data'] = mod_qr_data
        verification_report['checks_performed'].append('QR Code Extraction')
        
        # ========== STEP 3: DIGITAL SIGNATURE VERIFICATION ==========
        if doc_type == 'AADHAAR' and orig_qr_codes:
            print("\n[STEP 3] Verifying digital signature...")
            sig_verification = verify_aadhaar_digital_signature(orig_qr_codes[0]['data'])
            verification_report['digital_signature'] = sig_verification
            verification_report['checks_performed'].append('Digital Signature Verification')
            
            if sig_verification.get('verified'):
                verification_report['authenticity_indicators'].append('Valid Aadhaar QR structure and UID format')
                print(f"✓ Digital signature structure valid")
            else:
                verification_report['forgery_indicators'].append(f"Invalid signature: {sig_verification.get('reason')}")
                print(f"✗ Digital signature issue: {sig_verification.get('reason')}")
        
        # ========== STEP 4: QR DATA COMPARISON ==========
        print("\n[STEP 4] Comparing QR data between documents...")
        if orig_qr_data and mod_qr_data:
            qr_comparison = compare_qr_data(orig_qr_data, mod_qr_data)
            verification_report['qr_comparison'] = qr_comparison
            verification_report['confidence_scores']['qr_match'] = 100 - qr_comparison['forgery_percentage']
            verification_report['checks_performed'].append('QR Data Comparison')
            
            if qr_comparison['forgery_percentage'] == 0:
                verification_report['authenticity_indicators'].append('QR codes match perfectly')
                print(f"✓ QR data matches: {qr_comparison['match_score']}/{qr_comparison['total_fields']} fields")
            else:
                verification_report['forgery_indicators'].append(f"QR data mismatch: {qr_comparison['forgery_percentage']}%")
                print(f"✗ QR data mismatches found: {len(qr_comparison['mismatches'])}")
                for mismatch in qr_comparison['mismatches'][:3]:  # Show first 3
                    print(f"  - {mismatch}")
        
        # ========== STEP 5: OCR EXTRACTION ==========
        print("\n[STEP 5] Extracting text via OCR...")
        orig_ocr_text = extract_text_from_image(original_path)
        mod_ocr_text = extract_text_from_image(modified_path)
        verification_report['original_ocr_length'] = len(orig_ocr_text)
        verification_report['modified_ocr_length'] = len(mod_ocr_text)
        verification_report['checks_performed'].append('OCR Text Extraction')
        print(f"✓ OCR extracted: {len(orig_ocr_text)} chars (original), {len(mod_ocr_text)} chars (modified)")
        
        # ========== STEP 6: QR vs OCR CONSISTENCY CHECK ==========
        print("\n[STEP 6] Comparing QR data with OCR text...")
        if orig_qr_data:
            qr_ocr_comparison = compare_qr_with_ocr(orig_qr_data, orig_ocr_text)
            verification_report['qr_ocr_comparison'] = qr_ocr_comparison
            verification_report['confidence_scores']['qr_ocr_consistency'] = qr_ocr_comparison.get('consistency_score', 0)
            verification_report['checks_performed'].append('QR-OCR Consistency Check')
            
            if qr_ocr_comparison.get('verdict') == 'CONSISTENT':
                verification_report['authenticity_indicators'].append(f"QR and OCR data consistent ({qr_ocr_comparison['consistency_score']}%)")
                print(f"✓ QR-OCR consistency: {qr_ocr_comparison['consistency_score']}%")
            else:
                verification_report['forgery_indicators'].append(f"QR and OCR data inconsistent ({qr_ocr_comparison['consistency_score']}%)")
                print(f"✗ QR-OCR inconsistencies: {len(qr_ocr_comparison.get('inconsistencies', []))}")
                for incon in qr_ocr_comparison.get('inconsistencies', [])[:3]:
                    print(f"  - {incon}")
        
        # ========== STEP 7: ERROR LEVEL ANALYSIS (ELA) ==========
        print("\n[STEP 7] Performing Error Level Analysis...")
        orig_ela = perform_ela(original_path)
        mod_ela = perform_ela(modified_path)
        
        orig_ela_score = calculate_ela_score(orig_ela) if orig_ela is not None else 0
        mod_ela_score = calculate_ela_score(mod_ela) if mod_ela is not None else 0
        
        verification_report['ela_scores'] = {
            'original': orig_ela_score,
            'modified': mod_ela_score,
            'difference': abs(orig_ela_score - mod_ela_score)
        }
        verification_report['checks_performed'].append('Error Level Analysis')
        print(f"✓ ELA scores: Original={orig_ela_score:.2f}, Modified={mod_ela_score:.2f}")
        
        # ===== IMPROVED: More sensitive ELA thresholds for photo detection =====
        ela_difference = abs(orig_ela_score - mod_ela_score)
        
        if ela_difference > 0.5:  # Even small ELA differences are significant
            verification_report['forgery_indicators'].append(f"ELA difference detected - possible image manipulation (Δ={ela_difference:.2f})")
            print(f"⚠ ELA difference: {ela_difference:.2f} - Image manipulation suspected")
        
        if mod_ela_score > 30:
            verification_report['forgery_indicators'].append(f"High ELA score indicates tampering ({mod_ela_score:.2f})")
            print(f"✗ High tampering detected in modified document")
        elif mod_ela_score > 5:  # Lower threshold for detection
            verification_report['forgery_indicators'].append(f"Moderate ELA score suggests possible editing ({mod_ela_score:.2f})")
            print(f"⚠ Moderate tampering indicators")
        else:
            verification_report['authenticity_indicators'].append(f"Low ELA score suggests minimal tampering ({mod_ela_score:.2f})")
            print(f"✓ Low tampering indicators")
        
        # ========== STEP 8: STRUCTURAL SIMILARITY (SSIM) ==========
        print("\n[STEP 8] Calculating Structural Similarity...")
        ssim_result = calculate_ssim_score(original_path, modified_path)
        verification_report['ssim'] = ssim_result
        verification_report['checks_performed'].append('Structural Similarity Analysis')
        
        # Initialize text_changes list early (will be populated in Step 9)
        text_changes = []
        
        if 'error' not in ssim_result:
            similarity = ssim_result['similarity_percentage']
            verification_report['confidence_scores']['visual_similarity'] = similarity
            print(f"✓ SSIM: {similarity}% similar")
            
            # ===== CRITICAL: Check if low similarity indicates photo/image change =====
            if similarity < 95:  # More sensitive threshold for image changes
                dissimilarity = 100 - similarity
                if dissimilarity > 5:  # Even 5% difference is significant
                    verification_report['forgery_indicators'].append(f"Visual differences detected - possible photo/image modification ({dissimilarity:.2f}% dissimilar)")
                    print(f"⚠ Visual differences: {dissimilarity:.2f}% - Photo/image may be modified")
                    
                    # Add to text changes for visibility
                    text_changes.append({
                        'original': 'Original Photo',
                        'modified': 'Modified Photo (detected)',
                        'type': 'image_change',
                        'critical': True
                    })
            
            if similarity < 80:
                verification_report['forgery_indicators'].append(f"Low visual similarity ({similarity}%)")
                print(f"✗ Significant visual differences detected")
            else:
                verification_report['authenticity_indicators'].append(f"High visual similarity ({similarity}%)")
                print(f"✓ Documents visually similar")
        
        # ========== STEP 9: TEXT CHANGES ANALYSIS ==========
        print("\n[STEP 9] Analyzing text changes between documents...")
        verification_report['checks_performed'].append('Text Changes Analysis')
        
        # Continue with text_changes list (already initialized in Step 8)
        # text_changes = []  # Already initialized above
        numerical_changes = []
        numerical_changes_tracker = set()  # Track unique numerical changes to avoid duplicates
        
        if orig_ocr_text and mod_ocr_text:
            import difflib
            import re
            
            # ===== IMPROVED: Use SequenceMatcher for better word-to-word tracking =====
            orig_words = orig_ocr_text.split()
            mod_words = mod_ocr_text.split()
            
            matcher = difflib.SequenceMatcher(None, orig_words, mod_words)
            
            for tag, i1, i2, j1, j2 in matcher.get_opcodes():
                if tag == 'replace':
                    # Words were replaced
                    orig_phrase = ' '.join(orig_words[i1:i2])
                    mod_phrase = ' '.join(mod_words[j1:j2])
                    
                    # Check if this is a pure number change
                    if re.match(r'^[\d\s/\-:]+$', orig_phrase) and re.match(r'^[\d\s/\-:]+$', mod_phrase):
                        # This is a numerical change (like DOB or Aadhaar number)
                        change_key = f"{orig_phrase.strip()}|{mod_phrase.strip()}"
                        if change_key not in numerical_changes_tracker:
                            numerical_changes_tracker.add(change_key)
                            numerical_changes.append({
                                'original': orig_phrase.strip(),
                                'modified': mod_phrase.strip(),
                                'type': 'number_change'
                            })
                    else:
                        # Text change
                        text_changes.append({
                            'original': orig_phrase.strip(),
                            'modified': mod_phrase.strip(),
                            'type': 'text_change'
                        })
                
                elif tag == 'delete':
                    # Words were deleted
                    deleted_phrase = ' '.join(orig_words[i1:i2])
                    if len(text_changes) < 20:  # Limit storage
                        text_changes.append({
                            'original': deleted_phrase.strip(),
                            'modified': '[DELETED]',
                            'type': 'deletion'
                        })
                
                elif tag == 'insert':
                    # Words were inserted
                    inserted_phrase = ' '.join(mod_words[j1:j2])
                    if len(text_changes) < 20:  # Limit storage
                        text_changes.append({
                            'original': '[NONE]',
                            'modified': inserted_phrase.strip(),
                            'type': 'insertion'
                        })
            
            # ===== CRITICAL: Detect 12-digit Aadhaar number changes =====
            orig_aadhaar = re.findall(r'\b\d{4}\s*\d{4}\s*\d{4}\b', orig_ocr_text)
            mod_aadhaar = re.findall(r'\b\d{4}\s*\d{4}\s*\d{4}\b', mod_ocr_text)
            
            # Compare only at matching positions (avoid duplicates)
            if orig_aadhaar and mod_aadhaar:
                for i, orig_num in enumerate(orig_aadhaar):
                    if i < len(mod_aadhaar):
                        mod_num = mod_aadhaar[i]
                        orig_normalized = orig_num.replace(' ', '')
                        mod_normalized = mod_num.replace(' ', '')
                        
                        if orig_normalized != mod_normalized:
                            change_key = f"{orig_num.strip()}|{mod_num.strip()}"
                            if change_key not in numerical_changes_tracker:
                                numerical_changes_tracker.add(change_key)
                                numerical_changes.insert(0, {  # Add at beginning (high priority)
                                    'original': orig_num,
                                    'modified': mod_num,
                                    'type': 'aadhaar_number_change',
                                    'critical': True
                                })
            
            # ===== CRITICAL: Detect DOB/Date changes (DD/MM/YYYY or DD-MM-YYYY) =====
            orig_dates = re.findall(r'\b\d{2}[/\-]\d{2}[/\-]\d{4}\b', orig_ocr_text)
            mod_dates = re.findall(r'\b\d{2}[/\-]\d{2}[/\-]\d{4}\b', mod_ocr_text)
            
            # Compare only at matching positions (avoid duplicates)
            if orig_dates and mod_dates:
                for i, orig_date in enumerate(orig_dates):
                    if i < len(mod_dates):
                        mod_date = mod_dates[i]
                        if orig_date != mod_date:
                            change_key = f"{orig_date}|{mod_date}"
                            if change_key not in numerical_changes_tracker:
                                numerical_changes_tracker.add(change_key)
                                numerical_changes.insert(0, {  # Add at beginning (high priority)
                                    'original': orig_date,
                                    'modified': mod_date,
                                    'type': 'date_change',
                                    'critical': True
                                })
            
            verification_report['text_changes'] = text_changes[:20]  # Limit to 20
            verification_report['numerical_changes'] = numerical_changes[:20]  # Limit to 20
            
            print(f"✓ Text changes detected: {len(text_changes)}")
            print(f"✓ Numerical changes detected: {len(numerical_changes)}")
            
            # Check for critical changes
            critical_changes = [c for c in numerical_changes if c.get('critical')]
            if critical_changes:
                verification_report['forgery_indicators'].append(f"CRITICAL: Aadhaar number/DOB modified ({len(critical_changes)} critical changes)")
                print(f"⚠ CRITICAL: {len(critical_changes)} critical field changes detected!")
            
            if len(text_changes) > 0 or len(numerical_changes) > 0:
                verification_report['forgery_indicators'].append(f"Text/numerical modifications detected ({len(text_changes)} text, {len(numerical_changes)} numbers)")
        
        # ========== STEP 10: METADATA ANALYSIS ==========
        print("\n[STEP 10] Analyzing file metadata...")
        orig_metadata = extract_file_metadata(original_path)
        mod_metadata = extract_file_metadata(modified_path)
        
        verification_report['metadata'] = {
            'original': orig_metadata,
            'modified': mod_metadata
        }
        verification_report['checks_performed'].append('File Metadata Analysis')
        print(f"✓ Metadata extracted: Hash, timestamps, PDF properties")
        
        # Check for suspicious metadata
        if orig_metadata.get('sha256_hash') == mod_metadata.get('sha256_hash'):
            verification_report['authenticity_indicators'].append('Identical file hashes (files are same)')
            print(f"✓ File hashes match - documents are identical")
        else:
            verification_report['forgery_indicators'].append('Different file hashes (files modified)')
            print(f"✗ File hashes differ - documents are not identical")
        
        # ========== STEP 11: FINAL VERDICT CALCULATION ==========
        print("\n" + "="*60)
        print("[FINAL VERDICT CALCULATION]")
        print("="*60 + "\n")
        
        forgery_score = 0
        total_weight = 0
        
        # Weight different checks
        if 'qr_match' in verification_report['confidence_scores']:
            qr_forgery = 100 - verification_report['confidence_scores']['qr_match']
            forgery_score += qr_forgery * 0.35  # 35% weight
            total_weight += 0.35
            print(f"QR Match Score: {100-qr_forgery:.2f}% (Weight: 35%)")
        
        if 'qr_ocr_consistency' in verification_report['confidence_scores']:
            ocr_forgery = 100 - verification_report['confidence_scores']['qr_ocr_consistency']
            forgery_score += ocr_forgery * 0.25  # 25% weight
            total_weight += 0.25
            print(f"QR-OCR Consistency: {100-ocr_forgery:.2f}% (Weight: 25%)")
        
        if 'visual_similarity' in verification_report['confidence_scores']:
            visual_forgery = 100 - verification_report['confidence_scores']['visual_similarity']
            forgery_score += visual_forgery * 0.20  # 20% weight
            total_weight += 0.20
            print(f"Visual Similarity: {100-visual_forgery:.2f}% (Weight: 20%)")
        
        if 'ela_scores' in verification_report:
            ela_forgery = verification_report['ela_scores']['modified']
            forgery_score += ela_forgery * 0.20  # 20% weight
            total_weight += 0.20
            print(f"ELA Tampering Score: {100-ela_forgery:.2f}% (Weight: 20%)")
        
        # ===== CRITICAL: Add heavy penalty for critical field changes =====
        critical_changes = [c for c in verification_report.get('numerical_changes', []) if c.get('critical')]
        if critical_changes:
            critical_penalty = min(len(critical_changes) * 30, 60)  # 30 points per critical change, max 60
            forgery_score += critical_penalty
            print(f"⚠ Critical Field Changes Penalty: +{critical_penalty} points ({len(critical_changes)} critical changes)")
        
        # ===== CRITICAL: Add penalty for image/photo changes =====
        image_changes = [c for c in verification_report.get('text_changes', []) if c.get('type') == 'image_change']
        if image_changes:
            image_penalty = 25  # Fixed 25 points for photo modification
            forgery_score += image_penalty
            print(f"⚠ Photo/Image Change Penalty: +{image_penalty} points")
        
        # Normalize
        if total_weight > 0:
            forgery_score = forgery_score / total_weight
        
        # Calculate confidence score (inverse of forgery)
        confidence = 100 - forgery_score
        
        verification_report['forgery_score'] = round(forgery_score, 2)
        verification_report['confidence_score'] = round(confidence, 2)
        
        print(f"\nForgery Score: {forgery_score:.2f}/100")
        print(f"Authenticity Confidence: {confidence:.2f}/100")
        
        # Determine verdict
        if forgery_score < 15:
            verdict = "ORIGINAL"
            reason = "All verification checks passed with high confidence"
        elif forgery_score < 35:
            verdict = "LIKELY ORIGINAL"
            reason = "Minor inconsistencies detected, likely due to scan quality or minor edits"
        elif forgery_score < 60:
            verdict = "SUSPICIOUS"
            reason = "Multiple inconsistencies detected, requires manual review"
        else:
            verdict = "FORGED"
            reason = "Significant tampering detected across multiple verification checks"
        
        verification_report['final_verdict'] = verdict
        verification_report['reasoning'].append(reason)
        
        # Add detailed reasoning
        if len(verification_report['forgery_indicators']) > 0:
            verification_report['reasoning'].append(f"Forgery indicators: {', '.join(verification_report['forgery_indicators'][:3])}")
        
        if len(verification_report['authenticity_indicators']) > 0:
            verification_report['reasoning'].append(f"Authenticity indicators: {', '.join(verification_report['authenticity_indicators'][:3])}")
        
        print(f"\n{'='*60}")
        print(f"VERDICT: {verdict}")
        print(f"CONFIDENCE: {confidence:.2f}%")
        print(f"REASON: {reason}")
        print(f"{'='*60}\n")
        
        return verification_report
        
    except Exception as e:
        print(f"\n[ERROR] Verification failed: {e}")
        import traceback
        traceback.print_exc()
        
        verification_report['final_verdict'] = 'ERROR'
        verification_report['confidence_score'] = 0
        verification_report['reasoning'].append(f'Verification error: {str(e)}')
        return verification_report


def generate_verification_pdf_report(report: Dict, output_path: str = None) -> str:
    """
    Generate a professional PDF report for document verification.
    Returns the path to the generated PDF file.
    """
    try:
        from reportlab.lib.pagesizes import letter, A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image
        from reportlab.lib.units import inch
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
        import tempfile
        
        if output_path is None:
            temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.pdf')
            output_path = temp_file.name
            temp_file.close()
        
        # Create PDF document
        doc = SimpleDocTemplate(output_path, pagesize=letter,
                                rightMargin=72, leftMargin=72,
                                topMargin=72, bottomMargin=18)
        
        # Container for the 'Flowable' objects
        elements = []
        
        # Define styles
        styles = getSampleStyleSheet()
        
        # Custom styles
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#1a1a1a'),
            spaceAfter=30,
            alignment=TA_CENTER,
            fontName='Helvetica-Bold'
        )
        
        heading_style = ParagraphStyle(
            'CustomHeading',
            parent=styles['Heading2'],
            fontSize=16,
            textColor=colors.HexColor('#2c3e50'),
            spaceAfter=12,
            spaceBefore=12,
            fontName='Helvetica-Bold'
        )
        
        subheading_style = ParagraphStyle(
            'CustomSubHeading',
            parent=styles['Heading3'],
            fontSize=12,
            textColor=colors.HexColor('#34495e'),
            spaceAfter=8,
            fontName='Helvetica-Bold'
        )
        
        normal_style = styles['Normal']
        
        # Title
        elements.append(Paragraph("🔐 DOCUMENT VERIFICATION REPORT", title_style))
        elements.append(Spacer(1, 20))
        
        # Document Names
        orig_doc_name = report.get('original_document_name', 'Unknown')
        mod_doc_name = report.get('modified_document_name', 'Unknown')
        
        doc_names_data = [
            ['Original Document:', orig_doc_name],
            ['Modified Document:', mod_doc_name]
        ]
        
        doc_names_table = Table(doc_names_data, colWidths=[2*inch, 4*inch])
        doc_names_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#e8f4f8')),
            ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor('#2c3e50')),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        elements.append(doc_names_table)
        elements.append(Spacer(1, 10))
        
        # Timestamp
        timestamp_text = f"<b>Report Generated:</b> {report.get('timestamp', 'N/A')}"
        elements.append(Paragraph(timestamp_text, normal_style))
        elements.append(Spacer(1, 20))
        
        # ===== VERDICT SECTION =====
        elements.append(Paragraph("VERIFICATION VERDICT", heading_style))
        
        verdict = report.get('final_verdict', 'UNKNOWN')
        confidence = report.get('confidence_score', 0)
        forgery_score = report.get('forgery_score', 0)
        
        # Verdict color coding
        if verdict == "ORIGINAL":
            verdict_color = colors.green
            verdict_symbol = "✓"
        elif verdict == "LIKELY ORIGINAL":
            verdict_color = colors.orange
            verdict_symbol = "⚠"
        elif verdict == "SUSPICIOUS":
            verdict_color = colors.orangered
            verdict_symbol = "⚠"
        elif verdict == "FORGED":
            verdict_color = colors.red
            verdict_symbol = "✗"
        else:
            verdict_color = colors.grey
            verdict_symbol = "?"
        
        verdict_data = [
            ['Verdict:', f"{verdict_symbol} {verdict}"],
            ['Confidence Score:', f"{confidence:.2f}%"],
            ['Forgery Score:', f"{forgery_score:.2f}/100"],
            ['Document Type:', report.get('document_type', 'UNKNOWN')]
        ]
        
        verdict_table = Table(verdict_data, colWidths=[2*inch, 4*inch])
        verdict_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8f9fa')),
            ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor('#2c3e50')),
            ('TEXTCOLOR', (1, 0), (1, 0), verdict_color),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 11),
            ('FONTSIZE', (1, 0), (1, 0), 14),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
            ('TOPPADDING', (0, 0), (-1, -1), 12),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        
        elements.append(verdict_table)
        elements.append(Spacer(1, 20))
        
        # ===== AI FORENSIC ANALYSIS =====
        if report.get('ai_summary'):
            elements.append(Paragraph("🤖 AI Forensic Analysis", heading_style))
            elements.append(Spacer(1, 10))
            
            # Add AI summary with proper formatting
            ai_text = report['ai_summary'].replace('**', '')  # Remove markdown
            ai_paragraphs = ai_text.split('\n\n')
            
            for para in ai_paragraphs:
                if para.strip():
                    if para.strip().startswith('#'):
                        clean_para = para.replace('#', '').strip()
                        elements.append(Paragraph(clean_para, subheading_style))
                    else:
                        elements.append(Paragraph(para.strip(), normal_style))
                    elements.append(Spacer(1, 8))
            
            elements.append(Spacer(1, 20))
        
        # ===== REASONING =====
        elements.append(Paragraph("Analysis Summary", heading_style))
        reasoning_list = report.get('reasoning', [])
        for reason in reasoning_list:
            elements.append(Paragraph(f"• {reason}", normal_style))
        elements.append(Spacer(1, 20))
        
        # ===== VERIFICATION SCORES =====
        elements.append(Paragraph("Detailed Confidence Scores", heading_style))
        
        scores = report.get('confidence_scores', {})
        if scores:
            score_data = [['Verification Method', 'Score']]
            for key, value in scores.items():
                method_name = key.replace('_', ' ').title()
                score_data.append([method_name, f"{value:.2f}%"])
            
            score_table = Table(score_data, colWidths=[3.5*inch, 2.5*inch])
            score_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#3498db')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('ALIGN', (1, 1), (1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 11),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#ecf0f1')),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ]))
            elements.append(score_table)
            elements.append(Spacer(1, 20))
        
        # ===== CHECKS PERFORMED =====
        elements.append(Paragraph("Verification Methods Used", heading_style))
        checks = report.get('checks_performed', [])
        checks_text = ", ".join(checks) if checks else "None"
        elements.append(Paragraph(checks_text, normal_style))
        elements.append(Spacer(1, 20))
        
        # ===== FORGERY INDICATORS =====
        forgery_indicators = report.get('forgery_indicators', [])
        if forgery_indicators:
            elements.append(Paragraph("🚨 Forgery Indicators", heading_style))
            for indicator in forgery_indicators:
                elements.append(Paragraph(f"<font color='red'>✗</font> {indicator}", normal_style))
            elements.append(Spacer(1, 15))
        
        # ===== AUTHENTICITY INDICATORS =====
        auth_indicators = report.get('authenticity_indicators', [])
        if auth_indicators:
            elements.append(Paragraph("✓ Authenticity Indicators", heading_style))
            for indicator in auth_indicators:
                elements.append(Paragraph(f"<font color='green'>✓</font> {indicator}", normal_style))
            elements.append(Spacer(1, 15))
        
        # ===== PAGE BREAK =====
        elements.append(PageBreak())
        
        # ===== DETAILED ANALYSIS =====
        elements.append(Paragraph("DETAILED TECHNICAL ANALYSIS", heading_style))
        elements.append(Spacer(1, 10))
        
        # QR Code Comparison
        if report.get('qr_comparison'):
            elements.append(Paragraph("QR Code Field Comparison", subheading_style))
            qr_comp = report['qr_comparison']
            
            qr_data = [
                ['Match Score:', f"{qr_comp.get('match_score', 0)}/{qr_comp.get('total_fields', 0)} fields"],
                ['Forgery Percentage:', f"{qr_comp.get('forgery_percentage', 0)}%"]
            ]
            
            if qr_comp.get('mismatches'):
                elements.append(Paragraph("<b>Field Mismatches:</b>", normal_style))
                mismatch_data = [['Field', 'Original', 'Modified']]
                for mm in qr_comp['mismatches'][:10]:  # Limit to 10
                    mismatch_data.append([
                        mm.get('field', 'N/A'),
                        str(mm.get('original', 'N/A'))[:30],
                        str(mm.get('modified', 'N/A'))[:30]
                    ])
                
                mismatch_table = Table(mismatch_data, colWidths=[1.5*inch, 2.25*inch, 2.25*inch])
                mismatch_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e74c3c')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, -1), 9),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
                    ('TOPPADDING', (0, 0), (-1, -1), 6),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#fadbd8')),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ]))
                elements.append(mismatch_table)
            else:
                elements.append(Paragraph("<font color='green'>✓ All QR fields match</font>", normal_style))
            
            elements.append(Spacer(1, 15))
        
        # Text Changes
        if report.get('text_changes') and len(report['text_changes']) > 0:
            elements.append(Paragraph("Text Changes Detected", subheading_style))
            
            text_change_data = [['Original Text', 'Modified Text']]
            for change in report['text_changes'][:15]:  # Limit to 15
                text_change_data.append([
                    str(change.get('original', 'N/A'))[:40],
                    str(change.get('modified', 'N/A'))[:40]
                ])
            
            text_change_table = Table(text_change_data, colWidths=[3*inch, 3*inch])
            text_change_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f39c12')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#fdebd0')),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ]))
            elements.append(text_change_table)
            elements.append(Spacer(1, 15))
        
        # Numerical Changes
        if report.get('numerical_changes') and len(report['numerical_changes']) > 0:
            elements.append(Paragraph("Numerical Changes Detected", subheading_style))
            
            num_change_data = [['Original Number', 'Modified Number']]
            for change in report['numerical_changes'][:15]:  # Limit to 15
                num_change_data.append([
                    str(change.get('original', 'N/A')),
                    str(change.get('modified', 'N/A'))
                ])
            
            num_change_table = Table(num_change_data, colWidths=[3*inch, 3*inch])
            num_change_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e67e22')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8e5d0')),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ]))
            elements.append(num_change_table)
            elements.append(Spacer(1, 15))
        
        # QR-OCR Consistency
        if report.get('qr_ocr_comparison'):
            elements.append(Paragraph("QR vs OCR Consistency Check", subheading_style))
            qr_ocr = report['qr_ocr_comparison']
            
            elements.append(Paragraph(f"<b>Verdict:</b> {qr_ocr.get('verdict', 'N/A')}", normal_style))
            elements.append(Paragraph(f"<b>Consistency Score:</b> {qr_ocr.get('consistency_score', 0):.1f}%", normal_style))
            
            if qr_ocr.get('inconsistencies'):
                elements.append(Paragraph("<b>Inconsistencies Found:</b>", normal_style))
                for incon in qr_ocr['inconsistencies'][:5]:
                    elements.append(Paragraph(f"<font color='red'>✗</font> {incon}", normal_style))
            
            elements.append(Spacer(1, 15))
        
        # ELA Results
        if report.get('ela_scores'):
            elements.append(Paragraph("Error Level Analysis (ELA)", subheading_style))
            ela = report['ela_scores']
            
            ela_data = [
                ['Original Document:', f"{ela.get('original', 0):.2f}"],
                ['Modified Document:', f"{ela.get('modified', 0):.2f}"],
                ['Difference:', f"{ela.get('difference', 0):.2f}"]
            ]
            
            ela_table = Table(ela_data, colWidths=[3*inch, 3*inch])
            ela_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f0f0f0')),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ]))
            elements.append(ela_table)
            elements.append(Spacer(1, 15))
        
        # SSIM Results
        if report.get('ssim') and 'error' not in report['ssim']:
            elements.append(Paragraph("Structural Similarity (SSIM)", subheading_style))
            ssim_data = report['ssim']
            
            elements.append(Paragraph(f"<b>Similarity Score:</b> {ssim_data.get('similarity_percentage', 0):.2f}%", normal_style))
            elements.append(Paragraph(f"<b>Dissimilarity:</b> {ssim_data.get('dissimilarity_percentage', 0):.2f}%", normal_style))
            elements.append(Spacer(1, 15))
        
        # Digital Signature
        if report.get('digital_signature'):
            elements.append(Paragraph("Digital Signature Verification", subheading_style))
            sig = report['digital_signature']
            
            if sig.get('verified'):
                elements.append(Paragraph("<font color='green'>✓ Signature structure verified</font>", normal_style))
            else:
                elements.append(Paragraph(f"<font color='red'>✗ {sig.get('reason', 'Verification failed')}</font>", normal_style))
            
            elements.append(Spacer(1, 15))
        
        # Metadata
        if report.get('metadata'):
            elements.append(Paragraph("File Metadata Comparison", subheading_style))
            
            orig_meta = report['metadata'].get('original', {})
            mod_meta = report['metadata'].get('modified', {})
            
            meta_data = [
                ['Property', 'Original', 'Modified'],
                ['File Size', f"{orig_meta.get('file_size', 0):,} bytes", f"{mod_meta.get('file_size', 0):,} bytes"],
                ['SHA256 Hash', orig_meta.get('sha256_hash', 'N/A')[:20] + '...', mod_meta.get('sha256_hash', 'N/A')[:20] + '...']
            ]
            
            meta_table = Table(meta_data, colWidths=[2*inch, 2*inch, 2*inch])
            meta_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#95a5a6')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#ecf0f1')),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ]))
            elements.append(meta_table)
        
        # Footer
        elements.append(Spacer(1, 30))
        elements.append(Paragraph("<i>This is an automated verification report generated by rule-based analysis. No machine learning models were used.</i>", 
                                 ParagraphStyle('Footer', parent=normal_style, fontSize=8, textColor=colors.grey, alignment=TA_CENTER)))
        
        # Build PDF
        doc.build(elements)
        
        print(f"[INFO] PDF report generated: {output_path}")
        return output_path
        
    except Exception as e:
        print(f"[ERROR] PDF generation failed: {e}")
        import traceback
        traceback.print_exc()
        return None
