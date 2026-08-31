import hashlib,json
from datetime import datetime
from pathlib import Path
from sqlalchemy import select,update

from app.core.exceptions import AppError
from app.core.logging import log_event
from app.models import ITRFormType,ITRSchemaArtifact,ITRSchemaSource

class ITRSchemaIngestionService:
    def __init__(self,db):self.db=db
    @staticmethod
    def _assert_safe_refs(value):
        if isinstance(value,dict):
            for key,item in value.items():
                if key=="$ref" and isinstance(item,str) and not item.startswith("#/"):raise AppError("ITR_SCHEMA_UNSAFE_REFERENCE","Remote schema references are not allowed.",422)
                ITRSchemaIngestionService._assert_safe_refs(item)
        elif isinstance(value,list):
            for item in value:ITRSchemaIngestionService._assert_safe_refs(item)
    def ingest_manifest(self,manifest_path=None):
        base=Path(__file__).resolve().parent;path=Path(manifest_path) if manifest_path else base/"schema_manifest.json";manifest=json.loads(path.read_text(encoding="utf-8"));return [self.ingest(item,path.parent) for item in manifest["schemas"]]
    def ingest(self,item,base):
        if item["assessment_year"]!="2026-27" or item["form_type"] not in {"ITR-1","ITR-2"}:raise AppError("ITR_SCHEMA_NOT_AVAILABLE","Only approved AY 2026-27 ITR-1/ITR-2 schemas may be ingested.",422)
        raw=(base/item["artifact_path"]).read_bytes();digest=hashlib.sha256(raw).hexdigest()
        if digest!=item["expected_sha256"]:raise AppError("ITR_SCHEMA_VERSION_MISMATCH","Official schema artifact hash does not match the controlled manifest.",422)
        schema=json.loads(raw.decode("utf-8-sig"));self._assert_safe_refs(schema)
        existing=self.db.scalar(select(ITRSchemaSource).where(ITRSchemaSource.assessment_year==item["assessment_year"],ITRSchemaSource.form_type==ITRFormType(item["form_type"]),ITRSchemaSource.content_hash==digest))
        if existing:
            if not existing.is_active:self.db.execute(update(ITRSchemaSource).where(ITRSchemaSource.assessment_year==item["assessment_year"],ITRSchemaSource.form_type==ITRFormType(item["form_type"])).values(is_active=False));existing.is_active=True;self.db.commit()
            return {"source_id":existing.id,"status":"unchanged","form_type":item["form_type"],"schema_version":existing.schema_version,"content_hash":digest}
        self.db.execute(update(ITRSchemaSource).where(ITRSchemaSource.assessment_year==item["assessment_year"],ITRSchemaSource.form_type==ITRFormType(item["form_type"]),ITRSchemaSource.is_active.is_(True)).values(is_active=False))
        source=ITRSchemaSource(assessment_year=item["assessment_year"],form_type=ITRFormType(item["form_type"]),title=item["title"],authority=item["authority"],source_url=item["source_url"],schema_version=item["schema_version"],retrieved_at=datetime.fromisoformat(item["retrieved_at"]),verified_at=datetime.fromisoformat(item["verified_at"]),content_hash=digest,is_active=True,metadata_json={"artifact_name":item["artifact_name"],"schema_dialect":schema.get("$schema")})
        self.db.add(source);self.db.flush();self.db.add(ITRSchemaArtifact(schema_source_id=source.id,artifact_type="json_schema",artifact_name=item["artifact_name"],raw_schema_json=schema,normalized_schema_json=schema,content_hash=digest,processing_status="processed"));self.db.commit();log_event("itr_schema_source_ingested",schema_source_id=source.id,form_type=item["form_type"],schema_version=item["schema_version"])
        return {"source_id":source.id,"status":"ingested","form_type":item["form_type"],"schema_version":item["schema_version"],"content_hash":digest}
