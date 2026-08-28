import fitz


class KnowledgePDFParser:
    def extract(self, content: bytes):
        with fitz.open(stream=content,filetype="pdf") as document:
            return "\n\n".join(f"[Page {page.number+1}]\n{page.get_text('text')}" for page in document)
