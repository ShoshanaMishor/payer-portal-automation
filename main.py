"""
Payer Portal Automation - FastAPI Server
Provides endpoints for EOB retrieval and Appeal submission
"""
import asyncio
import sys
import uuid
from datetime import date
from typing import List, Optional, Literal
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field
import structlog

from skills.orchestrator import PayerOrchestrator

# Fix for Windows asyncio subprocess issue
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

# Initialize logger
logger = structlog.get_logger()

# Initialize FastAPI app
app = FastAPI(
    title="Payer Portal Automation API",
    description="API for automating EOB retrieval and Appeal submissions",
    version="1.0.0"
)

# ============================================================================
# Pydantic Models - Request/Response Schemas
# ============================================================================

class EOBRetrievalRequest(BaseModel):
    """Request model for EOB retrieval endpoint"""
    payerId: str = Field(..., description="Payer identifier from CSV")
    taxId: str = Field(..., description="Provider Tax ID")
    dateFrom: date = Field(..., description="Start date for EOB search (YYYY-MM-DD)")
    dateTo: date = Field(..., description="End date for EOB search (YYYY-MM-DD)")
    download: bool = Field(default=True, description="Whether to download PDF files")
    forceRedownload: bool = Field(default=False, description="Re-download even if EOB exists in current run")
    headless: bool = Field(default=True, description="Run browser in headless mode")

    class Config:
        json_schema_extra = {
            "example": {
                "payerId": "PAYER_001",
                "taxId": "12-3456789",
                "dateFrom": "2025-11-01",
                "dateTo": "2026-01-31",
                "download": True,
                "forceRedownload": False,
                "headless": True
            }
        }


class EOBRecord(BaseModel):
    """Individual EOB record in the response"""
    eobId: str = Field(..., description="Unique EOB identifier")
    serviceDate: str = Field(..., description="Date of service")
    amount: float = Field(..., description="EOB amount")
    pdfPath: Optional[str] = Field(None, description="Local path to downloaded PDF")


class EOBRetrievalResponse(BaseModel):
    """Response model for EOB retrieval endpoint"""
    runId: str = Field(..., description="Unique identifier for this execution run")
    status: Literal["success", "partial", "error"] = Field(..., description="Overall execution status")
    payerId: str
    taxId: str
    totalRecords: int = Field(..., description="Total number of EOB records found")
    downloadedCount: int = Field(..., description="Number of PDFs successfully downloaded")
    records: List[EOBRecord] = Field(default_factory=list, description="List of EOB records")
    errorMessage: Optional[str] = Field(None, description="Error details if status is error")


class AppealSubmissionRequest(BaseModel):
    """Request model for appeal submission endpoint"""
    payerId: str = Field(..., description="Payer identifier from CSV")
    taxId: str = Field(..., description="Provider Tax ID")
    claimId: str = Field(..., description="Claim identifier to appeal")
    appealType: str = Field(..., description="Type of appeal (e.g., 'Clinical Review', 'Payment Dispute')")
    appealReason: str = Field(..., description="Detailed reason for the appeal")
    attachmentBase64: Optional[str] = Field(None, description="Base64-encoded file attachment")
    attachmentFilename: Optional[str] = Field(None, description="Original filename of attachment")
    submit: bool = Field(default=True, description="If false, performs dry-run without clicking final submit")
    headless: bool = Field(default=True, description="Run browser in headless mode")

    class Config:
        json_schema_extra = {
            "example": {
                "payerId": "PAYER_001",
                "taxId": "12-3456789",
                "claimId": "CLM-2024-001234",
                "appealType": "Clinical Review",
                "appealReason": "Medical necessity documentation was not considered",
                "submit": False,
                "headless": True
            }
        }


class AppealSubmissionResponse(BaseModel):
    """Response model for appeal submission endpoint"""
    runId: str = Field(..., description="Unique identifier for this execution run")
    status: Literal["success", "error", "dry-run"] = Field(..., description="Submission status")
    payerId: str
    taxId: str
    claimId: str
    confirmationId: Optional[str] = Field(None, description="Portal confirmation ID (if submitted)")
    isDryRun: bool = Field(..., description="Whether this was a dry run")
    errorMessage: Optional[str] = Field(None, description="Error details if status is error")


# ============================================================================
# API Endpoints
# ============================================================================

@app.get("/", tags=["Health"])
async def root():
    """Health check endpoint"""
    return {
        "service": "Payer Portal Automation API",
        "status": "operational",
        "version": "1.0.0"
    }


@app.post(
    "/api/payer/eobs",
    response_model=EOBRetrievalResponse,
    status_code=status.HTTP_200_OK,
    tags=["EOB Operations"]
)
async def retrieve_eobs(request: EOBRetrievalRequest):
    """
    Retrieve EOB records from a payer portal.
    
    This endpoint:
    1. Loads payer credentials from payer_targets.csv
    2. Launches browser and logs into the portal
    3. Navigates to EOB search section
    4. Retrieves EOB records for the specified date range
    5. Optionally downloads PDF files
    6. Returns structured data with download artifacts
    """
    logger.info("eob_retrieval_request", payload=request.dict())
    
    orchestrator = PayerOrchestrator()
    
    try:
        result = await orchestrator.execute_eob_retrieval(
            payer_id=request.payerId,
            tax_id=request.taxId,
            date_from=request.dateFrom,
            date_to=request.dateTo,
            download=request.download,
            force_redownload=request.forceRedownload,
            headless=request.headless
        )
        
        logger.info("eob_retrieval_success", run_id=result["runId"], total_records=result["totalRecords"])
        return EOBRetrievalResponse(**result)
        
    except ValueError as e:
        logger.error("eob_retrieval_validation_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error("eob_retrieval_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve EOBs: {str(e)}"
        )


@app.post(
    "/api/payer/submit-appeal",
    response_model=AppealSubmissionResponse,
    status_code=status.HTTP_200_OK,
    tags=["Appeal Operations"]
)
async def submit_appeal(request: AppealSubmissionRequest):
    """
    Submit an appeal for a claim on a payer portal.
    
    This endpoint:
    1. Loads payer credentials from payer_targets.csv
    2. Launches browser and logs into the portal
    3. Searches for the specified claim
    4. Fills out the appeal form with provided details
    5. Optionally uploads attachments
    6. Submits the appeal (unless dry-run mode is enabled)
    7. Returns confirmation ID
    """
    logger.info("appeal_submission_request", payload=request.dict(exclude={"attachmentBase64"}))
    
    orchestrator = PayerOrchestrator()
    
    try:
        result = await orchestrator.execute_appeal_submission(
            payer_id=request.payerId,
            tax_id=request.taxId,
            claim_id=request.claimId,
            appeal_type=request.appealType,
            appeal_reason=request.appealReason,
            attachment_base64=request.attachmentBase64,
            attachment_filename=request.attachmentFilename,
            submit=request.submit,
            headless=request.headless
        )
        
        logger.info("appeal_submission_success", run_id=result["runId"], status=result["status"])
        return AppealSubmissionResponse(**result)
        
    except ValueError as e:
        logger.error("appeal_submission_validation_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error("appeal_submission_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to submit appeal: {str(e)}"
        )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
