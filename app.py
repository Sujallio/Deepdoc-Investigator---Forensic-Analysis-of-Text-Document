import streamlit as st
from extractor import extract_text_from_pdf, chunk_text
from vectorstore import build_vectorstore, load_vectorstore, VECTORSTORE_DIR
from compare import compare_pdfs
from compare import compare_images_ssim
import uuid
import os
import tempfile
import json
import re
import pandas as pd
from typing import List, Dict, Tuple
import google.generativeai as genai
import difflib
import numpy as np
import plotly.graph_objects as go
from datetime import datetime
import io
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage, PageBreak
from reportlab.lib.units import inch
from reportlab.lib import colors
import matplotlib.pyplot as plt
import matplotlib
matplotlib.use('Agg')  # Use non-GUI backend
from pyzbar.pyzbar import decode
from PIL import Image
import requests
import cv2

# -------------------- PAGE SETUP --------------------
st.set_page_config(page_title="Deepdoc Investigator", layout="wide")

# -------------------- GEMINI API SETUP --------------------
GEMINI_API_KEY = "AIzaSyClq-kWdGDvBp5rnefo2-5ZNAZ2sN13tb8"
genai.configure(api_key=GEMINI_API_KEY)

st.title("📄 Deepdoc Investigator - Forensic Analysis & Document Verification")

# -------------------- TABS --------------------
tab1, tab2, tab3 = st.tabs(
    [
        "📁 Batch Document Comparison",
        "🛂 Legal Document Verification",
        "🖼️ Image Forgery Detector",
    ]
)

# =====================================================================
# TAB 1: BATCH DOCUMENT COMPARISON
# =====================================================================


# -------------------- HELPER FUNCTIONS --------------------
def scan_qr_code(image_bytes):
    """Scan QR code from image and return decoded data"""
    try:
        # Convert bytes to PIL Image
        image = Image.open(io.BytesIO(image_bytes))
        
        # Try to decode QR code
        decoded_objects = decode(image)
        
        if decoded_objects:
            qr_data = []
            for obj in decoded_objects:
                qr_data.append({
                    'type': obj.type,
                    'data': obj.data.decode('utf-8'),
                    'rect': obj.rect
                })
            return qr_data
        return None
    except Exception as e:
        st.warning(f"QR code scan error: {str(e)}")
        return None


def fetch_original_from_qr(qr_url):
    """Fetch original certificate/document from QR code URL - handles both direct images and certificate pages"""
    try:
        # Check if it's a valid URL
        if not qr_url.startswith(('http://', 'https://')):
            return None, "QR code does not contain a valid URL", None
        
        # Fetch the content from URL
        response = requests.get(qr_url, timeout=15, headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }, allow_redirects=True)
        
        if response.status_code == 200:
            content_type = response.headers.get('content-type', '').lower()
            
            # Direct image URL
            if 'image' in content_type:
                return response.content, None, qr_url
            
            # HTML page (like Unstop certificate preview)
            elif 'html' in content_type:
                html_content = response.text
                
                # Try multiple extraction methods
                img_url = None
                
                # Method 1: OpenGraph image tag
                og_match = re.search(r'<meta\s+property=["\']og:image["\']\s+content=["\']([^"\']+)["\']', html_content, re.IGNORECASE)
                if og_match:
                    img_url = og_match.group(1)
                
                # Method 2: Twitter card image
                if not img_url:
                    twitter_match = re.search(r'<meta\s+name=["\']twitter:image["\']\s+content=["\']([^"\']+)["\']', html_content, re.IGNORECASE)
                    if twitter_match:
                        img_url = twitter_match.group(1)
                
                # Method 3: Look for certificate image tags
                if not img_url:
                    img_patterns = [
                        r'<img[^>]+id=["\'][^"\']*certificate[^"\']*["\'][^>]+src=["\']([^"\']+)["\']',
                        r'<img[^>]+class=["\'][^"\']*certificate[^"\']*["\'][^>]+src=["\']([^"\']+)["\']',
                        r'<img[^>]+src=["\']([^"\']*certificate[^"\']*\.(?:jpg|jpeg|png|webp))["\']',
                        r'background-image:\s*url\(["\']?([^"\')\s]+certificate[^"\')\s]*)["\']?\)',
                    ]
                    
                    for pattern in img_patterns:
                        match = re.search(pattern, html_content, re.IGNORECASE)
                        if match:
                            img_url = match.group(1)
                            break
                
                # Method 4: Look for any image in common certificate hosting patterns
                if not img_url:
                    cdn_patterns = [
                        r'src=["\']([^"\']*(?:cloudinary|imgix|amazonaws|cloudfront)[^"\']*\.(?:jpg|jpeg|png|webp))["\']',
                        r'<img[^>]+src=["\']([^"\']+\.(?:jpg|jpeg|png|webp))["\']',
                    ]
                    
                    for pattern in cdn_patterns:
                        matches = re.findall(pattern, html_content, re.IGNORECASE)
                        if matches:
                            # Take the first large image (likely the certificate)
                            img_url = matches[0] if isinstance(matches[0], str) else matches[0][0]
                            break
                
                # Try to fetch the extracted image URL
                if img_url:
                    # Make absolute URL if relative
                    if not img_url.startswith('http'):
                        from urllib.parse import urljoin
                        img_url = urljoin(qr_url, img_url)
                    
                    try:
                        img_response = requests.get(img_url, timeout=10, headers={
                            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                        })
                        if img_response.status_code == 200 and 'image' in img_response.headers.get('content-type', '').lower():
                            return img_response.content, None, img_url
                    except:
                        pass
                
                # If still no image found, provide detailed error
                return None, f"Could not extract certificate image from the preview page. The page URL is: {qr_url}\n\nPlease manually:\n1. Open the URL in a browser\n2. Download the certificate image\n3. Upload it below for comparison", qr_url
            else:
                return None, f"URL returned unexpected content type: {content_type}", qr_url
        else:
            return None, f"Failed to fetch from URL (HTTP {response.status_code})", qr_url
            
    except requests.exceptions.Timeout:
        return None, "Request timed out - the certificate server may be slow or unavailable", None
    except requests.exceptions.RequestException as e:
        return None, f"Network error: {str(e)}", None
    except Exception as e:
        return None, f"Unexpected error: {str(e)}", None


def extract_numbers_from_text(text: str) -> List[Dict[str, str]]:
    """Extract all numbers from text including currency, percentages, dates, decimals."""
    patterns = [
        # Currency with symbols
        (r"[\$€£¥₹]\s*[\d,]+\.?\d*", "currency"),
        # Percentages
        (r"\d+\.?\d*\s*%", "percentage"),
        # Dates (various formats)
        (r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}", "date"),
        (r"\d{4}[/-]\d{1,2}[/-]\d{1,2}", "date"),
        # Decimals and integers
        (r"\d+\.\d+", "decimal"),
        (r"\b\d+\b", "integer"),
    ]

    found_numbers = []
    for pattern, num_type in patterns:
        matches = re.finditer(pattern, text)
        for match in matches:
            found_numbers.append(
                {"value": match.group(), "type": num_type, "position": match.start()}
            )

    # Remove duplicates (keep more specific types)
    unique_numbers = []
    positions_seen = set()
    for num in sorted(found_numbers, key=lambda x: (x["position"], -len(x["value"]))):
        if num["position"] not in positions_seen:
            unique_numbers.append(num)
            positions_seen.add(num["position"])

    return unique_numbers


def compare_numerical_changes(orig_text: str, mod_text: str) -> List[Dict[str, str]]:
    """Compare numerical values between original and modified text."""
    orig_numbers = extract_numbers_from_text(orig_text)
    mod_numbers = extract_numbers_from_text(mod_text)

    changes = []

    # Simple approach: compare by position/context
    # For more sophisticated matching, we'd need context analysis
    orig_values = [n["value"] for n in orig_numbers]
    mod_values = [n["value"] for n in mod_numbers]

    # Find added and removed numbers
    orig_set = set(orig_values)
    mod_set = set(mod_values)

    removed = list(
        orig_set - mod_set
    )  # Convert to list to avoid set mutation during iteration
    added = list(
        mod_set - orig_set
    )  # Convert to list to avoid set mutation during iteration

    # Track which values have been paired
    used_removed = set()
    used_added = set()

    # Pair up removed and added numbers as changes
    for old_val in removed:
        if old_val in used_removed:
            continue

        for new_val in added:
            if new_val in used_added:
                continue

            # Check if they're the same type of number
            old_num = next((n for n in orig_numbers if n["value"] == old_val), None)
            new_num = next((n for n in mod_numbers if n["value"] == new_val), None)

            if old_num and new_num and old_num["type"] == new_num["type"]:
                changes.append(
                    {
                        "old_value": old_val,
                        "new_value": new_val,
                        "type": old_num["type"],
                    }
                )
                # Mark as used to avoid duplicate pairing
                used_removed.add(old_val)
                used_added.add(new_val)
                break

    return changes


def generate_llm_summary(
    orig_text: str, mod_text: str, doc_name: str, changes_count: int
) -> str:
    """Generate AI-powered summary of document changes using Gemini 2.0 Flash."""
    try:
        # Create Gemini model (using 2.0 Flash for better performance)
        model = genai.GenerativeModel('gemini-2.0-flash')
        
        # Create detailed prompt for analysis
        prompt = f"""You are a forensic document analyst. Analyze the differences between original and modified versions of this document.

**Document Name:** {doc_name}
**Total Changes Detected:** {changes_count}

**Original Text:**
{orig_text[:3000]}

**Modified Text:**
{mod_text[:3000]}

Generate a **professional forensic analysis report** following this EXACT structure:

**Document Forensics Analysis Report**

**1. Overview:**

Write a detailed paragraph summarizing:
- What document is being analyzed
- What pages contain changes
- Primary nature of modifications (additions, deletions, replacements)
- Overall context of changes (e.g., resume update, project portfolio changes)

**2. Page-by-Page Changes:**\

* **Page 0:**
    * **Deletions:**
        - List each deleted section/entry with dates and brief description
        - Include technologies or details mentioned
    * **Insertions:**
        - List each added section/entry with dates and brief description
        - Include technologies or details mentioned

**3. Analysis:**

* **Nature of Changes:** Describe what types of modifications were made (content shifts, skill updates, date changes, etc.)
* **Significance:**
    - Analyze what the deletions might indicate
    - Analyze what the insertions suggest
    - Note any patterns in dates or technologies
* **Potential Reasons for Modification:**
    - Job application tailoring
    - Portfolio update
    - Career focus shift
    - Skill emphasis changes

**4. Key Modifications:**

* Highlight the most significant changes and their implications
* Explain professional motivations for changes
* Note any recency patterns or skill diversification

Provide detailed, professional analysis with specific examples from the text. Format using markdown with proper hierarchy."""
        
        # Generate response
        response = model.generate_content(prompt)
        return response.text
        
    except Exception as e:
        # Fallback to template if API fails (quota exceeded or other errors)
        return f"""**Document Forensics Analysis Report**

**1. Overview:**
Analysis of modifications between original and modified versions of {doc_name}.
Total changes detected: {changes_count}

**2. Changes Summary:**
The document contains {changes_count} modification(s) across its pages.

**3. Analysis:**
- **Nature of Changes:** Content modifications detected
- **Detection Method:** Text comparison algorithms
- **Note:** AI summary temporarily unavailable (quota limit reached)

**4. Key Modifications:**
Refer to the "Text Differences" section below for detailed comparison."""


