"""
MCP Client for Playwright Browser Automation

This module provides a JSON-RPC client to communicate with the Playwright MCP server,
enabling structured accessibility-based browser automation instead of screenshot analysis.
"""

import asyncio
import json
import logging
import subprocess
import sys
import tempfile
import shutil
import os
from typing import Dict, Any, List, Optional, Union
from pathlib import Path
import uuid


class MCPError(Exception):
    """Base exception for MCP-related errors."""
    pass


class MCPConnectionError(MCPError):
    """Raised when MCP server connection fails."""
    pass


class MCPServerError(MCPError):
    """Raised when MCP server returns an error."""
    pass


class PlaywrightMCPClient:
    """
    JSON-RPC client for communicating with Playwright MCP server.
    
    Provides structured accessibility-based browser automation by communicating
    with the @playwright/mcp Node.js server via stdio transport.
    """
    
    def __init__(self, project_root: str = None, headless: bool = True):
        """
        Initialize MCP client.
        
        Args:
            project_root: Root directory of the project (where package.json is located)
            headless: Whether to run browser in headless mode (default: True)
        """
        self.project_root = Path(project_root) if project_root else Path.cwd()
        self.headless = headless
        self.process: Optional[subprocess.Popen] = None
        self.logger = logging.getLogger(__name__)
        self._request_id = 0
        self._initialized = False
        self.temp_profile_dir = None
        self.temp_cache_dir = None
        
    async def start(self) -> None:
        """Start the MCP server process with isolated browser profile."""
        try:
            # Create temporary directories for complete isolation
            self.temp_profile_dir = tempfile.mkdtemp(prefix="mcp_profile_")
            self.temp_cache_dir = tempfile.mkdtemp(prefix="mcp_cache_")
            self.logger.info(f"🔐 Created isolated profile: {self.temp_profile_dir}")
            self.logger.info(f"🔐 Created isolated cache: {self.temp_cache_dir}")
            
            # Set environment variables to force browser isolation
            env = os.environ.copy()
            
            # Force Playwright to use our temporary directories
            env['PLAYWRIGHT_BROWSERS_PATH'] = '0'  # Use default browser install
            env['USER_DATA_DIR'] = self.temp_profile_dir
            env['CHROME_USER_DATA_DIR'] = self.temp_profile_dir
            env['TMPDIR'] = self.temp_cache_dir
            env['TEMP'] = self.temp_cache_dir
            env['TMP'] = self.temp_cache_dir
            
            # Add Chrome/Chromium flags via environment
            chrome_flags = [
                f'--user-data-dir={self.temp_profile_dir}',
                '--no-sandbox',
                '--disable-web-security',
                '--disable-features=IsolateOrigins,site-per-process',
                '--disable-site-isolation-trials',
                '--incognito',
                '--disable-plugins',
                '--disable-extensions',
                '--disable-background-networking',
                '--disable-background-timer-throttling',
                '--disable-backgrounding-occluded-windows',
                '--disable-sync',
                '--disable-translate',
                '--metrics-recording-only',
                '--disable-default-apps',
                '--mute-audio',
                '--no-first-run',
                '--disable-prompt-on-repost',
                '--disable-client-side-phishing-detection',
                '--disable-component-extensions-with-background-pages',
                '--disable-ipc-flooding-protection',
                '--password-store=basic',
                '--use-mock-keychain',
                '--force-fieldtrials=*BackgroundTracing/default/',
            ]
            env['PLAYWRIGHT_CHROMIUM_ARGS'] = ' '.join(chrome_flags)
            
            # Build MCP command with proper isolation flags
            cmd = ["npx", "@playwright/mcp"]
            if self.headless:
                cmd.append("--headless")
            
            # CRITICAL: Use MCP's native isolation flags
            cmd.extend([
                "--isolated",  # Keep browser profile in memory, don't save to disk
                "--user-data-dir", self.temp_profile_dir,  # Use our temporary directory
                "--no-sandbox",  # Disable sandbox for automation
                "--ignore-https-errors",  # Ignore HTTPS errors
                "--block-service-workers",  # Block service workers that can persist data
            ])
            
            self.logger.info(f"🚀 Starting MCP server with native isolation flags")
            self.logger.debug(f"Command: {' '.join(cmd)}")
            self.logger.debug(f"Profile dir: {self.temp_profile_dir}")
            self.logger.debug(f"Cache dir: {self.temp_cache_dir}")
            
            self.process = subprocess.Popen(
                cmd,
                cwd=self.project_root,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=0,
                env=env  # Still use custom environment for extra safety
            )
            
            # Wait for process to start
            await asyncio.sleep(2)
            
            if self.process.poll() is not None:
                stderr_output = self.process.stderr.read() if self.process.stderr else ""
                raise MCPConnectionError(f"MCP server failed to start. Error: {stderr_output}")
            
            # Initialize the connection
            await self._initialize_connection()
            self._initialized = True
            self.logger.info("✅ MCP server started with isolated browser profile")
            
        except Exception as e:
            await self.stop()
            raise MCPConnectionError(f"Failed to start MCP server: {e}")
    
    async def clear_browser_storage(self) -> Dict[str, Any]:
        """Clear all browser storage for session isolation."""
        if not self._initialized:
            raise MCPConnectionError("MCP client not initialized")
        
        try:
            # Clear storage via evaluate
            request = {
                "jsonrpc": "2.0",
                "id": self._get_request_id(),
                "method": "tools/call",
                "params": {
                    "name": "browser_evaluate",
                    "arguments": {
                        "function": """() => {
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
                                return 'Storage cleared successfully';
                            } catch (e) {
                                return 'Storage clearing completed with limitations: ' + e.message;
                            }
                        }"""
                    }
                }
            }
            
            response = await self._send_request(request)
            self.logger.debug("🧹 MCP browser storage cleared")
            return response
            
        except Exception as e:
            self.logger.warning(f"⚠️ MCP storage clearing failed: {e}")
            return {"error": str(e)}
    
    async def stop(self) -> None:
        """Stop the MCP server and cleanup ALL temporary data."""
        self._initialized = False
        
        if self.process:
            try:
                self.process.terminate()
                await asyncio.sleep(1)
                
                if self.process.poll() is None:
                    self.process.kill()
                    await asyncio.sleep(1)
                    
                self.process = None
                self.logger.info("🗑️ MCP server stopped")
                
            except Exception as e:
                self.logger.error(f"Error stopping MCP server: {e}")
        
        # Clean up temporary directories - CRITICAL for isolation
        for temp_dir, dir_name in [(self.temp_profile_dir, "profile"), 
                                   (self.temp_cache_dir, "cache")]:
            if temp_dir and os.path.exists(temp_dir):
                try:
                    # Try multiple times in case of file locks
                    for attempt in range(3):
                        try:
                            shutil.rmtree(temp_dir, ignore_errors=False)
                            self.logger.info(f"✅ Cleaned up temp {dir_name}: {temp_dir}")
                            break
                        except Exception as e:
                            if attempt < 2:
                                await asyncio.sleep(1)  # Wait for file locks to release
                            else:
                                # Force cleanup on Windows
                                if os.name == 'nt':
                                    os.system(f'rmdir /s /q "{temp_dir}"')
                                else:
                                    os.system(f'rm -rf "{temp_dir}"')
                                self.logger.warning(f"Force cleaned {dir_name}: {temp_dir}")
                except Exception as e:
                    self.logger.warning(f"Failed to clean {dir_name} dir: {e}")
        
        self.temp_profile_dir = None
        self.temp_cache_dir = None
    
    async def _initialize_connection(self) -> None:
        """Initialize the JSON-RPC connection with the MCP server."""
        # Send initialization request
        init_request = {
            "jsonrpc": "2.0",
            "id": self._get_request_id(),
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {
                    "tools": {}
                },
                "clientInfo": {
                    "name": "quiz-automation",
                    "version": "1.0.0"
                }
            }
        }
        
        response = await self._send_request(init_request)
        
        if "error" in response:
            raise MCPServerError(f"Initialization failed: {response['error']}")
        
        # Send initialized notification
        initialized_notification = {
            "jsonrpc": "2.0",
            "method": "notifications/initialized"
        }
        
        await self._send_notification(initialized_notification)
    
    async def navigate_to_url(self, url: str) -> Dict[str, Any]:
        """
        Navigate browser to the specified URL.
        
        Args:
            url: Target URL to navigate to
            
        Returns:
            Dict containing navigation result
        """
        if not self._initialized:
            raise MCPConnectionError("MCP client not initialized")
        
        request = {
            "jsonrpc": "2.0",
            "id": self._get_request_id(),
            "method": "tools/call",
            "params": {
                "name": "browser_navigate",
                "arguments": {
                    "url": url
                }
            }
        }
        
        response = await self._send_request(request)
        return self._handle_response(response)
    
    async def get_accessibility_snapshot(self) -> Dict[str, Any]:
        """
        Get the current page's accessibility tree snapshot.
        
        Returns:
            Dict containing the accessibility tree structure
        """
        if not self._initialized:
            raise MCPConnectionError("MCP client not initialized")
        
        request = {
            "jsonrpc": "2.0",
            "id": self._get_request_id(),
            "method": "tools/call",
            "params": {
                "name": "browser_snapshot",
                "arguments": {}
            }
        }
        
        response = await self._send_request(request)
        return self._handle_response(response)
    
    async def click_element(self, element_ref: str = None, element_description: str = None, role: str = None, name: str = None) -> Dict[str, Any]:
        """
        Click an element using MCP element reference and description.
        
        Args:
            element_ref: Direct element reference ID (e.g., "e49" from [ref=e49])
            element_description: Human-readable description of element (e.g., "Male button")
            role: Element role (for auto-generating description)
            name: Element accessible name (for auto-generating description)
            
        Returns:
            Dict containing click result
        """
        if not self._initialized:
            raise MCPConnectionError("MCP client not initialized")
        
        # Build arguments - both element and ref are required
        if element_ref:
            # If description not provided, try to generate one
            if not element_description:
                if role and name:
                    element_description = f"{name} {role}"
                else:
                    element_description = f"Element {element_ref}"
            
            arguments = {
                "element": element_description,
                "ref": element_ref
            }
        else:
            raise ValueError("element_ref is required for MCP clicking")
        
        request = {
            "jsonrpc": "2.0",
            "id": self._get_request_id(),
            "method": "tools/call",
            "params": {
                "name": "browser_click",
                "arguments": arguments
            }
        }
        
        response = await self._send_request(request)
        return self._handle_response(response)
    
    async def fill_input(self, element_ref: Optional[str] = None, element_description: Optional[str] = None, role: Optional[str] = None, name: Optional[str] = None, value: str = "") -> Dict[str, Any]:
        """
        Fill an input element with text.
        
        Args:
            element_ref: Direct element reference ID
            element_description: Human-readable description of element
            role: Element role (e.g., "textbox")
            name: Element accessible name
            value: Text to fill
            
        Returns:
            Dict containing fill result
        """
        if not self._initialized:
            raise MCPConnectionError("MCP client not initialized")
        
        # Build arguments similar to click_element - both element and ref are required
        if element_ref:
            # If description not provided, try to generate one
            if not element_description:
                if role and name:
                    element_description = f"{name} {role}"
                else:
                    element_description = f"Element {element_ref}"
            
            arguments = {
                "element": element_description,
                "ref": element_ref,
                "text": value
            }
        else:
            raise ValueError("element_ref is required for MCP text input")
        
        request = {
            "jsonrpc": "2.0",
            "id": self._get_request_id(),
            "method": "tools/call",
            "params": {
                "name": "browser_type",
                "arguments": arguments
            }
        }
        
        response = await self._send_request(request)
        return self._handle_response(response)
    
    async def wait_for_changes(self, timeout_ms: int = 5000) -> Dict[str, Any]:
        """
        Wait for page changes and return updated accessibility snapshot.
        
        Args:
            timeout_ms: Maximum time to wait for changes
            
        Returns:
            Dict containing updated accessibility tree
        """
        if not self._initialized:
            raise MCPConnectionError("MCP client not initialized")
        
        request = {
            "jsonrpc": "2.0",
            "id": self._get_request_id(),
            "method": "tools/call",
            "params": {
                "name": "browser_wait",
                "arguments": {
                    "timeout": timeout_ms
                }
            }
        }
        
        response = await self._send_request(request)
        return self._handle_response(response)
    
    async def take_screenshot(self, output_path: str) -> Dict[str, Any]:
        """
        Take a screenshot of the current page.
        
        Args:
            output_path: Path where to save the screenshot
            
        Returns:
            Dict containing screenshot result
        """
        if not self._initialized:
            raise MCPConnectionError("MCP client not initialized")

        request = {
            "jsonrpc": "2.0",
            "id": self._get_request_id(),
            "method": "tools/call",
            "params": {
                "name": "browser_take_screenshot",
                "arguments": {
                    "filename": output_path
                }
            }
        }

        response = await self._send_request(request)
        result = self._handle_response(response)
        
        # Extract base64 image data from MCP response and save it manually
        if isinstance(result, dict) and 'content' in result:
            for content_item in result['content']:
                if content_item.get('type') == 'image' and 'data' in content_item:
                    try:
                        # Decode base64 image data
                        import base64
                        image_data = base64.b64decode(content_item['data'])
                        
                        # Create directory if needed (handle both absolute and relative paths)
                        import os
                        dir_path = os.path.dirname(output_path)
                        if dir_path:
                            os.makedirs(dir_path, exist_ok=True)
                        
                        # Save the image data to the specified path
                        with open(output_path, 'wb') as f:
                            f.write(image_data)
                        
                        self.logger.info(f"Screenshot saved to {output_path} ({len(image_data)} bytes)")
                        break
                    except Exception as e:
                        self.logger.error(f"Failed to save screenshot: {e}")
        
        return result
    
    async def take_full_page_screenshot(self, output_path: str) -> Dict[str, Any]:
        """
        Capture full page screenshot including content outside viewport.
        Useful for capturing complete paywall/subscription pages.
        
        Args:
            output_path: Path where to save the screenshot
            
        Returns:
            Dict with screenshot info and success status
        """
        if not self._initialized:
            raise MCPConnectionError("MCP client not initialized")

        # Get page dimensions first to understand scroll requirements
        try:
            # Get current viewport and page dimensions
            dimensions_request = {
                "jsonrpc": "2.0",
                "id": self._get_request_id(),
                "method": "tools/call",
                "params": {
                    "name": "browser_snapshot",
                    "arguments": {}
                }
            }
            
            # Take full page screenshot (non-viewport constrained)
            request = {
                "jsonrpc": "2.0",
                "id": self._get_request_id(),
                "method": "tools/call",
                "params": {
                    "name": "browser_take_screenshot",
                    "arguments": {
                        "filename": output_path,
                        "fullPage": True  # Capture entire page, not just viewport
                    }
                }
            }

            response = await self._send_request(request)
            result = self._handle_response(response)
            
            screenshot_success = False
            screenshot_size = 0
            
            # Extract base64 image data from MCP response and save it manually
            if isinstance(result, dict) and 'content' in result:
                for content_item in result['content']:
                    if content_item.get('type') == 'image' and 'data' in content_item:
                        try:
                            # Decode base64 image data
                            import base64
                            image_data = base64.b64decode(content_item['data'])
                            screenshot_size = len(image_data)
                            
                            # Create directory if needed (handle both absolute and relative paths)
                            import os
                            dir_path = os.path.dirname(output_path)
                            if dir_path:
                                os.makedirs(dir_path, exist_ok=True)
                            
                            # Save the image data to the specified path
                            with open(output_path, 'wb') as f:
                                f.write(image_data)
                            
                            screenshot_success = True
                            self.logger.info(f"Full page screenshot saved to {output_path} ({screenshot_size} bytes)")
                            break
                        except Exception as e:
                            self.logger.error(f"Failed to save full page screenshot: {e}")
                            return {
                                "success": False,
                                "error": f"Failed to save screenshot: {e}",
                                "output_path": output_path
                            }
            
            if not screenshot_success:
                # Fallback to regular screenshot if full page fails
                self.logger.warning("Full page screenshot failed, attempting regular viewport screenshot")
                fallback_result = await self.take_screenshot(output_path)
                return {
                    "success": True,
                    "fallback_used": True,
                    "output_path": output_path,
                    "size_bytes": 0,
                    "mcp_result": fallback_result
                }
            
            return {
                "success": True,
                "output_path": output_path,
                "size_bytes": screenshot_size,
                "full_page": True,
                "mcp_result": result
            }
            
        except Exception as e:
            self.logger.error(f"Full page screenshot failed: {e}")
            # Fallback to regular screenshot
            try:
                self.logger.info("Attempting fallback to regular screenshot")
                fallback_result = await self.take_screenshot(output_path)
                return {
                    "success": True,
                    "fallback_used": True,
                    "error": f"Full page failed: {e}",
                    "output_path": output_path,
                    "mcp_result": fallback_result
                }
            except Exception as fallback_error:
                return {
                    "success": False,
                    "error": f"Both full page and fallback screenshots failed: {e}, {fallback_error}",
                    "output_path": output_path
                }
    
    async def _send_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Send a JSON-RPC request and wait for response."""
        if not self.process:
            raise MCPConnectionError("MCP server process not running")
        
        try:
            # Send request
            request_json = json.dumps(request) + "\n"
            self.process.stdin.write(request_json)
            self.process.stdin.flush()
            
            # Read response
            response_line = self.process.stdout.readline()
            if not response_line:
                raise MCPConnectionError("No response from MCP server")
            
            response = json.loads(response_line.strip())
            return response
            
        except Exception as e:
            raise MCPConnectionError(f"Communication error: {e}")
    
    async def _send_notification(self, notification: Dict[str, Any]) -> None:
        """Send a JSON-RPC notification (no response expected)."""
        if not self.process:
            raise MCPConnectionError("MCP server process not running")
        
        try:
            notification_json = json.dumps(notification) + "\n"
            self.process.stdin.write(notification_json)
            self.process.stdin.flush()
            
        except Exception as e:
            raise MCPConnectionError(f"Notification error: {e}")
    
    def _get_request_id(self) -> int:
        """Generate a unique request ID."""
        self._request_id += 1
        return self._request_id
    
    def _handle_response(self, response: Dict[str, Any]) -> Dict[str, Any]:
        """Handle JSON-RPC response and extract result or raise error."""
        if "error" in response:
            error = response["error"]
            raise MCPServerError(f"MCP server error: {error.get('message', 'Unknown error')}")
        
        return response.get("result", {})
    
    async def __aenter__(self):
        """Async context manager entry."""
        await self.start()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.stop()