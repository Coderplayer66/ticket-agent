"""Create a test PDF fixture for extraction tests."""
from reportlab.pdfgen import canvas
from pathlib import Path


def main() -> None:
    fixture_dir = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
    fixture_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = fixture_dir / "test_complaint.pdf"

    c = canvas.Canvas(str(pdf_path))
    c.setFont("Helvetica", 12)
    lines = [
        "Customer Complaint Form",
        "",
        "Account ID: ACC-20240315",
        "Issue: User cannot log in, password reset attempted 3 times.",
        "Date: 2024-03-15 09:00",
        "Priority: High",
        "Contact: test@example.com",
    ]
    y = 750
    for line in lines:
        c.drawString(50, y, line)
        y -= 20
    c.save()
    print(f"Test PDF created: {pdf_path}")


if __name__ == "__main__":
    main()
