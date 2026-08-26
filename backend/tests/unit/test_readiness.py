from types import SimpleNamespace

from app.models.entities import DocumentType, ProcessingStatus
from app.services.readiness import ReadinessService


def test_readiness_is_deterministic():
    profile = SimpleNamespace(has_ais=True, has_form26as=False)
    document = SimpleNamespace(document_type=DocumentType.FORM_16, processing_status=ProcessingStatus.PROCESSED)
    result = ReadinessService().calculate(profile, [document])
    assert result.score == 80
    assert "does not confirm" in result.disclaimer

