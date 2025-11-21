import pdfplumber
from typing import List
from langchain_text_splitters import RecursiveCharacterTextSplitter

def extract_text_from_pdf(path: str) -> List[str]:
    """Extract text from each page of a PDF and return list of page texts."""
    pages = []
    with pdfplumber.open(path) as pdf:
        for p in pdf.pages:
            txt = p.extract_text() or ""
            pages.append(txt)
    return pages

def chunk_text(text: str, page: int = 0, chunk_size: int = 1000, chunk_overlap: int = 200):
    """Return list of dicts with 'page', 'text', and 'id' for each chunk."""
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    docs = splitter.split_text(text)
    out = []
    for i, d in enumerate(docs):
        out.append({
            'id': f"page-{page}-chunk-{i}",
            'text': d,
            'page': page,
        })
    return out
