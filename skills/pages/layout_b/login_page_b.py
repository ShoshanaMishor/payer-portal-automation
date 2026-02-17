"""
Login Page - Layout B
Handles authentication for portals using Layout B structure
"""
from typing import Optional
import structlog
from ..base_page import BasePage

logger = structlog.get_logger()


class LoginPageB(BasePage):
    """
    Login page implementation for Layout B portals.
    
    Layout B characteristics:
    - Modal-based login form
    - Username and password fields in modal-body
    - Login button inside modal footer
    """
    
    # Selectors for Layout B
    LOGIN_MODAL = ".modal-body"
    USERNAME_INPUT = ".modal-body input[name='username']"
    PASSWORD_INPUT = ".modal-body input[name='password']"
    LOGIN_BUTTON = ".modal-footer button.btn-login"
    ERROR_MESSAGE = ".modal-body .alert-danger"
    
    # Alternative selectors for self-healing
    ALT_USERNAME_ARIA = "textbox[aria-label*='username' i]"
    ALT_PASSWORD_ARIA = "textbox[aria-label*='password' i]"
    ALT_LOGIN_TEXT = "Sign In"
    
    async def login(self, username: str, password: str) -> bool:
        """
        Perform login operation with self-healing selectors.
        
        Args:
            username: Portal username
            password: Portal password
            
        Returns:
            True if login succeeded, False otherwise
        """
        logger.info("login_attempt_layout_b", username=username)
        
        # Wait for modal to be visible
        try:
            await self.page.locator(self.LOGIN_MODAL).wait_for(state="visible", timeout=5000)
        except Exception:
            logger.warning("login_modal_not_visible_trying_to_proceed_anyway")
        
        # Use smart_action for self-healing username input
        success = await self.smart_action(
            selector=self.USERNAME_INPUT,
            description="username input field in modal",
            action_type="fill",
            layout_context="modal-body",
            value=username
        )
        
        if not success:
            logger.error("username_input_failed_after_healing_attempt")
            return False
        
        # Use smart_action for self-healing password input
        success = await self.smart_action(
            selector=self.PASSWORD_INPUT,
            description="password input field in modal",
            action_type="fill",
            layout_context="modal-body",
            value=password
        )
        
        if not success:
            logger.error("password_input_failed_after_healing_attempt")
            return False
        
        # Use smart_action for self-healing login button
        success = await self.smart_action(
            selector=self.LOGIN_BUTTON,
            description="login button in modal footer",
            action_type="click",
            layout_context="modal-footer"
        )
        
        if not success:
            logger.error("login_button_click_failed_after_healing_attempt")
            return False
        
        # Wait for navigation
        await self.wait_for_navigation()
        
        # Check for error messages
        error_text = await self.get_text(self.ERROR_MESSAGE, timeout=2000)
        if error_text:
            logger.error("login_failed_with_error", error=error_text)
            return False
        
        logger.info("login_success_layout_b", username=username)
        return True
    
    async def is_logged_in(self) -> bool:
        """
        Verify if user is currently logged in.
        
        Returns:
            True if logged in, False otherwise
        """
        # Check if modal is still visible
        try:
            is_modal_visible = await self.page.locator(self.LOGIN_MODAL).is_visible(timeout=2000)
            return not is_modal_visible
        except:
            return True  # If modal is not visible, assume logged in
