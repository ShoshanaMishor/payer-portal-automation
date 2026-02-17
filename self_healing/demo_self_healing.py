"""
Self-Healing Demo Script
Demonstrates the automatic selector healing and patching capabilities
"""
import asyncio
from datetime import date
from playwright.async_api import async_playwright
import structlog

# Configure basic logging
structlog.configure(
    processors=[
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer()
    ]
)

logger = structlog.get_logger()


async def demo_self_healing():
    """
    Demonstration of self-healing selector mechanism.
    
    This demo shows:
    1. How smart_action detects broken selectors
    2. How SelectorDiscovery finds replacements
    3. How SelectorPatcher updates source files
    """
    
    logger.info("self_healing_demo_started")
    
    # Import after logging is configured
    from skills.metadata_loader import MetadataLoader
    from skills.pages.layout_factory import PageFactory
    
    # Load configuration
    loader = MetadataLoader("payer_targets.csv")
    config = loader.get_config("PAYER_001", "12-3456789")
    
    if not config:
        logger.error("demo_config_not_found")
        return
    
    logger.info("demo_config_loaded", layout=config.layout)
    
    # Initialize browser
    playwright = await async_playwright().start()
    browser = await playwright.chromium.launch(headless=False)  # Visible for demo
    context = await browser.new_context()
    page = await context.new_page()
    
    run_id = "DEMO-001"
    artifacts_dir = "./artifacts/demo"
    
    try:
        # Navigate to portal
        logger.info("navigating_to_portal", url=config.portal_url)
        await page.goto(config.portal_url)
        
        # Create login page using factory
        login_page = PageFactory.create_login_page(
            page=page,
            run_id=run_id,
            artifacts_dir=artifacts_dir,
            layout=config.layout
        )
        
        logger.info("demo_attempting_login_with_self_healing")
        
        # This will use smart_action which includes self-healing
        # If selectors are broken, they will be automatically discovered and patched
        success = await login_page.login(config.username, config.password)
        
        if success:
            logger.info("demo_login_successful")
            
            # Check if any patches were applied
            patch_history = login_page.patcher.get_patch_history()
            if patch_history:
                logger.info("patches_were_applied", history=patch_history)
                print("\n" + "="*80)
                print("SELF-HEALING OCCURRED!")
                print("="*80)
                for file, patches in patch_history.items():
                    print(f"\nFile: {file}")
                    for patch in patches:
                        print(f"  ✓ Fixed: {patch['old']} → {patch['new']}")
                        print(f"    Strategy: {patch['strategy']}")
                print("="*80 + "\n")
            else:
                logger.info("no_healing_needed_selectors_working")
                print("\n✓ All selectors working correctly - no healing needed\n")
        else:
            logger.error("demo_login_failed")
        
        # Take a screenshot
        await page.screenshot(path=f"{artifacts_dir}/demo_final_state.png")
        logger.info("demo_screenshot_saved")
        
        # Wait a bit to observe
        await asyncio.sleep(3)
        
    except Exception as e:
        logger.error("demo_error", error=str(e))
    
    finally:
        await browser.close()
        await playwright.stop()
        logger.info("demo_complete")


async def demo_patcher_only():
    """
    Demonstration of the SelectorPatcher utility standalone.
    Shows how source code patching works without browser automation.
    """
    from skills.utils.patcher import SelectorPatcher
    
    logger.info("patcher_demo_started")
    
    # Create a test file
    test_file = "./artifacts/demo/test_page.py"
    test_content = '''"""
Test Page Object
"""
class TestPage:
    # Selectors
    USERNAME_INPUT = "#old-username"
    LOGIN_BUTTON = "button[type='submit']"
    
    async def login(self):
        await self.page.click("#old-username")
        await self.page.fill("#old-password", "test")
'''
    
    # Write test file
    from pathlib import Path
    Path("./artifacts/demo").mkdir(parents=True, exist_ok=True)
    with open(test_file, 'w') as f:
        f.write(test_content)
    
    logger.info("test_file_created", path=test_file)
    
    # Create patcher
    patcher = SelectorPatcher(dry_run=False)
    
    # Apply patches
    logger.info("applying_patch_1")
    success = patcher.apply_source_patch(
        file_path=test_file,
        old_selector="#old-username",
        new_selector="#new-username-input"
    )
    
    if success:
        logger.info("patch_1_applied_successfully")
    
    logger.info("applying_patch_2")
    success = patcher.apply_source_patch(
        file_path=test_file,
        old_selector="#old-password",
        new_selector="input[name='password']"
    )
    
    if success:
        logger.info("patch_2_applied_successfully")
    
    # Show results
    with open(test_file, 'r') as f:
        patched_content = f.read()
    
    print("\n" + "="*80)
    print("PATCHED FILE CONTENT")
    print("="*80)
    print(patched_content)
    print("="*80 + "\n")
    
    # Show history
    history = patcher.get_patch_history()
    logger.info("patcher_demo_complete", history=history)


if __name__ == "__main__":
    import sys
    
    print("""
╔════════════════════════════════════════════════════════════════════════════╗
║                    SELF-HEALING AUTOMATION DEMO                            ║
╚════════════════════════════════════════════════════════════════════════════╝

This demo showcases the automatic selector healing and patching system.

Choose a demo:
  1. Full Self-Healing Demo (requires test portal)
  2. Patcher Demo Only (no browser needed)
  3. Exit

""")
    
    choice = input("Enter choice (1-3): ").strip()
    
    if choice == "1":
        print("\n🚀 Starting Full Self-Healing Demo...\n")
        asyncio.run(demo_self_healing())
    elif choice == "2":
        print("\n🔧 Starting Patcher Demo...\n")
        asyncio.run(demo_patcher_only())
    else:
        print("Exiting.")
        sys.exit(0)
