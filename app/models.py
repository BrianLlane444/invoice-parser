"""
Pydantic models for the Invoice Parser API.

Defines request/response schemas with validation.
"""

from typing import Optional

from pydantic import BaseModel, Field


class LineItem(BaseModel):
    """A single line item from an invoice."""
    
    description: str = Field(..., description="Description of the item or service")
    quantity: float = Field(..., description="Quantity of items", ge=0)
    unit_price: float = Field(..., description="Price per unit", ge=0)
    total: float = Field(..., description="Total price for this line item", ge=0)
    
    class Config:
        json_schema_extra = {
            "example": {
                "description": "Laptop Stand",
                "quantity": 2,
                "unit_price": 45.50,
                "total": 91.00
            }
        }


class InvoiceResponse(BaseModel):
    """Structured invoice data extracted from a document."""
    
    invoice_number: str = Field(..., description="The invoice number or ID")
    date: str = Field(..., description="Invoice date (YYYY-MM-DD format)")
    vendor_name: str = Field(..., description="Name of the vendor/supplier")
    total_amount: float = Field(..., description="Total amount including tax", ge=0)
    currency: str = Field(default="EUR", description="Currency code (EUR, USD, etc.)")
    line_items: Optional[list[LineItem]] = Field(
        default=None, 
        description="List of line items (if extractable)"
    )
    
    # Additional metadata
    confidence_score: Optional[float] = Field(
        default=None,
        description="Extraction confidence score (0-1)",
        ge=0,
        le=1
    )
    raw_text: Optional[str] = Field(
        default=None,
        description="Raw text extracted from the document (for debugging)"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "invoice_number": "INV-2024-001",
                "date": "2024-03-15",
                "vendor_name": "Tech Supplies GmbH",
                "total_amount": 1250.50,
                "currency": "EUR",
                "line_items": [
                    {
                        "description": "Laptop Stand",
                        "quantity": 2,
                        "unit_price": 45.50,
                        "total": 91.00
                    }
                ],
                "confidence_score": 0.95
            }
        }


class ExtractionError(BaseModel):
    """Error response for failed extractions."""
    
    error: str = Field(..., description="Error message")
    detail: Optional[str] = Field(default=None, description="Detailed error information")
    
    class Config:
        json_schema_extra = {
            "example": {
                "error": "Failed to extract invoice data",
                "detail": "Could not identify invoice number in the document"
            }
        }


class HealthResponse(BaseModel):
    """Health check response."""
    
    status: str = Field(..., description="Service status")
    llm_provider: str = Field(..., description="Configured LLM provider")
    version: str = Field(default="1.0.0", description="API version")
    
    class Config:
        json_schema_extra = {
            "example": {
                "status": "healthy",
                "llm_provider": "anthropic",
                "version": "1.0.0"
            }
        }
