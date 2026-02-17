"""
EOB Page - Layout B
Handles EOB search and retrieval for portals using Layout B structure
"""
from typing import List, Dict, Optional
from datetime import date
import structlog
from ..base_page import BasePage

logger = structlog.get_logger()


class EOBPageB(BasePage):
    """
    EOB page implementation for Layout B portals.
    
    Layout B characteristics:
    - EOB search inside modal or form-wrapper
    - Different table structure with data attributes
    - Alternative download mechanism
    """
    
    # Selectors for Layout B
    NAV_EOB_LINK = "nav a[href*='eob'], nav .menu-item:has-text('EOB')"
    FORM_WRAPPER = ".form-wrapper"
    TAX_ID_INPUT = ".form-wrapper input[data-field='taxId']"
    DATE_FROM_INPUT = ".form-wrapper input[data-field='dateFrom']"
    DATE_TO_INPUT = ".form-wrapper input[data-field='dateTo']"
    SEARCH_BUTTON = ".form-wrapper button.btn-search"
    RESULTS_CONTAINER = ".results-container"
    RESULTS_TABLE = ".results-container table.data-grid"
    RESULTS_ROWS = "tbody tr"
    DOWNLOAD_BUTTON = "button[data-action='download']"
    NO_RESULTS_MESSAGE = ".results-container .empty-state"
    
    # Alternative selectors
    ALT_TAX_ID_NAME = "taxId"
    ALT_SEARCH_BUTTON = ".btn-primary:has-text('Search')"
    
    async def navigate_to_eob_search(self) -> bool:
        """
        Navigate to EOB search page from anywhere in the portal.
        
        Returns:
            True if navigation succeeded, False otherwise
        """
        logger.info("navigating_to_eob_search_layout_b")
        
        success = await self.wait_and_click(self.NAV_EOB_LINK)
        if not success:
            logger.warning("navigation_link_not_found_trying_text_based")
            success = await self.wait_and_click("EOB", use_text=True)
            
            if not success:
                logger.error("eob_navigation_failed")
                await self.discover_selectors("EOB navigation link")
                return False
        
        await self.wait_for_navigation()
        
        # Wait for form wrapper to appear
        try:
            await self.page.locator(self.FORM_WRAPPER).wait_for(state="visible", timeout=5000)
        except Exception:
            logger.warning("form_wrapper_not_immediately_visible")
        
        logger.info("eob_search_navigation_success")
        return True
    
    async def search_eobs(self, tax_id: str, date_from: date, date_to: date) -> bool:
        """
        Perform EOB search with given parameters.
        
        Args:
            tax_id: Provider tax ID
            date_from: Start date for search
            date_to: End date for search
            
        Returns:
            True if search executed successfully, False otherwise
        """
        logger.info("executing_eob_search_layout_b", tax_id=tax_id, date_from=str(date_from), date_to=str(date_to))
        
        # Fill Tax ID
        success = await self.safe_fill(self.TAX_ID_INPUT, tax_id)
        if not success:
            logger.warning("tax_id_input_failed_trying_name_attribute")
            # Try by name attribute
            tax_input = self.page.locator(f"input[name='{self.ALT_TAX_ID_NAME}']")
            try:
                await tax_input.fill(tax_id)
                success = True
            except Exception:
                logger.error("tax_id_input_not_found")
                await self.discover_selectors("Tax ID input in form wrapper")
                return False
        
        # Fill date range
        success = await self.safe_fill(self.DATE_FROM_INPUT, date_from.strftime("%Y-%m-%d"))
        if not success:
            logger.warning("date_from_input_failed_trying_alternative_format")
            # Try alternative date format
            await self.safe_fill(self.DATE_FROM_INPUT, date_from.strftime("%m/%d/%Y"))
        
        success = await self.safe_fill(self.DATE_TO_INPUT, date_to.strftime("%Y-%m-%d"))
        if not success:
            logger.warning("date_to_input_failed_trying_alternative_format")
            await self.safe_fill(self.DATE_TO_INPUT, date_to.strftime("%m/%d/%Y"))
        
        # Click search button
        success = await self.wait_and_click(self.SEARCH_BUTTON)
        if not success:
            logger.warning("search_button_failed_trying_alternative")
            success = await self.wait_and_click(self.ALT_SEARCH_BUTTON)
            if not success:
                logger.error("search_button_not_found")
                await self.discover_selectors("Search button in form wrapper")
                return False
        
        # Wait for results to load
        await self.wait_for_navigation()
        
        # Wait for results container
        try:
            await self.page.locator(self.RESULTS_CONTAINER).wait_for(state="visible", timeout=10000)
        except Exception:
            logger.warning("results_container_not_visible")
        
        logger.info("eob_search_executed")
        return True
    
    async def extract_eob_results(self) -> List[Dict[str, str]]:
        """
        Extract EOB records from the results table.
        
        Returns:
            List of EOB records with eobId, serviceDate, and amount
        """
        logger.info("extracting_eob_results_layout_b")
        
        # Check for no results message
        no_results = await self.get_text(self.NO_RESULTS_MESSAGE, timeout=2000)
        if no_results:
            logger.info("no_eob_results_found")
            return []
        
        # Extract table data
        table_data = await self.get_table_data(self.RESULTS_TABLE, self.RESULTS_ROWS)
        
        if not table_data:
            logger.warning("no_table_data_extracted_attempting_data_attribute_extraction")
            # Fallback: try data attribute extraction
            table_data = await self._extract_by_data_attributes()
        
        # Normalize column names (handle variations)
        normalized_results = []
        for row in table_data:
            normalized = {
                "eobId": row.get("EOB ID") or row.get("ID") or row.get("eobId") or row.get("Reference") or "",
                "serviceDate": row.get("Service Date") or row.get("Date") or row.get("serviceDate") or row.get("DOS") or "",
                "amount": row.get("Amount") or row.get("Total") or row.get("amount") or row.get("Payment") or "0.00"
            }
            
            # Clean amount (remove $ and commas)
            normalized["amount"] = normalized["amount"].replace("$", "").replace(",", "").strip()
            
            if normalized["eobId"]:  # Only include rows with an EOB ID
                normalized_results.append(normalized)
        
        logger.info("eob_results_extracted", count=len(normalized_results))
        return normalized_results
    
    async def _extract_by_data_attributes(self) -> List[Dict[str, str]]:
        """
        Fallback extraction using data attributes (Layout B specific).
        
        Returns:
            List of row data extracted from data attributes
        """
        try:
            rows = await self.page.locator(f"{self.RESULTS_TABLE} {self.RESULTS_ROWS}").all()
            results = []
            
            for row in rows:
                # Try to extract from data attributes
                eob_id = await row.get_attribute("data-eob-id") or ""
                service_date = await row.get_attribute("data-service-date") or ""
                amount = await row.get_attribute("data-amount") or ""
                
                # If data attributes not found, fall back to cell content
                if not eob_id:
                    cells = await row.locator("td").all_text_contents()
                    if len(cells) >= 3:
                        eob_id = cells[0].strip()
                        service_date = cells[1].strip()
                        amount = cells[2].strip()
                
                if eob_id:
                    results.append({
                        "EOB ID": eob_id,
                        "Service Date": service_date,
                        "Amount": amount
                    })
            
            return results
            
        except Exception as e:
            logger.error("data_attribute_extraction_failed", error=str(e))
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
        logger.info("downloading_eob_pdf_layout_b", eob_id=eob_id, row_index=row_index)
        
        try:
            # Layout B uses button with data-action attribute
            download_selector = f"{self.RESULTS_TABLE} {self.RESULTS_ROWS}:nth-child({row_index + 1}) {self.DOWNLOAD_BUTTON}"
            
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
