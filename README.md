# Invoice Parser API

A FastAPI application that extracts structured data from invoice images using the **DSPy framework** for declarative LLM programming.

## Overview

This application accepts invoice images (PNG format) and extracts key information using AI:
- Invoice number
- Date (normalized to YYYY-MM-DD)
- Vendor/supplier name
- Total amount
- Currency
- Line items (descriptions, quantities, prices)

**Supports:** German and English invoices with automatic number format conversion.

---

## Architecture


FastAPI application = { /extract endpoint(pydantic validation) ----> DSPy Parse module(signatures) -----> Calude (Vision Analysis) }


### DSPy Design Decisions

**Why DSPy instead of raw prompts?**

DSPy provides a declarative approach to LLM programming:

1. **Signatures** define what we want (inputs/outputs) without specifying how
2. **Modules** (Predict, ChainOfThought) handle the execution strategy
3. The framework automatically constructs prompts and parses outputs

```python
# Traditional approach: Manual prompt engineering
prompt = f"Extract invoice number from: {text}..."

# DSPy approach: Declarative specification
class InvoiceExtraction(dspy.Signature):
    invoice_image: dspy.Image = dspy.InputField()
    invoice_number: str = dspy.OutputField(desc="The invoice number")
```

**Signature Design:**

- `InvoiceExtraction`: Basic extraction with typed output fields
- `InvoiceExtractionWithReasoning`: Adds step-by-step reasoning for complex invoices

I chose `ChainOfThought` over basic `Predict` because:
- Invoice layouts vary significantly
- Reasoning helps identify where fields are located
- Better accuracy on edge cases (German number formats, various date formats)

---

## Quick Start

### Prerequisites

- Python 3.11+
- An LLM API key (Anthropic Claude recommended) OR Ollama installed locally

### Installation

1. **Clone the repository:**
```bash
git clone https://github.com/BrianLlane444/invoice-parser.git
cd invoice-parser
```

2. **Create virtual environment:**
```bash
python -m venv venv
source venv/bin/activate 
```

3. **Install dependencies:**
```bash
pip install -r requirements.txt
```

4. **Configure environment:**
```bash
cp .env.example .env
# Edit .env and add your API key
```

5. **Run the application:**
```bash
uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`

---

## Docker Deployment

### Using Docker Compose (Recommended)

```bash
# Build and run
docker-compose up --build

# Run in background
docker-compose up -d

# View logs
docker-compose logs -f
```

### Using Docker directly

```bash
# Build
docker build -t invoice-parser .

# Run
docker run -p 8000:8000 -e ANTHROPIC_API_KEY=your-key invoice-parser
```

---

## Usage Guide

### API Documentation

Once running, visit:
- **Swagger UI:** http://localhost:8000/docs
- **ReDoc:** http://localhost:8000/redoc

### Extract Invoice Data

**Using curl:**
```bash
curl -X POST "http://localhost:8000/extract" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@samples/Invoice1.png"
```

**Using Python:**
```python
import requests

with open("invoice.png", "rb") as f:
    response = requests.post(
        "http://localhost:8000/extract",
        files={"file": ("invoice.png", f, "image/png")}
    )

print(response.json())
```

### Example Response

```json
{
  "invoice_number": "RE-2025-08-451",
  "date": "2025-08-26",
  "vendor_name": "Präzisionstechnik Schmitt GmbH",
  "total_amount": 35396.55,
  "currency": "EUR",
  "line_items": [
    {
      "description": "Ventilblock, hydraulisch, Typ HV-4 für Actros-Baureihe",
      "quantity": 150.0,
      "unit_price": 185.50,
      "total": 27825.00
    },
    {
      "description": "Dichtungssatz, hochdruckfest, für Ventilblock HV-4",
      "quantity": 150.0,
      "unit_price": 12.80,
      "total": 1920.00
    }
  ]
}
```

### Health Check

