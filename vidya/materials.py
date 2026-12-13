"""Page-aware extraction, chunking and lexical retrieval."""
import hashlib
import io
import math
import re
import threading
from collections import Counter
from contextlib import closing
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageOps

MAX_BYTES = 12 * 1024 * 1024
MAX_PAGES = 120
MAX_CHARS = 500_000
pdf_lock = threading.Lock()
SAMPLE = Path(__file__).resolve().parents[1] / "static" / "sample-materials" / "light-and-leaves.pdf"


class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def normalize(text):
    return " ".join(text.split())


def photo(data, kind):
    try:
        with Image.open(io.BytesIO(data), formats=[kind]) as img:
            if img.width * img.height > 25_000_000:
                raise ValueError
            prepared = ImageOps.exif_transpose(img).convert("RGB")
            prepared.thumbnail((1600, 1600))
            out = io.BytesIO()
            prepared.save(out, "JPEG", quality=84)
            return out.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError):
        raise Problem("This image could not be read. Try a clear JPG or PNG up to 25 megapixels.") from None


def scan_preview(page):
    # Bound memory per page so a scan-heavy PDF can keep every page available.
    scale = min(2, 1500 / max(1, *page.get_size()))
    with closing(page.render(scale=scale)) as bitmap:
        image = bitmap.to_pil().convert("RGB")
    while True:
        out = io.BytesIO()
        image.save(out, "JPEG", quality=83)
        if out.tell() <= 384 * 1024:
            return out.getvalue()
        image = image.reduce(2)


def extract(data, suffix):
    if not data or len(data) > MAX_BYTES:
        raise Problem("Choose a nonempty file under 12 MB.")
    if suffix == ".txt":
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise Problem("Save the text file as UTF-8 and try again.") from None
        if not text.strip() or "\0" in text:
            raise Problem("Add some readable text first.")
        if len(text) > MAX_CHARS:
            raise Problem("Split your notes into files of up to 500,000 characters.")
        return [{"text": text.strip(), "method": "text"}], {}
    if suffix in {".jpg", ".jpeg", ".png"}:
        image = photo(data, "PNG" if suffix == ".png" else "JPEG")
        return [{"text": "", "method": "image"}], {1: image}
    if suffix != ".pdf" or not data.startswith(b"%PDF-"):
        raise Problem("Choose a valid PDF, UTF-8 TXT, JPG or PNG.")
    images: dict[int, bytes] = {}
    pages = []
    total = 0
    with pdf_lock:
        try:
            with pdfium.PdfDocument(data) as pdf:
                if not 0 < len(pdf) <= MAX_PAGES:
                    raise Problem("Choose a PDF with 1 to 120 pages.")
                for i in range(len(pdf)):
                    with closing(pdf[i]) as page:
                        with closing(page.get_textpage()) as layer:
                            text = layer.get_text_bounded().strip()
                        total += len(text)
                        if total > MAX_CHARS:
                            raise Problem("Split the PDF into smaller sections so all pages can be indexed.")
                        pages.append({"text": text, "method": "pdf" if text else "unreadable"})
                        if not text:
                            images[i + 1] = scan_preview(page)
        except pdfium.PdfiumError as error:
            message = "Remove the PDF password and upload again." if "password" in str(error).lower() else "This PDF could not be opened. Export a fresh copy and try again."
            raise Problem(message) from None
    return pages, images


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def passages(pages):
    result = []
    for page, source in enumerate(pages, 1):
        original = source["text"]
        words = list(re.finditer(r"\S+", original))
        for offset in range(0, len(words), 158):
            span = words[offset:offset + 180]
            start, end = span[0].start(), span[-1].end()
            result.append({"id": f"p{page}-{offset // 158 + 1}", "page": page, "start": start,
                           "end": end, "text": normalize(original[start:end]), "method": source["method"]})
            if offset + len(span) == len(words):
                break
    return result


def tokens(text):
    return re.findall(r"[^\W_]{2,}", text.casefold(), flags=re.UNICODE)


def retrieve(chunks, query="", preferred=(), limit=12):
    if len(chunks) <= limit:
        return chunks
    terms = set(tokens(query))
    words = [Counter(tokens(chunk["text"])) for chunk in chunks]
    frequency = Counter(token for counts in words for token in terms.intersection(counts))
    preferred = set(preferred)

    def score(index):
        overlap = sum(math.log(1 + len(chunks) / frequency[token]) * min(3, words[index][token])
                      for token in terms.intersection(words[index]))
        return (chunks[index]["id"] in preferred) * 40 + overlap

    ranked = sorted(range(len(chunks)), key=lambda i: (-score(i), i))[:limit]
    return [chunks[i] for i in sorted(ranked)]
