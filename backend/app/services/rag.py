"""RAG Service — Document ingestion, text chunking, and FTS5 search."""

import re
from io import BytesIO
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
import anyio
from pypdf import PdfReader
from sqlalchemy import text
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import RAGDocument, RAGChunk


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 100) -> List[str]:
    """Splits text into chunks of roughly chunk_size characters with overlap.
    Preserves word boundaries by searching backwards for spaces/punctuation.
    """
    if not text:
        return []
    chunks = []
    text_len = len(text)
    start = 0
    while start < text_len:
        end = start + chunk_size
        if end >= text_len:
            chunk = text[start:text_len].strip()
            if chunk:
                chunks.append(chunk)
            break
        
        # Search backwards for a space or punctuation to split cleanly
        split_pos = end
        for i in range(end, max(start, end - 50), -1):
            if text[i] in (' ', '\n', '\t', '.', ',', '?', '!'):
                split_pos = i + 1
                break
        
        chunk = text[start:split_pos].strip()
        if chunk:
            chunks.append(chunk)
        
        # Calculate next start index based on overlap
        next_start = split_pos - overlap
        if next_start <= start:
            # Prevent infinite loop in case we can't find a boundary
            next_start = start + chunk_size - overlap
        start = max(next_start, start + 1)
        
    return chunks


def _extract_pdf_pages_sync(file_bytes: bytes) -> List[Dict[str, Any]]:
    """Synchronous CPU-bound PDF text extraction."""
    reader = PdfReader(BytesIO(file_bytes))
    pages_data = []
    for idx, page in enumerate(reader.pages):
        text_content = page.extract_text() or ""
        pages_data.append({
            "page_number": idx + 1,
            "text": text_content
        })
    return pages_data


async def extract_pdf_pages(file_bytes: bytes) -> List[Dict[str, Any]]:
    """Runs CPU-bound PDF extraction in a separate thread pool."""
    return await anyio.to_thread.run_sync(_extract_pdf_pages_sync, file_bytes)


def clean_fts_query(query: str) -> str:
    """Cleans a search query to be compatible with FTS5 MATCH syntax.
    Strips special control characters and joins terms with OR for high recall.
    """
    # Replace non-word/non-whitespace characters with spaces
    clean = re.sub(r'[^\w\s]', ' ', query)
    words = clean.split()
    if not words:
        return ""
    # Use OR to allow soft matches across terms, which ranks documents higher if they have more matching terms
    return " OR ".join(words)


async def ingest_document(
    session: AsyncSession, 
    filename: str, 
    file_bytes: bytes
) -> RAGDocument:
    """Ingests a document (PDF or plaintext/Markdown) into the SQLite database.
    Stores chunks in the relational table and syncs them to the FTS5 virtual table.
    """
    # 1. Create document entry
    doc = RAGDocument(filename=filename, uploaded_at=_utcnow())
    session.add(doc)
    await session.flush()  # Populates doc.id

    is_pdf = filename.lower().endswith(".pdf")
    
    if is_pdf:
        # Extract pages with pdf parser
        pages = await extract_pdf_pages(file_bytes)
        for page_data in pages:
            page_num = page_data["page_number"]
            page_text = page_data["text"]
            chunks = chunk_text(page_text)
            
            for chunk_content in chunks:
                # Add to relational database
                chunk = RAGChunk(
                    document_id=doc.id,
                    content=chunk_content,
                    page_number=page_num
                )
                session.add(chunk)
                await session.flush()  # Populates chunk.id
                
                # Add to FTS5 table
                await session.execute(
                    text("INSERT INTO rag_chunks_fts (chunk_id, content) VALUES (:chunk_id, :content)"),
                    {"chunk_id": chunk.id, "content": chunk_content}
                )
    else:
        # Assume plaintext or markdown
        try:
            text_content = file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text_content = file_bytes.decode("latin-1", errors="ignore")
            
        chunks = chunk_text(text_content)
        for chunk_content in chunks:
            # Add to relational database
            chunk = RAGChunk(
                document_id=doc.id,
                content=chunk_content,
                page_number=None
            )
            session.add(chunk)
            await session.flush()  # Populates chunk.id
            
            # Add to FTS5 table
            await session.execute(
                text("INSERT INTO rag_chunks_fts (chunk_id, content) VALUES (:chunk_id, :content)"),
                {"chunk_id": chunk.id, "content": chunk_content}
            )

    await session.commit()
    await session.refresh(doc)
    return doc


async def search_rag(
    session: AsyncSession, 
    query: str, 
    limit: int = 5
) -> List[Dict[str, Any]]:
    """Searches the FTS5 table using BM25 ranking and joins details from the database."""
    cleaned = clean_fts_query(query)
    if not cleaned:
        return []

    sql = text("""
        SELECT c.id, c.content, c.page_number, d.filename, bm25(rag_chunks_fts) as score
        FROM rag_chunks_fts f
        JOIN rag_chunks c ON f.chunk_id = c.id
        JOIN rag_documents d ON c.document_id = d.id
        WHERE rag_chunks_fts MATCH :query
        ORDER BY score ASC
        LIMIT :limit
    """)

    try:
        result = await session.execute(sql, {"query": cleaned, "limit": limit})
        rows = result.all()
    except Exception as e:
        # Safe fallback if FTS5 syntax fails or has issues
        print(f"[RAG] FTS5 Match failed for '{cleaned}': {e}")
        return []

    return [
        {
            "id": row.id,
            "content": row.content,
            "page_number": row.page_number,
            "filename": row.filename,
            "score": float(row.score)
        }
        for row in rows
    ]
