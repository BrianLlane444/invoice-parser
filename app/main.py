"""
Invoice Parser API - FastAPI Application

A RESTful API for extracting structured data from invoice images
using the DSPy framework for LLM-based extraction.
"""

import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.dspy_parser import get_parser_service, InvoiceParserService
from app.models import ExtractionError, HealthResponse, InvoiceResponse

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# =============================================================================
# Application Lifecycle
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan handler.
    
    Initializes the parser service on startup and handles cleanup on shutdown.
    """
    # Startup
    logger.info("Starting Invoice Parser API...")
    settings = get_settings()
    logger.info(f"LLM Provider: {settings.llm_provider}")
    
    # Validate configuration
    try:
        settings.validate_provider_config()
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        raise
    
    # Initialize parser service (this configures DSPy)
    try:
        _ = get_parser_service()
        logger.info("Parser service initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize parser service: {e}")
        raise
    
    yield  # Application runs here
    
    # Shutdown
    logger.info("Shutting down Invoice Parser API...")


# =============================================================================
# FastAPI Application
# =============================================================================

app = FastAPI(
    title="Invoice Parser API",
    description="""
    Extract structured data from invoice images using AI.
    
    ## Features
    - Upload invoice images (PNG format)
    - Extract key fields: invoice number, date, vendor, total amount
    - Optional line item extraction
    - Supports German and English invoices
    
    ## Tech Stack
    - **DSPy**: Declarative LLM programming framework
    - **Claude/GPT/Ollama**: Configurable LLM backend
    - **FastAPI**: Modern Python web framework
    """,
    version="1.0.0",
    lifespan=lifespan,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# API Endpoints
# =============================================================================

@app.get("/", tags=["Root"])
async def root():
    """Root endpoint with API information."""
    return {
        "name": "Invoice Parser API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health"
    }


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check():
    """
    Health check endpoint.
    
    Returns the service status and configured LLM provider.
    """
    settings = get_settings()
    return HealthResponse(
        status="healthy",
        llm_provider=settings.llm_provider,
        version="1.0.0"
    )


@app.post(
    "/extract",
    response_model=InvoiceResponse,
    responses={
        400: {"model": ExtractionError, "description": "Invalid input"},
        422: {"model": ExtractionError, "description": "Validation error"},
        500: {"model": ExtractionError, "description": "Extraction failed"},
    },
    tags=["Extraction"],
    summary="Extract invoice data from an image",
    description="""
    Upload an invoice image and extract structured data.
    
    **Supported formats:** PNG (as specified in requirements)
    
    **Extracted fields:**
    - Invoice number
    - Date (converted to YYYY-MM-DD)
    - Vendor name
    - Total amount
    - Currency
    - Line items (optional)
    
    **Handles:**
    - German and English invoices
    - German number format (1.234,56)
    - Various date formats
    """
)
async def extract_invoice(
    file: Annotated[UploadFile, File(description="Invoice image file (PNG format)")]
) -> InvoiceResponse:
    """
    Extract structured data from an uploaded invoice image.
    
    Args:
        file: The invoice image file (PNG format)
        
    Returns:
        Extracted invoice data as structured JSON
        
    Raises:
        HTTPException: If file validation or extraction fails
    """
    settings = get_settings()
    
    # Validate file type
    if not file.content_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not determine file type"
        )
    
    allowed_types = ["image/png", "image/jpeg", "image/jpg"]
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file type: {file.content_type}. Allowed: {allowed_types}"
        )
    
    # Read file content
    try:
        content = await file.read()
    except Exception as e:
        logger.error(f"Failed to read uploaded file: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to read uploaded file"
        )
    
    # Check file size
    max_size = settings.get_max_file_size_bytes()
    if len(content) > max_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too large. Maximum size: {settings.max_file_size_mb}MB"
        )
    
    # Check file is not empty
    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty"
        )
    
    # Extract invoice data
    try:
        parser_service = get_parser_service()
        result = parser_service.parse_invoice(content, file.content_type)
        logger.info(f"Successfully extracted invoice: {result.invoice_number}")
        return result
        
    except ValueError as e:
        logger.error(f"Extraction validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Extraction failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to extract invoice data: {str(e)}"
        )


# =============================================================================
# Error Handlers
# =============================================================================

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc: HTTPException):
    """Custom handler for HTTP exceptions."""
    return JSONResponse(
        status_code=exc.status_code,
        content=ExtractionError(
            error=exc.detail if isinstance(exc.detail, str) else "Request failed",
            detail=str(exc.detail) if not isinstance(exc.detail, str) else None
        ).model_dump()
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc: Exception):
    """Catch-all handler for unexpected exceptions."""
    logger.error(f"Unexpected error: {exc}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ExtractionError(
            error="Internal server error",
            detail="An unexpected error occurred. Please try again."
        ).model_dump()
    )


# =============================================================================
# Run directly for development
# =============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
