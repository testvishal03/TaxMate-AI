from abc import ABC, abstractmethod
from pathlib import Path
from typing import BinaryIO


class DocumentStorage(ABC):
    @abstractmethod
    def save(self, stored_filename: str, content: bytes) -> Path: ...
    @abstractmethod
    def delete(self, stored_filename: str) -> None: ...
    @abstractmethod
    def open(self, stored_filename: str) -> BinaryIO: ...


class LocalDocumentStorage(DocumentStorage):
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, filename: str) -> Path:
        path = (self.root / Path(filename).name).resolve()
        if path.parent != self.root:
            raise ValueError("Unsafe storage path")
        return path

    def save(self, stored_filename: str, content: bytes) -> Path:
        path = self._safe_path(stored_filename)
        path.write_bytes(content)
        return path

    def delete(self, stored_filename: str) -> None:
        path = self._safe_path(stored_filename)
        if path.exists(): path.unlink()

    def open(self, stored_filename: str) -> BinaryIO:
        return self._safe_path(stored_filename).open("rb")

