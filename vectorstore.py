import os
import pickle
from typing import List
import numpy as np
from sentence_transformers import SentenceTransformer

# Optional native backends
try:
    import faiss
except Exception:
    faiss = None

try:
    import hnswlib
except Exception:
    hnswlib = None

try:
    from sklearn.neighbors import NearestNeighbors
except Exception:
    NearestNeighbors = None

VECTORSTORE_DIR = os.path.join(os.path.dirname(__file__), 'vectorstores')
os.makedirs(VECTORSTORE_DIR, exist_ok=True)

EMBED_MODEL_NAME = 'all-MiniLM-L6-v2'

def _embed_texts(texts: List[str]) -> np.ndarray:
    model = SentenceTransformer(EMBED_MODEL_NAME)
    emb = model.encode(texts, show_progress_bar=False)
    return np.array(emb, dtype='float32')

def build_vectorstore(chunks: List[dict], index_path: str, meta_path: str):
    """Build a vector store and persist metadata.

    Saves one of: .faiss (faiss), .hnsw (hnswlib) or .npy (embeddings fallback).
    """
    texts = [c['text'] for c in chunks]
    metas = [{'id': c['id'], 'page': c.get('page', None), 'text': c['text']} for c in chunks]
    emb = _embed_texts(texts)

    # prefer faiss
    if faiss is not None:
        dim = emb.shape[1]
        idx = faiss.IndexFlatL2(dim)
        idx.add(emb)
        faiss.write_index(idx, index_path + '.faiss')
    elif hnswlib is not None:
        dim = emb.shape[1]
        idx = hnswlib.Index(space='cosine', dim=dim)
        idx.init_index(max_elements=len(emb), ef_construction=200, M=16)
        idx.add_items(emb, ids=list(range(len(emb))))
        idx.set_ef(50)
        idx.save_index(index_path + '.hnsw')
    else:
        # fallback: persist embeddings
        np.save(index_path + '.npy', emb)

    with open(meta_path, 'wb') as fh:
        pickle.dump(metas, fh)

def load_vectorstore(index_path: str, meta_path: str):
    """Load vector index (if present) and metadata. Returns (index, metas).

    index may be a faiss.Index, hnswlib.Index, dict {'nn','emb'} for sklearn, or
    dict {'emb'} when only the raw embeddings are available.
    """
    if not os.path.exists(meta_path):
        raise FileNotFoundError('Meta file not found')

    index = None
    if os.path.exists(index_path + '.faiss') and faiss is not None:
        index = faiss.read_index(index_path + '.faiss')
    elif os.path.exists(index_path + '.hnsw') and hnswlib is not None:
        idx = hnswlib.Index(space='cosine', dim=1)
        idx.load_index(index_path + '.hnsw')
        index = idx
    elif os.path.exists(index_path + '.npy'):
        emb = np.load(index_path + '.npy')
        if NearestNeighbors is not None:
            nn = NearestNeighbors(metric='cosine')
            nn.fit(emb)
            index = {'nn': nn, 'emb': emb}
        else:
            index = {'emb': emb}

    with open(meta_path, 'rb') as fh:
        import os
        import pickle
        from typing import List, Tuple
        import numpy as np
        from sentence_transformers import SentenceTransformer

        # Optional backends
        try:
            import faiss
        except Exception:
            faiss = None

        try:
            import hnswlib
        except Exception:
            hnswlib = None

        try:
            from sklearn.neighbors import NearestNeighbors
        except Exception:
            NearestNeighbors = None

        VECTORSTORE_DIR = os.path.join(os.path.dirname(__file__), 'vectorstores')
        os.makedirs(VECTORSTORE_DIR, exist_ok=True)

        EMBED_MODEL_NAME = 'all-MiniLM-L6-v2'


        def _embed_texts(texts: List[str]) -> np.ndarray:
            model = SentenceTransformer(EMBED_MODEL_NAME)
            emb = model.encode(texts, show_progress_bar=False)
            return np.array(emb, dtype='float32')


        def build_vectorstore(chunks: List[dict], index_path: str, meta_path: str) -> None:
            """Build and persist a vector store.

            Writes one of:
              - index_path + '.faiss'  (if faiss available)
              - index_path + '.hnsw'   (if hnswlib available)
              - index_path + '.npy'    (fallback: raw embeddings)

            Always writes metadata (meta_path) as pickled list of metas.
            """
            texts = [c['text'] for c in chunks]
            metas = [{'id': c['id'], 'page': c.get('page', None), 'text': c['text']} for c in chunks]

            emb = _embed_texts(texts)
            dim = emb.shape[1]

            # Prefer faiss
            if faiss is not None:
                idx = faiss.IndexFlatL2(dim)
                idx.add(emb)
                faiss.write_index(idx, index_path + '.faiss')
            elif hnswlib is not None:
                idx = hnswlib.Index(space='cosine', dim=dim)
                idx.init_index(max_elements=len(emb), ef_construction=200, M=16)
                idx.add_items(emb, ids=list(range(len(emb))))
                idx.set_ef(50)
                idx.save_index(index_path + '.hnsw')
            else:
                # fallback: persist raw embeddings
                np.save(index_path + '.npy', emb)

            with open(meta_path, 'wb') as fh:
                pickle.dump(metas, fh)


        def load_vectorstore(index_path: str, meta_path: str) -> Tuple[object, List[dict]]:
            """Load persisted index (if any) and metadata.

            Returns (index, metas). Index types:
              - faiss.Index (if .faiss present and faiss available)
              - hnswlib.Index (if .hnsw present and hnswlib available)
              - dict {'nn': NearestNeighbors, 'emb': np.ndarray} (if .npy present and sklearn available)
              - dict {'emb': np.ndarray} (if .npy present and sklearn not available)
              - (None, metas) if no index files found
            """
            if not os.path.exists(meta_path):
                raise FileNotFoundError('Meta file not found')

            index = None
            if os.path.exists(index_path + '.faiss') and faiss is not None:
                index = faiss.read_index(index_path + '.faiss')
            elif os.path.exists(index_path + '.hnsw') and hnswlib is not None:
                idx = hnswlib.Index(space='cosine', dim=1)
                idx.load_index(index_path + '.hnsw')
                index = idx
            elif os.path.exists(index_path + '.npy'):
                emb = np.load(index_path + '.npy')
                if NearestNeighbors is not None:
                    nn = NearestNeighbors(metric='cosine')
                    nn.fit(emb)
                    index = {'nn': nn, 'emb': emb}
                else:
                    index = {'emb': emb}

            with open(meta_path, 'rb') as fh:
                metas = pickle.load(fh)

            return index, metas
    NearestNeighbors = None

