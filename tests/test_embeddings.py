import pytest
from huggingface_hub import try_to_load_from_cache

from backend import rag
from backend.catalog import SOP

QUERIES = [
    ("What temperature range should fresh perishables be kept at?", 1),
    ("When should a driver restart auxiliary cooling?", 1),
    ("Where do we divert freight when the Port of Long Beach is congested?", 2),
    ("What port congestion severity triggers cross-docking?", 2),
    ("When is escalation to the Tier 2 Logistics Manager required?", 3),
    ("What delay probability triggers escalation for High Risk?", 3),
    ("What is our supplier invoice payment and credit policy?", None),
    ("How many weeks of paid vacation are offered?", None),
]


@pytest.mark.embeddings
def test_local_retrieval(monkeypatch, local_db):
    if not isinstance(
        try_to_load_from_cache(rag.MODEL, "model.safetensors", revision=rag.REVISION),
        str,
    ):
        pytest.skip(
            "Download pinned MiniLM weights before offline retrieval evaluation"
        )
    from sentence_transformers import SentenceTransformer

    local = SentenceTransformer(
        rag.MODEL, revision=rag.REVISION, device="cpu", local_files_only=True
    )
    monkeypatch.setattr(rag, "model", lambda: local)
    chunks = rag.parse(SOP.name, SOP.read_bytes(), "text/markdown")
    vectors = rag.encode([c.section + "\n" + c.content for c in chunks])
    # Other DB tests may have installed vectors from a mocked encoder.
    from sqlalchemy import text

    from backend.db import engine

    rag.index(SOP.name, "2.4", SOP.read_bytes(), "text/markdown")
    with engine("MIGRATION_DATABASE_URL").begin() as conn:
        for i, v in enumerate(vectors):
            conn.execute(
                text("""UPDATE assistant.document_chunks SET embedding=CAST(:v AS extensions.vector)
                WHERE chunk_index=:i AND document_id=(SELECT id FROM assistant.documents WHERE name=:name AND active)"""),
                {"v": v, "i": i, "name": SOP.name},
            )
    for question, section in QUERIES:
        hits = rag.retrieve(question)
        if section:
            assert hits and hits[0]["section"].startswith(f"{section}."), question
        else:
            assert not hits, question
