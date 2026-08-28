from html.parser import HTMLParser


class _TextExtractor(HTMLParser):
    def __init__(self): super().__init__();self.parts=[];self.ignored=0
    def handle_starttag(self,tag,attrs):
        if tag in {"script","style","noscript"}:self.ignored+=1
        elif tag in {"h1","h2","h3","h4","p","li","tr","br"}:self.parts.append("\n")
    def handle_endtag(self,tag):
        if tag in {"script","style","noscript"}:self.ignored=max(0,self.ignored-1)
        elif tag in {"h1","h2","h3","h4","p","li","tr"}:self.parts.append("\n")
    def handle_data(self,data):
        if not self.ignored:self.parts.append(data)


class KnowledgeHTMLParser:
    def extract(self, content: bytes | str):
        parser=_TextExtractor();parser.feed(content.decode("utf-8","replace") if isinstance(content,bytes) else content)
        return "\n".join(line.strip() for line in "".join(parser.parts).splitlines() if line.strip())