def extract_text_from_file(file_path: str) -> List[str]:
    """Extract text from PDF, DOCX or DOC files and return a list of page-like strings.

    For PDFs this will return a list of pages. For Word documents it returns a single-item
    list containing the full text (Word doesn't expose pages reliably).
    """
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return extract_text_from_pdf(file_path)

    if ext == ".docx":
        try:
            from docx import Document

            doc = Document(file_path)
            paragraphs = [p.text for p in doc.paragraphs]
            full_text = "\n".join(paragraphs)
            return [full_text] if full_text.strip() else ["[Empty document]"]
        except Exception as e:
            return [f"[Error extracting .docx: {e}]"]

    if ext == ".doc":
        # Try win32com on Windows (requires MS Word installed)
        try:
            import win32com.client

            word = win32com.client.Dispatch("Word.Application")
            word.Visible = False
            # Convert to absolute path for COM
            abs_path = os.path.abspath(file_path)
            doc = word.Documents.Open(abs_path)
            text = doc.Content.Text
            doc.Close(False)
            word.Quit()
            return [text] if text.strip() else ["[Empty document]"]
        except Exception as e:
            return [
                f"[Error extracting .doc: {e}. Note: .doc files require Microsoft Word installed on Windows.]"
            ]

    return [f"[Unsupported file type: {ext}]"]


def compare_texts(orig_pages: List[str], mod_pages: List[str]):
    """Compare two lists of page-like strings and return a report similar to compare_pdfs()."""
    page_similarities = []
    diffs = []
    max_pages = max(len(orig_pages), len(mod_pages))
    for i in range(max_pages):
        orig_text = orig_pages[i] if i < len(orig_pages) else ""
        mod_text = mod_pages[i] if i < len(mod_pages) else ""

        # similarity via SequenceMatcher on full text
        sim = difflib.SequenceMatcher(None, orig_text, mod_text).ratio()
        page_similarities.append({"page": i, "similarity": sim})

        orig_lines = orig_text.splitlines(keepends=True)
        mod_lines = mod_text.splitlines(keepends=True)
        seqm = difflib.SequenceMatcher(a=orig_lines, b=mod_lines)
        parts = []
        for tag, alo, ahi, blo, bhi in seqm.get_opcodes():
            if tag == "equal":
                continue
            elif tag == "replace":
                deleted = "".join(orig_lines[alo:ahi])
                inserted = "".join(mod_lines[blo:bhi])
                if deleted.strip():
                    parts.append(
                        f"<div style='margin:6px 0;padding:6px;border-radius:6px;background:#fff1f1;'>"
                        f"<strong style='color:#b30000'>Deleted:</strong> "
                        f"<del style='background:#ffd3d3;color:#6b0000;padding:2px 4px;border-radius:3px'>{deleted}</del></div>"
                    )
                if inserted.strip():
                    parts.append(
                        f"<div style='margin:6px 0;padding:6px;border-radius:6px;background:#f2fff6;'>"
                        f"<strong style='color:#006600'>Inserted:</strong> "
                        f"<ins style='background:#c8ffd1;color:#003d00;padding:2px 4px;border-radius:3px'>{inserted}</ins></div>"
                    )
            elif tag == "delete":
                deleted = "".join(orig_lines[alo:ahi])
                parts.append(
                    f"<div style='margin:6px 0;padding:6px;border-radius:6px;background:#fff1f1;'>"
                    f"<strong style='color:#b30000'>Deleted:</strong> "
                    f"<del style='background:#ffd3d3;color:#6b0000;padding:2px 4px;border-radius:3px'>{deleted}</del></div>"
                )
            elif tag == "insert":
                inserted = "".join(mod_lines[blo:bhi])
                parts.append(
                    f"<div style='margin:6px 0;padding:6px;border-radius:6px;background:#f2fff6;'>"
                    f"<strong style='color:#006600'>Inserted:</strong> "
                    f"<ins style='background:#c8ffd1;color:#003d00;padding:2px 4px;border-radius:3px'>{inserted}</ins></div>"
                )

        diff_html = (
            "".join(parts)
            if parts
            else "<div><em>No changes detected on this page.</em></div>"
        )
        diffs.append({"page": i, "similarity": sim, "diff_html": diff_html})

    avg_sim = (
        float(np.mean([p["similarity"] for p in page_similarities]))
        if page_similarities
        else 0.0
    )
    overall_percent_changed = 100.0 * (1.0 - avg_sim)
    return {
        "overall_percent_changed": overall_percent_changed,
        "page_similarities": page_similarities,
        "diffs": diffs,
    }


