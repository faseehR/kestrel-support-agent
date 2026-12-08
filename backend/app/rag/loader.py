"""Load knowledge-base documents and split them into chunks with metadata.

Supported formats: .md, .txt, .pdf (PDF needs `pypdf`).

Chunking strategy: split Markdown by "## " section headings first (a section usually answers one
question), then split long sections by paragraph into chunks of at most ~`max_chars`. Each chunk
keeps its document title, section heading and category, so answers can cite a precise source.
"""
import hashlib
import re
from dataclasses import asdict, dataclass
from pathlib import Path

SUPPORTED_SUFFIXES = {".md", ".txt", ".pdf"}


@dataclass
class Chunk:
    id: str
    doc_id: str
    title: str
    section: str
    category: str
    text: str

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def search_text(self) -> str:
        # Include title + section so a heading like "Warranty periods" helps retrieval.
        return f"{self.title}. {self.section}. {self.text}"


def _parse_front_matter(raw: str) -> tuple[dict[str, str], str]:
    meta: dict[str, str] = {}
    if raw.startswith("---"):
        end = raw.find("\n---", 3)
        if end != -1:
            for line in raw[3:end].strip().splitlines():
                if ":" in line:
                    key, value = line.split(":", 1)
                    meta[key.strip()] = value.strip()
            raw = raw[end + 4:]
    return meta, raw


def _clean(text: str) -> str:
    text = re.sub(r"^>\s?.*$", "", text, flags=re.MULTILINE)  # drop "> synthetic content" notes
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _read_text(path: Path) -> str:
    if path.suffix == ".pdf":
        from pypdf import PdfReader  # imported lazily: only needed for PDFs

        return "\n\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
    return path.read_text(encoding="utf-8")


def _split_long(text: str, max_chars: int) -> list[str]:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    pieces: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if current and len(current) + len(paragraph) + 2 > max_chars:
            pieces.append(current)
            current = paragraph
        else:
            current = f"{current}\n\n{paragraph}" if current else paragraph
    if current:
        pieces.append(current)
    return pieces


def chunk_document(doc_id: str, raw: str, max_chars: int = 900) -> list[Chunk]:
    meta, body = _parse_front_matter(raw)
    title = meta.get("title") or doc_id.replace("-", " ").title()
    category = meta.get("category", "general")
    body = re.sub(r"^# .*$", "", body, count=1, flags=re.MULTILINE)  # drop the H1 (title is in metadata)

    sections: list[tuple[str, str]] = []
    current_heading, buffer = "Overview", []
    for line in body.splitlines():
        if line.startswith("## "):
            if buffer:
                sections.append((current_heading, "\n".join(buffer)))
            current_heading, buffer = line[3:].strip(), []
        else:
            buffer.append(line)
    if buffer:
        sections.append((current_heading, "\n".join(buffer)))

    chunks: list[Chunk] = []
    for heading, text in sections:
        cleaned = _clean(text)
        if not cleaned:
            continue
        for index, piece in enumerate(_split_long(cleaned, max_chars)):
            digest = hashlib.sha1(f"{doc_id}|{heading}|{index}".encode()).hexdigest()[:12]
            chunks.append(Chunk(id=f"{doc_id}:{digest}", doc_id=doc_id, title=title, section=heading,
                                category=category, text=piece))
    return chunks


def load_knowledge_base(directory: str | Path) -> list[Chunk]:
    directory = Path(directory)
    if not directory.is_dir():
        raise FileNotFoundError(f"Knowledge base directory not found: {directory}")
    chunks: list[Chunk] = []
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() in SUPPORTED_SUFFIXES and path.is_file():
            chunks.extend(chunk_document(path.stem, _read_text(path)))
    return chunks
