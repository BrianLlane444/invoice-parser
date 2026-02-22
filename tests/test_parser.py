"""
Tests for the Invoice Parser API.

pytest tests/ -v
"""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Set test environment variables before importing app
os.environ.setdefault("LLM_PROVIDER", "anthropic")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")

from app.main import app
from app.models import InvoiceResponse, LineItem


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def client():
    """Create a test client for the FastAPI app."""
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def sample_invoice_path():
    """Path to sample invoice for testing."""
    return Path(__file__).parent.parent / "samples" / "sample_invoice.png"


# =============================================================================
# Health Check Tests
# =============================================================================

class TestHealthEndpoint:
    """Tests for the health check endpoint."""
    
    def test_health_returns_200(self, client):
        """Health endpoint should return 200 OK."""
        response = client.get("/health")
        assert response.status_code == 200
    
    def test_health_returns_status(self, client):
        """Health endpoint should return status field."""
        response = client.get("/health")
        data = response.json()
        assert "status" in data
        assert data["status"] == "healthy"
    
    def test_health_returns_provider(self, client):
        """Health endpoint should return configured LLM provider."""
        response = client.get("/health")
        data = response.json()
        assert "llm_provider" in data


# =============================================================================
# Root Endpoint Tests
# =============================================================================

class TestRootEndpoint:
    """Tests for the root endpoint."""
    
    def test_root_returns_200(self, client):
        """Root endpoint should return 200 OK."""
        response = client.get("/")
        assert response.status_code == 200
    
    def test_root_returns_api_info(self, client):
        """Root endpoint should return API information."""
        response = client.get("/")
        data = response.json()
        assert "name" in data
        assert "version" in data


# =============================================================================
# Extract Endpoint Tests
# =============================================================================

class TestExtractEndpoint:
    """Tests for the invoice extraction endpoint."""
    
    def test_extract_rejects_non_image(self, client):
        """Extract endpoint should reject non-image files."""
        response = client.post(
            "/extract",
            files={"file": ("test.txt", b"not an image", "text/plain")}
        )
        assert response.status_code == 400
    
    def test_extract_rejects_empty_file(self, client):
        """Extract endpoint should reject empty files."""
        response = client.post(
            "/extract",
            files={"file": ("empty.png", b"", "image/png")}
        )
        assert response.status_code == 400
    
    def test_extract_requires_file(self, client):
        """Extract endpoint should require a file."""
        response = client.post("/extract")
        assert response.status_code == 422  # Validation error


# =============================================================================
# Model Tests
# =============================================================================

class TestModels:
    """Tests for Pydantic models."""
    
    def test_line_item_creation(self):
        """LineItem model should accept valid data."""
        item = LineItem(
            description="Test Item",
            quantity=2.0,
            unit_price=10.0,
            total=20.0
        )
        assert item.description == "Test Item"
        assert item.total == 20.0
    
    def test_invoice_response_creation(self):
        """InvoiceResponse model should accept valid data."""
        response = InvoiceResponse(
            invoice_number="INV-001",
            date="2024-01-15",
            vendor_name="Test Vendor",
            total_amount=100.0,
            currency="EUR"
        )
        assert response.invoice_number == "INV-001"
        assert response.currency == "EUR"
    
    def test_invoice_response_with_line_items(self):
        """InvoiceResponse should handle line items."""
        items = [
            LineItem(description="Item 1", quantity=1, unit_price=50, total=50),
            LineItem(description="Item 2", quantity=2, unit_price=25, total=50),
        ]
        response = InvoiceResponse(
            invoice_number="INV-002",
            date="2024-01-15",
            vendor_name="Test Vendor",
            total_amount=100.0,
            currency="EUR",
            line_items=items
        )
        assert len(response.line_items) == 2


# =============================================================================
# Integration Tests (require API key)
# =============================================================================

@pytest.mark.skipif(
    os.getenv("ANTHROPIC_API_KEY", "test-key") == "test-key",
    reason="Requires real API key"
)
class TestIntegration:
    """Integration tests that require a real API key."""
    
    def test_extract_sample_invoice(self, client, sample_invoice_path):
        """Test extraction with a real sample invoice."""
        if not sample_invoice_path.exists():
            pytest.skip("Sample invoice not found")
        
        with open(sample_invoice_path, "rb") as f:
            response = client.post(
                "/extract",
                files={"file": ("invoice.png", f, "image/png")}
            )
        
        assert response.status_code == 200
        data = response.json()
        assert "invoice_number" in data
        assert "total_amount" in data
