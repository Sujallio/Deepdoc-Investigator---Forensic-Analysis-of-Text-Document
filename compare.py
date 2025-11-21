from extractor import extract_text_from_pdf, chunk_text
from vectorstore import load_vectorstore, VECTORSTORE_DIR, EMBED_MODEL_NAME
from sentence_transformers import SentenceTransformer
import numpy as np
import os
import difflib
from skimage.metrics import structural_similarity as ssim
from PIL import Image
import io
import cv2
import numpy as np

def _embed_texts(texts):
    model = SentenceTransformer(EMBED_MODEL_NAME)
    emb = model.encode(texts, show_progress_bar=False)
    return np.array(emb, dtype='float32')

def compare_pdfs(original_meta_path: str, modified_pdf_path: str):
    # load original index and metas
    index_path = os.path.join(os.path.dirname(original_meta_path), 'faiss_index')
    index, metas = load_vectorstore(index_path, original_meta_path)

    # Reconstruct original per-page text by joining chunks
    pages = {}
    for m in metas:
        p = m.get('page', 0)
        pages.setdefault(p, []).append(m['text'])
    orig_page_texts = {p: '\n'.join(chunks) for p, chunks in pages.items()}

    # Extract modified PDF
    mod_pages = extract_text_from_pdf(modified_pdf_path)

    # For each modified page, compute similarity to original corresponding page
    page_similarities = []
    diffs = []
    for i, mod_text in enumerate(mod_pages):
        orig_text = orig_page_texts.get(i, '')
        # simple heuristic: if both empty -> similarity 1
        if not orig_text and not mod_text:
            sim = 1.0
        else:
            embs = _embed_texts([orig_text or '', mod_text or ''])
            # cosine similarity
            a = embs[0]
            b = embs[1]
            denom = (np.linalg.norm(a) * np.linalg.norm(b))
            sim = float((np.dot(a, b) / denom) if denom != 0 else 0.0)

        page_similarities.append({'page': i, 'similarity': sim})

        # produce diff but include only modified segments (insert/replace/delete)
        orig_lines = orig_text.splitlines(keepends=True)
        mod_lines = mod_text.splitlines(keepends=True)
        seqm = difflib.SequenceMatcher(a=orig_lines, b=mod_lines)
        parts = []
        for tag, alo, ahi, blo, bhi in seqm.get_opcodes():
            if tag == 'equal':
                # skip unchanged lines to show only modified parts
                continue
            elif tag == 'replace':
                # show deleted (original) and inserted (modified) with highlights
                deleted = ''.join(orig_lines[alo:ahi])
                inserted = ''.join(mod_lines[blo:bhi])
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
            elif tag == 'delete':
                deleted = ''.join(orig_lines[alo:ahi])
                parts.append(
                    f"<div style='margin:6px 0;padding:6px;border-radius:6px;background:#fff1f1;'>"
                    f"<strong style='color:#b30000'>Deleted:</strong> "
                    f"<del style='background:#ffd3d3;color:#6b0000;padding:2px 4px;border-radius:3px'>{deleted}</del></div>"
                )
            elif tag == 'insert':
                inserted = ''.join(mod_lines[blo:bhi])
                parts.append(
                    f"<div style='margin:6px 0;padding:6px;border-radius:6px;background:#f2fff6;'>"
                    f"<strong style='color:#006600'>Inserted:</strong> "
                    f"<ins style='background:#c8ffd1;color:#003d00;padding:2px 4px;border-radius:3px'>{inserted}</ins></div>"
                )

        if parts:
            diff_html = "".join(parts)
        else:
            diff_html = "<div><em>No changes detected on this page.</em></div>"

        diffs.append({'page': i, 'similarity': sim, 'diff_html': diff_html})

    # overall percent changed = 100 * (1 - avg similarity)
    avg_sim = float(np.mean([p['similarity'] for p in page_similarities])) if page_similarities else 0.0
    overall_percent_changed = 100.0 * (1.0 - avg_sim)

    return {
        'overall_percent_changed': overall_percent_changed,
        'page_similarities': page_similarities,
        'diffs': diffs,
    }


