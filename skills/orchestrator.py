"""
Payer Orchestrator - Coordinates automation flows
Implements EOB retrieval and Appeal submission business logic
"""
import asyncio
import os
import sys
import uuid
from datetime import date
from typing import Dict, List, Optional, Any
from pathlib import Path
import structlog
from playwright.async_api import async_playwright, Browser, BrowserContext, Page

from .metadata_loader import MetadataLoader, PayerConfig
from .pages.layout_factory import PageFactory

# Fix for Windows asyncio subprocess issue
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

logger = structlog.get_logger()


class PayerOrchestrator:
    """
    Orchestrates end-to-end automation flows for payer portals.
    Manages browser lifecycle, page navigation, and data extraction.
    """
    
    def __init__(self, csv_path: str = "payer_targets.csv"):
        """
        Initialize orchestrator.
        
        Args:
            csv_path: Path to payer configuration CSV
        """
        self.metadata_loader = MetadataLoader(csv_path)
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.playwright = None
        self.run_id: str = ""
        self.artifacts_dir: str = ""
    
    async def _initialize_browser(self, headless: bool = True) -> Page:
        """
        Initialize Playwright browser and create a new page.
        
        Args:
            headless: Run browser in headless mode
            
        Returns:
            Playwright page instance
        """
        logger.info("initializing_browser", headless=headless)
        
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(headless=headless)
        self.context = await self.browser.new_context()
        self.page = await self.context.new_page()
        
        # Set default timeout
        self.page.set_default_timeout(30000)
        
        logger.info("browser_initialized")
        return self.page
    
    async def _cleanup_browser(self):
        """Clean up browser resources."""
        logger.info("cleaning_up_browser")
        
        try:
            if self.page:
                await self.page.close()
            if self.context:
                await self.context.close()
            if self.browser:
                await self.browser.close()
            if self.playwright:
                await self.playwright.stop()
        except Exception as e:
            logger.error("browser_cleanup_error", error=str(e))
        
        logger.info("browser_cleanup_complete")
    
    def _setup_artifacts(self) -> str:
        """
        Create artifacts directory for the current run.
        
        Returns:
            Path to artifacts directory
        """
        self.run_id = f"RUN-{uuid.uuid4().hex[:8].upper()}"
        self.artifacts_dir = f"./artifacts/{self.run_id}"
        
        # Create directory structure
        Path(self.artifacts_dir).mkdir(parents=True, exist_ok=True)
        Path(f"{self.artifacts_dir}/eobs").mkdir(exist_ok=True)
        Path(f"{self.artifacts_dir}/screenshots").mkdir(exist_ok=True)
        Path(f"{self.artifacts_dir}/failures").mkdir(exist_ok=True)
        
        logger.info("artifacts_setup_complete", run_id=self.run_id, path=self.artifacts_dir)
        return self.artifacts_dir
    
    async def execute_eob_retrieval(
        self,
        payer_id: str,
        tax_id: str,
        date_from: date,
        date_to: date,
        download: bool = True,
        force_redownload: bool = False,
        headless: bool = True
    ) -> Dict[str, Any]:
        """
        Execute complete EOB retrieval flow.
        
        Args:
            payer_id: Payer identifier
            tax_id: Provider tax ID
            date_from: Start date for search
            date_to: End date for search
            download: Whether to download PDF files
            force_redownload: Re-download even if file exists
            headless: Run browser in headless mode
            
        Returns:
            Dictionary with runId, status, records, etc.
        """
        logger.info(
            "eob_retrieval_flow_started",
            payer_id=payer_id,
            tax_id=tax_id,
            date_from=str(date_from),
            date_to=str(date_to)
        )
        
        # Setup
        self._setup_artifacts()
        
        try:
            # Validate and get config
            self.metadata_loader.validate_exists(payer_id, tax_id)
            config = self.metadata_loader.get_config(payer_id, tax_id)
            
            # Initialize browser
            page = await self._initialize_browser(headless)
            
            # Navigate to portal
            logger.info("navigating_to_portal", url=config.portal_url)
            await page.goto(config.portal_url)
            
            # Rate limiting delay
            await page.wait_for_timeout(config.min_delay_ms)
            
            # Create page objects using factory
            login_page = PageFactory.create_login_page(page, self.run_id, self.artifacts_dir, config.layout)
            eob_page = PageFactory.create_eob_page(page, self.run_id, self.artifacts_dir, config.layout)
            
            # Execute login
            login_success = await login_page.login(config.username, config.password)
            if not login_success:
                raise Exception("Login failed")
            
            # Navigate to EOB search
            nav_success = await eob_page.navigate_to_eob_search()
            if not nav_success:
                raise Exception("Failed to navigate to EOB search")
            
            # Execute search
            search_success = await eob_page.search_eobs(tax_id, date_from, date_to)
            if not search_success:
                raise Exception("Failed to execute EOB search")
            
            # Extract results
            records = await eob_page.extract_eob_results()
            logger.info("eob_records_extracted", count=len(records))
            
            # Download PDFs if requested
            downloaded_count = 0
            if download and records:
                for idx, record in enumerate(records):
                    eob_id = record["eobId"]
                    
                    # Check if already downloaded (unless force_redownload)
                    pdf_path = f"{self.artifacts_dir}/eobs/{eob_id}.pdf"
                    if not force_redownload and os.path.exists(pdf_path):
                        logger.info("eob_already_downloaded_skipping", eob_id=eob_id)
                        record["pdfPath"] = pdf_path
                        downloaded_count += 1
                        continue
                    
                    # Download PDF
                    file_path = await eob_page.download_eob_pdf(eob_id, idx)
                    if file_path:
                        record["pdfPath"] = file_path
                        downloaded_count += 1
                    
                    # Rate limiting between downloads
                    await page.wait_for_timeout(config.min_delay_ms)
            
            # Prepare response
            response = {
                "runId": self.run_id,
                "status": "success",
                "payerId": payer_id,
                "taxId": tax_id,
                "totalRecords": len(records),
                "downloadedCount": downloaded_count,
                "records": [
                    {
                        "eobId": r["eobId"],
                        "serviceDate": r["serviceDate"],
                        "amount": float(r["amount"]) if r["amount"] else 0.0,
                        "pdfPath": r.get("pdfPath")
                    }
                    for r in records
                ]
            }
            
            logger.info("eob_retrieval_flow_completed", run_id=self.run_id, status="success")
            return response
            
        except Exception as e:
            logger.error("eob_retrieval_flow_error", error=str(e), run_id=self.run_id)
            
            # Take failure screenshot
            if self.page:
                try:
                    screenshot_path = f"{self.artifacts_dir}/failures/eob_flow_error.png"
                    await self.page.screenshot(path=screenshot_path, full_page=True)
                except:
                    pass
            
            return {
                "runId": self.run_id,
                "status": "error",
                "payerId": payer_id,
                "taxId": tax_id,
                "totalRecords": 0,
                "downloadedCount": 0,
                "records": [],
                "errorMessage": str(e)
            }
            
        finally:
            await self._cleanup_browser()
    
    async def execute_appeal_submission(
        self,
        payer_id: str,
        tax_id: str,
        claim_id: str,
        appeal_type: str,
        appeal_reason: str,
        attachment_base64: Optional[str] = None,
        attachment_filename: Optional[str] = None,
        submit: bool = True,
        headless: bool = True
    ) -> Dict[str, Any]:
        """
        Execute complete appeal submission flow.
        
        Args:
            payer_id: Payer identifier
            tax_id: Provider tax ID
            claim_id: Claim identifier
            appeal_type: Type of appeal
            appeal_reason: Detailed reason for appeal
            attachment_base64: Base64-encoded file attachment
            attachment_filename: Original filename
            submit: If False, performs dry-run without final submission
            headless: Run browser in headless mode
            
        Returns:
            Dictionary with runId, status, confirmationId, etc.
        """
        logger.info(
            "appeal_submission_flow_started",
            payer_id=payer_id,
            tax_id=tax_id,
            claim_id=claim_id,
            appeal_type=appeal_type,
            dry_run=not submit
        )
        
        # Setup
        self._setup_artifacts()
        
        try:
            # Validate and get config
            self.metadata_loader.validate_exists(payer_id, tax_id)
            config = self.metadata_loader.get_config(payer_id, tax_id)
            
            # Initialize browser
            page = await self._initialize_browser(headless)
            
            # Navigate to portal
            logger.info("navigating_to_portal", url=config.portal_url)
            await page.goto(config.portal_url)
            
            # Rate limiting delay
            await page.wait_for_timeout(config.min_delay_ms)
            
            # Create page objects using factory
            login_page = PageFactory.create_login_page(page, self.run_id, self.artifacts_dir, config.layout)
            appeal_page = PageFactory.create_appeal_page(page, self.run_id, self.artifacts_dir, config.layout)
            
            # Execute login
            login_success = await login_page.login(config.username, config.password)
            if not login_success:
                raise Exception("Login failed")
            
            # Navigate to claims
            nav_success = await appeal_page.navigate_to_claims()
            if not nav_success:
                raise Exception("Failed to navigate to claims")
            
            # Search for claim
            search_success = await appeal_page.search_claim(claim_id)
            if not search_success:
                raise Exception(f"Failed to find claim: {claim_id}")
            
            # Initiate appeal
            appeal_init_success = await appeal_page.initiate_appeal()
            if not appeal_init_success:
                raise Exception("Failed to initiate appeal")
            
            # Fill appeal form
            form_success = await appeal_page.fill_appeal_form(
                appeal_type=appeal_type,
                appeal_reason=appeal_reason,
                attachment_base64=attachment_base64,
                attachment_filename=attachment_filename
            )
            if not form_success:
                raise Exception("Failed to fill appeal form")
            
            # Submit appeal (or perform dry-run)
            confirmation_id = await appeal_page.submit_appeal(dry_run=not submit)
            
            # Prepare response
            response = {
                "runId": self.run_id,
                "status": "dry-run" if not submit else "success",
                "payerId": payer_id,
                "taxId": tax_id,
                "claimId": claim_id,
                "confirmationId": confirmation_id,
                "isDryRun": not submit
            }
            
            logger.info("appeal_submission_flow_completed", run_id=self.run_id, status=response["status"])
            return response
            
        except Exception as e:
            logger.error("appeal_submission_flow_error", error=str(e), run_id=self.run_id)
            
            # Take failure screenshot
            if self.page:
                try:
                    screenshot_path = f"{self.artifacts_dir}/failures/appeal_flow_error.png"
                    await self.page.screenshot(path=screenshot_path, full_page=True)
                except:
                    pass
            
            return {
                "runId": self.run_id,
                "status": "error",
                "payerId": payer_id,
                "taxId": tax_id,
                "claimId": claim_id,
                "confirmationId": None,
                "isDryRun": not submit,
                "errorMessage": str(e)
            }
            
        finally:
            await self._cleanup_browser()
