import os
from sentence_transformers import SentenceTransformer
from vectorstore import build_vectorstore, load_vectorstore
import numpy as np

OUT_DIR = os.path.join(os.path.dirname(__file__), 'vectorstores', 'smoke_test')
os.makedirs(OUT_DIR, exist_ok=True)
INDEX_PATH = os.path.join(OUT_DIR, 'test_index')
META_PATH = os.path.join(OUT_DIR, 'test_meta.pkl')

# Synthetic per-page chunks for original and modified documents
chunks_orig = [
    {'id': 'p0_c0', 'page': 0, 'text': 'This is a sample document. It contains a short sentence on page one.'},
    {'id': 'p1_c0', 'page': 1, 'text': 'Second page: important facts are present here.'}
]

chunks_mod = [
    {'id': 'p0_c0', 'page': 0, 'text': 'This is a sample document. It contains a short sentence on page one.'},
    # small tamper on page 1
    {'id': 'p1_c0', 'page': 1, 'text': 'Second page: some facts were changed and one sentence was removed.'}
]

print('Building vectorstore from original chunks...')
build_vectorstore(chunks_orig, INDEX_PATH, META_PATH)
print('Saved index/meta to:', INDEX_PATH + '(.faiss/.hnsw/.npy)', META_PATH)

# Load metas back
index, metas = load_vectorstore(INDEX_PATH, META_PATH)
print('Loaded', len(metas), 'metas; index type:', type(index))

# Embed texts of original and modified using the same model
model = SentenceTransformer('all-MiniLM-L6-v2')
orig_texts = [m['text'] for m in metas]
mod_texts = [c['text'] for c in chunks_mod]
orig_emb = model.encode(orig_texts, show_progress_bar=False)
mod_emb = model.encode(mod_texts, show_progress_bar=False)

# cosine similarities per page (match by page index)
def cosine(a, b):
    a = np.array(a, dtype=float)
    b = np.array(b, dtype=float)
    denom = (np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)

sims = []
for i in range(min(len(orig_emb), len(mod_emb))):
    s = cosine(orig_emb[i], mod_emb[i])
    sims.append(s)
    print(f'Page {i} similarity: {s:.4f}')

if sims:
    percent_changed = float(np.mean([1 - s for s in sims])) * 100.0
else:
    percent_changed = 100.0

print(f'Overall percent changed (approx): {percent_changed:.2f}%')
print('Smoke test complete.')
