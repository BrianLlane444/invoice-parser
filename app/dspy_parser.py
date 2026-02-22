"""
DSPy-based invoice parsing logic.

This module implements the core extraction logic using DSPy's declarative
approach to programming language models.

Key concepts:
- Signatures: Define input/output structure declaratively
- Modules: Wrap signatures with execution strategies (Predict, ChainOfThought)
- The framework handles prompt construction and output parsing automatically
"""

import base64
import json
import logging
import re
from pathlib import Path
from typing import Optional

import dspy

from app.config import get_settings
from app.models import InvoiceResponse, LineItem

logger = logging.getLogger(__name__)


# =============================================================================
# DSPy Signatures
# =============================================================================

class InvoiceExtraction(dspy.Signature):
    """
    Extract structured information from an invoice document.
    
    The invoice may be in German or English. Handle both languages appropriately.
    Convert dates to YYYY-MM-DD format regardless of input format.
    Convert numbers from German format (1.234,56) to standard format (1234.56).
    """
    
    # Input: the invoice image
    invoice_image: dspy.Image = dspy.InputField(
        desc="Image of an invoice document (PNG format)"
    )
    
    # Output fields
    invoice_number: str = dspy.OutputField(
        desc="The invoice number or document ID (e.g., 'INV-2024-001', 'RE-2025-08-451')"
    )
    date: str = dspy.OutputField(
        desc="Invoice date in YYYY-MM-DD format (convert from any format)"
    )
    vendor_name: str = dspy.OutputField(
        desc="Name of the vendor/supplier company"
    )
    total_amount: float = dspy.OutputField(
        desc="Total amount including tax as a decimal number (e.g., 1234.56)"
    )
    currency: str = dspy.OutputField(
        desc="Currency code (EUR, USD, etc.). Default to EUR for German invoices."
    )
    line_items_json: str = dspy.OutputField(
        desc='Line items as JSON array: [{"description": "...", "quantity": 1.0, "unit_price": 10.0, "total": 10.0}]. Return "[]" if no line items found.'
    )


class InvoiceExtractionWithReasoning(dspy.Signature):
    """
    Extract structured information from an invoice document with step-by-step reasoning.
    
    First analyze the document structure, identify key fields, then extract values.
    Handle German and English invoices. Convert dates to YYYY-MM-DD format.
    Convert German number format (1.234,56) to standard format (1234.56).
    """
    
    invoice_image: dspy.Image = dspy.InputField(
        desc="Image of an invoice document"
    )
    
    reasoning: str = dspy.OutputField(
        desc="Step-by-step reasoning about the document structure and field locations"
    )
    invoice_number: str = dspy.OutputField(
        desc="The invoice number or document ID"
    )
    date: str = dspy.OutputField(
        desc="Invoice date in YYYY-MM-DD format"
    )
    vendor_name: str = dspy.OutputField(
        desc="Name of the vendor/supplier company"
    )
    total_amount: float = dspy.OutputField(
        desc="Total amount including tax as a decimal number"
    )
    currency: str = dspy.OutputField(
        desc="Currency code (EUR, USD, etc.)"
    )
    line_items_json: str = dspy.OutputField(
        desc='Line items as JSON array. Return "[]" if none found.'
    )


# =============================================================================
# DSPy Module
# =============================================================================

class InvoiceParser(dspy.Module):
    """
    DSPy module for extracting structured data from invoice images.
    
    Uses ChainOfThought for better reasoning about complex invoice layouts.
    Falls back to basic Predict if reasoning fails.
    """
    
    def __init__(self, use_reasoning: bool = True):
        """
        Initialize the invoice parser.
        
        Args:
            use_reasoning: If True, use ChainOfThought for step-by-step reasoning.
                          This is more accurate but slightly slower.
        """
        super().__init__()
        
        if use_reasoning:
            # ChainOfThought adds reasoning before answering - better for complex documents
            self.extractor = dspy.ChainOfThought(InvoiceExtractionWithReasoning)
        else:
            # Basic prediction - faster but may miss nuances
            self.extractor = dspy.Predict(InvoiceExtraction)
        
        self.use_reasoning = use_reasoning
    
    def forward(self, invoice_image: dspy.Image) -> dspy.Prediction:
        """
        Extract invoice data from an image.
        
        Args:
            invoice_image: DSPy Image object containing the invoice
            
        Returns:
            DSPy Prediction with extracted fields
        """
        return self.extractor(invoice_image=invoice_image)


