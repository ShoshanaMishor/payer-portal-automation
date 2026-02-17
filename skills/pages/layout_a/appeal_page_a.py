"""
Appeal Page - Layout A
Handles appeal submission for portals using Layout A structure
"""
from typing import Optional
import base64
import tempfile
from pathlib import Path
import structlog
from ..base_page import BasePage

logger = structlog.get_logger()


class AppealPageA(BasePage):
    """
    Appeal page implementation for Layout A portals.
    
    Layout A characteristics:
    - Claims search in main content area
    - Appeal form with type and reason fields
    - File upload capability
    - Submit button with confirmation
    """
    
    # Selectors for Layout A
    NAV_CLAIMS_LINK = "a[href*='claims'], a:has-text('Claims')"
    CLAIM_SEARCH_INPUT = "#claimId"
    CLAIM_SEARCH_BUTTON = "button:has-text('Search')"
    APPEAL_BUTTON = "button:has-text('File Appeal')"
    APPEAL_TYPE_SELECT = "#appealType"
    APPEAL_REASON_TEXTAREA = "#appealReason"
    FILE_UPLOAD_INPUT = "input[type='file']"
    SUBMIT_APPEAL_BUTTON = "button:has-text('Submit Appeal')"
    CONFIRMATION_MESSAGE = ".confirmation-message"
    CONFIRMATION_ID_ELEMENT = ".confirmation-id"
    
    # Alternative selectors
    ALT_CLAIM_PLACEHOLDER = "Claim ID"
    ALT_REASON_PLACEHOLDER = "Enter reason for appeal"
    
    async def navigate_to_claims(self) -> bool:
        """
        Navigate to claims search page.
        
        Returns:
            True if navigation succeeded, False otherwise
        """
        logger.info("navigating_to_claims_layout_a")
        
        success = await self.wait_and_click(self.NAV_CLAIMS_LINK)
        if not success:
            logger.warning("claims_nav_link_failed_trying_text")
            success = await self.wait_and_click("Claims", use_text=True)
            
            if not success:
                logger.error("claims_navigation_failed")
                await self.discover_selectors("Claims navigation link")
                return False
        
        await self.wait_for_navigation()
        logger.info("claims_navigation_success")
        return True
    
    async def search_claim(self, claim_id: str) -> bool:
        """
        Search for a specific claim.
        
        Args:
            claim_id: Claim identifier to search for
            
        Returns:
            True if claim found, False otherwise
        """
        logger.info("searching_claim_layout_a", claim_id=claim_id)
        
        success = await self.safe_fill(self.CLAIM_SEARCH_INPUT, claim_id)
        if not success:
            logger.warning("claim_search_input_failed_trying_placeholder")
            success = await self.safe_fill(self.ALT_CLAIM_PLACEHOLDER, claim_id, use_placeholder=True)
            if not success:
                logger.error("claim_search_input_not_found")
                await self.discover_selectors("Claim ID search input")
                return False
        
        success = await self.wait_and_click(self.CLAIM_SEARCH_BUTTON)
        if not success:
            logger.warning("claim_search_button_failed")
            success = await self.wait_and_click("Search", use_text=True)
            if not success:
                logger.error("claim_search_button_not_found")
                return False
        
        await self.wait_for_navigation()
        logger.info("claim_search_executed")
        return True
    
    async def initiate_appeal(self) -> bool:
        """
        Click the button to start appeal process.
        
        Returns:
            True if appeal form opened, False otherwise
        """
        logger.info("initiating_appeal_layout_a")
        
        success = await self.wait_and_click(self.APPEAL_BUTTON, timeout=10000)
        if not success:
            logger.warning("appeal_button_failed_trying_alternatives")
            # Try alternative text variations
            for text in ["Appeal", "File Appeal", "Submit Appeal"]:
                success = await self.wait_and_click(text, use_text=True)
                if success:
                    break
            
            if not success:
                logger.error("appeal_initiation_failed")
                await self.discover_selectors("File Appeal button")
                return False
        
        await self.page.wait_for_timeout(1000)  # Wait for form to appear
        logger.info("appeal_form_opened")
        return True
    
    async def fill_appeal_form(
        self,
        appeal_type: str,
        appeal_reason: str,
        attachment_base64: Optional[str] = None,
        attachment_filename: Optional[str] = None
    ) -> bool:
        """
        Fill out the appeal form with self-healing selectors.
        
        Args:
            appeal_type: Type of appeal
            appeal_reason: Detailed reason for appeal
            attachment_base64: Base64-encoded file content (optional)
            attachment_filename: Original filename (optional)
            
        Returns:
            True if form filled successfully, False otherwise
        """
        logger.info("filling_appeal_form_layout_a", appeal_type=appeal_type)
        
        # Select appeal type with smart_action
        success = await self.smart_action(
            selector=self.APPEAL_TYPE_SELECT,
            description="Appeal Type dropdown",
            action_type="select",
            layout_context="main-content",
            value=appeal_type
        )
        
        if not success:
            logger.error("appeal_type_select_failed_after_healing")
            return False
        
        # Fill reason with smart_action
        success = await self.smart_action(
            selector=self.APPEAL_REASON_TEXTAREA,
            description="Appeal Reason textarea",
            action_type="fill",
            layout_context="main-content",
            value=appeal_reason
        )
        
        if not success:
            logger.error("appeal_reason_field_failed_after_healing")
            return False
        
        # Handle file attachment if provided
        if attachment_base64 and attachment_filename:
            success = await self._upload_attachment(attachment_base64, attachment_filename)
            if not success:
                logger.warning("file_attachment_upload_failed")
                # Continue anyway, as attachment might be optional
        
        logger.info("appeal_form_filled_successfully")
        return True
    
    async def _upload_attachment(self, attachment_base64: str, filename: str) -> bool:
        """
        Handle file upload from base64 content.
        
        Args:
            attachment_base64: Base64-encoded file content
            filename: Original filename
            
        Returns:
            True if upload succeeded, False otherwise
        """
        try:
            # Decode base64 and save to temp file
            file_content = base64.b64decode(attachment_base64)
            
            with tempfile.NamedTemporaryFile(delete=False, suffix=Path(filename).suffix) as temp_file:
                temp_file.write(file_content)
                temp_path = temp_file.name
            
            # Upload the file
            success = await self.upload_file(self.FILE_UPLOAD_INPUT, temp_path)
            
            # Clean up temp file
            Path(temp_path).unlink(missing_ok=True)
            
            if success:
                logger.info("attachment_uploaded", filename=filename)
            
            return success
            
        except Exception as e:
            logger.error("attachment_upload_error", error=str(e))
            return False
    
    async def submit_appeal(self, dry_run: bool = False) -> Optional[str]:
        """
        Submit the appeal form.
        
        Args:
            dry_run: If True, skip the final submit click (for testing)
            
        Returns:
            Confirmation ID if successful, None otherwise
        """
        logger.info("submitting_appeal_layout_a", dry_run=dry_run)
        
        if dry_run:
            logger.info("dry_run_mode_skipping_submit_click")
            # Generate simulated confirmation ID
            confirmation_id = f"DRY-RUN-{self.run_id[:8]}"
            logger.info("dry_run_confirmation", confirmation_id=confirmation_id)
            return confirmation_id
        
        # Click submit button
        success = await self.wait_and_click(self.SUBMIT_APPEAL_BUTTON)
        if not success:
            logger.warning("submit_button_failed_trying_alternatives")
            for text in ["Submit", "Submit Appeal", "Confirm"]:
                success = await self.wait_and_click(text, use_text=True)
                if success:
                    break
            
            if not success:
                logger.error("submit_button_not_found")
                await self.discover_selectors("Submit Appeal button")
                return None
        
        # Wait for confirmation
        await self.wait_for_navigation()
        
        # Extract confirmation ID
        confirmation_id = await self._extract_confirmation_id()
        
        if confirmation_id:
            logger.info("appeal_submitted_successfully", confirmation_id=confirmation_id)
        else:
            logger.warning("appeal_submitted_but_no_confirmation_id")
            # Use run ID as fallback
            confirmation_id = f"APPEAL-{self.run_id[:8]}"
        
        return confirmation_id
    
    async def _extract_confirmation_id(self) -> Optional[str]:
        """
        Extract confirmation ID from the confirmation page.
        
        Returns:
            Confirmation ID or None if not found
        """
        try:
            # Try to find confirmation ID element
            conf_id = await self.get_text(self.CONFIRMATION_ID_ELEMENT, timeout=5000)
            if conf_id:
                # Clean up the text (remove labels like "Confirmation ID: ")
                conf_id = conf_id.replace("Confirmation ID:", "").replace("ID:", "").strip()
                return conf_id
            
            # Fallback: look in confirmation message
            conf_message = await self.get_text(self.CONFIRMATION_MESSAGE, timeout=3000)
            if conf_message:
                # Try to extract ID from message using regex
                import re
                match = re.search(r'(?:ID|Number|Reference):\s*([A-Z0-9-]+)', conf_message, re.IGNORECASE)
                if match:
                    return match.group(1)
            
            return None
            
        except Exception as e:
            logger.error("confirmation_id_extraction_error", error=str(e))
            return None
