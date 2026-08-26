from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models import TaxProfile
from app.repositories import TaxProfileRepository
from app.schemas import TaxProfileInput


class TaxProfileService:
    def __init__(self, db: Session): self.db, self.repo = db, TaxProfileRepository(db)

    def get(self, user_id: str) -> TaxProfile:
        profile = self.repo.for_user(user_id)
        if not profile: raise AppError("TAX_PROFILE_NOT_FOUND", "Complete your tax profile first.", 404)
        return profile

    def upsert(self, user_id: str, data: TaxProfileInput) -> TaxProfile:
        fy_start, ay_start = int(data.financial_year[:4]), int(data.assessment_year[:4])
        if ay_start != fy_start + 1:
            raise AppError("INVALID_ASSESSMENT_YEAR", "Assessment year must follow the financial year.", 422)
        profile = self.repo.for_user(user_id)
        values = data.model_dump()
        if profile:
            for key, value in values.items(): setattr(profile, key, value)
        else:
            profile = TaxProfile(user_id=user_id, **values); self.db.add(profile)
        self.db.commit(); self.db.refresh(profile)
        return profile

