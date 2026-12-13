"""Rebuild the original sample PDF with ReportLab."""
from pathlib import Path
from textwrap import wrap

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
PAGES = [
    ("Light and photosynthesis", "Plants use light energy to make sugars from carbon dioxide and water.", [
        "Leaves contain chlorophyll, which absorbs some of the light reaching the leaf. Photosynthesis uses absorbed light energy to make sugars. The plant can use those sugars as a source of energy or as material for growth.",
        "When light is scarce, increasing light can raise the rate of photosynthesis if the plant has enough water and carbon dioxide. Once another resource limits the rate, adding more light alone may have little effect.",
        "An aquatic plant in dim light releases few oxygen bubbles. If a lamp is moved closer while the water temperature and carbon dioxide supply stay the same, an increase in bubbles can be evidence of faster photosynthesis.",
    ]),
    ("Water, stomata and gas exchange", "Stomata allow gases to move between a leaf and the surrounding air.", [
        "Carbon dioxide enters the leaf through pores called stomata. Water vapor can leave through those same pores. When water is scarce, the plant can close stomata to slow this loss.",
        "Closing stomata conserves water, but it can also reduce the carbon dioxide available for photosynthesis. Even in bright light, a dry plant may make less sugar if its stomata are mostly closed.",
        "A plant moved into a drier room can reduce its water loss by partly closing its stomata. The likely trade-off is less carbon dioxide entering the leaf. Brightening the room does not remove that constraint.",
    ]),
    ("Comparing limiting factors", "A limiting factor is a resource or condition that constrains the current rate.", [
        "The same factor does not limit photosynthesis in every situation. A shaded leaf with plenty of water and carbon dioxide may be limited by light. A well-lit leaf with too little carbon dioxide may instead be limited by carbon dioxide.",
        "To test which resource currently limits the rate, change one candidate factor while keeping the others as constant as possible. A rate increase after adding a resource supports the idea that it was limiting the original rate.",
        "Imagine two identical aquatic plants under equal lamps. Add a source of dissolved carbon dioxide to just one plant and keep the temperature the same. If only that plant releases more oxygen bubbles, the comparison supports carbon dioxide limitation under the original conditions.",
    ]),
]


def main():
    path = ROOT / "static" / "sample-materials" / "light-and-leaves.pdf"
    path.parent.mkdir(parents=True, exist_ok=True)
    c = Canvas(str(path), pagesize=A4, invariant=True)
    c.setTitle("Light & Leaves")
    c.setAuthor("Vidya AI")
    width, height = A4
    for i, (title, description, paragraphs) in enumerate(PAGES, 1):
        c.setFillColor(HexColor("#F8F7F3"))
        c.rect(0, 0, width, height, fill=1, stroke=0)
        c.setStrokeColor(HexColor("#D2A96A"))
        c.setLineWidth(1.5)
        c.line(62, 763, 96, 763)
        c.setFillColor(HexColor("#20332B"))
        c.setFont("Times-Roman", 32)
        c.drawString(62, 708, title)
        c.setFont("Helvetica-Bold", 10.5)
        c.drawString(62, 671, description)
        c.setStrokeColor(HexColor("#D9DCD1"))
        c.line(62, 648, width - 62, 648)
        y = 610
        c.setFont("Helvetica", 12)
        for paragraph in paragraphs:
            for line in wrap(paragraph, 75):
                c.drawString(62, y, line)
                y -= 19
            y -= 22
        c.setStrokeColor(HexColor("#D9DCD1"))
        c.line(62, 99, width - 62, 99)
        c.setFillColor(HexColor("#254D3B"))
        c.setFont("Helvetica-Bold", 9)
        c.drawString(62, 77, "VIDYA AI  /  LIGHT & LEAVES")
        c.drawRightString(width - 62, 77, f"{i} / {len(PAGES)}")
        c.showPage()
    c.save()


if __name__ == "__main__":
    main()