VECTORSTORE_DIR = os.path.join(os.path.dirname(__file__), 'vectorstores')
os.makedirs(VECTORSTORE_DIR, exist_ok=True)

EMBED_MODEL_NAME = 'all-MiniLM-L6-v2'

def _embed_texts(texts: List[str]) -> np.ndarray:
    model = SentenceTransformer(EMBED_MODEL_NAME)
    emb = model.encode(texts, show_progress_bar=False)
    return np.array(emb, dtype='float32')

def build_vectorstore(chunks: List[dict], index_path: str, meta_path: str):
    texts = [c['text'] for c in chunks]
    ids = [c['id'] for c in chunks]
    metas = [{'id': c['id'], 'page': c.get('page', None), 'text': c['text']} for c in chunks]
    emb = _embed_texts(texts)
    dim = emb.shape[1]

    # Prefer faiss if available
    if faiss is not None:
        index = faiss.IndexFlatL2(dim)
        index.add(emb)
        faiss.write_index(index, index_path + '.faiss')
    elif hnswlib is not None:
        # Build an HNSWLib index using cosine
        p = hnswlib.Index(space='cosine', dim=dim)
        p.init_index(max_elements=len(emb), ef_construction=200, M=16)
        p.add_items(emb, ids=list(range(len(emb))))
        p.set_ef(50)
        p.save_index(index_path + '.hnsw')
    elif NearestNeighbors is not None:
        # fallback: save embeddings and use sklearn NearestNeighbors at query time
        np.save(index_path + '.npy', emb)
    else:
        raise ImportError("No vector index backend available. Install faiss-cpu, hnswlib, or scikit-learn.")

    with open(meta_path, 'wb') as f:
        pickle.dump(metas, f)

def load_vectorstore(index_path: str, meta_path: str):
    if not os.path.exists(meta_path):
        raise FileNotFoundError('Meta file not found')

    index = None
    if os.path.exists(index_path + '.faiss') and faiss is not None:
        index = faiss.read_index(index_path + '.faiss')
    elif os.path.exists(index_path + '.hnsw') and hnswlib is not None:
        p = hnswlib.Index(space='cosine', dim=1)
        p.load_index(index_path + '.hnsw')
        index = p
    elif os.path.exists(index_path + '.npy') and NearestNeighbors is not None:
        emb = np.load(index_path + '.npy')
        nn = NearestNeighbors(metric='cosine')
        nn.fit(emb)
        index = {'nn': nn, 'emb': emb}

    with open(meta_path, 'rb') as f:
        metas = pickle.load(f)

    return index, metas
import os
import pickle
from typing import List
import numpy as np
from sentence_transformers import SentenceTransformer

try:
    import faiss
except Exception:  # pragma: no cover - faiss may not be installed in analysis env
    faiss = None

try:
    import hnswlib
except Exception:
    hnswlib = None

VECTORSTORE_DIR = os.path.join(os.path.dirname(__file__), 'vectorstores')
os.makedirs(VECTORSTORE_DIR, exist_ok=True)

