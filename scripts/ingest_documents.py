from backend.catalog import SOP
from backend.rag import index
from scripts.cli import run


def ingest():
    return index(SOP.name, "2.4", SOP.read_bytes(), "text/markdown")


if __name__ == "__main__":
    run(ingest)