# =============================================================================
# Helper Functions
# =============================================================================

def parse_line_items(line_items_json: str) -> Optional[list[LineItem]]:
    """
    Parse line items JSON string into Pydantic models.
    
    Handles variations in LLM output format:
    - quantity as number or string with unit ("150 Stk.")
    - total vs total_price key names
    """
    if not line_items_json or line_items_json.strip() in ["[]", "", "null", "None"]:
        return None
    
    try:
        # Clean up the JSON string
        cleaned = line_items_json.strip()
        
        # Handle potential markdown code blocks
        if cleaned.startswith("```"):
            cleaned = re.sub(r"```json?\s*", "", cleaned)
            cleaned = re.sub(r"```\s*$", "", cleaned)
        
        items_data = json.loads(cleaned)
        
        if not isinstance(items_data, list):
            logger.warning(f"Line items is not a list: {type(items_data)}")
            return None
        
        line_items = []
        for item in items_data:
            try:
                # Extract quantity - handle "150 Stk." format
                quantity_raw = item.get("quantity", 0)
                if isinstance(quantity_raw, str):
                    # Extract number from string like "150 Stk." or "10 Std"
                    match = re.search(r"[\d.,]+", quantity_raw)
                    quantity = float(match.group().replace(",", ".")) if match else 0
                else:
                    quantity = float(quantity_raw)
                
                # Extract unit_price
                # Extract unit_price - handle both "unit_price" and "rate" keys
                unit_price = item.get("unit_price") or item.get("rate") or 0
                unit_price = float(unit_price)
                
                # Extract total - handle both "total" and "total_price" keys
                total = item.get("total") or item.get("total_price") or 0
                total = float(total)
                
                line_items.append(LineItem(
                    description=str(item.get("description", "")),
                    quantity=quantity,
                    unit_price=unit_price,
                    total=total
                ))
            except (ValueError, TypeError) as e:
                logger.warning(f"Failed to parse line item {item}: {e}")
                continue
        
        return line_items if line_items else None
        
    except json.JSONDecodeError as e:
        logger.warning(f"Failed to parse line items JSON: {e}")
        return None


def load_image_as_dspy_image(image_path: str | Path) -> dspy.Image:
    """
    Load an image file and convert to DSPy Image format.
    
    Args:
        image_path: Path to the image file
        
    Returns:
        DSPy Image object
    """
    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Image not found: {path}")
    
    return dspy.Image.from_file(str(path))


def detect_image_type(image_bytes: bytes) -> str:
    """
    Detect the actual image type from file bytes (magic bytes).
    
    Args:
        image_bytes: Raw image bytes
        
    Returns:
        MIME type string
    """
    # Check magic bytes at the start of the file
    if image_bytes[:8] == b'\x89PNG\r\n\x1a\n':
        return "image/png"
    elif image_bytes[:2] == b'\xff\xd8':
        return "image/jpeg"
    elif image_bytes[:6] in (b'GIF87a', b'GIF89a'):
        return "image/gif"
    elif image_bytes[:4] == b'RIFF' and image_bytes[8:12] == b'WEBP':
        return "image/webp"
    else:
        # Default to PNG, but log a warning
        logger.warning("Could not detect image type from bytes, defaulting to PNG")
        return "image/png"