EMBED_MODEL_NAME = 'all-MiniLM-L6-v2'

def _embed_texts(texts: List[str]) -> np.ndarray:
    model = SentenceTransformer(EMBED_MODEL_NAME)
    emb = model.encode(texts, show_progress_bar=False)
    return np.array(emb, dtype='float32')

def build_vectorstore(chunks: List[dict], index_path: str, meta_path: str):
    texts = [c['text'] for c in chunks]
    ids = [c['id'] for c in chunks]
    metas = [{'id': c['id'], 'page': c.get('page', None), 'text': c['text']} for c in chunks]
    emb = _embed_texts(texts)
    dim = emb.shape[1]
    # Prefer faiss if available
    if faiss is not None:
        index = faiss.IndexFlatL2(dim)
        index.add(emb)
        faiss.write_index(index, index_path + '.faiss')
    elif hnswlib is not None:
        # Build an HNSWLib index using cosine (hnswlib uses 'cosine' as space)
        p = hnswlib.Index(space='cosine', dim=dim)
        p.init_index(max_elements=len(emb), ef_construction=200, M=16)
        p.add_items(emb, ids=list(range(len(emb))))
        p.set_ef(50)
        p.save_index(index_path + '.hnsw')
    else:
        raise ImportError("Neither faiss nor hnswlib is available. Install one of them (e.g. `pip install faiss-cpu` or `pip install hnswlib`).")
    with open(meta_path, 'wb') as f:
        pickle.dump(metas, f)

def load_vectorstore(index_path: str, meta_path: str):
    if not os.path.exists(meta_path):
        raise FileNotFoundError('Meta file not found')
    # detect faiss vs hnsw saved file
    if os.path.exists(index_path + '.faiss') and faiss is not None:
        index = faiss.read_index(index_path + '.faiss')
    elif os.path.exists(index_path + '.hnsw') and hnswlib is not None:
        # When loading with hnswlib we won't know dim easily; load_index handles it
        p = hnswlib.Index(space='cosine', dim=1)
        p.load_index(index_path + '.hnsw')
        index = p
    else:
        raise ImportError('No supported index file found or required library missing (faiss/hnswlib).')
    with open(meta_path, 'rb') as f:
        metas = pickle.load(f)
    return index, metas
import os
import pickle
from typing import List
from sentence_transformers import SentenceTransformer
try:
    import faiss
except Exception:  # pragma: no cover - faiss may not be installed in analysis env
    faiss = None
import numpy as np

VECTORSTORE_DIR = os.path.join(os.path.dirname(__file__), 'vectorstores')
os.makedirs(VECTORSTORE_DIR, exist_ok=True)

EMBED_MODEL_NAME = 'all-MiniLM-L6-v2'

def _embed_texts(texts: List[str]) -> np.ndarray:
    model = SentenceTransformer(EMBED_MODEL_NAME)
    emb = model.encode(texts, show_progress_bar=False)
    return np.array(emb, dtype='float32')

def build_vectorstore(chunks: List[dict], index_path: str, meta_path: str):
    texts = [c['text'] for c in chunks]
    ids = [c['id'] for c in chunks]
    metas = [{'id': c['id'], 'page': c.get('page', None), 'text': c['text']} for c in chunks]
    emb = _embed_texts(texts)
    dim = emb.shape[1]

    # Prefer faiss if available
    if faiss is not None:
        index = faiss.IndexFlatL2(dim)
        index.add(emb)
        # write with .faiss suffix
        faiss.write_index(index, index_path + '.faiss')
    elif hnswlib is not None:
        p = hnswlib.Index(space='cosine', dim=dim)
        p.init_index(max_elements=len(emb), ef_construction=200, M=16)
        p.add_items(emb, ids=list(range(len(emb))))
        p.set_ef(50)
        p.save_index(index_path + '.hnsw')
    else:
        # fallback: persist raw embeddings to .npy
        np.save(index_path + '.npy', emb)

    with open(meta_path, 'wb') as f:
        pickle.dump(metas, f)

def load_vectorstore(index_path: str, meta_path: str):
    if not os.path.exists(meta_path):
        raise FileNotFoundError('Meta file not found')

    index = None
    # try faiss
    if os.path.exists(index_path + '.faiss') and faiss is not None:
        index = faiss.read_index(index_path + '.faiss')
    elif os.path.exists(index_path + '.hnsw') and hnswlib is not None:
        p = hnswlib.Index(space='cosine', dim=1)
        p.load_index(index_path + '.hnsw')
        index = p
    elif os.path.exists(index_path + '.npy'):
        emb = np.load(index_path + '.npy')
        if NearestNeighbors is not None:
            nn = NearestNeighbors(metric='cosine')
            nn.fit(emb)
            index = {'nn': nn, 'emb': emb}
        else:
            index = {'emb': emb}

    with open(meta_path, 'rb') as f:
        metas = pickle.load(f)

    return index, metas
