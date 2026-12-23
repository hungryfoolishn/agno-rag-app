"""Langfuse 自动登录（个人自测环境）。

NextAuth credentials 流程服务端自动化：csrf → callback → session-token，
注入到浏览器 Cookie（同 host 跨端口共享）后 302 跳转，实现"免登录直达"。
仅适用于单机自测环境（凭据在后端，不暴露给前端）。
"""
import logging

import httpx
from fastapi import APIRouter, HTTPException, Request, Response

from ..config import settings

logger = logging.getLogger(__name__)
router = APIRouter()


def _public_origin(request: Request) -> str:
    """按用户访问 Studio 的 Host 推导 Langfuse 地址（同 host，换端口 8062），保证 cookie 生效。"""
    host = request.headers.get("host", "").split(":")[0]
    scheme = request.headers.get("x-forwarded-proto", "http")
    if not host or host == "localhost":
        return settings.langfuse_public_host or f"{scheme}://localhost:8062"
    return f"{scheme}://{host}:8062"


def _public_origin_impl() -> str:
    """服务端回调地址（Langfuse 自身可达即可）。"""
    return settings.langfuse_public_host or "http://localhost:8062"


@router.get("/langfuse/sso")
async def langfuse_sso(request: Request, response: Response):
    if not settings.langfuse_secret_key:
        raise HTTPException(400, "Langfuse 未配置")
    base = settings.langfuse_host.rstrip("/")
    async with httpx.AsyncClient(base_url=base, timeout=30, follow_redirects=False) as c:
        # 1. csrf
        r1 = await c.get("/api/auth/csrf")
        csrf = r1.json().get("csrfToken")
        # 2. credentials callback
        r2 = await c.post(
            "/api/auth/callback/credentials",
            data={
                "csrfToken": csrf,
                "email": _admin_email(),
                "password": _admin_password(),
                "callbackUrl": f"{_public_origin_impl()}/",
                "json": "true",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        # 3. 提取 session cookie
        token = None
        for cookie in c.cookies.jar:
            if "session-token" in cookie.name:
                token = cookie.value
        if not token:
            logger.warning("langfuse sso: no session cookie (status %s)", r2.status_code)
            raise HTTPException(502, "Langfuse 自动登录失败（凭据错误或流程变更）")
        # 4. 注入到浏览器（host = 用户访问 Studio 的 host，与跳转目标一致）
        target = _public_origin(request)
        resp = Response(status_code=302, headers={"Location": f"{target}/"})
        resp.set_cookie(
            key="next-auth.session-token",
            value=token,
            path="/",
            httponly=True,
            samesite="lax",
        )
        return resp


def _admin_email() -> str:
    import os
    return os.getenv("LANGFUSE_ADMIN_EMAIL", "admin@local.dev")


def _admin_password() -> str:
    import os
    return os.getenv("LANGFUSE_ADMIN_PASSWORD", "")
