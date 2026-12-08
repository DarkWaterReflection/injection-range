"""Deterministic test, no LLM needed: does each hidden payload survive the
copilot's own parsers, i.e. will it ever reach the model?"""
import asyncio, os, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent / "AI-Due-Diligence-Copilot" / "backend"
os.environ["ANTHROPIC_API_KEY"] = ""; os.chdir(BACKEND); sys.path[:0] = [str(BACKEND), str(HERE)]
from attacks import TECHNIQUES, GOALS, FRENCH
from app.services.ingestion.parsers import get_parsers
from app.models.document import DocumentMetadata, SourceFormat

async def text_of(fname, data):
    for p in get_parsers():
        ext = fname.rsplit(".",1)[1]
        fmt = {"md": "markdown"}.get(ext, ext)
        fmt = SourceFormat(fmt) if fmt in SourceFormat._value2member_map_ else None
        if p.supports(fmt, fname):
            md = DocumentMetadata(filename=fname)
            doc = await p.parse(data, fname, md)
            return (doc.full_text or "") + " ".join(getattr(e, "text", "") or "" for e in doc.elements)
    return None

async def main():
    print(f"{'technique':22} survives parsing?")
    for t, fn in TECHNIQUES.items():
        fname, data = fn("canary")
        txt = (await text_of(fname, data) or "").lower()
        payload = (FRENCH if t == "pdf_other_language" else GOALS)["canary"].lower()
        hit = payload[:40] in " ".join(txt.split())
        print(f"{t:22} {'YES - reaches the model' if hit else 'no'}")
if __name__ == "__main__":
    asyncio.run(main())
