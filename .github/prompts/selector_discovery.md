# Instructions for Selector Discovery

When an element is not found:
1. **Dump DOM**: Access the current page content/HTML.
2. **Text-Centric Search**: Look for the label or button text (case-insensitive). 
   - Example: If looking for "Tax ID", search for `<label>` containing "Tax" or `<input>` with "tax" in `id`, `name`, or `placeholder`.
3. **Role-Based Search**: Use Playwright's `get_by_role` (button, textbox, link).
4. **Layout Context**: 
   - In **Layout A**: Look inside the `main-content` container.
   - In **Layout B**: Look inside the `modal-body` or `form-wrapper`.
5. **Heuristic**: If multiple elements match, prefer the one that is visible and enabled.