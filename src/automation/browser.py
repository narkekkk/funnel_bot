import asyncio
import logging
import tempfile
import shutil
from typing import Optional, Dict, Any
from pathlib import Path
from playwright.async_api import async_playwright, Browser, Page, BrowserContext
from contextlib import asynccontextmanager

from ..config.models import WebsiteConfig


class BrowserError(Exception):
    pass


class BrowserManager:
    def __init__(self, headless: bool = True, screenshot_quality: int = 90):
        self.headless = headless
        self.screenshot_quality = screenshot_quality
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.playwright = None
        self.logger = logging.getLogger(__name__)
        self.temp_user_data_dir: Optional[Path] = None
    
    async def start(self):
        try:
            # Create temporary user data directory for complete isolation
            self.temp_user_data_dir = Path(tempfile.mkdtemp(prefix="browser_session_"))
            self.logger.info(f"🔒 Created isolated browser session directory: {self.temp_user_data_dir}")
            
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(
                headless=self.headless,
                args=[
                    '--no-sandbox',
                    '--disable-blink-features=AutomationControlled',
                    '--disable-web-security',
                    '--disable-features=VizDisplayCompositor',
                    f'--user-data-dir={self.temp_user_data_dir}',
                    '--disable-extensions',
                    '--disable-plugins',
                    '--disable-background-networking',
                    '--disable-background-timer-throttling',
                    '--disable-client-side-phishing-detection',
                    '--disable-default-apps',
                    '--disable-dev-shm-usage',
                    '--disable-sync',
                    '--no-first-run',
                    '--no-default-browser-check',
                    '--disable-prompt-on-repost',
                    '--disable-hang-monitor',
                    '--disable-ipc-flooding-protection',
                    '--force-fresh-browser-session',  # Force fresh session
                    '--incognito'  # Enable incognito mode
                ]
            )
            
            # Create isolated browser context (incognito-like)
            self.context = await self.browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                # Complete isolation settings
                accept_downloads=False,
                ignore_https_errors=True,
                java_script_enabled=True,
                # Clear all storage
                storage_state=None,  # No persistent storage
                # Disable cache
                extra_http_headers={'Cache-Control': 'no-cache, no-store, must-revalidate'}
            )
            
            self.page = await self.context.new_page()
            
            # Add stealth scripts and clear all browser storage
            await self.page.add_init_script("""
                // Anti-detection scripts
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
                Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
                
                // Clear all possible storage for complete isolation
                try {
                    localStorage.clear();
                    sessionStorage.clear();
                    if ('caches' in window) {
                        caches.keys().then(names => {
                            names.forEach(name => caches.delete(name));
                        });
                    }
                    // Clear IndexedDB
                    if ('indexedDB' in window) {
                        indexedDB.databases().then(databases => {
                            databases.forEach(db => indexedDB.deleteDatabase(db.name));
                        });
                    }
                } catch (e) {
                    console.log('Storage clearing completed with some limitations');
                }
            """)
            
            # Clear all cookies and additional storage
            await self._clear_all_browser_data()
            
            self.logger.info("🚀 Browser started successfully with complete session isolation")
            
        except Exception as e:
            await self.stop()
            raise BrowserError(f"Failed to start browser: {e}")
    
    async def _clear_all_browser_data(self):
        """Clear all browser data for complete session isolation."""
        try:
            if self.context:
                # Clear cookies
                await self.context.clear_cookies()
                
                # Clear permissions
                await self.context.clear_permissions()
                
                self.logger.debug("🧹 Cleared all browser cookies and permissions")
                
        except Exception as e:
            self.logger.warning(f"⚠️ Some browser data clearing failed: {e}")
    
    async def stop(self):
        try:
            # Clean browser resources
            if self.page:
                await self.page.close()
            if self.context:
                await self.context.close()
            if self.browser:
                await self.browser.close()
            if self.playwright:
                await self.playwright.stop()
                
            # Clean up temporary user data directory
            if self.temp_user_data_dir and self.temp_user_data_dir.exists():
                try:
                    shutil.rmtree(self.temp_user_data_dir)
                    self.logger.info(f"🗑️ Cleaned up temporary browser directory: {self.temp_user_data_dir}")
                except Exception as e:
                    self.logger.warning(f"⚠️ Failed to clean up temp directory: {e}")
                    
        except Exception as e:
            self.logger.error(f"Error stopping browser: {e}")
        finally:
            self.page = None
            self.context = None
            self.browser = None
            self.playwright = None
            self.temp_user_data_dir = None
    
    @asynccontextmanager
    async def session(self):
        await self.start()
        try:
            yield self
        finally:
            await self.stop()
    
    async def navigate_to(self, url: str, timeout: int = 30000) -> bool:
        if not self.page:
            raise BrowserError("Browser not started")
        
        try:
            # Clear any existing storage before navigation for extra isolation
            await self._clear_all_browser_data()
            
            response = await self.page.goto(url, timeout=timeout, wait_until='networkidle')
            if response and response.status >= 400:
                self.logger.warning(f"HTTP {response.status} when navigating to {url}")
                return False
            
            await self.page.wait_for_load_state('networkidle', timeout=timeout)
            self.logger.info(f"✅ Successfully navigated to {url} with isolated session")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to navigate to {url}: {e}")
            return False
    
    async def force_clear_storage(self) -> None:
        """Force clear all browser storage during a session."""
        if not self.page:
            return
            
        try:
            # Clear storage via JavaScript
            await self.page.evaluate("""
                () => {
                    try {
                        localStorage.clear();
                        sessionStorage.clear();
                        if ('caches' in window) {
                            caches.keys().then(names => {
                                names.forEach(name => caches.delete(name));
                            });
                        }
                        if ('indexedDB' in window) {
                            indexedDB.databases().then(databases => {
                                databases.forEach(db => indexedDB.deleteDatabase(db.name));
                            });
                        }
                    } catch (e) {
                        console.log('Storage clearing completed with some limitations');
                    }
                }
            """)
            
            # Clear cookies and permissions
            await self._clear_all_browser_data()
            self.logger.debug("🧹 Force cleared all browser storage")
            
        except Exception as e:
            self.logger.warning(f"⚠️ Force storage clear failed: {e}")
    
    async def take_screenshot(self, output_path: str) -> bool:
        if not self.page:
            raise BrowserError("Browser not started")
        
        try:
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            
            if output_path.endswith('.jpg') or output_path.endswith('.jpeg'):
                await self.page.screenshot(
                    path=output_path,
                    full_page=True,
                    quality=self.screenshot_quality,
                    type='jpeg'
                )
            else:
                await self.page.screenshot(
                    path=output_path,
                    full_page=True,
                    type='png'
                )
            
            self.logger.debug(f"Screenshot saved to {output_path}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to take screenshot: {e}")
            return False
    
    async def click_element(self, selector: str, timeout: int = 10000) -> bool:
        if not self.page:
            raise BrowserError("Browser not started")
        
        self.logger.debug(f"Attempting to click element: {selector}")
        
        try:
            # Strategy 1: Wait for element and check visibility first
            try:
                await self.page.wait_for_selector(selector, timeout=timeout, state='visible')
                element = self.page.locator(selector).first
                
                # Check if element is actually clickable
                if await element.is_visible() and await element.is_enabled():
                    await element.click(timeout=5000)
                    await self.page.wait_for_timeout(1000)
                    self.logger.debug(f"Standard click successful: {selector}")
                    return True
            except Exception as e:
                self.logger.debug(f"Standard click failed for {selector}: {e}")
            
            # Strategy 2: Try scrolling to element and clicking
            try:
                element = self.page.locator(selector).first
                if await element.count() > 0:
                    await element.scroll_into_view_if_needed()
                    await self.page.wait_for_timeout(500)
                    await element.click(force=True)
                    await self.page.wait_for_timeout(1000)
                    self.logger.debug(f"Scroll and force click successful: {selector}")
                    return True
            except Exception as e:
                self.logger.debug(f"Scroll and click failed for {selector}: {e}")
            
            # Strategy 3: Try with JavaScript dispatch events
            try:
                result = await self.page.evaluate(f"""
                    () => {{
                        const element = document.querySelector('{selector}');
                        if (element) {{
                            // Scroll element into view
                            element.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
                            
                            // Dispatch mouse events in sequence
                            const events = ['mouseover', 'mousedown', 'mouseup', 'click'];
                            events.forEach(eventType => {{
                                const event = new MouseEvent(eventType, {{
                                    view: window,
                                    bubbles: true,
                                    cancelable: true
                                }});
                                element.dispatchEvent(event);
                            }});
                            
                            return {{ success: true, tagName: element.tagName, text: element.textContent?.trim() || '' }};
                        }}
                        return {{ success: false }};
                    }}
                """)
                
                if result and result.get('success'):
                    await self.page.wait_for_timeout(1500)
                    self.logger.debug(f"JS event dispatch successful: {selector} ({result.get('tagName')}: '{result.get('text')[:50]}')")
                    return True
            except Exception as e:
                self.logger.debug(f"JS event dispatch failed for {selector}: {e}")
            
            # Strategy 4: Try finding similar elements if exact selector fails
            try:
                similar_result = await self._find_and_click_similar_element(selector)
                if similar_result:
                    self.logger.debug(f"Similar element click successful for: {selector}")
                    return True
            except Exception as e:
                self.logger.debug(f"Similar element search failed for {selector}: {e}")
            
            self.logger.error(f"All click strategies failed for: {selector}")
            return False
            
        except Exception as e:
            self.logger.error(f"Failed to click {selector}: {e}")
            return False
    
    async def fill_input(self, selector: str, value: str, timeout: int = 5000) -> bool:
        """Fill input with fallback to smart_fill_input method."""
        if not self.page:
            raise BrowserError("Browser not started")
        
        try:
            # Try standard fill first
            await self.page.wait_for_selector(selector, timeout=timeout)
            await self.page.fill(selector, value)
            await self.page.wait_for_timeout(500)
            self.logger.debug(f"Filled input {selector} with value")
            return True
            
        except Exception as e:
            self.logger.debug(f"Standard fill failed for {selector}: {e}, trying smart fill")
            # Fallback to enhanced filling method
            return await self.smart_fill_input(selector, value, timeout)
    
    async def select_option(self, selector: str, value: str, timeout: int = 5000) -> bool:
        if not self.page:
            raise BrowserError("Browser not started")
        
        try:
            await self.page.wait_for_selector(selector, timeout=timeout)
            await self.page.select_option(selector, value)
            await self.page.wait_for_timeout(500)
            self.logger.debug(f"Selected option {value} in {selector}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to select option in {selector}: {e}")
            return False
    
    async def get_page_text(self) -> str:
        if not self.page:
            raise BrowserError("Browser not started")
        
        try:
            return await self.page.inner_text('body')
        except Exception as e:
            self.logger.error(f"Failed to get page text: {e}")
            return ""
    
    async def wait_for_navigation(self, timeout: int = 10000):
        if not self.page:
            raise BrowserError("Browser not started")
        
        try:
            await self.page.wait_for_load_state('networkidle', timeout=timeout)
        except Exception as e:
            self.logger.error(f"Navigation timeout: {e}")
    
    async def is_element_present(self, selector: str) -> bool:
        if not self.page:
            return False
        
        try:
            element = await self.page.query_selector(selector)
            return element is not None
        except Exception:
            return False
    
    async def get_current_url(self) -> str:
        if not self.page:
            return ""
        return self.page.url
    
    async def click_coordinates(self, x_pct: float, y_pct: float, w_pct: float = None, h_pct: float = None) -> bool:
        """Click at specific screen coordinates using percentage-based positioning.
        
        Args:
            x_pct: X coordinate as percentage of viewport width (0-100)
            y_pct: Y coordinate as percentage of viewport height (0-100)
            w_pct: Optional width percentage for bounding box center calculation
            h_pct: Optional height percentage for bounding box center calculation
            
        Returns:
            bool: True if click succeeded, False otherwise
        """
        if not self.page:
            raise BrowserError("Browser not started")
        
        try:
            # Get viewport dimensions
            viewport = await self.page.viewport_size()
            viewport_width = viewport["width"]
            viewport_height = viewport["height"]
            
            # Calculate target coordinates
            if w_pct and h_pct:
                # Click center of bounding box
                x = viewport_width * (x_pct + w_pct / 2) / 100
                y = viewport_height * (y_pct + h_pct / 2) / 100
                self.logger.debug(f"Clicking center of bounding box at ({x_pct}%, {y_pct}%) size ({w_pct}%, {h_pct}%)")
            else:
                # Click specific point
                x = viewport_width * x_pct / 100
                y = viewport_height * y_pct / 100
                self.logger.debug(f"Clicking point at ({x_pct}%, {y_pct}%)")
            
            # Ensure coordinates are within viewport
            x = max(0, min(x, viewport_width - 1))
            y = max(0, min(y, viewport_height - 1))
            
            self.logger.info(f"Coordinate click: ({x:.1f}, {y:.1f}) in {viewport_width}x{viewport_height} viewport")
            
            # Perform the click with mouse
            await self.page.mouse.click(x, y)
            await self.page.wait_for_timeout(1000)  # Wait for potential page changes
            
            self.logger.info(f"✅ Coordinate click successful at ({x:.1f}, {y:.1f})")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to click coordinates ({x_pct}%, {y_pct}%): {e}")
            return False
    
    async def _find_and_click_similar_element(self, original_selector: str) -> bool:
        """Try to find and click similar elements when exact selector fails."""
        try:
            # Extract useful parts from the selector
            text_patterns = self._extract_text_from_selector(original_selector)
            
            # Try alternative selectors based on common patterns
            alternative_selectors = self._generate_alternative_selectors(original_selector)
            
            for alt_selector in alternative_selectors:
                try:
                    if await self.is_element_present(alt_selector):
                        element = self.page.locator(alt_selector).first
                        if await element.is_visible():
                            await element.click(force=True)
                            await self.page.wait_for_timeout(1000)
                            self.logger.debug(f"Alternative selector worked: {alt_selector}")
                            return True
                except Exception:
                    continue
            
            # Try text-based search for buttons and links
            for text_pattern in text_patterns:
                try:
                    result = await self.page.evaluate(f"""
                        () => {{
                            const elements = Array.from(document.querySelectorAll('button, a, [role="button"], input[type="button"], input[type="submit"]'));
                            const target = elements.find(el => {{
                                const text = el.textContent?.toLowerCase().trim() || '';
                                const value = el.value?.toLowerCase().trim() || '';
                                return text.includes('{text_pattern.lower()}') || value.includes('{text_pattern.lower()}');
                            }});
                            
                            if (target && target.offsetParent !== null) {{
                                target.click();
                                return {{ success: true, text: target.textContent?.trim() || target.value || '' }};
                            }}
                            return {{ success: false }};
                        }}
                    """)
                    
                    if result and result.get('success'):
                        await self.page.wait_for_timeout(1000)
                        self.logger.debug(f"Text-based click successful: '{text_pattern}' -> '{result.get('text')}'")
                        return True
                except Exception:
                    continue
            
            return False
            
        except Exception as e:
            self.logger.debug(f"Similar element search error: {e}")
            return False
    
    def _extract_text_from_selector(self, selector: str) -> list:
        """Extract potential text content from CSS selectors."""
        import re
        
        text_patterns = []
        
        # Extract text from :has-text() or :contains()
        text_matches = re.findall(r':has-text\(["\']([^"\'\']+)["\']\)', selector)
        text_patterns.extend(text_matches)
        
        text_matches = re.findall(r':contains\(["\']([^"\'\']+)["\']\)', selector)
        text_patterns.extend(text_matches)
        
        # Extract quoted text
        quoted_matches = re.findall(r'["\']([^"\'\']+)["\']', selector)
        text_patterns.extend(quoted_matches)
        
        # Common button/link keywords
        keywords = ['next', 'continue', 'submit', 'start', 'begin', 'male', 'female', 'yes', 'no']
        for keyword in keywords:
            if keyword.lower() in selector.lower():
                text_patterns.append(keyword)
        
        return list(set(text_patterns))  # Remove duplicates
    
    def _generate_alternative_selectors(self, original_selector: str) -> list:
        """Generate alternative selectors when the original fails."""
        alternatives = []
        
        # If selector is too specific, try broader versions
        if '>' in original_selector or '+' in original_selector or '~' in original_selector:
            # Try just the last part
            parts = original_selector.split()[-1]
            if parts:
                alternatives.append(parts)
        
        # Try common substitutions
        common_substitutions = {
            ':nth-child(': ':nth-of-type(',
            ':nth-of-type(': ':nth-child(',
            'button:has-text': 'button:contains',
            ':contains': ':has-text',
            'div:nth-': 'div:first-',
            'div:first-': 'div:last-',
        }
        
        for old, new in common_substitutions.items():
            if old in original_selector:
                alternatives.append(original_selector.replace(old, new))
        
        # Try removing pseudo-selectors
        import re
        simplified = re.sub(r':(nth-child|nth-of-type|first-child|last-child)\([^)]+\)', '', original_selector)
        if simplified != original_selector:
            alternatives.append(simplified)
        
        # Try just the element type
        element_match = re.match(r'^([a-zA-Z]+)', original_selector)
        if element_match:
            alternatives.append(element_match.group(1))
        
        return alternatives
    
    async def wait_for_element_to_be_clickable(self, selector: str, timeout: int = 10000) -> bool:
        """Wait for element to be both visible and enabled."""
        try:
            await self.page.wait_for_selector(selector, timeout=timeout, state='visible')
            
            # Wait for element to be enabled
            await self.page.wait_for_function(f"""
                () => {{
                    const element = document.querySelector('{selector}');
                    return element && !element.disabled && element.offsetParent !== null;
                }}
            """, timeout=timeout)
            
            return True
        except Exception:
            return False
    
    async def smart_fill_input(self, selector: str, value: str, timeout: int = 5000) -> bool:
        """Enhanced input filling with better error handling."""
        if not self.page:
            raise BrowserError("Browser not started")
        
        try:
            # Wait for element to be ready
            await self.page.wait_for_selector(selector, timeout=timeout, state='visible')
            element = self.page.locator(selector).first
            
            # Clear existing content
            await element.click()
            await element.fill('')
            await self.page.wait_for_timeout(200)
            
            # Type new value
            await element.type(value, delay=50)
            await self.page.wait_for_timeout(300)
            
            # Verify the value was set
            actual_value = await element.input_value()
            if actual_value == value:
                self.logger.debug(f"Successfully filled input {selector} with '{value}'")
                return True
            else:
                self.logger.warning(f"Input value mismatch. Expected: '{value}', Got: '{actual_value}'")
                return False
                
        except Exception as e:
            self.logger.error(f"Failed to fill input {selector}: {e}")
            return False