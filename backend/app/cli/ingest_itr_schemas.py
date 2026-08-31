from app.core.database import SessionLocal
from app.itr_schemas.ingestion import ITRSchemaIngestionService

def main():
    with SessionLocal() as db:
        for result in ITRSchemaIngestionService(db).ingest_manifest():print(result)

if __name__=="__main__":main()
