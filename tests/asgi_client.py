"""
tests/asgi_client.py
--------------------
Lightweight, dependency-free ASGI Test Client for testing FastAPI applications.
Bypasses the missing 'httpx' dependency requirement of starlette.testclient.TestClient
and avoids WinError 10013 socket permission restrictions on Windows sandboxes by dispatching
directly through the ASGI 3.0 interface in-process.
"""

import asyncio
import io
import json
import urllib.parse
from typing import Dict, Any, Optional, Union, List, Tuple


class ASGIResponse:
    def __init__(self, status_code: int, headers: Dict[str, str], body: bytes):
        self.status_code = status_code
        self.headers = headers
        self.content = body
        self._text: Optional[str] = None
        self._json: Any = None

    @property
    def text(self) -> str:
        if self._text is None:
            self._text = self.content.decode("utf-8", errors="replace")
        return self._text

    def json(self) -> Any:
        if self._json is None:
            self._json = json.loads(self.text)
        return self._json


class TestASGIClient:
    def __init__(self, app):
        self.app = app

    def request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Any] = None,
        data: Optional[Union[Dict[str, Any], bytes, str]] = None,
        files: Optional[List[Tuple[str, Tuple[str, bytes, str]]]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> ASGIResponse:
        return asyncio.run(
            self._async_request(
                method=method,
                path=path,
                params=params,
                json_data=json_data,
                data=data,
                files=files,
                headers=headers,
            )
        )

    async def _async_request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Any] = None,
        data: Optional[Union[Dict[str, Any], bytes, str]] = None,
        files: Optional[List[Tuple[str, Tuple[str, bytes, str]]]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> ASGIResponse:
        parsed_url = urllib.parse.urlparse(path)
        raw_path = parsed_url.path
        query_string = parsed_url.query

        if params:
            query_parts = []
            if query_string:
                query_parts.append(query_string)
            query_parts.append(urllib.parse.urlencode(params))
            query_string = "&".join(query_parts)

        req_headers = {
            "host": "testserver",
            "user-agent": "test-asgi-client",
        }
        if headers:
            for k, v in headers.items():
                req_headers[k.lower()] = v

        body_bytes = b""
        if json_data is not None:
            body_bytes = json.dumps(json_data).encode("utf-8")
            req_headers["content-type"] = "application/json"
        elif files:
            boundary = "----WebKitFormBoundary7MA4YWxkTrZu0gW"
            req_headers["content-type"] = f"multipart/form-data; boundary={boundary}"
            buf = io.BytesIO()

            # Add form data if present
            if isinstance(data, dict):
                for k, v in data.items():
                    buf.write(f"--{boundary}\r\n".encode("utf-8"))
                    buf.write(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode("utf-8"))
                    buf.write(str(v).encode("utf-8") + b"\r\n")

            # Add files
            for field_name, file_tuple in files:
                filename, file_content, mime_type = file_tuple
                buf.write(f"--{boundary}\r\n".encode("utf-8"))
                buf.write(
                    f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode("utf-8")
                )
                buf.write(f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8"))
                buf.write(file_content + b"\r\n")

            buf.write(f"--{boundary}--\r\n".encode("utf-8"))
            body_bytes = buf.getvalue()
        elif data is not None:
            if isinstance(data, dict):
                body_bytes = urllib.parse.urlencode(data).encode("utf-8")
                req_headers["content-type"] = "application/x-www-form-urlencoded"
            elif isinstance(data, str):
                body_bytes = data.encode("utf-8")
            elif isinstance(data, bytes):
                body_bytes = data

        req_headers["content-length"] = str(len(body_bytes))

        # ASGI Scope
        asgi_headers = [
            (k.encode("latin-1"), v.encode("latin-1"))
            for k, v in req_headers.items()
        ]
        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.0"},
            "http_version": "1.1",
            "method": method.upper(),
            "scheme": "http",
            "path": urllib.parse.unquote(raw_path),
            "raw_path": raw_path.encode("latin-1"),
            "query_string": query_string.encode("latin-1"),
            "headers": asgi_headers,
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
        }

        request_complete = False
        response_complete = asyncio.Event()

        async def receive():
            nonlocal request_complete
            if request_complete:
                await response_complete.wait()
                return {"type": "http.disconnect"}

            request_complete = True
            return {
                "type": "http.request",
                "body": body_bytes,
                "more_body": False,
            }

        status_code = 500
        resp_headers = {}
        resp_body_parts = []

        async def send(message):
            nonlocal status_code, resp_headers, resp_body_parts
            msg_type = message.get("type")
            if msg_type == "http.response.start":
                status_code = message.get("status", 500)
                for hk, hv in message.get("headers", []):
                    resp_headers[hk.decode("latin-1").lower()] = hv.decode("latin-1")
            elif msg_type == "http.response.body":
                resp_body_parts.append(message.get("body", b""))
                if not message.get("more_body", False):
                    response_complete.set()

        await self.app(scope, receive, send)
        return ASGIResponse(status_code, resp_headers, b"".join(resp_body_parts))

    def get(self, path: str, params: Optional[Dict[str, Any]] = None, headers: Optional[Dict[str, str]] = None) -> ASGIResponse:
        return self.request("GET", path, params=params, headers=headers)

    def post(
        self,
        path: str,
        json_data: Optional[Any] = None,
        data: Optional[Any] = None,
        files: Optional[List[Tuple[str, Tuple[str, bytes, str]]]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> ASGIResponse:
        return self.request("POST", path, json_data=json_data, data=data, files=files, headers=headers)

    def put(
        self,
        path: str,
        json_data: Optional[Any] = None,
        data: Optional[Any] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> ASGIResponse:
        return self.request("PUT", path, json_data=json_data, data=data, headers=headers)

    def delete(self, path: str, headers: Optional[Dict[str, str]] = None) -> ASGIResponse:
        return self.request("DELETE", path, headers=headers)
