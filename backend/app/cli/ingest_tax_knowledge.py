import argparse
from pathlib import Path

from app.core.database import SessionLocal
from app.knowledge import KnowledgeIngestionService


def main():
    parser=argparse.ArgumentParser(description="Ingest TaxMate's approved tax-knowledge manifest")
    parser.add_argument("--force",action="store_true",help="Rebuild chunks and embeddings even when source text is unchanged")
    args=parser.parse_args()
    manifest=Path(__file__).parents[1]/"knowledge"/"sources"/"verified_sources.json"
    with SessionLocal() as db:
        for result in KnowledgeIngestionService(db).ingest_manifest(manifest,force=args.force):print(result)


if __name__ == "__main__":main()
