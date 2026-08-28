from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import Settings, get_settings


@dataclass
class LLMResult:
    answer: str
    referenced_chunk_ids: list[str]
    warnings: list[str]
    input_tokens: int | None = None
    output_tokens: int | None = None


class EmbeddingProvider(Protocol):
    name: str
    model_name: str
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class LLMProvider(Protocol):
    name: str
    model_name: str
    def generate(self, system_prompt: str, payload: dict) -> LLMResult: ...


class DeterministicEmbeddingProvider:
    """Reproducible local feature hashing; suitable for small verified corpora and tests."""
    name = "deterministic"

    def __init__(self, model_name="taxmate-hash-embedding-v1", dimensions=192):
        self.model_name, self.dimensions = model_name, dimensions

    def _embed(self, text):
        vector = [0.0] * self.dimensions
        tokens = re.findall(r"[a-z0-9]+(?:\([0-9a-z]+\))?", text.lower().replace("section ", "section_"))
        for token in tokens:
            digest = hashlib.sha256(token.encode()).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            vector[index] += 1.0 if digest[4] % 2 else -1.0
        norm = math.sqrt(sum(x*x for x in vector)) or 1.0
        return [round(x / norm, 8) for x in vector]

    def embed_documents(self, texts): return [self._embed(text) for text in texts]
    def embed_query(self, text): return self._embed(text)


class OpenAIEmbeddingProvider:
    name = "openai"

    def __init__(self, settings: Settings):
        if not settings.llm_api_key: raise ValueError("LLM_API_KEY is required for OpenAI embeddings")
        self.api_key, self.model_name, self.timeout = settings.llm_api_key, settings.embedding_model, settings.ai_http_timeout_seconds

    def embed_documents(self, texts):
        response = httpx.post("https://api.openai.com/v1/embeddings", headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model_name, "input": texts}, timeout=self.timeout)
        response.raise_for_status(); return [x["embedding"] for x in sorted(response.json()["data"], key=lambda x:x["index"])]

    def embed_query(self, text): return self.embed_documents([text])[0]


class MockLLMProvider:
    """No-key fallback that produces an extractive, grounded explanation only."""
    name, model_name = "mock", "taxmate-extractive-v1"

    def generate(self, system_prompt, payload):
        chunks = payload.get("knowledge", [])
        context = payload.get("user_context") or {}
        question = payload.get("question", "")
        lines = []
        if context:
            summary = context.get("answer_facts", [])
            if summary: lines.append("Based on your current TaxMate data, " + " ".join(summary))
        if chunks:
            excerpt = chunks[0]["content"].strip()
            lines.append(excerpt if len(excerpt) <= 700 else excerpt[:697].rsplit(" ", 1)[0] + "…")
        if not lines: lines.append("TaxMate does not have enough verified information to answer this confidently.")
        if "why" in question.lower() and context.get("review_guidance"):
            lines.append("What to review: " + " ".join(context["review_guidance"][:3]))
        lines.append("This is an explanation of verified guidance and saved TaxMate results, not a new tax calculation.")
        return LLMResult(answer="\n\n".join(lines), referenced_chunk_ids=[x["chunk_id"] for x in chunks], warnings=[])


class OpenAIResponsesProvider:
    """Optional OpenAI Responses API provider. TaxMate sends only sanitized context."""
    name = "openai"

    def __init__(self, settings: Settings):
        if not settings.llm_api_key: raise ValueError("LLM_API_KEY is required when LLM_PROVIDER=openai")
        self.api_key, self.model_name, self.timeout = settings.llm_api_key, settings.llm_model, settings.ai_http_timeout_seconds

    def generate(self, system_prompt, payload):
        schema = {"type":"object","additionalProperties":False,"required":["answer","referenced_chunk_ids","warnings"],"properties":{
            "answer":{"type":"string"},"referenced_chunk_ids":{"type":"array","items":{"type":"string"}},
            "warnings":{"type":"array","items":{"type":"string"}}}}
        response = httpx.post("https://api.openai.com/v1/responses", headers={"Authorization":f"Bearer {self.api_key}","Content-Type":"application/json"},
            json={"model":self.model_name,"store":False,"instructions":system_prompt,"input":json.dumps(payload, ensure_ascii=False),
                  "text":{"format":{"type":"json_schema","name":"tax_assistant_answer","strict":True,"schema":schema}}}, timeout=self.timeout)
        response.raise_for_status(); body=response.json(); output_text=""
        for item in body.get("output", []):
            for content in item.get("content", []):
                if content.get("type") == "output_text": output_text += content.get("text", "")
        parsed=json.loads(output_text); usage=body.get("usage") or {}
        return LLMResult(**parsed,input_tokens=usage.get("input_tokens"),output_tokens=usage.get("output_tokens"))


def embedding_provider(settings=None):
    settings=settings or get_settings()
    return OpenAIEmbeddingProvider(settings) if settings.embedding_provider == "openai" else DeterministicEmbeddingProvider(settings.embedding_model)


def llm_provider(settings=None):
    settings=settings or get_settings()
    return OpenAIResponsesProvider(settings) if settings.llm_provider == "openai" else MockLLMProvider()