# -------------------- PDF REPORT GENERATION --------------------
def generate_pdf_report(results):
    """Generate a comprehensive PDF report with all analysis details"""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter,
                            rightMargin=72, leftMargin=72,
                            topMargin=72, bottomMargin=18)
    story = []
    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        textColor=colors.HexColor('#1a1a1a'),
        spaceAfter=30,
        alignment=1,  # Center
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
    
    # Title Page
    story.append(Paragraph("📄 DEEPDOC INVESTIGATOR", title_style))
    story.append(Paragraph("Batch Document Forensic Analysis Report", styles['Heading2']))
    story.append(Spacer(1, 0.5*inch))
    
    # Metadata
    valid_results = [r for r in results if "error" not in r]
    metadata = [
        ["Generated:", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ["Total Pairs Analyzed:", str(len(valid_results))],
        ["Total Errors:", str(len(results) - len(valid_results))],
    ]
    metadata_table = Table(metadata, colWidths=[2*inch, 3*inch])
    metadata_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#3498db')),
        ('TEXTCOLOR', (0, 0), (0, -1), colors.whitesmoke),
        ('BACKGROUND', (1, 0), (1, -1), colors.HexColor('#ecf0f1')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(metadata_table)
    story.append(Spacer(1, 0.3*inch))
    
    # Executive Summary
    if valid_results:
        avg_change = np.mean([r['report']['overall_percent_changed'] for r in valid_results])
        total_numerical = sum(len(r.get('numerical_changes', [])) for r in valid_results)
        
        story.append(Paragraph("Executive Summary", heading_style))
        summary_data = [
            ["Average Change Percentage:", f"{avg_change:.2f}%"],
            ["Total Numerical Changes:", str(total_numerical)],
            ["High-Risk Documents:", str(sum(1 for r in valid_results if r['report']['overall_percent_changed'] > 20))]
        ]
        summary_table = Table(summary_data, colWidths=[3*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f39c12')),
            ('TEXTCOLOR', (0, 0), (0, -1), colors.whitesmoke),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('BACKGROUND', (1, 0), (1, -1), colors.HexColor('#fef5e7')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(summary_table)
        story.append(PageBreak())
        
        # Add line graph as image
        try:
            fig, ax = plt.subplots(figsize=(10, 5))
            doc_nums = list(range(1, len(valid_results) + 1))
            changes = [r['report']['overall_percent_changed'] for r in valid_results]
            
            # Plot line with markers
            ax.plot(doc_nums, changes, marker='o', linewidth=2, markersize=8, color='#ff4b4b', linestyle='-')
            
            # Set x-axis labels to show "Pair 1", "Pair 2", etc.
            ax.set_xticks(doc_nums)
            ax.set_xticklabels([f'Pair {i}' for i in doc_nums], fontsize=9)
            
            ax.set_xlabel('Document Pairs', fontsize=11, fontweight='bold')
            ax.set_ylabel('Percent Changed (%)', fontsize=11, fontweight='bold')
            ax.set_title('Document Change Analysis', fontsize=14, fontweight='bold')
            ax.grid(True, alpha=0.3, linestyle='--')
            
            # Add value labels on points
            for i, (x, y) in enumerate(zip(doc_nums, changes)):
                ax.annotate(f'{y:.1f}%', (x, y), textcoords="offset points", 
                           xytext=(0,8), ha='center', fontsize=8, color='#333')
            
            # Save chart to bytes
            img_buffer = io.BytesIO()
            plt.savefig(img_buffer, format='png', bbox_inches='tight', dpi=150)
            img_buffer.seek(0)
            plt.close()
            
            # Add to PDF
            story.append(RLImage(img_buffer, width=6*inch, height=3*inch))
            story.append(Spacer(1, 0.3*inch))
        except Exception as e:
            story.append(Paragraph(f"Error generating chart: {str(e)}", styles['Normal']))
        
        story.append(PageBreak())
        
        # Detailed sections for each document pair
        for idx, result in enumerate(valid_results, 1):
            story.append(Paragraph(f"DOCUMENT PAIR {idx}", heading_style))
            story.append(Paragraph(
                f"{result['original_name']} ↔ {result['modified_name']}", 
                subheading_style
            ))
            story.append(Spacer(1, 0.2*inch))
            
            # Statistics table
            numerical_changes_count = len(result.get('numerical_changes', [])) if result.get('numerical_changes') else 0
            stats = [
                ["Metric", "Value"],
                ["Overall Change", f"{result['report']['overall_percent_changed']:.2f}%"],
                ["SSIM Similarity", f"{result.get('ssim_score', 0)*100:.2f}%"],
                ["Numerical Changes", str(numerical_changes_count)]
            ]
            stats_table = Table(stats, colWidths=[2.5*inch, 2*inch])
            stats_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#3498db')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('BACKGROUND', (0, 1), (0, -1), colors.HexColor('#ecf0f1')),
                ('FONTNAME', (0, 1), (0, -1), 'Helvetica-Bold'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
            ]))
            story.append(stats_table)
            story.append(Spacer(1, 0.3*inch))
            
            # AI Summary
            if result.get('llm_summary'):
                story.append(Paragraph("🤖 AI Analysis Summary", subheading_style))
                # Clean and format AI summary
                ai_text = result['llm_summary'].replace('**', '').strip()
                story.append(Paragraph(ai_text, styles['Normal']))
                story.append(Spacer(1, 0.2*inch))
            
            # Numerical changes
            if result.get('numerical_changes'):
                story.append(Paragraph("Numerical Changes Detected:", subheading_style))
                
                num_change_data = [['Original Value', 'New Value', 'Type']]
                for nc in result['numerical_changes'][:15]:  # Limit to 15
                    num_change_data.append([
                        str(nc.get('old_value', 'N/A')),
                        str(nc.get('new_value', 'N/A')),
                        str(nc.get('type', 'N/A'))
                    ])
                
                num_table = Table(num_change_data, colWidths=[2*inch, 2*inch, 1.5*inch])
                num_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e67e22')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('FONTSIZE', (0, 0), (-1, -1), 9),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
                    ('TOPPADDING', (0, 0), (-1, -1), 6),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8e5d0')),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ]))
                story.append(num_table)
                story.append(Spacer(1, 0.2*inch))
            
            # Page-by-page similarity
            if result.get('report', {}).get('page_similarities'):
                story.append(Paragraph("Page-by-Page Similarity Analysis:", subheading_style))
                
                page_data = [['Page', 'Similarity Score']]
                for ps in result['report']['page_similarities']:
                    page_data.append([
                        f"Page {ps['page']}",
                        f"{ps['similarity']*100:.2f}%"
                    ])
                
                page_table = Table(page_data, colWidths=[2*inch, 3.5*inch])
                page_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#27ae60')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('FONTSIZE', (0, 0), (-1, -1), 9),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
                    ('TOPPADDING', (0, 0), (-1, -1), 6),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#d5f4e6')),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ]))
                story.append(page_table)
                story.append(Spacer(1, 0.2*inch))
            
            # Text changes summary
            if result.get('report', {}).get('diffs'):
                story.append(Paragraph("Text Changes Summary:", subheading_style))
                changes_count = sum(1 for page in result['report']['diffs'] if 'No changes' not in page.get('diff_html', ''))
                story.append(Paragraph(f"Total pages with text changes: {changes_count}", styles['Normal']))
                story.append(Spacer(1, 0.2*inch))
            
            if idx < len(valid_results):
                story.append(PageBreak())
    
    # Build PDF
    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()


# -------------------- TAB1 MAIN UI --------------------
with tab1:
    st.markdown(
        """
    Upload multiple **original** and **modified** documents (PDF, DOCX, DOC) for batch comparison.  
    The system will analyze text changes, numerical alterations, and generate comprehensive reports.
    """
    )
    
    # -------------------- SESSION SETUP --------------------
    if "session_id" not in st.session_state:
        st.session_state["session_id"] = str(uuid.uuid4())
    if "batch_results" not in st.session_state:
        st.session_state["batch_results"] = []
    if "processing_history" not in st.session_state:
        st.session_state["processing_history"] = []

    session_dir = os.path.join(VECTORSTORE_DIR, st.session_state["session_id"])
    os.makedirs(session_dir, exist_ok=True)

    # -------------------- BATCH UPLOAD & PROCESSING --------------------
    st.markdown("---")
    st.subheader("📁 Batch Document Upload")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**Original Documents**")
        original_files = st.file_uploader(
            "Upload multiple original documents (PDF, DOCX, DOC)",
            type=["pdf", "docx", "doc"],
            accept_multiple_files=True,
            key="original_pdfs",
        )
        if original_files:
            st.success(f"✅ {len(original_files)} original file(s) uploaded")
            for i, f in enumerate(original_files, 1):
                st.text(f"{i}. {f.name}")

    with col2:
        st.markdown("**Modified Documents**")
        modified_files = st.file_uploader(
            "Upload multiple modified documents (PDF, DOCX, DOC)",
            type=["pdf", "docx", "doc"],
            accept_multiple_files=True,
            key="modified_pdfs",
        )
        if modified_files:
            st.success(f"✅ {len(modified_files)} modified file(s) uploaded")
            for i, f in enumerate(modified_files, 1):
                st.text(f"{i}. {f.name}")

    st.markdown("---")

    # -------------------- BATCH COMPARISON --------------------
    if st.button("🚀 Compare All Documents", type="primary", use_container_width=True):
        if not original_files or not modified_files:
            st.error("❌ Please upload both original and modified documents.")
        elif len(original_files) != len(modified_files):
            st.error(
                f"❌ Number of files must match! You uploaded {len(original_files)} original and {len(modified_files)} modified files."
            )
        else:
            st.markdown("---")
            st.subheader("🔄 Processing Documents...")

            # Clear previous results
            st.session_state["batch_results"] = []

        # Create pairs (sequential matching)
        pairs = list(zip(original_files, modified_files))
        total_pairs = len(pairs)

        # Progress tracking
        progress_bar = st.progress(0)
        status_text = st.empty()

        # Process each pair
        for idx, (orig_file, mod_file) in enumerate(pairs):
            status_text.markdown(
                f"**Processing pair {idx + 1}/{total_pairs}:** `{orig_file.name}` ↔ `{mod_file.name}`"
            )

            try:
                # Create unique directory for this pair
                pair_id = str(uuid.uuid4())
                pair_dir = os.path.join(session_dir, pair_id)
                os.makedirs(pair_dir, exist_ok=True)

                # Save original file (preserve extension)
                orig_ext = os.path.splitext(orig_file.name)[1].lower() if orig_file.name else ".pdf"
                if not orig_ext:
                    orig_ext = ".pdf"  # Default to PDF if no extension
                orig_path = os.path.join(pair_dir, "original" + orig_ext)
                with open(orig_path, "wb") as f:
                    f.write(orig_file.read())
                    orig_file.seek(0)  # Reset file pointer for potential reuse

                # Extract and build vector store for original
                orig_pages = extract_text_from_file(orig_path)
                if not orig_pages or len(orig_pages) == 0:
                    orig_pages = [""]  # Ensure at least one empty page
                orig_full_text = "\n\n".join(orig_pages)

                chunks = []
                for i, p in enumerate(orig_pages):
                    cs = chunk_text(p, page=i)
                    chunks.extend(cs)

                idx_path = os.path.join(pair_dir, "faiss_index")
                meta_path = os.path.join(pair_dir, "meta.pkl")
                build_vectorstore(chunks, index_path=idx_path, meta_path=meta_path)

                # Save modified file (preserve extension)
                mod_ext = os.path.splitext(mod_file.name)[1].lower() if mod_file.name else ".pdf"
                if not mod_ext:
                    mod_ext = ".pdf"  # Default to PDF if no extension
                mod_path = os.path.join(pair_dir, "modified" + mod_ext)
                with open(mod_path, "wb") as f:
                    f.write(mod_file.read())
                    mod_file.seek(0)  # Reset file pointer

                # Extract modified text
                mod_pages = extract_text_from_file(mod_path)
                if not mod_pages or len(mod_pages) == 0:
                    mod_pages = [""]  # Ensure at least one empty page
                mod_full_text = "\n\n".join(mod_pages)

                # Compare: if both are PDF use page-aware compare; otherwise use generic text compare
                if orig_ext == ".pdf" and mod_ext == ".pdf":
                    report = compare_pdfs(
                        original_meta_path=meta_path, modified_pdf_path=mod_path
                    )
                else:
                    report = compare_texts(orig_pages, mod_pages)

                # Ensure report has required keys
                if "diffs" not in report:
                    report["diffs"] = []
                if "page_similarities" not in report:
                    report["page_similarities"] = []
                if "overall_percent_changed" not in report:
                    report["overall_percent_changed"] = 0.0

                # Extract numerical changes
                numerical_changes = compare_numerical_changes(
                    orig_full_text, mod_full_text
                )

                # Count text changes
                text_changes_count = sum(
                    1
                    for page in report.get("diffs", [])
                    if "No changes" not in page.get("diff_html", "")
                )

                # Generate LLM summary
                llm_summary = generate_llm_summary(
                    orig_full_text, mod_full_text, orig_file.name, text_changes_count
                )

                # Store results
                result = {
                    "pair_index": idx + 1,
                    "original_name": orig_file.name,
                    "modified_name": mod_file.name,
                    "report": report,
                    "numerical_changes": numerical_changes,
                    "text_changes_count": text_changes_count,
                    "llm_summary": llm_summary,
                    "orig_full_text": orig_full_text,
                    "mod_full_text": mod_full_text,
                }

                st.session_state["batch_results"].append(result)

            except Exception as e:
                import traceback
                error_details = traceback.format_exc()
                st.error(f"❌ Error processing pair {idx + 1}: {str(e)}")
                st.code(error_details, language="python")
                st.session_state["batch_results"].append(
                    {
                        "pair_index": idx + 1,
                        "original_name": orig_file.name,
                        "modified_name": mod_file.name,
                        "error": str(e),
                        "error_details": error_details
                    }
                )

            # Update progress
            progress_bar.progress((idx + 1) / total_pairs)

        status_text.markdown("**✅ All documents processed successfully!**")
        st.success(f"🎉 Completed processing {total_pairs} document pair(s)!")
        
        # Add to processing history
        valid_count = len([r for r in st.session_state["batch_results"] if "error" not in r])
        if valid_count > 0:
            avg_change = np.mean([r['report']['overall_percent_changed'] 
                                  for r in st.session_state["batch_results"] 
                                  if "error" not in r])
            history_entry = {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "total_pairs": valid_count,
                "avg_change": avg_change,
                "session_id": st.session_state["session_id"][:8]
            }
            st.session_state["processing_history"].append(history_entry)

    # -------------------- RESULTS DISPLAY --------------------
    if st.session_state.get("batch_results"):
        st.markdown("---")
        st.markdown("## 📊 Analysis Results")

        results = st.session_state["batch_results"]

        # Filter out errors
        valid_results = [r for r in results if "error" not in r]
        error_results = [r for r in results if "error" in r]

        if error_results:
            with st.expander("⚠️ Processing Errors", expanded=False):
                for err in error_results:
                    st.error(
                        f"**Pair {err['pair_index']}:** {err['original_name']} ↔ {err['modified_name']}\n\nError: {err['error']}"
                    )

        if valid_results:
            # -------------------- TABLE 1: TEXT CHANGES SUMMARY --------------------
            st.markdown("### 📝 Text Changes Summary")

            text_summary_data = []
            for result in valid_results:
                report = result["report"]

                # Count actual changes (pages with modifications)
                changes_count = sum(
                    1
                    for page in report["diffs"]
                    if "No changes" not in page["diff_html"]
                )

                # Generate description
                if changes_count == 0:
                    description = "No text changes detected"
                else:
                    percent_changed = report["overall_percent_changed"]
                    description = f"{percent_changed:.1f}% of content changed across {changes_count} page(s)"

                text_summary_data.append(
                    {
                        "Document Pair": f"{result['original_name']} ↔ {result['modified_name']}",
                        "Changes Detected": changes_count,
                        "Description": description,
                    }
                )

            text_summary_df = pd.DataFrame(text_summary_data)
            st.dataframe(text_summary_df, use_container_width=True, hide_index=True)

            st.markdown("---")

        # -------------------- TABLE 2: NUMERICAL CHANGES SUMMARY --------------------
        st.markdown("### 🔢 Numerical Changes Summary")

        numerical_summary_data = []
        for result in valid_results:
            num_changes = result["numerical_changes"]

            if not num_changes:
                numerical_summary_data.append(
                    {
                        "Document Pair": f"{result['original_name']} ↔ {result['modified_name']}",
                        "Changes Detected": 0,
                        "Changes": "No numerical changes detected",
                    }
                )
            else:
                changes_str = "\n".join(
                    [
                        f"• {change['old_value']} → {change['new_value']}"
                        for change in num_changes[:5]  # Show first 5
                    ]
                )
                if len(num_changes) > 5:
                    changes_str += f"\n... and {len(num_changes) - 5} more"

                numerical_summary_data.append(
                    {
                        "Document Pair": f"{result['original_name']} ↔ {result['modified_name']}",
                        "Changes Detected": len(num_changes),
                        "Changes": changes_str,
                    }
                )

        numerical_summary_df = pd.DataFrame(numerical_summary_data)
        st.dataframe(numerical_summary_df, use_container_width=True, hide_index=True)

        st.markdown("---")

        # -------------------- DETAILED RESULTS (EXPANDABLE) --------------------
        st.markdown("### 📋 Detailed Results")
        st.markdown("Click on any document pair below to view detailed comparison:")

        for result in valid_results:
            pair_label = f"Pair {result['pair_index']}: {result['original_name']} ↔ {result['modified_name']}"

            with st.expander(pair_label, expanded=False):
                report = result["report"]

                # Metrics row
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric(
                        "Overall Change", f"{report['overall_percent_changed']:.2f}%"
                    )
                with col2:
                    st.metric("Text Changes", result["text_changes_count"])
                with col3:
                    st.metric("Numerical Changes", len(result["numerical_changes"]))

                st.markdown("---")

                # Short Summary for this pair
                st.markdown("**📝 Short Summary**")
                if result["llm_summary"]:
                    st.info(result["llm_summary"])
                else:
                    st.info("No summary available. Generate using the AI Summary button above.")

                st.markdown("---")

                # Per-page similarity
                st.markdown("**📊 Per-Page Similarity**")
                st.dataframe(report["page_similarities"], use_container_width=True)

                st.markdown("---")

                # Detailed text diffs
                st.markdown("**📝 Text Differences**")
                for page_info in report["diffs"]:
                    page_no = page_info["page"]
                    sim = page_info["similarity"]
                    with st.expander(f"Page {page_no} — Similarity: {sim:.3f}"):
                        st.markdown(page_info["diff_html"], unsafe_allow_html=True)

                st.markdown("---")

                # Numerical changes detail
                if result["numerical_changes"]:
                    st.markdown("**🔢 Numerical Changes Detail**")
                    num_changes_df = pd.DataFrame(result["numerical_changes"])
                    st.dataframe(
                        num_changes_df, use_container_width=True, hide_index=True
                    )

                # Download button for this pair
                st.download_button(
                    f"📥 Download Report for Pair {result['pair_index']}",
                    data=json.dumps(
                        {
                            "original": result["original_name"],
                            "modified": result["modified_name"],
                            "report": report,
                            "numerical_changes": result["numerical_changes"],
                            "llm_summary": result["llm_summary"],
                        },
                        indent=2,
                    ),
                    file_name=f"comparison_report_pair_{result['pair_index']}.json",
                    mime="application/json",
                )

        # ==================== NEW FEATURES ====================
        st.markdown("---")
        st.markdown("---")
        
        # 1. LINE GRAPH - Change Analysis Visualization
        st.markdown("### 📈 Change Analysis Visualization")
        st.markdown("Visual representation of document modifications across all pairs")
        
        # Create two columns for graphs
        graph_col1, graph_col2 = st.columns(2)
        
        with graph_col1:
            st.markdown("#### Text Changes")
            try:
                doc_names = []
                percent_changes = []
                
                for idx, result in enumerate(valid_results, 1):
                    pair_idx = result.get('pair_index', idx)
                    orig_name = result.get('original_name', f'Doc{idx}A')
                    mod_name = result.get('modified_name', f'Doc{idx}B')
                    
                    doc_names.append(f"{orig_name} → {mod_name}")
                    percent_changes.append(result['report']['overall_percent_changed'])
                
                if len(doc_names) > 0 and len(percent_changes) > 0:
                    # Create interactive line chart with Plotly
                    fig = go.Figure()
                    
                    # Add line trace
                    fig.add_trace(go.Scatter(
                        x=list(range(1, len(doc_names) + 1)),
                        y=percent_changes,
                        mode='lines+markers+text',
                        name='Change Percentage',
                        line=dict(color='#ff4b4b', width=3),
                        marker=dict(size=12, symbol='circle', color='#ff4b4b',
                                   line=dict(color='white', width=2)),
                        text=[f"{pc:.1f}%" for pc in percent_changes],
                        textposition="top center",
                        textfont=dict(size=10, color='#ff4b4b', family='Arial Black'),
                        hovertemplate='<b>%{customdata}</b><br>Change: %{y:.2f}%<extra></extra>',
                        customdata=doc_names
                    ))
                    
                    fig.update_layout(
                        title={
                            'text': "Text Change Analysis",
                            'x': 0.5,
                            'xanchor': 'center',
                            'font': {'size': 16, 'color': '#1f77b4'}
                        },
                        xaxis_title="Document Pair",
                        yaxis_title="% Changed",
                        xaxis=dict(
                            tickmode='array',
                            tickvals=list(range(1, len(doc_names) + 1)),
                            ticktext=[f"Pair {i}" for i in range(1, len(doc_names) + 1)],
                            showgrid=True,
                            gridcolor='lightgray',
                            tickfont=dict(size=11)
                        ),
                        yaxis=dict(
                            showgrid=True,
                            gridcolor='lightgray',
                            range=[0, max(percent_changes) * 1.2] if percent_changes else [0, 100],
                            ticksuffix='%',
                            tickfont=dict(size=11)
                        ),
                        hovermode='x unified',
                        height=400,
                        showlegend=False,
                        plot_bgcolor='white',
                        paper_bgcolor='white',
                        margin=dict(t=60, b=60, l=60, r=40)
                    )
                    
                    st.plotly_chart(fig, use_container_width=True, key=f"text_change_graph_{st.session_state['session_id']}")
                else:
                    st.warning("No text change data available")
            
            except Exception as e:
                st.error(f"Error generating text visualization: {str(e)}")
        
        with graph_col2:
            st.markdown("#### Numerical Changes")
            try:
                doc_names_num = []
                num_change_counts = []
                
                for idx, result in enumerate(valid_results, 1):
                    pair_idx = result.get('pair_index', idx)
                    orig_name = result.get('original_name', f'Doc{idx}A')
                    mod_name = result.get('modified_name', f'Doc{idx}B')
                    
                    doc_names_num.append(f"{orig_name} → {mod_name}")
                    # Count numerical changes for this pair
                    num_changes = len(result.get('numerical_changes', []))
                    num_change_counts.append(num_changes)
                
                if len(doc_names_num) > 0 and any(num_change_counts):
                    # Create interactive line chart with Plotly
                    fig_num = go.Figure()
                    
                    # Add line trace
                    fig_num.add_trace(go.Scatter(
                        x=list(range(1, len(doc_names_num) + 1)),
                        y=num_change_counts,
                        mode='lines+markers+text',
                        name='Numerical Changes',
                        line=dict(color='#00cc96', width=3),
                        marker=dict(size=12, symbol='diamond', color='#00cc96',
                                   line=dict(color='white', width=2)),
                        text=[f"{nc}" for nc in num_change_counts],
                        textposition="top center",
                        textfont=dict(size=10, color='#00cc96', family='Arial Black'),
                        hovertemplate='<b>%{customdata}</b><br>Changes: %{y}<extra></extra>',
                        customdata=doc_names_num
                    ))
                    
                    fig_num.update_layout(
                        title={
                            'text': "Numerical Change Analysis",
                            'x': 0.5,
                            'xanchor': 'center',
                            'font': {'size': 16, 'color': '#1f77b4'}
                        },
                        xaxis_title="Document Pair",
                        yaxis_title="Number of Changes",
                        xaxis=dict(
                            tickmode='array',
                            tickvals=list(range(1, len(doc_names_num) + 1)),
                            ticktext=[f"Pair {i}" for i in range(1, len(doc_names_num) + 1)],
                            showgrid=True,
                            gridcolor='lightgray',
                            tickfont=dict(size=11)
                        ),
                        yaxis=dict(
                            showgrid=True,
                            gridcolor='lightgray',
                            range=[0, max(num_change_counts) * 1.2 + 1] if num_change_counts and max(num_change_counts) > 0 else [0, 10],
                            tickfont=dict(size=11),
                            dtick=1
                        ),
                        hovermode='x unified',
                        height=400,
                        showlegend=False,
                        plot_bgcolor='white',
                        paper_bgcolor='white',
                        margin=dict(t=60, b=60, l=60, r=40)
                    )
                    
                    st.plotly_chart(fig_num, use_container_width=True, key=f"numerical_change_graph_{st.session_state['session_id']}")
                else:
                    st.info("No numerical changes detected")
            
            except Exception as e:
                st.error(f"Error generating numerical visualization: {str(e)}")
        
        st.markdown("---")
        
        # 2. COMPREHENSIVE SUMMARY SECTION
        st.markdown("### 📋 Comprehensive Forensic Summary")
        st.markdown("AI-generated detailed analysis of all document modifications combined")
        
        if st.button("🤖 Generate Complete Summary", type="primary", use_container_width=True, key=f"generate_summary_{st.session_state['session_id']}"):
            with st.spinner("Analyzing all document pairs and generating comprehensive forensic report..."):
                try:
                    # Build comprehensive prompt for ALL pairs
                    pairs_info = []
                    
                    for idx, result in enumerate(valid_results, 1):
                        pair_idx = result.get('pair_index', idx)
                        orig_name = result.get('original_name', f'Doc{idx}A')
                        mod_name = result.get('modified_name', f'Doc{idx}B')
                        
                        text_changes = result.get('text_changes', [])
                        numerical_changes = result.get('numerical_changes', [])
                        report = result.get('report', {})
                        
                        pair_data = f"""**Document Pair {pair_idx}:** {orig_name} → {mod_name}
- Pages Analyzed: {len(report.get('page_results', []))}
- Pages Changed: {report.get('changed_pages', 'N/A')}
- Overall Percentage Changed: {report.get('overall_percent_changed', 0):.2f}%
- Total Changes: {report.get('total_changes', 0)}
- Text Changes: {len(text_changes)}
- Numerical Changes: {len(numerical_changes)}"""
                        pairs_info.append(pair_data)
                    
                    # Create ONE comprehensive prompt for ALL pairs
                    combined_prompt = f"""You are a professional document forensics expert. Analyze ALL the following document pairs and provide ONE comprehensive, professional forensic analysis report that covers all pairs together.

**DOCUMENT PAIRS ANALYZED:**

{chr(10).join(pairs_info)}

**Instructions:**
Generate ONE detailed forensic analysis report that analyzes ALL pairs together following this structure:

**Document Forensics Analysis Report - Multiple Document Pairs**

**1. Document Pairs Overview:**
List all document pairs being analyzed with their names:
- Pair 1: [Original Name] → [Modified Name]
- Pair 2: [Original Name] → [Modified Name]
(etc.)

**2. Overall Summary:**
Provide a comprehensive overview of the modifications across ALL document pairs, noting patterns, trends, and common themes.

**3. Pair-by-Pair Analysis:**

For each pair, provide:

**Pair [X]: [Original] → [Modified]**
- **Page-by-Page Changes:**
  * Deletions: List what was removed
  * Insertions: List what was added
- **Key Modifications:** Highlight significant changes
- **Analysis:** Nature and significance of changes

**4. Cross-Document Analysis:**
- Common patterns across all pairs
- Potential reasons for modifications
- Professional insights and conclusions

**5. Key Findings:**
Summarize the most significant modifications across all documents and their implications.

Use professional forensic language, be detailed and specific. Format with proper markdown."""
                    
                    # Call Gemini API once for all pairs
                    model = genai.GenerativeModel('gemini-2.0-flash')
                    response = model.generate_content(combined_prompt)
                    
                    # Store single comprehensive summary
                    st.session_state['comprehensive_summary'] = response.text
                    st.success(f"✅ Successfully generated comprehensive summary for {len(valid_results)} document pair(s)!")
                    
                except Exception as e:
                    st.error(f"❌ Error generating summary: {str(e)}")
                    st.info("Please check your API key and try again.")
        
        # Display comprehensive summary if available
        if 'comprehensive_summary' in st.session_state and st.session_state['comprehensive_summary']:
            st.markdown("---")
            st.markdown("#### 📄 Comprehensive Forensic Analysis")
            
            # Display the single comprehensive summary
            with st.expander("📑 View Complete Analysis", expanded=True):
                st.markdown(st.session_state['comprehensive_summary'])
            
            # Download comprehensive summary
            st.download_button(
                label="💾 Download Comprehensive Summary",
                data=st.session_state['comprehensive_summary'],
                file_name=f"comprehensive_forensic_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt",
                mime="text/plain",
                use_container_width=True,
                key=f"download_comprehensive_summary_{st.session_state['session_id']}"
            )
        
        st.markdown("---")
        
        # 3. PDF REPORT DOWNLOAD
        st.markdown("### 📥 Download Complete Forensic Report")
        st.markdown("Export comprehensive analysis with graphs, summaries, and detailed findings")
        
        col_pdf1, col_pdf2 = st.columns(2)
        
        with col_pdf1:
            try:
                pdf_data = generate_pdf_report(st.session_state["batch_results"])
                st.download_button(
                    label="📑 Download PDF Report",
                    data=pdf_data,
                    file_name=f"forensic_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                    type="primary",
                    key=f"batch_pdf_download_{st.session_state['session_id']}"
                )
                st.caption("✅ Professional PDF with graphs, summaries & detailed analysis")
            except Exception as e:
                st.error(f"❌ Error generating PDF: {str(e)}")
                st.caption("Try using JSON export as backup")
            
            with col_pdf2:
                # JSON export as backup
                st.download_button(
                    label="📄 Download JSON Data",
                    data=json.dumps(st.session_state["batch_results"], indent=2, default=str),
                    file_name=f"analysis_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                    mime="application/json",
                    use_container_width=True,
                    key=f"batch_json_download_{st.session_state['session_id']}"
                )
                st.caption("💾 Raw analysis data in JSON format")

    st.markdown("---")

    # -------------------- SESSION INFO --------------------
    with st.expander("⚙️ Session Info & Settings", expanded=False):
        st.write("**Session ID:**", st.session_state["session_id"])
        st.write("**Session Folder:**", session_dir)
        st.write("**Processed Pairs:**", len(st.session_state.get("batch_results", [])))

        if st.button("🔄 Reset Session"):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()
    
    # -------------------- PROCESSING HISTORY --------------------
    st.markdown("---")
    st.markdown("### 📜 Processing History")
    
    if st.session_state.get("processing_history"):
        total_sessions = len(st.session_state["processing_history"])
        total_docs = sum(h["total_pairs"] for h in st.session_state["processing_history"])
        
        col_h1, col_h2 = st.columns(2)
        with col_h1:
            st.metric("📊 Total Sessions", total_sessions)
        with col_h2:
            st.metric("📁 Total Documents Analyzed", total_docs)
        
        with st.expander("📋 View Detailed History", expanded=False):
            for i, entry in enumerate(reversed(st.session_state["processing_history"]), 1):
                st.markdown(f"""
**Session {i}** - {entry['timestamp']}
- Documents Processed: **{entry['total_pairs']}** pairs
- Average Change: **{entry['avg_change']:.2f}%**
- Session ID: `{entry['session_id']}`
                """)
                if i < len(st.session_state["processing_history"]):
                    st.markdown("---")
    else:
        st.info("ℹ️ No processing history yet. Complete a batch comparison to see history.")

    # =====================================================================
    # TAB 2: LEGAL DOCUMENT VERIFICATION
    # =====================================================================


with tab2:
    st.markdown(
        """
    ### 🛂 Legal Document Verification System
    
    Upload original and potentially modified **Aadhaar Card**, **PAN Card**, or **Passport** documents.  
    The system will:
    - Extract and decode QR codes (Aadhaar/PAN)
    - Extract MRZ data (Passport)
    - Compare field-by-field for discrepancies
    - Calculate forgery percentage
    - Generate detailed forensic report
    """
    )

    from legal_doc_verifier import (
        extract_qr_codes,
        parse_aadhaar_qr,
        parse_pan_qr,
        extract_mrz_from_passport,
        detect_document_type,
        compare_qr_data,
        calculate_visual_tampering,
        generate_forgery_report,
    )

    st.markdown("---")
    st.subheader("📤 Upload Documents")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**Original Document**")
        orig_legal_doc = st.file_uploader(
            "Upload original Aadhaar/PAN/Passport (Image)",
            type=["png", "jpg", "jpeg", "pdf"],
            key="orig_legal_doc",
        )
        if orig_legal_doc:
            st.success(f"✅ {orig_legal_doc.name}")

    with col2:
        st.markdown("**Modified/Suspected Document**")
        mod_legal_doc = st.file_uploader(
            "Upload modified/suspected document (Image)",
            type=["png", "jpg", "jpeg", "pdf"],
            key="mod_legal_doc",
        )
        if mod_legal_doc:
            st.success(f"✅ {mod_legal_doc.name}")

    st.markdown("---")

    if st.button(
        "🔍 Verify Document Authenticity", type="primary", use_container_width=True
    ):
        if not orig_legal_doc or not mod_legal_doc:
            st.error("❌ Please upload both original and modified documents.")
        else:
            with st.spinner("🔬 Analyzing documents..."):
                try:
                    # Save uploaded files temporarily
                    import tempfile

                    # Determine file extensions
                    orig_ext = os.path.splitext(orig_legal_doc.name)[1] or '.png'
                    mod_ext = os.path.splitext(mod_legal_doc.name)[1] or '.png'

                    with tempfile.NamedTemporaryFile(
                        delete=False, suffix=orig_ext
                    ) as orig_tmp:
                        orig_tmp.write(orig_legal_doc.read())
                        orig_tmp_path = orig_tmp.name

                    with tempfile.NamedTemporaryFile(
                        delete=False, suffix=mod_ext
                    ) as mod_tmp:
                        mod_tmp.write(mod_legal_doc.read())
                        mod_tmp_path = mod_tmp.name

                    # Run comprehensive verification
                    st.info("🔍 Running comprehensive document verification...")
                    st.info("📋 Performing: QR extraction, Digital signature verification, OCR comparison, ELA, SSIM, Metadata analysis...")
                    
                    # Import the comprehensive verification function
                    from legal_doc_verifier import comprehensive_document_verification
                    
                    # Run verification
                    report = comprehensive_document_verification(orig_tmp_path, mod_tmp_path)

                    # Clean up temp files
                    import os
                    os.unlink(orig_tmp_path)
                    os.unlink(mod_tmp_path)

                    # Display Results
                    st.markdown("---")
                    st.success("✅ Comprehensive Verification Complete!")

                    # Main Verdict with color coding
                    verdict = report['final_verdict']
                    confidence = report['confidence_score']
                    
                    if verdict == "ORIGINAL":
                        st.markdown(f"## 🟢 Verdict: {verdict}")
                        st.success(f"✓ Document appears authentic with {confidence}% confidence")
                    elif verdict == "LIKELY ORIGINAL":
                        st.markdown(f"## 🟡 Verdict: {verdict}")
                        st.info(f"ℹ️ Document likely authentic with {confidence}% confidence")
                    elif verdict == "SUSPICIOUS":
                        st.markdown(f"## 🟠 Verdict: {verdict}")
                        st.warning(f"⚠️ Document shows signs of tampering - {confidence}% confidence")
                    elif verdict == "FORGED":
                        st.markdown(f"## 🔴 Verdict: {verdict}")
                        st.error(f"❌ Document appears forged - {confidence}% confidence in detection")
                    else:
                        st.markdown(f"## ⚪ Verdict: {verdict}")

                    # Key Metrics
                    st.markdown("### 📊 Verification Metrics")
                    col1, col2, col3, col4 = st.columns(4)
                    
                    with col1:
                        st.metric(
                            "Authenticity Confidence",
                            f"{confidence:.1f}%",
                            delta=f"{'High' if confidence > 70 else 'Low'} Trust",
                            delta_color="normal" if confidence > 70 else "inverse"
                        )
                    
                    with col2:
                        st.metric(
                            "Forgery Score",
                            f"{report['forgery_score']:.1f}%",
                            delta=f"{'Safe' if report['forgery_score'] < 35 else 'Risk'}",
                            delta_color="inverse" if report['forgery_score'] < 35 else "normal"
                        )
                    
                    with col3:
                        checks_done = len(report.get('checks_performed', []))
                        st.metric("Checks Performed", checks_done)
                    
                    with col4:
                        st.metric(
                            "Document Type",
                            report.get('document_type', 'UNKNOWN')
                        )
                    
                    # AI-Powered Summary
                    with st.expander("🤖 AI Forensic Analysis", expanded=True):
                        with st.spinner("Generating AI analysis..."):
                            try:
                                model = genai.GenerativeModel('gemini-2.0-flash')
                                
                                # Extract detailed change information
                                text_changes_detail = ""
                                if report.get('text_changes'):
                                    text_changes_detail = "\n".join([
                                        f"  - Original: '{c.get('original', 'N/A')}' → Modified: '{c.get('modified', 'N/A')}' (Critical: {c.get('critical', False)})"
                                        for c in report['text_changes'][:10]  # First 10 changes
                                    ])
                                
                                numerical_changes_detail = ""
                                if report.get('numerical_changes'):
                                    numerical_changes_detail = "\n".join([
                                        f"  - Original: '{c.get('original', 'N/A')}' → Modified: '{c.get('modified', 'N/A')}' (Critical: {c.get('critical', False)})"
                                        for c in report['numerical_changes'][:10]  # First 10 changes
                                    ])
                                    
                                    # Prepare comprehensive data for AI analysis
                                    ai_prompt = f"""You are a forensic document analyst examining identity documents (Aadhaar/PAN/Passport). Generate a **professional forensic analysis report**.

**Document Type:** {report.get('document_type', 'Unknown')}
**Verdict:** {verdict}
**Confidence Score:** {confidence}%
**Forgery Score:** {report['forgery_score']}%

**Verification Checks Performed:**
{chr(10).join(['- ' + check for check in report.get('checks_performed', [])])}

**Forgery Indicators Detected:**
{chr(10).join(['- ' + ind for ind in report.get('forgery_indicators', ['None detected'])])}

**Authenticity Indicators:**
{chr(10).join(['- ' + ind for ind in report.get('authenticity_indicators', ['None found'])])}

**Detailed Changes:**
Text Changes: {len(report.get('text_changes', []))} detected
{text_changes_detail if text_changes_detail else "  - No text changes detected"}

Numerical Changes: {len(report.get('numerical_changes', []))} detected
{numerical_changes_detail if numerical_changes_detail else "  - No numerical changes detected"}

Critical Changes: {len([c for c in report.get('numerical_changes', []) if c.get('critical')])} detected

Generate a **Document Forensics Analysis Report** following this structure:

**Document Forensics Analysis Report**

**1. Overview:**

Write 2-3 paragraphs describing:
- The document type and what was analyzed
- Summary of verification checks performed
- Overall assessment (original/forged/suspicious) with confidence level

**2. Verification Results:**

* **Authenticity Checks:**
    - List each authenticity indicator found
    - Explain what each indicates about document genuineness

* **Forgery Detection:**
    - List each forgery indicator detected
    - Explain the significance of each finding

**3. Analysis:**

* **Nature of Changes:** Describe detected modifications (text, numbers, images)
* **Significance:**
    - Analyze critical vs non-critical changes
    - Explain impact on document authenticity
    - Note any patterns or red flags
* **Technical Findings:**
    - QR code validation results
    - OCR consistency analysis
    - Image manipulation detection (ELA/SSIM)
    - Metadata verification

**4. Risk Assessment & Recommendations:**

* **Risk Level:** High/Medium/Low with explanation
* **Key Concerns:** Most significant issues detected
* **Recommended Actions:** What should be done with this document
* **Investigation Focus:** What areas need further scrutiny

Format using proper markdown. Be detailed and professional. Cite specific findings from the data provided."""
                                    
                                    response = model.generate_content(ai_prompt)
                                    st.markdown(response.text)
                                    
                            except Exception as e:
                                st.info("💡 AI analysis temporarily unavailable. Showing standard summary below.")
                    
                    st.markdown("### 🔍 Analysis Summary")
                    for reason in report.get('reasoning', []):
                        st.write(f"• {reason}")

                    # Detailed Scores
                    if report.get('confidence_scores'):
                        st.markdown("### 📈 Detailed Confidence Scores")
                        scores_col1, scores_col2, scores_col3 = st.columns(3)
                        
                        with scores_col1:
                            if 'qr_match' in report['confidence_scores']:
                                st.metric("QR Code Match", f"{report['confidence_scores']['qr_match']:.1f}%")
                        
                        with scores_col2:
                            if 'qr_ocr_consistency' in report['confidence_scores']:
                                st.metric("QR-OCR Consistency", f"{report['confidence_scores']['qr_ocr_consistency']:.1f}%")
                        
                        with scores_col3:
                            if 'visual_similarity' in report['confidence_scores']:
                                st.metric("Visual Similarity", f"{report['confidence_scores']['visual_similarity']:.1f}%")

                    # Forgery & Authenticity Indicators
                    indicator_col1, indicator_col2 = st.columns(2)
                    
                    with indicator_col1:
                        if report.get('forgery_indicators'):
                            st.markdown("### 🚨 Forgery Indicators")
                            for indicator in report['forgery_indicators']:
                                st.error(f"❌ {indicator}")
                    
                    with indicator_col2:
                        if report.get('authenticity_indicators'):
                            st.markdown("### ✅ Authenticity Indicators")
                            for indicator in report['authenticity_indicators']:
                                st.success(f"✓ {indicator}")

                        # Checks Performed
                        st.markdown("### 🔬 Verification Methods Used")
                        checks_cols = st.columns(3)
                        for idx, check in enumerate(report.get('checks_performed', [])):
                            with checks_cols[idx % 3]:
                                st.write(f"✓ {check}")

                        # QR Code Comparison Details
                        if report.get('qr_comparison'):
                            qr_comp = report['qr_comparison']
                            if qr_comp.get('mismatches'):
                                with st.expander("🔍 QR Code Field Mismatches", expanded=True):
                                    st.warning(f"Found {len(qr_comp['mismatches'])} mismatches")
                                    mismatch_data = []
                                    for mm in qr_comp['mismatches']:
                                        mismatch_data.append({
                                            "Field": mm["field"].upper(),
                                            "Original Value": mm["original"],
                                            "Modified Value": mm["modified"],
                                        })
                                    st.dataframe(pd.DataFrame(mismatch_data), use_container_width=True)
                            else:
                                st.success("✅ All QR code fields match perfectly!")

                        # Text Changes (excluding image changes and avoiding duplicates)
                        text_only_changes = [c for c in report.get('text_changes', []) if c.get('type') != 'image_change']
                        if text_only_changes and len(text_only_changes) > 0:
                            with st.expander("📝 Text Changes Detected", expanded=True):
                                st.warning(f"Found {len(text_only_changes)} text modifications")
                                text_change_data = []
                                seen = set()  # Track to avoid duplicates
                                for change in text_only_changes:
                                    key = f"{change['original']}|{change['modified']}"
                                    if key not in seen:
                                        seen.add(key)
                                        text_change_data.append({
                                            "Original Text": change['original'],
                                            "Modified Text": change['modified'],
                                            "Type": change.get('type', 'N/A')
                                        })
                                if text_change_data:
                                    st.dataframe(pd.DataFrame(text_change_data), use_container_width=True)
                        
                        # Numerical Changes (avoiding duplicates)
                        if report.get('numerical_changes') and len(report['numerical_changes']) > 0:
                            with st.expander("🔢 Numerical Changes Detected", expanded=True):
                                st.warning(f"Found {len(report['numerical_changes'])} numerical modifications")
                                num_change_data = []
                                seen = set()  # Track to avoid duplicates
                                for change in report['numerical_changes']:
                                    key = f"{change['original']}|{change['modified']}"
                                    if key not in seen:
                                        seen.add(key)
                                        num_change_data.append({
                                            "Original Number": change['original'],
                                            "Modified Number": change['modified'],
                                            "Type": change.get('type', 'N/A'),
                                            "Critical": "⚠️ Yes" if change.get('critical') else "No"
                                        })
                                if num_change_data:
                                    st.dataframe(pd.DataFrame(num_change_data), use_container_width=True)
                        
                        # Image Changes Detection
                        image_changes = [c for c in report.get('text_changes', []) if c.get('type') == 'image_change']
                        if image_changes:
                            with st.expander("🖼️ Image/Photo Changes Detected", expanded=True):
                                st.error(f"⚠️ Photo or image modification detected!")
                                st.write("Visual analysis indicates the document photo/image has been altered.")
                                st.write(f"**Dissimilarity Score:** {report.get('ssim', {}).get('dissimilarity_percentage', 0):.2f}%")

                        # QR-OCR Consistency Check
                        if report.get('qr_ocr_comparison'):
                            qr_ocr = report['qr_ocr_comparison']
                            with st.expander("📝 QR vs OCR Consistency Check"):
                                st.write(f"**Verdict:** {qr_ocr.get('verdict', 'N/A')}")
                                st.write(f"**Consistency Score:** {qr_ocr.get('consistency_score', 0):.1f}%")
                                
                                if qr_ocr.get('matches'):
                                    st.success("**Matches Found:**")
                                    for match in qr_ocr['matches']:
                                        st.write(f"✓ {match}")
                                
                                if qr_ocr.get('inconsistencies'):
                                    st.error("**Inconsistencies Found:**")
                                    for incon in qr_ocr['inconsistencies']:
                                        st.write(f"❌ {incon}")

                        # ELA Results
                        if report.get('ela_scores'):
                            ela = report['ela_scores']
                            with st.expander("🔬 Error Level Analysis (ELA) Results"):
                                st.write("**Tampering Detection Scores:**")
                                ela_col1, ela_col2, ela_col3 = st.columns(3)
                                with ela_col1:
                                    st.metric("Original Document", f"{ela['original']:.2f}")
                                with ela_col2:
                                    st.metric("Modified Document", f"{ela['modified']:.2f}")
                                with ela_col3:
                                    st.metric("Difference", f"{ela['difference']:.2f}")
                                
                                if ela['modified'] > 30:
                                    st.error("⚠️ High ELA score indicates significant tampering!")
                                elif ela['modified'] > 15:
                                    st.warning("⚠️ Moderate ELA score - possible minor edits")
                                else:
                                    st.success("✓ Low ELA score - minimal tampering detected")

                        # SSIM Results
                        if report.get('ssim') and 'error' not in report['ssim']:
                            ssim_data = report['ssim']
                            with st.expander("📊 Structural Similarity (SSIM) Analysis"):
                                st.write(f"**Similarity Score:** {ssim_data['similarity_percentage']:.2f}%")
                                st.write(f"**Dissimilarity:** {ssim_data['dissimilarity_percentage']:.2f}%")
                                
                                if ssim_data['similarity_percentage'] >= 95:
                                    st.success("✓ Documents are nearly identical")
                                elif ssim_data['similarity_percentage'] >= 80:
                                    st.info("ℹ️ Documents are similar with minor differences")
                                else:
                                    st.warning("⚠️ Significant structural differences detected")

                        # Digital Signature Verification (only for Aadhaar)
                        if report.get('digital_signature') and report.get('document_type') == 'AADHAAR':
                            sig = report['digital_signature']
                            with st.expander("🔐 Digital Signature Verification"):
                                if sig.get('verified'):
                                    st.success("✓ Digital signature structure is valid")
                                    st.write(f"- UID Format Valid: {sig.get('uid_format_valid', False)}")
                                    st.write(f"- XML Structure Valid: {sig.get('xml_structure_valid', False)}")
                                    st.write(f"- Required Fields: {sig.get('required_fields_found', 0)}/{sig.get('required_fields_total', 0)}")
                                else:
                                    st.warning(f"⚠️ {sig.get('reason', 'Signature not found')}")
                                
                                if sig.get('note'):
                                    st.info(f"ℹ️ {sig['note']}")

                        # Metadata Comparison
                        if report.get('metadata'):
                            with st.expander("📋 File Metadata Analysis"):
                                meta_col1, meta_col2 = st.columns(2)
                                
                                with meta_col1:
                                    st.write("**Original Document:**")
                                    orig_meta = report['metadata'].get('original', {})
                                    st.write(f"- File Size: {orig_meta.get('file_size', 0):,} bytes")
                                    st.write(f"- SHA256: {orig_meta.get('sha256_hash', '')[:16]}...")
                                    if orig_meta.get('created'):
                                        st.write(f"- Created: {orig_meta['created'][:10]}")
                                
                                with meta_col2:
                                    st.write("**Modified Document:**")
                                    mod_meta = report['metadata'].get('modified', {})
                                    st.write(f"- File Size: {mod_meta.get('file_size', 0):,} bytes")
                                    st.write(f"- SHA256: {mod_meta.get('sha256_hash', '')[:16]}...")
                                    if mod_meta.get('created'):
                                        st.write(f"- Created: {mod_meta['created'][:10]}")
                                
                                if orig_meta.get('sha256_hash') == mod_meta.get('sha256_hash'):
                                    st.success("✓ Identical file hashes - files are exactly the same")
                                else:
                                    st.warning("⚠️ Different file hashes - files have been modified")

                        # Extracted QR/MRZ Data (only show if data exists)
                        if report.get('original_qr_data') or report.get('modified_qr_data'):
                            with st.expander("📄 Extracted QR/MRZ Data"):
                                data_col1, data_col2 = st.columns(2)
                                
                                with data_col1:
                                    st.write("**Original Document Data:**")
                                    if report.get('original_qr_data'):
                                        st.json(report['original_qr_data'])
                                    else:
                                        st.info("No QR/MRZ data found")
                                
                                with data_col2:
                                    st.write("**Modified Document Data:**")
                                    if report.get('modified_qr_data'):
                                        st.json(report['modified_qr_data'])
                                    else:
                                        st.info("No QR/MRZ data found")

                        # Download Reports Section
                        st.markdown("### 📥 Download Reports")
                        # Generate AI summary for PDF report
                        try:
                            model = genai.GenerativeModel('gemini-2.0-flash')
                            
                            # Extract detailed change information
                            text_changes_detail = ""
                            if report.get('text_changes'):
                                text_changes_detail = "\n".join([
                                    f"  - Original: '{c.get('original', 'N/A')}' → Modified: '{c.get('modified', 'N/A')}' (Critical: {c.get('critical', False)})"
                                    for c in report['text_changes'][:10]  # First 10 changes
                                ])
                            
                            numerical_changes_detail = ""
                            if report.get('numerical_changes'):
                                numerical_changes_detail = "\n".join([
                                    f"  - Original: '{c.get('original', 'N/A')}' → Modified: '{c.get('modified', 'N/A')}' (Critical: {c.get('critical', False)})"
                                    for c in report['numerical_changes'][:10]  # First 10 changes
                                ])
                            
                            ai_prompt = f"""You are a forensic document analyst examining identity documents. Generate a **professional forensic analysis report**.

**Document Type:** {report.get('document_type', 'Unknown')}
**Verdict:** {verdict}
**Confidence Score:** {confidence}%
**Forgery Score:** {report['forgery_score']}%

**Verification Checks Performed:**
{chr(10).join(['- ' + check for check in report.get('checks_performed', [])])}

**Forgery Indicators Detected:**
{chr(10).join(['- ' + ind for ind in report.get('forgery_indicators', ['None detected'])])}

**Authenticity Indicators:**
{chr(10).join(['- ' + ind for ind in report.get('authenticity_indicators', ['None found'])])}

**Detailed Changes:**
Text Changes: {len(report.get('text_changes', []))} detected
{text_changes_detail if text_changes_detail else "  - No text changes detected"}

Numerical Changes: {len(report.get('numerical_changes', []))} detected
{numerical_changes_detail if numerical_changes_detail else "  - No numerical changes detected"}

Critical Changes: {len([c for c in report.get('numerical_changes', []) if c.get('critical')])} detected

Generate a **Document Forensics Analysis Report** following this structure:

**Document Forensics Analysis Report**

**1. Overview:**

Write 2-3 paragraphs describing:
- The document type and what was analyzed
- Summary of verification checks performed
- Overall assessment (original/forged/suspicious) with confidence level

**2. Verification Results:**

* **Authenticity Checks:**
    - List each authenticity indicator found
    - Explain what each indicates about document genuineness

* **Forgery Detection:**
    - List each forgery indicator detected
    - Explain the significance of each finding

**3. Analysis:**

* **Nature of Changes:** Describe detected modifications (text, numbers, images)
* **Significance:**
    - Analyze critical vs non-critical changes
    - Explain impact on document authenticity
    - Note any patterns or red flags
* **Technical Findings:**
    - QR code validation results
    - OCR consistency analysis
    - Image manipulation detection (ELA/SSIM)

**4. Risk Assessment & Recommendations:**

* **Risk Level:** High/Medium/Low with explanation
* **Key Concerns:** Most significant issues detected
* **Recommended Actions:** What should be done with this document

Format using proper markdown. Be detailed and professional."""
                            
                            response = model.generate_content(ai_prompt)
                            report['ai_summary'] = response.text
                        except:
                            report['ai_summary'] = None
                        
                        # Add document names to report
                        report['original_document_name'] = orig_legal_doc.name
                        report['modified_document_name'] = mod_legal_doc.name
                        
                        col_pdf, col_json = st.columns(2)
                        
                        with col_pdf:
                            # Generate and Download PDF Report
                            from legal_doc_verifier import generate_verification_pdf_report
                            
                            try:
                                pdf_path = generate_verification_pdf_report(report)
                                
                                if pdf_path and os.path.exists(pdf_path):
                                    with open(pdf_path, 'rb') as pdf_file:
                                        pdf_data = pdf_file.read()
                                    
                                    st.download_button(
                                        label="📑 Download PDF Report",
                                        data=pdf_data,
                                        file_name=f"verification_report_{report.get('document_type', 'document')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
                                        mime="application/pdf",
                                        use_container_width=True,
                                        key=f"legal_pdf_download_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
                                    )
                                    
                                    # Cleanup temp file
                                    try:
                                        os.unlink(pdf_path)
                                    except:
                                        pass
                                else:
                                    st.error("Failed to generate PDF report")
                            except Exception as pdf_error:
                                st.error(f"PDF generation error: {str(pdf_error)}")
                        
                        with col_json:
                            # JSON Report
                            report_json = json.dumps(report, indent=2)
                            st.download_button(
                                label="📥 Download JSON Report",
                                data=report_json,
                                file_name=f"verification_report_{report.get('document_type', 'document')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                                mime="application/json",
                                use_container_width=True,
                            key=f"legal_json_download_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
                        )

                except Exception as e:
                    st.error(f"❌ Error during verification: {str(e)}")
                    import traceback
                    st.code(traceback.format_exc())    # Information Section
    st.markdown("---")
    with st.expander("ℹ️ How It Works", expanded=False):
        st.markdown(
            """
        **Aadhaar Card:**
        - Extracts QR code containing demographic data
        - Verifies: UID, Name, Gender, DOB, Address fields
        - Detects tampering in QR data and visual modifications
        
        **PAN Card:**
        - Extracts QR code containing PAN number and personal details
        - Verifies: PAN number, Name, DOB, Father's name
        - Detects alterations in QR data
        
        **Passport:**
        - Extracts MRZ (Machine Readable Zone) at bottom
        - Verifies: Passport number, Name, Nationality, DOB, Expiry date
        - Detects changes in MRZ data and photo replacement
        
        **Forgery Score Calculation:**
        - QR/MRZ Data Mismatch: 70% weight (critical)
        - Visual Tampering: 30% weight (secondary)
        - Overall score determines authenticity verdict
        """
        )


# =====================================================================
# TAB 3: IMAGE FORGERY DETECTOR
# =====================================================================
with tab3:
    st.markdown(
        """
    ### 🖼️ Image Forgery Detector (SSIM-Based)
    
    Upload an original image and a modified/suspected image to detect tampering and forgery.  
    The system uses **SSIM (Structural Similarity Index)** to:
    - Generate a heatmap showing changed regions
    - Calculate percentage of pixels modified
    - Highlight suspicious areas with bounding boxes
    - **🆕 Scan QR codes to verify certificates automatically**
    """
    )

    st.markdown("---")
    
    # QR Code Verification Section
    st.subheader("📱 QR Code Certificate Verification")
    st.markdown("Upload a certificate with QR code to automatically verify its authenticity")
    
    qr_cert = st.file_uploader(
        "Upload Certificate with QR Code",
        type=["png", "jpg", "jpeg"],
        key="qr_cert",
        help="Upload a certificate that contains a QR code. The system will scan the QR code and fetch the original for comparison."
    )
    
    if qr_cert:
        col1, col2 = st.columns(2)
        
        with col1:
            st.image(qr_cert, caption="Uploaded Certificate", use_container_width=True)
        
        with col2:
            if st.button("🔍 Scan QR Code & Verify", type="primary", use_container_width=True):
                with st.spinner("Scanning QR code..."):
                    qr_cert_bytes = qr_cert.read()
                    qr_data = scan_qr_code(qr_cert_bytes)
                    
                    if qr_data:
                        st.success(f"✅ QR Code(s) detected: {len(qr_data)}")
                        
                        for idx, qr in enumerate(qr_data, 1):
                            st.info(f"**QR Code {idx}:**\n- Type: {qr['type']}\n- Data: {qr['data']}")
                            
                            # Try to fetch original from QR URL
                            if qr['type'] == 'QRCODE':
                                with st.spinner(f"Fetching original certificate from QR code {idx}..."):
                                    original_content, error, img_url = fetch_original_from_qr(qr['data'])
                                    
                                    if original_content:
                                        st.success(f"✅ Original certificate fetched successfully!")
                                        if img_url != qr['data']:
                                            st.caption(f"🔗 Image URL: {img_url}")
                                        
                                        # Display original
                                        st.image(original_content, caption="✅ Original Certificate (from QR)", use_container_width=True)
                                        
                                        # Perform comparison
                                        with st.spinner("Comparing certificates..."):
                                            report = compare_images_ssim(
                                                original_content, 
                                                qr_cert_bytes, 
                                                downscale=800, 
                                                thresh=0.35
                                            )
                                        
                                        st.markdown("---")
                                        st.subheader("📊 Certificate Verification Results")
                                        
                                        # Metrics
                                        col_m1, col_m2, col_m3 = st.columns(3)
                                        with col_m1:
                                            st.metric("Percent Changed", f"{report['percent_changed']:.2f}%")
                                        with col_m2:
                                            st.metric("SSIM Score", f"{report['ssim_score']:.4f}")
                                        with col_m3:
                                            if report["percent_changed"] < 5 and report["ssim_score"] > 0.9:
                                                verdict = "AUTHENTIC ✅"
                                                verdict_color = "success"
                                                verdict_msg = "The uploaded certificate matches the original"
                                            elif report["percent_changed"] < 15:
                                                verdict = "SUSPICIOUS ⚠️"
                                                verdict_color = "warning"
                                                verdict_msg = "The uploaded certificate has differences from the original"
                                            else:
                                                verdict = "FORGED ❌"
                                                verdict_color = "error"
                                                verdict_msg = "The uploaded certificate is FORGED"
                                            
                                            st.metric("Verdict", verdict)
                                        
                                        # Detailed verdict message
                                        st.markdown("---")
                                        if verdict_color == "success":
                                            st.success(f"✅ **AUTHENTIC CERTIFICATE**\n\n{verdict_msg} - The certificate is genuine.")
                                        elif verdict_color == "warning":
                                            st.warning(f"⚠️ **SUSPICIOUS CERTIFICATE**\n\n{verdict_msg}\n\n**Possible reasons:**\n- Minor edits or modifications\n- Screenshot vs original download\n- Compression artifacts\n\n**Recommendation:** Verify the certificate directly from the source.")
                                        else:
                                            st.error(f"❌ **FORGED CERTIFICATE DETECTED**\n\n{verdict_msg}\n\n**Evidence:**\n- {report['percent_changed']:.2f}% of the image has been modified\n- SSIM similarity score: {report['ssim_score']:.4f} (low)\n\n**⚠️ WARNING: This uploaded certificate does NOT match the original certificate from the QR code. It appears to be FORGED or heavily tampered.**")
                                        
                                        # Heatmap
                                        st.markdown("---")
                                        st.subheader("🗺️ Tampering Detection Heatmap")
                                        st.markdown("Red boxes indicate modified/tampered regions")
                                        st.image(report["heatmap_pil"], use_container_width=True)
                                        
                                        # Download
                                        buf = io.BytesIO()
                                        report["heatmap_pil"].save(buf, format="PNG")
                                        st.download_button(
                                            label="📥 Download Verification Report",
                                            data=buf.getvalue(),
                                            file_name=f"qr_verification_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png",
                                            mime="image/png"
                                        )
                                    else:
                                        st.error(f"❌ Could not fetch original certificate")
                                        st.info(f"🔗 **Certificate URL:** {qr['data']}")
                                        
                                        # Show detailed error
                                        with st.expander("📋 Error Details"):
                                            st.code(error)
                                        
                                        # Provide clear instructions
                                        st.markdown("---")
                                        st.warning("### 📌 Manual Verification Required")
                                        st.markdown(f"""
**To verify this certificate manually:**

1. Click here to open: [{qr['data']}]({qr['data']})
2. Download the original certificate from that page
3. Upload both images in the "Manual Image Upload" section below
4. Click "Detect Forgery" to compare them

The system will then:
- Scan QR codes in both images
- Compare the QR code URLs
- Analyze image differences
- Tell you if one or both certificates are forged
                                        """)
                    else:
                        st.warning("⚠️ No QR code detected in the image")
                        st.info("💡 Make sure the QR code is clearly visible and try uploading a higher quality image")
    
    st.markdown("---")
    st.subheader("📤 Manual Image Upload (Alternative Method)")
    st.markdown("If QR verification doesn't work, upload both images manually:")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Original Image**")
        orig_img = st.file_uploader(
            "Upload original image", type=["png", "jpg", "jpeg"], key="orig_img"
        )
        if orig_img:
            st.image(orig_img, caption="Original Image", use_container_width=True)

    with col2:
        st.markdown("**Modified/Suspected Image**")
        mod_img = st.file_uploader(
            "Upload modified image", type=["png", "jpg", "jpeg"], key="mod_img"
        )
        if mod_img:
            st.image(mod_img, caption="Modified Image", use_container_width=True)

    st.markdown("---")
    st.subheader("⚙️ Detection Settings")

    col1, col2 = st.columns(2)
    with col1:
        downscale = st.number_input(
            "Downscale max dimension (pixels, 0=no downscale)",
            min_value=0,
            max_value=2000,
            value=800,
            help="Reduce image size for faster processing. 0 = no downscaling",
        )
    with col2:
        thresh = st.slider(
            "Sensitivity threshold",
            min_value=0.0,
            max_value=1.0,
            value=0.35,
            step=0.05,
            help="Lower = more sensitive (detects smaller changes)",
        )

    st.markdown("---")

    if st.button(
        "🔍 Detect Forgery",
        key="compare_images",
        type="primary",
        use_container_width=True,
    ):
        if orig_img is None or mod_img is None:
            st.error("❌ Please upload both original and modified images.")
        else:
            with st.spinner("🔬 Analyzing images for tampering..."):
                orig_bytes = orig_img.read()
                mod_bytes = mod_img.read()
                
                # Check for QR codes in both images
                qr_orig = scan_qr_code(orig_bytes)
                qr_mod = scan_qr_code(mod_bytes)
                
                report = compare_images_ssim(
                    orig_bytes, mod_bytes, downscale=(downscale or None), thresh=thresh
                )

            st.success("✅ Analysis complete!")
            
            # Show QR code information if found
            if qr_orig or qr_mod:
                st.markdown("---")
                st.subheader("📱 QR Code Detection")
                col_qr1, col_qr2 = st.columns(2)
                
                with col_qr1:
                    if qr_orig:
                        st.success(f"✅ QR code found in original image")
                        for qr in qr_orig:
                            st.caption(f"Data: {qr['data']}")
                    else:
                        st.info("ℹ️ No QR code in original")
                
                with col_qr2:
                    if qr_mod:
                        st.success(f"✅ QR code found in modified image")
                        for qr in qr_mod:
                            st.caption(f"Data: {qr['data']}")
                    else:
                        st.info("ℹ️ No QR code in modified")
                
                # Compare QR codes
                if qr_orig and qr_mod:
                    qr_orig_data = [q['data'] for q in qr_orig]
                    qr_mod_data = [q['data'] for q in qr_mod]
                    if qr_orig_data == qr_mod_data:
                        st.success("✅ QR codes match in both images")
                    else:
                        st.error("❌ **QR codes are DIFFERENT**")
                        st.error("🚨 **This means BOTH certificates are from DIFFERENT sources!**")
                        with st.expander("View QR Code Details"):
                            st.write("**Image 1 QR Code:**", qr_orig_data)
                            st.write("**Image 2 QR Code:**", qr_mod_data)

            st.markdown("---")
            st.subheader("📊 Forgery Analysis Results")

            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric(
                    "Percent Changed",
                    f"{report['percent_changed']:.2f}%",
                    help="Percentage of pixels that were modified",
                )
            with col2:
                st.metric(
                    "SSIM Score",
                    f"{report['ssim_score']:.4f}",
                    help="Structural similarity (1.0 = identical, 0.0 = completely different)",
                )
            with col3:
                # Determine forgery level
                if report["percent_changed"] < 5:
                    forgery_level = "LOW ✅"
                    forgery_color = "success"
                elif report["percent_changed"] < 20:
                    forgery_level = "MEDIUM ⚠️"
                    forgery_color = "warning"
                else:
                    forgery_level = "HIGH ❌"
                    forgery_color = "error"
                st.metric("Forgery Level", forgery_level)
            
            with col4:
                # Overall verdict
                if report["percent_changed"] < 5 and report["ssim_score"] > 0.9:
                    verdict = "AUTHENTIC ✅"
                    verdict_color = "success"
                elif report["percent_changed"] < 15:
                    verdict = "SUSPICIOUS ⚠️"
                    verdict_color = "warning"
                else:
                    verdict = "FORGED ❌"
                    verdict_color = "error"
                st.metric("Verdict", verdict)
            
            # Detailed verdict message
            st.markdown("---")
            if verdict_color == "success":
                st.success("✅ **Images appear to be identical or very similar** - No significant forgery detected")
            elif verdict_color == "warning":
                st.warning("⚠️ **Images show moderate differences** - Possible forgery or editing detected\n\n**Analysis:**")
                if qr_orig and qr_mod and qr_orig[0]['data'] != qr_mod[0]['data']:
                    st.error("- ❌ QR codes are DIFFERENT (Strong forgery indicator)")
                st.info(f"- Changed regions: {report['percent_changed']:.2f}%\n- Similarity: {report['ssim_score']:.4f}")
                
                # Check which one might be forged
                st.warning("**⚠️ At least one of the certificates appears to be forged or edited.**")
            else:
                st.error("❌ **Significant differences detected between the two images**\n\n**Forgery Analysis:**")
                
                # Detailed forgery indicators
                if qr_orig and qr_mod:
                    if qr_orig[0]['data'] != qr_mod[0]['data']:
                        st.error("- ❌ **QR codes point to DIFFERENT certificates**")
                        st.error("  → Both certificates have QR codes but they're different!")
                    else:
                        st.warning("- ⚠️ QR codes match, but images are very different")
                        st.info("  → One or both certificates may have been edited after QR generation")
                elif qr_orig and not qr_mod:
                    st.error("- ❌ QR code found only in 'Original' image")
                    st.warning("  → The 'Modified' image is likely FORGED (QR code removed)")
                elif not qr_orig and qr_mod:
                    st.error("- ❌ QR code found only in 'Modified' image")
                    st.warning("  → The 'Original' image might be FORGED or not a certificate")
                
                st.error(f"- ❌ High change percentage: **{report['percent_changed']:.2f}%**")
                st.error(f"- ❌ Low similarity score: **{report['ssim_score']:.4f}**")
                
                st.markdown("---")
                st.error("### 🚨 FINAL VERDICT:")
                
                # Determine which is likely forged
                if qr_orig and qr_mod and qr_orig[0]['data'] != qr_mod[0]['data']:
                    st.error("## ❌ BOTH CERTIFICATES ARE NOT ORIGINAL")
                    st.error("""
**Evidence:**
- Both certificates contain QR codes
- The QR codes point to DIFFERENT URLs/certificates
- This means these are TWO DIFFERENT certificates

**Conclusion:**
Neither of the uploaded certificates is the same as the other. If you're trying to verify authenticity, you need to:
1. Download the ORIGINAL certificate from one of the QR code URLs
2. Compare it with the uploaded certificate
                    """)
                elif qr_orig and not qr_mod:
                    st.error("**The 'Modified/Suspected' certificate is likely FORGED** (No QR code found)")
                    st.info("The original has a QR code, but the modified version doesn't - indicating tampering")
                elif not qr_orig and qr_mod:
                    st.error("**The 'Original' certificate is questionable** (No QR code found)")
                    st.info("The modified image has a QR code, but the 'original' doesn't")
                else:
                    st.error("**Cannot determine authenticity - No QR codes found in either image**")
                    st.warning("""
Based on the high percentage of differences ({:.2f}%), these images are significantly different.
At least one (or possibly both) has been forged or heavily edited.
                    """.format(report['percent_changed']))

            st.markdown("---")
            st.subheader("🗺️ Tampering Heatmap")
            st.markdown(
                "Red bounding boxes indicate regions with detected modifications."
            )
            st.image(report["heatmap_pil"], use_container_width=True)

            # Download option
            st.markdown("---")
            import io

            buf = io.BytesIO()
            report["heatmap_pil"].save(buf, format="PNG")
            st.download_button(
                label="📥 Download Heatmap",
                data=buf.getvalue(),
                file_name=f"forgery_heatmap_{orig_img.name}",
                mime="image/png",
            )

    # Information Section
    st.markdown("---")
    with st.expander("ℹ️ How SSIM Forgery Detection Works", expanded=False):
        st.markdown(
            """
        **SSIM (Structural Similarity Index Method):**
        - Compares structural information between images (luminance, contrast, structure)
        - More accurate than pixel-by-pixel comparison
        - Detects subtle tampering like cloning, splicing, retouching
        
        **Heatmap Generation:**
        - Hot colors (red/yellow) = High difference (tampered regions)
        - Cool colors (blue/green) = Low difference (unchanged areas)
        - Bounding boxes highlight connected regions of change
        
        **Best Practices:**
        - Use high-resolution images for better accuracy
        - Adjust sensitivity threshold based on image noise
        - Lower threshold = detects smaller changes but may flag compression artifacts
        """
        )
