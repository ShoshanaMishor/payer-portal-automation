# Self-Healing Automation System

## Overview

The Payer Portal Automation framework includes an advanced **Self-Healing Mechanism** that automatically detects, fixes, and permanently patches broken selectors in your Page Objects.

## How It Works

### The "Fix-it" Loop

1. **Action Attempt**: A Playwright action is attempted with the existing selector
2. **Failure Detection**: If the action times out or fails, the system detects it
3. **Selector Discovery**: The `SelectorDiscovery` utility scans the DOM to find alternative selectors
4. **Validation**: The new selector is tested to confirm it works
5. **Source Patching**: The original `.py` file is automatically updated with the new selector
6. **Backup Creation**: A `.bak` file is created before any modification

### Architecture Components

#### 1. `BasePage.smart_action()` 
The core self-healing method that wraps Playwright actions:

```python
await self.smart_action(
    selector="#username",           # Current selector (will be auto-fixed if broken)
    description="username input",   # Human-readable description for discovery
    action_type="fill",            # Type of action: "click", "fill", or "select"
    layout_context="main-content", # DOM context for discovery
    value="myusername"             # Action-specific parameters
)
```

#### 2. `SelectorDiscovery`
Implements intelligent DOM scanning using multiple strategies:
- **Text-centric search**: Matches element text, labels, placeholders
- **Role-based search**: Uses ARIA roles and semantic HTML
- **Layout context filtering**: Limits search to specific containers
- **Heuristic scoring**: Prefers visible, enabled elements

#### 3. `SelectorPatcher`
Automatically modifies Python source files using three strategies:
- **Class constant replacement**: Updates `USERNAME_INPUT = "#old"` to use new selector
- **Inline method calls**: Patches selectors in `page.click("#old")` calls
- **String literal matching**: General-purpose string replacement

## Usage Examples

### Before (Manual Selector Management)
```python
async def login(self, username: str, password: str) -> bool:
    success = await self.safe_fill(self.USERNAME_INPUT, username)
    if not success:
        # Manual fallback logic
        success = await self.safe_fill("Username", username, use_placeholder=True)
        if not success:
            logger.error("login_failed")
            return False
    # ... more manual fallback code
```

### After (Self-Healing)
```python
async def login(self, username: str, password: str) -> bool:
    success = await self.smart_action(
        selector=self.USERNAME_INPUT,
        description="username input field",
        action_type="fill",
        layout_context="main-content",
        value=username
    )
    
    if not success:
        logger.error("login_failed_after_auto_healing")
        return False
    # Clean, simple code - healing happens automatically
```

## Configuration

### Enable/Disable Auto-Healing

In `BasePage.__init__()`:
```python
def __init__(self, page: Page, run_id: str, artifacts_dir: str, enable_auto_heal: bool = True):
    self.enable_auto_heal = enable_auto_heal
```

Set `enable_auto_heal=False` to disable auto-patching (useful for testing).

### Dry-Run Mode

In `BasePage.__init__()`:
```python
self.patcher = SelectorPatcher(dry_run=True)  # Test without modifying files
```

## Supported Actions

| Action Type | Usage | Parameters |
|------------|-------|------------|
| `click` | Click an element | None |
| `fill` | Fill an input field | `value: str` |
| `select` | Select dropdown option | `value: str` |

## Layout Context

The `layout_context` parameter helps discovery target the right DOM area:

| Layout | Context Options |
|--------|----------------|
| Layout A | `"main-content"` (default) |
| Layout B | `"modal-body"`, `"form-wrapper"`, `"modal-footer"` |

## Logging

The self-healing system provides detailed structured logs:

```python
# Successful healing
logger.info("healing_succeeded_selector_works", new=new_selector)
logger.info("source_patched_successfully", file=caller_file, old=selector, new=new_selector)

# Healing failures
logger.error("healing_failed_no_candidates_found", description=description)
logger.warning("source_patch_failed_manual_update_needed", file=caller_file)
```

