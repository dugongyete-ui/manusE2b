import asyncio
import os
import logging
import httpx
from typing import Optional, List, BinaryIO, Any
from e2b import Sandbox as E2BSandboxSDK
from app.domain.external.sandbox import Sandbox, Browser
from app.domain.models.tool_result import ToolResult
from app.infrastructure.external.browser.browser_use_browser import BrowserUseBrowser
from app.infrastructure.external.browser.playwright_browser import PlaywrightBrowser
from app.core.config import get_settings

logger = logging.getLogger(__name__)

class E2BSandbox(Sandbox):
    """E2B Sandbox implementation that replaces DockerSandbox."""
    
    def __init__(self, e2b_sandbox: E2BSandboxSDK):
        self.e2b_sandbox = e2b_sandbox
        self._id = e2b_sandbox.sandbox_id
        # E2B provides public URLs for exposed ports
        # Port 8080 is our FastAPI app, 9222 is Chrome CDP
        self._ip = e2b_sandbox.get_host(8080)
        self.base_url = f"http://{self._ip}"
        self._cdp_url = f"http://{e2b_sandbox.get_host(9222)}"
        self._vnc_url = f"wss://{e2b_sandbox.get_host(5901)}" # E2B uses wss for public endpoints
        self.client = httpx.AsyncClient(timeout=600)
        logger.info(f"E2B Sandbox created: {self.id}, Hostname: {self.ip}")

    @property
    def id(self) -> str:
        return self._id

    @property
    def ip(self) -> str:
        return self._ip

    @property
    def cdp_url(self) -> str:
        return self._cdp_url

    @property
    def vnc_url(self) -> str:
        return self._vnc_url

    async def destroy(self) -> bool:
        """Destroy E2B sandbox"""
        try:
            await asyncio.to_thread(self.e2b_sandbox.kill)
            return True
        except Exception as e:
            logger.error(f"Failed to destroy E2B sandbox: {str(e)}")
            return False

    async def get_browser(self) -> Browser:
        """Get browser instance connected to E2B sandbox"""
        settings = get_settings()
        engine = (settings.browser_engine or "browser_use").lower().strip()
        if engine == "browser_use":
            return BrowserUseBrowser(self.cdp_url)
        return PlaywrightBrowser(self.cdp_url)

    @classmethod
    async def create(cls) -> Sandbox:
        """Create a new E2B sandbox instance using our custom template"""
        settings = get_settings()
        api_key = os.getenv("E2B_API_KEY")
        # Template ID from config or default
        template_id = getattr(settings, "e2b_template_id", "efb1pjfnzc3d7di190ms")
        
        logger.info(f"Creating E2B sandbox from template: {template_id}")
        e2b_sandbox = await asyncio.to_thread(
            E2BSandboxSDK.create,
            template=template_id,
            api_key=api_key
        )
        instance = cls(e2b_sandbox)
        await instance.ensure_sandbox()
        return instance

    @classmethod
    async def get(cls, id: str) -> Sandbox:
        """Connect to an existing E2B sandbox"""
        api_key = os.getenv("E2B_API_KEY")
        e2b_sandbox = await asyncio.to_thread(
            E2BSandboxSDK.connect,
            sandbox_id=id,
            api_key=api_key
        )
        return cls(e2b_sandbox)

    async def ensure_sandbox(self) -> None:
        """Ensure sandbox is ready by checking that all services are RUNNING"""
        max_retries = 30
        retry_interval = 2
        
        for attempt in range(max_retries):
            try:
                response = await self.client.get(f"{self.base_url}/api/v1/supervisor/status")
                response.raise_for_status()
                tool_result = ToolResult(**response.json())
                
                if not tool_result.success:
                    await asyncio.sleep(retry_interval)
                    continue
                
                services = tool_result.data or []
                all_running = all(s.get("statename") == "RUNNING" for s in services)
                
                if all_running and services:
                    logger.info(f"All {len(services)} services are RUNNING - E2B sandbox is ready")
                    return
                
                await asyncio.sleep(retry_interval)
            except Exception as e:
                logger.warning(f"Waiting for E2B sandbox services (attempt {attempt + 1}): {str(e)}")
                await asyncio.sleep(retry_interval)
        
        logger.error("E2B Sandbox services failed to start in time")

    async def exec_command(self, session_id: str, exec_dir: str, command: str) -> ToolResult:
        response = await self.client.post(
            f"{self.base_url}/api/v1/shell/exec",
            json={"id": session_id, "exec_dir": exec_dir, "command": command}
        )
        return ToolResult(**response.json())

    async def view_shell(self, session_id: str, console: bool = False) -> ToolResult:
        response = await self.client.post(
            f"{self.base_url}/api/v1/shell/view",
            json={"id": session_id, "console": console}
        )
        return ToolResult(**response.json())

    async def wait_for_process(self, session_id: str, seconds: Optional[int] = None) -> ToolResult:
        response = await self.client.post(
            f"{self.base_url}/api/v1/shell/wait",
            json={"id": session_id, "seconds": seconds}
        )
        return ToolResult(**response.json())

    async def write_to_process(self, session_id: str, input_text: str, press_enter: bool = True) -> ToolResult:
        response = await self.client.post(
            f"{self.base_url}/api/v1/shell/write",
            json={"id": session_id, "input": input_text, "press_enter": press_enter}
        )
        return ToolResult(**response.json())

    async def kill_process(self, session_id: str) -> ToolResult:
        response = await self.client.post(
            f"{self.base_url}/api/v1/shell/kill",
            json={"id": session_id}
        )
        return ToolResult(**response.json())

    async def file_write(self, file: str, content: str, append: bool = False, 
                        leading_newline: bool = False, trailing_newline: bool = False, 
                        sudo: bool = False) -> ToolResult:
        response = await self.client.post(
            f"{self.base_url}/api/v1/file/write",
            json={
                "file": file, "content": content, "append": append,
                "leading_newline": leading_newline, "trailing_newline": trailing_newline, "sudo": sudo
            }
        )
        return ToolResult(**response.json())

    async def file_read(self, file: str, start_line: int = None, 
                        end_line: int = None, sudo: bool = False) -> ToolResult:
        response = await self.client.post(
            f"{self.base_url}/api/v1/file/read",
            json={"file": file, "start_line": start_line, "end_line": end_line, "sudo": sudo}
        )
        return ToolResult(**response.json())
        
    async def file_exists(self, path: str) -> ToolResult:
        response = await self.client.post(
            f"{self.base_url}/api/v1/file/exists",
            json={"path": path}
        )
        return ToolResult(**response.json())
        
    async def file_delete(self, path: str) -> ToolResult:
        response = await self.client.post(
            f"{self.base_url}/api/v1/file/delete",
            json={"path": path}
        )
        return ToolResult(**response.json())
        
    async def file_list(self, path: str) -> ToolResult:
        response = await self.client.post(
            f"{self.base_url}/api/v1/file/list",
            json={"path": path}
        )
        return ToolResult(**response.json())

    async def file_replace(self, file: str, old_str: str, new_str: str, sudo: bool = False) -> ToolResult:
        response = await self.client.post(
            f"{self.base_url}/api/v1/file/replace",
            json={"file": file, "old_str": old_str, "new_str": new_str, "sudo": sudo}
        )
        return ToolResult(**response.json())

    async def file_search(self, file: str, regex: str, sudo: bool = False) -> ToolResult:
        response = await self.client.post(
            f"{self.base_url}/api/v1/file/search",
            json={"file": file, "regex": regex, "sudo": sudo}
        )
        return ToolResult(**response.json())

    async def file_find(self, path: str, glob_pattern: str) -> ToolResult:
        response = await self.client.post(
            f"{self.base_url}/api/v1/file/find",
            json={"path": path, "glob": glob_pattern}
        )
        return ToolResult(**response.json())

    async def file_upload(self, file_data: BinaryIO, path: str, filename: str = None) -> ToolResult:
        files = {"file": (filename or "upload", file_data, "application/octet-stream")}
        data = {"path": path}
        response = await self.client.post(
            f"{self.base_url}/api/v1/file/upload",
            files=files,
            data=data
        )
        return ToolResult(**response.json())

    async def file_download(self, path: str) -> BinaryIO:
        response = await self.client.get(
            f"{self.base_url}/api/v1/file/download",
            params={"path": path}
        )
        response.raise_for_status()
        import io
        return io.BytesIO(response.content)