def load_image_from_bytes(image_bytes: bytes, media_type: str = "image/png") -> dspy.Image:
    """
    Create a DSPy Image from raw bytes.
    
    Args:
        image_bytes: Raw image bytes
        media_type: MIME type of the image (will be auto-detected)
        
    Returns:
        DSPy Image object
    """
    # Auto-detect the actual image type from bytes
    actual_media_type = detect_image_type(image_bytes)
    
    if actual_media_type != media_type:
        logger.info(f"Image type detected as {actual_media_type} (was labeled as {media_type})")
    
    # Encode to base64
    base64_data = base64.b64encode(image_bytes).decode("utf-8")
    
    # Create data URL with the CORRECT media type
    data_url = f"data:{actual_media_type};base64,{base64_data}"
    
    return dspy.Image.from_url(data_url)


# =============================================================================
# Main Parser Class (High-Level Interface)
# =============================================================================

class InvoiceParserService:
    """
    High-level service for invoice parsing.
    
    Handles LLM configuration, image loading, and result formatting.
    """
    
    def __init__(self):
        """Initialize the parser service with configured LLM."""
        self.settings = get_settings()
        self._configure_llm()
        self.parser = InvoiceParser(use_reasoning=True)
    
    def _configure_llm(self) -> None:
        """Configure DSPy with the appropriate LLM backend."""
        settings = self.settings
        
        if settings.llm_provider == "anthropic":
            if not settings.anthropic_api_key:
                raise ValueError("ANTHROPIC_API_KEY is required")
            
            lm = dspy.LM(
                f"anthropic/{settings.anthropic_model}",
                api_key=settings.anthropic_api_key,
                max_tokens=4096
            )
            
        elif settings.llm_provider == "openai":
            if not settings.openai_api_key:
                raise ValueError("OPENAI_API_KEY is required")
            
            lm = dspy.LM(
                f"openai/{settings.openai_model}",
                api_key=settings.openai_api_key,
                max_tokens=4096
            )
            
        elif settings.llm_provider == "ollama":
            lm = dspy.LM(
                f"ollama_chat/{settings.ollama_model}",
                api_base=settings.ollama_base_url,
                max_tokens=4096
            )
            
        else:
            raise ValueError(f"Unknown LLM provider: {settings.llm_provider}")
        
        dspy.configure(lm=lm)
        logger.info(f"Configured DSPy with {settings.llm_provider} provider")
    
    def parse_invoice(self, image_bytes: bytes, media_type: str = "image/png") -> InvoiceResponse:
        """
        Parse an invoice image and return structured data.
        
        Args:
            image_bytes: Raw image bytes
            media_type: MIME type of the image
            
        Returns:
            InvoiceResponse with extracted data
            
        Raises:
            ValueError: If extraction fails
        """
        # Convert bytes to DSPy Image
        invoice_image = load_image_from_bytes(image_bytes, media_type)
        
        # Run extraction
        logger.info("Starting invoice extraction...")
        result = self.parser(invoice_image=invoice_image)
        logger.info("Extraction complete")
        
        # Debug: log raw line_items_json from LLM
        logger.info(f"Raw line_items_json: {repr(result.line_items_json)}")
        
        # Parse line items
        line_items = parse_line_items(result.line_items_json)
        
        # Build response
        response = InvoiceResponse(
            invoice_number=result.invoice_number,
            date=result.date,
            vendor_name=result.vendor_name,
            total_amount=float(result.total_amount),
            currency=result.currency,
            line_items=line_items,
        )
        
        return response
    
    def parse_invoice_from_file(self, file_path: str | Path) -> InvoiceResponse:
        """
        Parse an invoice from a file path.
        
        Args:
            file_path: Path to the invoice image
            
        Returns:
            InvoiceResponse with extracted data
        """
        path = Path(file_path)
        image_bytes = path.read_bytes()
        
        # Determine media type from extension
        extension = path.suffix.lower()
        media_types = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".gif": "image/gif",
            ".webp": "image/webp",
        }
        media_type = media_types.get(extension, "image/png")
        
        return self.parse_invoice(image_bytes, media_type)


# =============================================================================
# Module initialization
# =============================================================================

# Lazy initialization of the parser service
_parser_service: Optional[InvoiceParserService] = None


def get_parser_service() -> InvoiceParserService:
    """Get or create the parser service singleton."""
    global _parser_service
    if _parser_service is None:
        _parser_service = InvoiceParserService()
    return _parser_service