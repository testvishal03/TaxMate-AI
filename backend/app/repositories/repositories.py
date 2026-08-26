from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, RefreshToken, TaxProfile, User


class UserRepository:
    def __init__(self, db: Session): self.db = db
    def by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(User.email == email.lower()))
    def by_id(self, user_id: str) -> User | None: return self.db.get(User, user_id)
    def add(self, user: User) -> User: self.db.add(user); self.db.flush(); return user


class RefreshTokenRepository:
    def __init__(self, db: Session): self.db = db
    def by_hash(self, token_hash: str) -> RefreshToken | None:
        return self.db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    def add(self, token: RefreshToken) -> RefreshToken: self.db.add(token); self.db.flush(); return token


class TaxProfileRepository:
    def __init__(self, db: Session): self.db = db
    def for_user(self, user_id: str) -> TaxProfile | None:
        return self.db.scalar(select(TaxProfile).where(TaxProfile.user_id == user_id))


class DocumentRepository:
    def __init__(self, db: Session): self.db = db
    def owned(self, document_id: str, user_id: str) -> Document | None:
        return self.db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user_id))
    def for_user(self, user_id: str) -> list[Document]:
        return list(self.db.scalars(select(Document).where(Document.user_id == user_id).order_by(Document.uploaded_at.desc())))

