import hashlib
import io
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock

from pypdf import PdfReader
from sqlalchemy import text

from backend.config import ServiceError, setting
from backend.db import advisory_lock, engine, one, rows

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL_ID = MODEL + "@" + REVISION
MAX_BYTES = 2 * 1024 * 1024
MIMES = {
    ".md": ("text/markdown", "text/plain"),
    ".txt": ("text/plain",),
    ".pdf": ("application/pdf",),
}
_embedding_lock = Lock()


@dataclass(frozen=True)
class Chunk:
    section: str
    page: int | None
    content: str


def parse(name, data, mime):
    suffix = Path(name).suffix.lower()
    if (
        not re.fullmatch(r"[\w .()-]{1,150}", name)
        or mime not in MIMES.get(suffix, ())
        or not 0 < len(data) <= MAX_BYTES
    ):
        raise ServiceError(
            "Use a named UTF-8 Markdown, text or text-based PDF file up to 2 MiB.",
            422,
            "invalid_file",
        )
    try:
        if suffix == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise ValueError
            pdf = PdfReader(io.BytesIO(data), strict=True)
            if pdf.is_encrypted or len(pdf.pages) > 100:
                raise ValueError
            pages = [(i, p.extract_text() or "") for i, p in enumerate(pdf.pages, 1)]
        else:
            pages = [(None, data.decode("utf-8-sig"))]
        if sum(len(s) for _, s in pages) > 250_000:
            raise ValueError
        chunks = []
        for page, body in pages:
            if any(ord(c) < 32 and c not in "\r\n\t" for c in body):
                raise ValueError
            heading, lines = f"Page {page}" if page else "Document", []
            for line in [*body.splitlines(), "# "]:
                match = re.match(r"^#{1,6}\s+(.*)$", line)
                if not match:
                    lines.append(line)
                    continue
                content = "\n".join(lines).strip()
                if content:
                    for start in range(0, len(content), 680):
                        chunks.append(
                            Chunk(heading[:220], page, content[start : start + 760])
                        )
                        if start + 760 >= len(content):
                            break
                heading, lines = match[1].strip(), []
        if not chunks or len(chunks) > 500:
            raise ValueError
        return chunks
    except Exception:
        raise ServiceError(
            "Document could not be read within indexing limits.", 422, "invalid_file"
        ) from None


@lru_cache(maxsize=1)
def model():
    from sentence_transformers import SentenceTransformer

    if setting("EMBEDDING_MODEL", MODEL) != MODEL:
        raise ServiceError("This index requires the configured MiniLM model.")
    try:
        return SentenceTransformer(
            MODEL,
            revision=REVISION,
            device="cpu",
            trust_remote_code=False,
            local_files_only=True,
        )
    except OSError:
        return SentenceTransformer(
            MODEL, revision=REVISION, device="cpu", trust_remote_code=False
        )


def encode(texts):
    import numpy as np

    try:
        with _embedding_lock:
            vectors = model().encode(
                texts, normalize_embeddings=True, show_progress_bar=False, batch_size=16
            )
        if vectors.shape != (len(texts), 384) or not np.isfinite(vectors).all():
            raise ValueError
        return [json.dumps(v.tolist(), separators=(",", ":")) for v in vectors]
    except Exception:
        raise ServiceError(
            "Local MiniLM embeddings unavailable. Verify the pinned model download."
        ) from None


def index(name, version, data, mime, uid=None):
    chunks = parse(name, data, mime)
    digest = hashlib.sha256(data).hexdigest()
    params = dict(n=name, v=version, d=digest, model=MODEL_ID, mime=mime, uid=uid)
    with engine().begin() as conn:
        advisory_lock(conn, "supplychain-document-catalog")
        existing = rows(
            conn,
            "SELECT id,active FROM assistant.documents WHERE content_hash=:d",
            params,
        )
        if existing:
            return {**existing[0], "status": "duplicate"}
        vectors = encode([c.section + "\n" + c.content for c in chunks])
        conn.execute(
            text(
                "UPDATE assistant.documents SET active=false WHERE name=:n AND active"
            ),
            params,
        )
        doc = one(
            conn,
            """INSERT INTO assistant.documents(name,version,content_hash,model,mime_type,created_by)
            VALUES (:n,:v,:d,:model,:mime,:uid) RETURNING id""",
            params,
        )
        conn.execute(
            text("""INSERT INTO assistant.document_chunks(document_id,chunk_index,section,page_number,content,embedding)
            VALUES (:id,:i,:section,:page,:content,CAST(:vector AS extensions.vector))"""),
            [
                dict(
                    id=doc["id"],
                    i=i,
                    section=c.section,
                    page=c.page,
                    content=c.content,
                    vector=vectors[i],
                )
                for i, c in enumerate(chunks)
            ],
        )
    return {**doc, "status": "indexed", "chunks": len(chunks)}


def retrieve(query):
    vector = encode([query])[0]
    threshold = float(setting("RAG_MIN_SIMILARITY", "0.35"))
    if not 0 <= threshold <= 1:
        raise ServiceError("Invalid retrieval similarity threshold.")
    with engine().connect() as conn:
        return rows(
            conn,
            """WITH matches AS (
            SELECT d.name,d.version,d.content_hash,c.id AS chunk_id,c.section,c.page_number,c.content,
                1 - (c.embedding OPERATOR(extensions.<=>) CAST(:v AS extensions.vector)) AS similarity
            FROM assistant.document_chunks c JOIN assistant.documents d ON c.document_id=d.id
            WHERE d.active AND d.model=:model)
            SELECT * FROM matches WHERE similarity >= :threshold ORDER BY similarity DESC,chunk_id LIMIT 3""",
            {"v": vector, "model": MODEL_ID, "threshold": threshold},
        )
