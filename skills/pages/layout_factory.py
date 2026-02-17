"""
Layout Factory - Creates appropriate Page Objects based on portal layout
"""
from typing import Literal
from playwright.async_api import Page
import structlog

from .base_page import BasePage
from .layout_a.login_page_a import LoginPageA
from .layout_a.eob_page_a import EOBPageA
from .layout_a.appeal_page_a import AppealPageA
from .layout_b.login_page_b import LoginPageB
from .layout_b.eob_page_b import EOBPageB
from .layout_b.appeal_page_b import AppealPageB

logger = structlog.get_logger()


class PageFactory:
    """
    Factory class to instantiate the correct Page Objects based on layout type.
    Implements the Factory Pattern for clean separation between layouts.
    """
    
    @staticmethod
    def create_login_page(page: Page, run_id: str, artifacts_dir: str, layout: Literal["A", "B"]) -> BasePage:
        """
        Create a login page instance for the specified layout.
        
        Args:
            page: Playwright page instance
            run_id: Unique run identifier
            artifacts_dir: Directory for artifacts
            layout: Layout type (A or B)
            
        Returns:
            Login page instance
        """
        if layout == "A":
            logger.debug("factory_create", page_type="login", layout="A")
            return LoginPageA(page, run_id, artifacts_dir)
        elif layout == "B":
            logger.debug("factory_create", page_type="login", layout="B")
            return LoginPageB(page, run_id, artifacts_dir)
        else:
            raise ValueError(f"Unknown layout type: {layout}")
    
    @staticmethod
    def create_eob_page(page: Page, run_id: str, artifacts_dir: str, layout: Literal["A", "B"]) -> BasePage:
        """
        Create an EOB page instance for the specified layout.
        
        Args:
            page: Playwright page instance
            run_id: Unique run identifier
            artifacts_dir: Directory for artifacts
            layout: Layout type (A or B)
            
        Returns:
            EOB page instance
        """
        if layout == "A":
            logger.debug("factory_create", page_type="eob", layout="A")
            return EOBPageA(page, run_id, artifacts_dir)
        elif layout == "B":
            logger.debug("factory_create", page_type="eob", layout="B")
            return EOBPageB(page, run_id, artifacts_dir)
        else:
            raise ValueError(f"Unknown layout type: {layout}")
    
    @staticmethod
    def create_appeal_page(page: Page, run_id: str, artifacts_dir: str, layout: Literal["A", "B"]) -> BasePage:
        """
        Create an appeal page instance for the specified layout.
        
        Args:
            page: Playwright page instance
            run_id: Unique run identifier
            artifacts_dir: Directory for artifacts
            layout: Layout type (A or B)
            
        Returns:
            Appeal page instance
        """
        if layout == "A":
            logger.debug("factory_create", page_type="appeal", layout="A")
            return AppealPageA(page, run_id, artifacts_dir)
        elif layout == "B":
            logger.debug("factory_create", page_type="appeal", layout="B")
            return AppealPageB(page, run_id, artifacts_dir)
        else:
            raise ValueError(f"Unknown layout type: {layout}")
