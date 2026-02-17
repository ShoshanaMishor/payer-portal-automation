import os
import uuid
from playwright.async_api import async_playwright

class PayerSkills:
    def __init__(self):
        self.run_id = f"RUN-{uuid.uuid4().hex[:6].upper()}"
        self.artifacts_dir = f"./artifacts/{self.run_id}"
        os.makedirs(self.artifacts_dir, exist_ok=True)

    async def initialize_browser(self, headless=True):
        self.pw = await async_playwright().start()
        self.browser = await self.pw.chromium.launch(headless=headless)
        self.context = await self.browser.new_context()
        self.page = await self.context.new_page()
        return self.page

    async def safe_click(self, selector):
        """לחיצה עם המתנה מובנית - מגביר יציבות"""
        await self.page.wait_for_selector(selector, state="visible", timeout=5000)
        await self.page.click(selector)

    async def download_pdf(self, download_promise, eob_id):
        """ניהול הורדת קבצים ושמירתם בתיקיית ה-Run"""
        download = await download_promise
        path = os.path.join(self.artifacts_dir, f"{eob_id}.pdf")
        await download.save_as(path)
        return path

    async def close(self):
        await self.browser.close()
        await self.pw.stop()

    async def discover_selectors(self, target_description: str):
        # """
        # מתודה המאפשרת לסוכן 'לחקור' את הדף הנוכחי ולמצוא אלמנטים
        # על בסיס תיאור טקסטואלי.
        # """
        # שליפת כל הטקסטים של הכפתורים והלייבלים בדף
        elements = await self.page.evaluate('''() => {
            return Array.from(document.querySelectorAll('button, label, input')).map(el => ({
                tag: el.tagName,
                text: el.innerText || el.placeholder,
                id: el.id,
                name: el.name
            }));
        }''')
    
        # הסוכן ישתמש במידע הזה כדי להחליט מה הסלקטור הנכון
        return elements