def _load_image_from_bytesfile(file_path_or_bytes):
    """Load an image from a path or bytes and return grayscale and color versions as numpy arrays."""
    if isinstance(file_path_or_bytes, (bytes, bytearray)):
        img = Image.open(io.BytesIO(file_path_or_bytes)).convert('RGB')
    else:
        img = Image.open(file_path_or_bytes).convert('RGB')
    img_cv = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)
    return gray, img_cv


def compare_images_ssim(original_path_or_bytes, modified_path_or_bytes, downscale=None, thresh=0.5):
    """Compare two images using SSIM and return a report with heatmap overlay and percent changed.

    Args:
        original_path_or_bytes: path to original image file or bytes
        modified_path_or_bytes: path to modified image file or bytes
        downscale: if int provided, resize largest dimension to this for faster processing
        thresh: float in [0,1] for marking suspicious regions (lower means more sensitive)

    Returns:
        dict with keys: 'percent_changed', 'heatmap_bgr' (numpy array), 'heatmap_pil' (PIL Image), 'diff_map' (float 0..1)
    """
    # load
    orig_gray, orig_color = _load_image_from_bytesfile(original_path_or_bytes)
    mod_gray, mod_color = _load_image_from_bytesfile(modified_path_or_bytes)

    # ensure same shape: resize modified to original if needed
    if orig_gray.shape != mod_gray.shape:
        mod_gray = cv2.resize(mod_gray, (orig_gray.shape[1], orig_gray.shape[0]))
        mod_color = cv2.resize(mod_color, (orig_color.shape[1], orig_color.shape[0]))

    # optional downscale for speed
    if downscale is not None and downscale > 0:
        h, w = orig_gray.shape
        scale = downscale / max(h, w)
        if scale < 1.0:
            new_size = (int(w * scale), int(h * scale))
            orig_gray = cv2.resize(orig_gray, new_size)
            mod_gray = cv2.resize(mod_gray, new_size)
            orig_color = cv2.resize(orig_color, new_size)
            mod_color = cv2.resize(mod_color, new_size)

    # compute SSIM map
    score, diff = ssim(orig_gray, mod_gray, full=True)
    # diff is in range [-1,1], convert to 0..1 similarity map
    sim_map = (diff + 1.0) / 2.0

    # suspiciousness = 1 - sim_map
    diff_map = 1.0 - sim_map

    # threshold and morphological cleanup
    _, mask = cv2.threshold((diff_map * 255).astype('uint8'), int(thresh * 255), 255, cv2.THRESH_BINARY)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5,5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)

    # compute percent changed as percent of pixels in mask
    percent_changed = 100.0 * (mask.sum() / 255.0) / (mask.shape[0] * mask.shape[1])

    # create heatmap overlay on modified color image
    heat = cv2.applyColorMap((diff_map * 255).astype('uint8'), cv2.COLORMAP_JET)
    overlay = cv2.addWeighted(mod_color, 0.6, heat, 0.4, 0)

    # draw bounding boxes around connected components
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for cnt in contours:
        x,y,w,h = cv2.boundingRect(cnt)
        if w * h < 20:  # skip tiny
            continue
        cv2.rectangle(overlay, (x,y), (x+w, y+h), (0,0,255), 2)

    # convert overlay to PIL for easy display
    overlay_rgb = cv2.cvtColor(overlay, cv2.COLOR_BGR2RGB)
    overlay_pil = Image.fromarray(overlay_rgb)

    return {
        'percent_changed': percent_changed,
        'ssim_score': float(score),
        'heatmap_bgr': overlay,
        'heatmap_pil': overlay_pil,
        'diff_map': diff_map,
        'mask': mask,
    }
