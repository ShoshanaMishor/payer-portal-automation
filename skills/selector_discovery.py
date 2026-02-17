"""
Self-Healing Selector Discovery Utility
Implements the 'Fix-it' loop for automatic selector recovery
"""
from typing import List, Dict, Any, Optional
from playwright.async_api import Page
import structlog

logger = structlog.get_logger()


class SelectorDiscovery:
    """
    Autonomous selector discovery and recovery mechanism.
    Implements the logic from selector_discovery.md
    """
    
    def __init__(self, page: Page):
        """
        Initialize selector discovery.
        
        Args:
            page: Playwright page instance
        """
        self.page = page
    
    async def discover_element(
        self,
        target_description: str,
        layout_context: str = "main-content",
        element_types: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Discover elements matching the target description.
        
        Args:
            target_description: What to search for (e.g., "Tax ID input", "Login button")
            layout_context: Container to search within (e.g., "main-content", "modal-body")
            element_types: Specific element types to search (default: all interactive elements)
            
        Returns:
            List of candidate elements with match scores and properties
        """
        logger.info(
            "selector_discovery_initiated",
            target=target_description,
            context=layout_context
        )
        
        if element_types is None:
            element_types = ['button', 'input', 'select', 'textarea', 'a', 'label']
        
        # Step 1: Dump DOM
        elements = await self._dump_dom(element_types, layout_context)
        logger.debug("dom_dumped", count=len(elements))
        
        # Step 2: Text-centric search
        filtered = self._text_centric_filter(elements, target_description)
        logger.debug("text_filter_applied", matches=len(filtered))
        
        # Step 3: Role-based enhancement
        role_matches = await self._role_based_search(target_description)
        filtered.extend(role_matches)
        logger.debug("role_based_search_complete", additional_matches=len(role_matches))
        
        # Step 4: Layout context filtering
        if layout_context:
            filtered = await self._apply_layout_context(filtered, layout_context)
        
        # Step 5: Heuristic scoring (prefer visible and enabled)
        filtered = await self._apply_heuristics(filtered)
        
        # Sort by match score and visibility
        filtered.sort(key=lambda x: (x['match_score'], x.get('is_visible', False)), reverse=True)
        
        logger.info(
            "selector_discovery_complete",
            target=target_description,
            candidates_found=len(filtered),
            top_match=filtered[0] if filtered else None
        )
        
        return filtered[:10]  # Return top 10 candidates
    
    async def _dump_dom(self, element_types: List[str], context: str) -> List[Dict[str, Any]]:
        """
        Extract all interactive elements from the DOM.
        
        Args:
            element_types: Types of elements to extract
            context: Container selector to limit search scope
            
        Returns:
            List of element properties
        """
        selectors_js = ', '.join(element_types)
        context_selector = f".{context}" if context else "body"
        
        elements = await self.page.evaluate('''({selectors, context}) => {
            const container = document.querySelector(context) || document.body;
            const results = [];
            
            container.querySelectorAll(selectors).forEach(el => {
                // Only include visible elements
                if (el.offsetParent !== null || el.tagName === 'OPTION') {
                    results.push({
                        tag: el.tagName.toLowerCase(),
                        text: (el.innerText || el.textContent || '').trim(),
                        id: el.id || '',
                        name: el.name || '',
                        className: el.className || '',
                        placeholder: el.placeholder || '',
                        type: el.type || '',
                        ariaLabel: el.getAttribute('aria-label') || '',
                        title: el.title || '',
                        value: el.value || '',
                        href: el.href || '',
                        role: el.getAttribute('role') || '',
                        dataField: el.getAttribute('data-field') || '',
                        dataAction: el.getAttribute('data-action') || '',
                        isVisible: el.offsetParent !== null,
                        isEnabled: !el.disabled
                    });
                }
            });
            
            return results;
        }''', {"selectors": selectors_js, "context": context_selector})
        
        return elements
    
    def _text_centric_filter(
        self,
        elements: List[Dict[str, Any]],
        target_description: str
    ) -> List[Dict[str, Any]]:
        """
        Filter elements based on text content matching target description.
        
        Args:
            elements: List of element properties
            target_description: Description to match against
            
        Returns:
            Filtered elements with match scores
        """
        keywords = target_description.lower().split()
        filtered = []
        
        for el in elements:
            # Create searchable text from all text-based properties
            searchable_fields = [
                el.get('text', ''),
                el.get('id', ''),
                el.get('name', ''),
                el.get('placeholder', ''),
                el.get('ariaLabel', ''),
                el.get('title', ''),
                el.get('dataField', ''),
                el.get('dataAction', '')
            ]
            searchable = ' '.join(searchable_fields).lower()
            
            # Calculate match score
            match_score = 0
            matched_keywords = []
            
            for keyword in keywords:
                if keyword in searchable:
                    match_score += 1
                    matched_keywords.append(keyword)
            
            if match_score > 0:
                el['match_score'] = match_score
                el['matched_keywords'] = matched_keywords
                filtered.append(el)
        
        return filtered
    
    async def _role_based_search(self, target_description: str) -> List[Dict[str, Any]]:
        """
        Attempt to find elements using Playwright's role-based locators.
        
        Args:
            target_description: Description of what to find
            
        Returns:
            List of elements found via role-based search
        """
        results = []
        target_lower = target_description.lower()
        
        # Determine likely role based on keywords
        role_mappings = {
            'button': ['button', 'submit', 'click', 'login', 'search', 'file', 'appeal'],
            'textbox': ['input', 'field', 'enter', 'tax', 'id', 'claim', 'date'],
            'link': ['link', 'navigate', 'go to', 'eob', 'claims'],
            'combobox': ['select', 'dropdown', 'choose', 'type']
        }
        
        for role, keywords in role_mappings.items():
            if any(keyword in target_lower for keyword in keywords):
                try:
                    # Try to find elements with this role
                    elements = await self.page.get_by_role(role).all()
                    
                    for idx, element in enumerate(elements[:5]):  # Limit to 5 per role
                        try:
                            text = await element.text_content() or ""
                            is_visible = await element.is_visible()
                            is_enabled = await element.is_enabled()
                            
                            results.append({
                                'tag': role,
                                'text': text.strip(),
                                'role': role,
                                'match_score': 1,
                                'is_visible': is_visible,
                                'is_enabled': is_enabled,
                                'selector_type': 'role-based',
                                'matched_keywords': [role]
                            })
                        except Exception:
                            continue
                
                except Exception as e:
                    logger.debug("role_search_failed", role=role, error=str(e))
        
        return results
    
    async def _apply_layout_context(
        self,
        elements: List[Dict[str, Any]],
        layout_context: str
    ) -> List[Dict[str, Any]]:
        """
        Filter elements based on layout context (e.g., inside main-content vs modal-body).
        
        Args:
            elements: List of candidate elements
            layout_context: Context to filter by
            
        Returns:
            Filtered elements
        """
        # In a real implementation, we would check if elements are within the context
        # For now, we boost scores for elements likely in the right context
        
        for el in elements:
            # Boost score if element class/context indicates it's in the right place
            el_context = el.get('className', '').lower()
            
            if layout_context.lower() in el_context:
                el['match_score'] = el.get('match_score', 0) + 2
                el['context_match'] = True
            else:
                el['context_match'] = False
        
        return elements
    
    async def _apply_heuristics(self, elements: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Apply heuristics to prefer visible and enabled elements.
        
        Args:
            elements: List of candidate elements
            
        Returns:
            Elements with adjusted scores
        """
        for el in elements:
            # Boost visible and enabled elements
            if el.get('is_visible', False):
                el['match_score'] = el.get('match_score', 0) + 3
            
            if el.get('is_enabled', True):
                el['match_score'] = el.get('match_score', 0) + 1
            
            # Penalize empty or generic elements
            if not el.get('text', '').strip() and not el.get('ariaLabel', '').strip():
                el['match_score'] = max(0, el.get('match_score', 0) - 2)
        
        return elements
    
    def suggest_selector(self, element: Dict[str, Any]) -> str:
        """
        Generate a recommended selector for an element.
        
        Args:
            element: Element properties
            
        Returns:
            Suggested CSS selector or Playwright locator code
        """
        # Prefer specific attributes in order
        if element.get('id'):
            return f"#{element['id']}"
        
        if element.get('dataField'):
            return f"[data-field='{element['dataField']}']"
        
        if element.get('dataAction'):
            return f"[data-action='{element['dataAction']}']"
        
        if element.get('name'):
            return f"[name='{element['name']}']"
        
        if element.get('placeholder'):
            return f"page.get_by_placeholder('{element['placeholder']}')"
        
        if element.get('ariaLabel'):
            return f"[aria-label='{element['ariaLabel']}']"
        
        if element.get('text') and len(element['text']) < 50:
            return f"page.get_by_text('{element['text']}')"
        
        # Fallback: tag + class
        if element.get('className'):
            class_name = element['className'].split()[0]  # Use first class
            return f"{element.get('tag', 'div')}.{class_name}"
        
        return f"{element.get('tag', 'div')}"
