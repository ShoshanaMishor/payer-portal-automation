"""
Login Page - Layout A
Handles authentication for portals using Layout A structure
"""
from typing import Optional
import structlog
from ..base_page import BasePage

logger = structlog.get_logger()


class LoginPageA(BasePage):
    """
    Login page implementation for Layout A portals.
    
    Layout A characteristics:
    - Username and password fields in main content area
    - Login button clearly labeled
    - Simple form structure
    """
    
    # Selectors for Layout A
    USERNAME_INPUT = "#username"
    PASSWORD_INPUT = "#password"
    LOGIN_BUTTON = "button[type='submit']"
    ERROR_MESSAGE = ".error-message"
    
    # Alternative selectors for self-healing
    ALT_USERNAME_PLACEHOLDER = "Username"
    ALT_PASSWORD_PLACEHOLDER = "Password"
    ALT_LOGIN_TEXT = "Login"
    
    async def login(self, username: str, password: str) -> bool:
        """
        Perform login operation with self-healing selectors.
        
        Args:
            username: Portal username
            password: Portal password
            
        Returns:
            True if login succeeded, False otherwise
        """
        logger.info("login_attempt_layout_a", username=username)
        
        # Use smart_action for self-healing username input
        success = await self.smart_action(
            selector=self.USERNAME_INPUT,
            description="username input field",
            action_type="fill",
            layout_context="main-content",
            value=username
        )
        
        if not success:
            logger.error("username_input_failed_after_healing_attempt")
            return False
        
        # Use smart_action for self-healing password input
        success = await self.smart_action(
            selector=self.PASSWORD_INPUT,
            description="password input field",
            action_type="fill",
            layout_context="main-content",
            value=password
        )
        
        if not success:
            logger.error("password_input_failed_after_healing_attempt")
            return False
        
        # Use smart_action for self-healing login button
        success = await self.smart_action(
            selector=self.LOGIN_BUTTON,
            description="login submit button",
            action_type="click",
            layout_context="main-content"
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
        
        logger.info("login_success_layout_a", username=username)
        return True
    
    async def is_logged_in(self) -> bool:
        """
        Verify if user is currently logged in.
        
        Returns:
            True if logged in, False otherwise
        """
        # Check if we're still on login page
        try:
            is_on_login = await self.page.locator(self.LOGIN_BUTTON).is_visible(timeout=2000)
            return not is_on_login
        except:
            return True  # If login button is not visible, assume logged in
