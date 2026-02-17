"""
BasePage - Foundation for all Page Objects
Provides shared browser interaction utilities with self-healing capabilities
"""
import os
import uuid
import inspect
from pathlib import Path
from typing import Optional, List, Dict, Any, Literal
from playwright.async_api import Page, expect, TimeoutError as PlaywrightTimeoutError
import structlog

from ..selector_discovery import SelectorDiscovery
from ..utils.patcher import SelectorPatcher

logger = structlog.get_logger()


class BasePage:
    """
    Base class for all Page Objects.
    Provides robust browser interaction methods with built-in error handling
    and self-healing selector discovery.
    """
    
    def __init__(self, page: Page, run_id: str, artifacts_dir: str, enable_auto_heal: bool = True):
        """
        Initialize BasePage.
        
        Args:
            page: Playwright page instance
            run_id: Unique run identifier
            artifacts_dir: Directory for saving artifacts
            enable_auto_heal: Enable automatic selector healing and patching
        """
        self.page = page
        self.run_id = run_id
        self.artifacts_dir = Path(artifacts_dir)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        
        # Create subdirectories for organized artifact storage
        self.screenshots_dir = self.artifacts_dir / "screenshots"
        self.downloads_dir = self.artifacts_dir / "downloads"
        self.failures_dir = self.artifacts_dir / "failures"
        
        for dir_path in [self.screenshots_dir, self.downloads_dir, self.failures_dir]:
            dir_path.mkdir(exist_ok=True)
        
        # Initialize self-healing components
        self.enable_auto_heal = enable_auto_heal
        self.discovery = SelectorDiscovery(page)
        self.patcher = SelectorPatcher(dry_run=False)  # Set to True to test without modifying files
        
        logger.debug("base_page_initialized", run_id=run_id, auto_heal=enable_auto_heal)
    
    def _get_caller_file(self) -> Optional[str]:
        """
        Identify the Python file that called a BasePage method.
        Used for automatic selector patching.
        
        Returns:
            Absolute path to caller's file, or None if not found
        """
        try:
            # Walk up the call stack to find the first non-BasePage caller
            for frame_info in inspect.stack()[2:]:  # Skip self and immediate caller
                filename = frame_info.filename
                
                # Skip BasePage itself and Python library files
                if 'base_page.py' not in filename and 'site-packages' not in filename:
                    logger.debug("caller_identified", file=filename, line=frame_info.lineno)
                    return os.path.abspath(filename)
            
            return None
            
        except Exception as e:
            logger.warning("caller_identification_failed", error=str(e))
            return None
    
    async def smart_action(
        self,
        selector: str,
        description: str,
        action_type: Literal["click", "fill", "select"],
        layout_context: str = "main-content",
        **kwargs
    ) -> bool:
        """
        Self-healing action wrapper with automatic selector discovery and patching.
        
        This method attempts to perform an action, and if it fails due to a selector
        issue, it will:
        1. Use SelectorDiscovery to find a replacement selector
        2. Patch the source file to permanently fix the selector
        3. Retry the action with the new selector
        
        Args:
            selector: CSS selector or locator string
            description: Human-readable description (e.g., "Login Submit Button")
            action_type: Type of action - "click", "fill", or "select"
            layout_context: Layout context for discovery (e.g., "main-content", "modal-body")
            **kwargs: Additional arguments for the action (e.g., value for fill)
            
        Returns:
            True if action succeeded (with or without healing), False otherwise
            
        Example:
            await self.smart_action("#btn-login", "Login Submit Button", "click")
            await self.smart_action("#username", "Username Input", "fill", value="user123")
        """
        logger.debug(
            "smart_action_initiated",
            selector=selector,
            description=description,
            action=action_type
        )
        
        # First attempt with original selector
        try:
            success = await self._execute_action(selector, action_type, **kwargs)
            if success:
                logger.debug("smart_action_success_first_attempt", selector=selector)
                return True
        except PlaywrightTimeoutError:
            logger.warning(
                "smart_action_timeout_initiating_healing",
                selector=selector,
                description=description
            )
        except Exception as e:
            logger.warning(
                "smart_action_error_initiating_healing",
                selector=selector,
                error=str(e)
            )
        
        # Auto-healing: selector failed, attempt discovery
        if not self.enable_auto_heal:
            logger.info("auto_heal_disabled_skipping_recovery")
            return False
        
        logger.info("selector_healing_started", selector=selector, description=description)
        
        # Step 1: Discover new selector
        candidates = await self.discovery.discover_element(
            target_description=description,
            layout_context=layout_context
        )
        
        if not candidates:
            logger.error("healing_failed_no_candidates_found", description=description)
            await self._save_failure_artifacts(f"healing_failed_{description.replace(' ', '_')[:30]}")
            return False
        
        # Get best candidate
        best_match = candidates[0]
        new_selector = self.discovery.suggest_selector(best_match)
        
        logger.info(
            "healing_candidate_found",
            old=selector,
            new=new_selector,
            match_score=best_match.get('match_score'),
            element_info=best_match
        )
        
        # Step 2: Test new selector
        try:
            success = await self._execute_action(new_selector, action_type, **kwargs)
            if not success:
                logger.error("healing_failed_new_selector_also_failed", new=new_selector)
                return False
        except Exception as e:
            logger.error("healing_failed_new_selector_error", new=new_selector, error=str(e))
            return False
        
        logger.info("healing_succeeded_selector_works", new=new_selector)
        
        # Step 3: Patch source file to make fix permanent
        caller_file = self._get_caller_file()
        if caller_file:
            patch_success = self.patcher.apply_source_patch(
                file_path=caller_file,
                old_selector=selector,
                new_selector=new_selector,
                context=description
            )
            
            if patch_success:
                logger.info(
                    "source_patched_successfully",
                    file=caller_file,
                    old=selector,
                    new=new_selector
                )
            else:
                logger.warning(
                    "source_patch_failed_manual_update_needed",
                    file=caller_file,
                    old=selector,
                    new=new_selector
                )
        else:
            logger.warning("caller_file_not_identified_cannot_patch")
        
        return True
    
    async def _execute_action(
        self,
        selector: str,
        action_type: str,
        timeout: int = 5000,
        **kwargs
    ) -> bool:
        """
        Execute a Playwright action on an element.
        
        Args:
            selector: CSS selector or locator
            action_type: Type of action
            timeout: Maximum wait time
            **kwargs: Additional action arguments
            
        Returns:
            True if action succeeded
        """
        try:
            element = self.page.locator(selector)
            await element.wait_for(state="visible", timeout=timeout)
            
            if action_type == "click":
                await element.click()
            elif action_type == "fill":
                value = kwargs.get("value", "")
                await element.fill(value)
            elif action_type == "select":
                value = kwargs.get("value", "")
                await element.select_option(value)
            else:
                raise ValueError(f"Unknown action type: {action_type}")
            
            return True
            
        except PlaywrightTimeoutError:
            return False
        except Exception:
            return False
    
    async def wait_and_click(self, selector: str, timeout: int = 5000, use_text: bool = False) -> bool:
        """
        Wait for element and click it with enhanced error handling.
        
        Args:
            selector: CSS selector or text content if use_text=True
            timeout: Maximum wait time in milliseconds
            use_text: If True, treat selector as text content to search for
            
        Returns:
            True if click succeeded, False if failed
        """
        try:
            if use_text:
                # Use text-based locator for better stability
                element = self.page.get_by_text(selector, exact=False)
            else:
                element = self.page.locator(selector)
            
            await element.wait_for(state="visible", timeout=timeout)
            await element.click()
            logger.debug("click_success", selector=selector, use_text=use_text)
            return True
            
        except PlaywrightTimeoutError:
            logger.warning("click_timeout", selector=selector, timeout=timeout)
            await self._save_failure_artifacts(f"click_failed_{selector.replace(' ', '_')[:50]}")
            return False
        except Exception as e:
            logger.error("click_error", selector=selector, error=str(e))
            await self._save_failure_artifacts(f"click_error_{selector.replace(' ', '_')[:50]}")
            return False
    
    async def safe_fill(self, selector: str, value: str, timeout: int = 5000, use_placeholder: bool = False) -> bool:
        """
        Safely fill an input field with validation.
        
        Args:
            selector: CSS selector or placeholder text if use_placeholder=True
            value: Value to fill
            timeout: Maximum wait time in milliseconds
            use_placeholder: If True, locate by placeholder attribute
            
        Returns:
            True if fill succeeded, False if failed
        """
        try:
            if use_placeholder:
                element = self.page.get_by_placeholder(selector)
            else:
                element = self.page.locator(selector)
            
            await element.wait_for(state="visible", timeout=timeout)
            await element.fill(value)
            logger.debug("fill_success", selector=selector, value_length=len(value))
            return True
            
        except PlaywrightTimeoutError:
            logger.warning("fill_timeout", selector=selector, timeout=timeout)
            await self._save_failure_artifacts(f"fill_failed_{selector.replace(' ', '_')[:50]}")
            return False
        except Exception as e:
            logger.error("fill_error", selector=selector, error=str(e))
            await self._save_failure_artifacts(f"fill_error_{selector.replace(' ', '_')[:50]}")
            return False
    
    async def safe_select(self, selector: str, value: str, timeout: int = 5000) -> bool:
        """
        Select an option from a dropdown.
        
        Args:
            selector: CSS selector for the select element
            value: Value or label to select
            timeout: Maximum wait time in milliseconds
            
        Returns:
            True if selection succeeded, False if failed
        """
        try:
            element = self.page.locator(selector)
            await element.wait_for(state="visible", timeout=timeout)
            await element.select_option(value)
            logger.debug("select_success", selector=selector, value=value)
            return True
            
        except PlaywrightTimeoutError:
            logger.warning("select_timeout", selector=selector, timeout=timeout)
            return False
        except Exception as e:
            logger.error("select_error", selector=selector, error=str(e))
            return False
    
    async def wait_for_navigation(self, timeout: int = 30000):
        """
        Wait for page to reach network idle state.
        
        Args:
            timeout: Maximum wait time in milliseconds
        """
        try:
            await self.page.wait_for_load_state("networkidle", timeout=timeout)
            logger.debug("navigation_complete")
        except PlaywrightTimeoutError:
            logger.warning("navigation_timeout", timeout=timeout)
        except Exception as e:
            logger.error("navigation_error", error=str(e))
    
    async def get_text(self, selector: str, timeout: int = 5000) -> Optional[str]:
        """
        Get text content of an element.
        
        Args:
            selector: CSS selector
            timeout: Maximum wait time in milliseconds
            
        Returns:
            Text content or None if failed
        """
        try:
            element = self.page.locator(selector)
            await element.wait_for(state="visible", timeout=timeout)
            text = await element.text_content()
            return text.strip() if text else None
        except Exception as e:
            logger.warning("get_text_error", selector=selector, error=str(e))
            return None
    
    async def get_table_data(self, table_selector: str, row_selector: str = "tbody tr") -> List[Dict[str, str]]:
        """
        Extract data from a table.
        
        Args:
            table_selector: CSS selector for the table
            row_selector: CSS selector for rows (relative to table)
            
        Returns:
            List of dictionaries representing table rows
        """
        try:
            table = self.page.locator(table_selector)
            await table.wait_for(state="visible", timeout=5000)
            
            # Get headers
            headers = await table.locator("thead th").all_text_contents()
            if not headers:
                # Try alternative header structure
                headers = await table.locator("tr:first-child th").all_text_contents()
            
            # Get rows
            rows = await table.locator(row_selector).all()
            data = []
            
            for row in rows:
                cells = await row.locator("td").all_text_contents()
                if len(cells) >= len(headers):
                    row_data = {headers[i].strip(): cells[i].strip() for i in range(len(headers))}
                    data.append(row_data)
            
            logger.debug("table_extraction_success", rows=len(data), columns=len(headers))
            return data
            
        except Exception as e:
            logger.error("table_extraction_error", selector=table_selector, error=str(e))
            return []
    
    async def download_file(self, download_trigger_selector: str, filename: str) -> Optional[str]:
        """
        Handle file download.
        
        Args:
            download_trigger_selector: Selector for the download button/link
            filename: Name to save the downloaded file as
            
        Returns:
            Path to downloaded file or None if failed
        """
        try:
            async with self.page.expect_download() as download_info:
                await self.page.click(download_trigger_selector)
            
            download = await download_info.value
            file_path = self.downloads_dir / filename
            await download.save_as(file_path)
            
            logger.info("download_success", filename=filename, path=str(file_path))
            return str(file_path)
            
        except Exception as e:
            logger.error("download_error", selector=download_trigger_selector, error=str(e))
            await self._save_failure_artifacts(f"download_failed_{filename}")
            return None
    
    async def upload_file(self, input_selector: str, file_path: str) -> bool:
        """
        Upload a file through a file input.
        
        Args:
            input_selector: CSS selector for the file input element
            file_path: Path to file to upload
            
        Returns:
            True if upload succeeded, False if failed
        """
        try:
            file_input = self.page.locator(input_selector)
            await file_input.set_input_files(file_path)
            logger.debug("upload_success", file=file_path)
            return True
        except Exception as e:
            logger.error("upload_error", selector=input_selector, error=str(e))
            return False
    
    async def discover_selectors(self, target_description: str) -> List[Dict[str, Any]]:
        """
        Self-healing: discover selectors when elements are not found.
        Scans the DOM for elements matching the target description.
        
        Args:
            target_description: Description of what to find (e.g., "Tax ID input", "Submit button")
            
        Returns:
            List of potential element matches with their properties
        """
        logger.info("selector_discovery_started", target=target_description)
        
        try:
            # Execute JavaScript to gather all interactive elements
            elements = await self.page.evaluate('''() => {
                const results = [];
                const selectors = ['button', 'input', 'select', 'textarea', 'a', 'label'];
                
                selectors.forEach(tag => {
                    document.querySelectorAll(tag).forEach(el => {
                        if (el.offsetParent !== null) {  // Only visible elements
                            results.push({
                                tag: el.tagName.toLowerCase(),
                                text: el.innerText || el.textContent || '',
                                id: el.id || '',
                                name: el.name || '',
                                className: el.className || '',
                                placeholder: el.placeholder || '',
                                type: el.type || '',
                                ariaLabel: el.getAttribute('aria-label') || '',
                                title: el.title || ''
                            });
                        }
                    });
                });
                
                return results;
            }''')
            
            logger.info("selector_discovery_complete", elements_found=len(elements))
            
            # Filter elements based on target description
            keywords = target_description.lower().split()
            filtered = []
            
            for el in elements:
                match_score = 0
                searchable = f"{el['text']} {el['id']} {el['name']} {el['placeholder']} {el['ariaLabel']} {el['title']}".lower()
                
                for keyword in keywords:
                    if keyword in searchable:
                        match_score += 1
                
                if match_score > 0:
                    el['match_score'] = match_score
                    filtered.append(el)
            
            # Sort by match score
            filtered.sort(key=lambda x: x['match_score'], reverse=True)
            
            logger.debug("selector_discovery_filtered", matches=len(filtered), top_matches=filtered[:3])
            return filtered
            
        except Exception as e:
            logger.error("selector_discovery_error", error=str(e))
            return []
    
    async def _save_failure_artifacts(self, identifier: str):
        """
        Save screenshot and HTML for debugging failed operations.
        
        Args:
            identifier: Unique identifier for the failure
        """
        try:
            timestamp = uuid.uuid4().hex[:8]
            base_name = f"{identifier}_{timestamp}"
            
            # Save screenshot
            screenshot_path = self.failures_dir / f"{base_name}.png"
            await self.page.screenshot(path=str(screenshot_path), full_page=True)
            
            # Save HTML
            html_path = self.failures_dir / f"{base_name}.html"
            content = await self.page.content()
            html_path.write_text(content, encoding='utf-8')
            
            logger.info("failure_artifacts_saved", screenshot=str(screenshot_path), html=str(html_path))
            
        except Exception as e:
            logger.error("failed_to_save_artifacts", error=str(e))
    
    async def take_screenshot(self, name: str) -> str:
        """
        Take a screenshot for documentation purposes.
        
        Args:
            name: Name for the screenshot file
            
        Returns:
            Path to the screenshot
        """
        screenshot_path = self.screenshots_dir / f"{name}.png"
        await self.page.screenshot(path=str(screenshot_path))
        logger.debug("screenshot_taken", path=str(screenshot_path))
        return str(screenshot_path)
