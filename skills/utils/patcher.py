"""
Source Code Patcher - Automatically updates selectors in Page Object files
Implements the self-healing "Fix-it" loop by permanently fixing broken selectors
"""
import re
import os
from pathlib import Path
from typing import Optional, Dict, Tuple
import structlog

logger = structlog.get_logger()


class SelectorPatcher:
    """
    Utility to patch selector constants in Python source files.
    Part of the self-healing mechanism.
    """
    
    def __init__(self, dry_run: bool = False):
        """
        Initialize patcher.
        
        Args:
            dry_run: If True, log changes without actually modifying files
        """
        self.dry_run = dry_run
        self.patch_history: Dict[str, list] = {}
    
    def apply_source_patch(
        self,
        file_path: str,
        old_selector: str,
        new_selector: str,
        context: Optional[str] = None
    ) -> bool:
        """
        Update a selector in a Python source file.
        
        Args:
            file_path: Absolute path to the Python file
            old_selector: Selector to replace
            new_selector: New selector to use
            context: Optional context string to help identify the right line
            
        Returns:
            True if patch succeeded, False otherwise
        """
        file_path_obj = Path(file_path)
        
        if not file_path_obj.exists():
            logger.error("patch_failed_file_not_found", file=file_path)
            return False
        
        try:
            # Read current content
            with open(file_path_obj, 'r', encoding='utf-8') as f:
                original_content = f.read()
            
            # Attempt multiple patching strategies
            patched_content = None
            strategy_used = None
            
            # Strategy 1: Replace selector in class constant assignment
            patched_content, strategy_used = self._patch_class_constant(
                original_content, old_selector, new_selector
            )
            
            # Strategy 2: Replace selector in method call
            if not patched_content or patched_content == original_content:
                patched_content, strategy_used = self._patch_inline_selector(
                    original_content, old_selector, new_selector, context
                )
            
            # Strategy 3: Replace any string literal match
            if not patched_content or patched_content == original_content:
                patched_content, strategy_used = self._patch_string_literal(
                    original_content, old_selector, new_selector
                )
            
            if patched_content and patched_content != original_content:
                if self.dry_run:
                    logger.info(
                        "patch_dry_run",
                        file=file_path,
                        old=old_selector,
                        new=new_selector,
                        strategy=strategy_used
                    )
                    return True
                
                # Create backup
                backup_path = file_path_obj.with_suffix('.py.bak')
                with open(backup_path, 'w', encoding='utf-8') as f:
                    f.write(original_content)
                
                # Write patched content
                with open(file_path_obj, 'w', encoding='utf-8') as f:
                    f.write(patched_content)
                
                # Record patch
                if file_path not in self.patch_history:
                    self.patch_history[file_path] = []
                
                self.patch_history[file_path].append({
                    'old': old_selector,
                    'new': new_selector,
                    'strategy': strategy_used
                })
                
                logger.info(
                    "patch_applied_successfully",
                    file=file_path,
                    old=old_selector,
                    new=new_selector,
                    strategy=strategy_used,
                    backup=str(backup_path)
                )
                return True
            
            logger.warning(
                "patch_no_changes_made",
                file=file_path,
                old=old_selector,
                new=new_selector
            )
            return False
            
        except Exception as e:
            logger.error("patch_error", file=file_path, error=str(e))
            return False
    
    def _patch_class_constant(
        self,
        content: str,
        old_selector: str,
        new_selector: str
    ) -> Tuple[Optional[str], str]:
        """
        Patch selector defined as a class constant.
        Example: USERNAME_INPUT = "#username"
        """
        # Escape special regex characters in selectors
        old_escaped = re.escape(old_selector)
        
        # Pattern to match class constant assignment
        # Matches: CONSTANT_NAME = "selector" or CONSTANT_NAME = 'selector'
        pattern = rf'(\w+\s*=\s*["\'])({old_escaped})(["\'])'
        
        def replacer(match):
            return f"{match.group(1)}{new_selector}{match.group(3)}"
        
        patched = re.sub(pattern, replacer, content)
        
        if patched != content:
            return patched, "class_constant"
        
        return None, ""
    
    def _patch_inline_selector(
        self,
        content: str,
        old_selector: str,
        new_selector: str,
        context: Optional[str] = None
    ) -> Tuple[Optional[str], str]:
        """
        Patch selector used inline in method calls.
        Example: await self.page.click("#button")
        """
        old_escaped = re.escape(old_selector)
        
        # Pattern to match selector in method call
        # Matches method calls like: .click("selector"), .fill("selector", ...)
        pattern = rf'((?:click|fill|locator|wait_for_selector|get_by_|safe_)\s*\(["\'])({old_escaped})(["\'])'
        
        def replacer(match):
            return f"{match.group(1)}{new_selector}{match.group(3)}"
        
        patched = re.sub(pattern, replacer, content)
        
        if patched != content:
            return patched, "inline_method_call"
        
        return None, ""
    
    def _patch_string_literal(
        self,
        content: str,
        old_selector: str,
        new_selector: str
    ) -> Tuple[Optional[str], str]:
        """
        Patch any string literal matching the selector.
        This is the most aggressive strategy.
        """
        old_escaped = re.escape(old_selector)
        
        # Match quoted strings
        pattern = rf'(["\'])({old_escaped})(["\'])'
        
        def replacer(match):
            return f"{match.group(1)}{new_selector}{match.group(3)}"
        
        patched = re.sub(pattern, replacer, content, count=1)  # Only first occurrence
        
        if patched != content:
            return patched, "string_literal"
        
        return None, ""
    
    def get_patch_history(self, file_path: Optional[str] = None) -> Dict:
        """
        Get history of patches applied.
        
        Args:
            file_path: Optional filter by specific file
            
        Returns:
            Dictionary of patch history
        """
        if file_path:
            return {file_path: self.patch_history.get(file_path, [])}
        return self.patch_history


def apply_source_patch(
    file_path: str,
    old_selector: str,
    new_selector: str,
    dry_run: bool = False
) -> bool:
    """
    Convenience function to apply a single patch.
    
    Args:
        file_path: Path to Python file
        old_selector: Selector to replace
        new_selector: New selector
        dry_run: If True, don't actually modify the file
        
    Returns:
        True if successful
    """
    patcher = SelectorPatcher(dry_run=dry_run)
    return patcher.apply_source_patch(file_path, old_selector, new_selector)