```bash
curl http://localhost:8000/health
```

---

## ⚙️ Configuration

Configure via environment variables or `.env` file:

| Variable | Description | Default |
|----------|-------------|---------|
| `LLM_PROVIDER` | LLM backend: `anthropic`, `openai`, `ollama` | `anthropic` |
| `ANTHROPIC_API_KEY` | Anthropic API key (required for Claude) | - |
| `ANTHROPIC_MODEL` | Claude model to use | `claude-sonnet-4-20250514` |
| `OPENAI_API_KEY` | OpenAI API key (required for GPT) | - |
| `OPENAI_MODEL` | OpenAI model to use | `gpt-4o-mini (cheap)` |
| `OLLAMA_BASE_URL` | Ollama server URL | `http://localhost:11434` |
| `OLLAMA_MODEL` | Ollama model to use | `llava` |
| `MAX_FILE_SIZE_MB` | Maximum upload size | `10` |

---

## Testing

### Automated Tests

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=app

# Run specific test class
pytest tests/test_parser.py::TestHealthEndpoint -v
```

### Manual Testing Results

Tested against all 6 invoices provided through Swagger


### Edge Cases Handled

During testing, several edge cases were discovered and resolved:

1. **Image format mismatch**: Files with `.png` extension that were actually JPEGs → Implemented automatic detection from file bytes
2. **Inconsistent LLM keys**: `total_price` vs `total`, `rate` vs `unit_price` → Parser handles both
3. **Quantity as string**: `"150 Stk."` → Regex extraction of numeric value
4. **German number format**: `35.396,55` → LLM converts to standard format

For detailed edge case documentation, see [TESTING.md](TESTING.md).

---

## Project Structure

```
invoice-parser/
├── app/
│   ├── __init__.py
│   ├── main.py          # FastAPI application & endpoints
│   ├── models.py        # Pydantic request/response models
│   ├── dspy_parser.py   # DSPy signatures & extraction logic
│   └── config.py        # Settings management
├── samples/             # Test invoices (6 files)
│   ├── Invoice1.png
│   ├── Invoice2.png
│   ├── Invoice3.png
│   ├── AB1.png
│   ├── AB2.png
│   └── AB3.png
├── tests/
│   └── test_parser.py
├── README.md
├── TESTING.md           # Detailed test documentation
├── requirements.txt
├── .env.example
├── .gitignore
├── Dockerfile
└── docker-compose.yml
```

---

## Assumptions & Limitations

### Assumptions

1. **Single-page invoices:** Current implementation handles one image = one invoice
2. **PNG format:** As specified in requirements (JPEG also supported)
3. **Standard invoice layouts:** Expects typical invoice structure with header, line items, totals
4. **Latin alphabet:** Optimized for German/English text

### Limitations

1. **Multi-page documents:** Not supported in current version
2. **Handwritten invoices:** May have reduced accuracy
3. **Very low resolution:** Images should be readable quality
4. **Rate limits:** Depends on LLM provider limits
5. **Cost:** API calls incur costs (Claude Haiku: ~$0.001/invoice)

### Future Improvements

- [ ] Multi-page PDF support
- [ ] Batch processing endpoint
- [ ] Confidence scores per field
- [ ] DSPy optimizer for improved accuracy
- [ ] Caching for repeated documents

---

## Technical Details

### Dependencies

- **FastAPI:** Modern async web framework
- **DSPy:** Declarative LLM programming
- **Pydantic:** Data validation
- **Pillow:** Image processing
- **uvicorn:** ASGI server

### Error Handling

The API returns structured errors:

```json
{
  "error": "Failed to extract invoice data",
  "detail": "Could not identify invoice number in the document"
}
```

HTTP Status Codes:
- `200`: Successful extraction
- `400`: Invalid input (wrong file type, empty file)
- `422`: Validation error
- `500`: Extraction failed

---

## License

MIT License - see LICENSE file for details.

---

