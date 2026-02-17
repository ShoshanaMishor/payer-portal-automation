"""
EOB Page - Layout A
Handles EOB search and retrieval for portals using Layout A structure
"""
from typing import List, Dict, Optional
from datetime import date
import structlog
from ..base_page import BasePage

logger = structlog.get_logger()


class EOBPageA(BasePage):
    """
    EOB page implementation for Layout A portals.
    
    Layout A characteristics:
    - EOB search form in main-content container
    - Tax ID and date range inputs
    - Results displayed in a standard HTML table
    - Download links for each EOB
    """
    
    # Selectors for Layout A
    NAV_EOB_LINK = "a[href*='eob'], a:has-text('EOB')"
    TAX_ID_INPUT = "#taxId"
    DATE_FROM_INPUT = "#dateFrom"
    DATE_TO_INPUT = "#dateTo"
    SEARCH_BUTTON = "button:has-text('Search')"
    RESULTS_TABLE = "table.eob-results"
    RESULTS_ROWS = "tbody tr"
    DOWNLOAD_LINK = "a.download-pdf"
    NO_RESULTS_MESSAGE = ".no-results"
    
    # Alternative selectors
    ALT_TAX_ID_PLACEHOLDER = "Tax ID"
    ALT_SEARCH_BUTTON = "button[type='submit']"
    
    async def navigate_to_eob_search(self) -> bool:
        """
        Navigate to EOB search page from anywhere in the portal.
        
        Returns:
            True if navigation succeeded, False otherwise
        """
        logger.info("navigating_to_eob_search_layout_a")
        
        success = await self.wait_and_click(self.NAV_EOB_LINK)
        if not success:
            logger.warning("navigation_link_not_found_trying_text_based")
            success = await self.wait_and_click("EOB", use_text=True)
            
            if not success:
                logger.error("eob_navigation_failed")
                await self.discover_selectors("EOB navigation link")
                return False
        
        await self.wait_for_navigation()
        logger.info("eob_search_navigation_success")
        return True
    
    async def search_eobs(self, tax_id: str, date_from: date, date_to: date) -> bool:
        """
        Perform EOB search with given parameters using self-healing selectors.
        
        Args:
            tax_id: Provider tax ID
            date_from: Start date for search
            date_to: End date for search
            
        Returns:
            True if search executed successfully, False otherwise
        """
        logger.info("executing_eob_search_layout_a", tax_id=tax_id, date_from=str(date_from), date_to=str(date_to))
        
        # Fill Tax ID with smart_action
        success = await self.smart_action(
            selector=self.TAX_ID_INPUT,
            description="Tax ID input field",
            action_type="fill",
            layout_context="main-content",
            value=tax_id
        )
        
        if not success:
            logger.error("tax_id_input_failed_after_healing")
            return False
        
        # Fill date range
        success = await self.smart_action(
            selector=self.DATE_FROM_INPUT,
            description="From Date input field",
            action_type="fill",
            layout_context="main-content",
            value=date_from.strftime("%Y-%m-%d")
        )
        
        if not success:
            logger.warning("date_from_input_healing_failed_trying_alternative_format")
            # Try alternative date format
            success = await self.safe_fill(self.DATE_FROM_INPUT, date_from.strftime("%m/%d/%Y"))
        
        success = await self.smart_action(
            selector=self.DATE_TO_INPUT,
            description="To Date input field",
            action_type="fill",
            layout_context="main-content",
            value=date_to.strftime("%Y-%m-%d")
        )
        
        if not success:
            logger.warning("date_to_input_healing_failed_trying_alternative_format")
            success = await self.safe_fill(self.DATE_TO_INPUT, date_to.strftime("%m/%d/%Y"))
        
        # Click search button with smart_action
        success = await self.smart_action(
            selector=self.SEARCH_BUTTON,
            description="Search button",
            action_type="click",
            layout_context="main-content"
        )
        
        if not success:
            logger.error("search_button_failed_after_healing")
            return False
        
        # Wait for results to load
        await self.wait_for_navigation()
        logger.info("eob_search_executed")
        return True
    
    async def extract_eob_results(self) -> List[Dict[str, str]]:
        """
        Extract EOB records from the results table.
        
        Returns:
            List of EOB records with eobId, serviceDate, and amount
        """
        logger.info("extracting_eob_results_layout_a")
        
        # Check for no results message
        no_results = await self.get_text(self.NO_RESULTS_MESSAGE, timeout=2000)
        if no_results:
            logger.info("no_eob_results_found")
            return []
        
        # Extract table data
        table_data = await self.get_table_data(self.RESULTS_TABLE, self.RESULTS_ROWS)
        
        if not table_data:
            logger.warning("no_table_data_extracted_attempting_manual_extraction")
            # Fallback: try manual extraction
            table_data = await self._manual_table_extraction()
        
        # Normalize column names (handle variations)
        normalized_results = []
        for row in table_data:
            normalized = {
                "eobId": row.get("EOB ID") or row.get("ID") or row.get("eobId") or "",
                "serviceDate": row.get("Service Date") or row.get("Date") or row.get("serviceDate") or "",
                "amount": row.get("Amount") or row.get("Total") or row.get("amount") or "0.00"
            }
            
            # Clean amount (remove $ and commas)
            normalized["amount"] = normalized["amount"].replace("$", "").replace(",", "").strip()
            
            if normalized["eobId"]:  # Only include rows with an EOB ID
                normalized_results.append(normalized)
        
        logger.info("eob_results_extracted", count=len(normalized_results))
        return normalized_results
    
    async def _manual_table_extraction(self) -> List[Dict[str, str]]:
        """Fallback method for manual table extraction when standard method fails."""
        try:
            rows = await self.page.locator(f"{self.RESULTS_TABLE} {self.RESULTS_ROWS}").all()
            results = []
            
            for row in rows:
                cells = await row.locator("td").all_text_contents()
                if len(cells) >= 3:
                    results.append({
                        "EOB ID": cells[0].strip(),
                        "Service Date": cells[1].strip(),
                        "Amount": cells[2].strip()
                    })
            
            return results
        except Exception as e:
            logger.error("manual_extraction_failed", error=str(e))
            return []
    
    async def download_eob_pdf(self, eob_id: str, row_index: int) -> Optional[str]:
        """
        Download PDF for a specific EOB.
        
        Args:
            eob_id: EOB identifier
            row_index: Zero-based index of the row in the results table
            
        Returns:
            Path to downloaded file or None if failed
        """
        logger.info("downloading_eob_pdf_layout_a", eob_id=eob_id, row_index=row_index)
        
        try:
            # Construct selector for the download link in the specific row
            download_selector = f"{self.RESULTS_TABLE} {self.RESULTS_ROWS}:nth-child({row_index + 1}) {self.DOWNLOAD_LINK}"
            
            filename = f"{eob_id}.pdf"
            file_path = await self.download_file(download_selector, filename)
            
            if file_path:
                logger.info("eob_pdf_downloaded", eob_id=eob_id, path=file_path)
            else:
                logger.error("eob_pdf_download_failed", eob_id=eob_id)
            
            return file_path
            
        except Exception as e:
            logger.error("eob_download_error", eob_id=eob_id, error=str(e))
            return None