## Artifacts

When healing occurs, the system creates:
- **Backup files**: `login_page_a.py.bak` (original file before patching)
- **Failure screenshots**: `artifacts/{runId}/failures/healing_failed_*.png`
- **Failure HTML**: `artifacts/{runId}/failures/healing_failed_*.html`

## Best Practices

### 1. Write Descriptive Descriptions
```python
# Good
description="username input field in login modal"

# Bad  
description="input"
```

### 2. Use Appropriate Layout Context
```python
# Layout A (standard pages)
layout_context="main-content"

# Layout B (modal-based)
layout_context="modal-body"
```

### 3. Handle Failures Gracefully
```python
success = await self.smart_action(...)
if not success:
    logger.error("operation_failed_after_healing")
    await self.take_screenshot("failure_state")
    return False
```

### 4. Test Patched Code
After auto-healing patches a file:
1. Review the `.bak` file to see what changed
2. Test the updated code
3. Commit the patched file to version control

## Troubleshooting

### Issue: Healing finds wrong element

**Solution**: Provide more specific description and layout context
```python
# Instead of:
description="button"

# Use:
description="submit button for EOB search form"
layout_context="main-content"
```

### Issue: Source patch doesn't apply

**Possible causes**:
1. Selector is calculated dynamically (not a string literal)
2. File is read-only
3. Selector appears in multiple places

**Solution**: Check logs and manually update the file

### Issue: Caller file not identified

**Solution**: Ensure you're calling `smart_action` from a Page Object (not from a utility or orchestrator)

## Advanced: Custom Healing Logic

You can extend the self-healing behavior:

```python
class CustomLoginPage(LoginPageA):
    async def custom_heal_username(self, username: str) -> bool:
        # First try smart_action
        success = await self.smart_action(
            selector=self.USERNAME_INPUT,
            description="username input",
            action_type="fill",
            value=username
        )
        
        if not success:
            # Custom fallback logic
            logger.warning("attempting_custom_healing_strategy")
            # ... your custom logic here
        
        return success
```

## Security Considerations

- **Code Modification**: The patcher modifies source files. Use version control and review changes.
- **Backup Files**: `.bak` files contain original code. Don't commit them to version control.
- **Dry-Run Testing**: Always test with `dry_run=True` first in production environments.

## Performance Impact

- **First Attempt**: ~5ms overhead (selector wrapper)
- **Healing Triggered**: ~500-2000ms (DOM scan + validation + file patching)
- **Subsequent Runs**: No overhead (selector is fixed permanently)

## Maintenance

### Review Patch History
```python
# In a Page Object or orchestrator
patch_history = self.patcher.get_patch_history()
logger.info("patches_applied", history=patch_history)
```

### Clean Backup Files
```bash
# Remove .bak files after verifying patches
find . -name "*.py.bak" -delete
```

## Migration Guide

To add self-healing to existing Page Objects:

1. **Update method signatures** (if using custom initialization):
```python
# Add enable_auto_heal parameter
def __init__(self, page: Page, run_id: str, artifacts_dir: str, enable_auto_heal: bool = True):
    super().__init__(page, run_id, artifacts_dir, enable_auto_heal)
```

2. **Replace direct Playwright calls**:
```python
# Old
await self.page.click("#button")

# New
await self.smart_action("#button", "submit button", "click")
```

3. **Replace safe_fill/wait_and_click**:
```python
# Old
await self.safe_fill("#username", username)

# New
await self.smart_action("#username", "username input", "fill", value=username)
```

4. **Test thoroughly** with `dry_run=True` first!

---

## Summary

The self-healing mechanism provides:
- ✅ **Automatic recovery** from selector changes
- ✅ **Permanent fixes** via source code patching
- ✅ **Detailed logging** for debugging
- ✅ **Minimal code changes** required
- ✅ **Production-safe** with dry-run mode

This architecture ensures your automation remains resilient even when portal UIs change without notice.
