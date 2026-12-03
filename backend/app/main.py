import hmac
import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Depends
from fastapi.security import HTTPBearer
from fastapi.responses import JSONResponse
import redis.asyncio as aioredis
from app.config import config
from app.models import init_db
from app.api.routes import router

logger = logging.getLogger('studio')
logging.basicConfig(level=logging.INFO, format='%(message)s')
rate_cache = aioredis.from_url(config.redis_url)


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield
    await rate_cache.aclose()


app = FastAPI(title='VidStudio API', version='1.0.0', lifespan=lifespan, dependencies=[Depends(HTTPBearer(auto_error=False))])


@app.middleware('http')
async def guard(request: Request, call_next):
    if request.url.path == '/api/health':
        return await call_next(request)
    if config.api_token and request.url.path.startswith('/api/'):
        provided = request.headers.get('authorization', '').removeprefix('Bearer ')
        if not hmac.compare_digest(provided, config.api_token):
            return JSONResponse({'detail': 'Unauthorized'}, status_code=401)
    if request.method not in {'GET', 'HEAD', 'OPTIONS'}:
        # Browser mutations must originate from this application. Forwarded headers are ignored.
        origin = request.headers.get('origin')
        if origin:
            from urllib.parse import urlsplit
            if urlsplit(origin).netloc != request.headers.get('host'):
                return JSONResponse({'detail': 'Cross-origin request rejected'}, status_code=403)
    client = request.client.host if request.client else 'unknown'
    try:
        key = f'studio:rate:{client}:{int(time.time() // 60)}'
        async with rate_cache.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, 65)
            count, _ = await pipe.execute()
        if count > config.rate_limit:
            return JSONResponse({'detail': 'Quá nhiều yêu cầu / Too many requests'}, status_code=429, headers={'Retry-After': '60'})
    except Exception:
        return JSONResponse({'detail': 'Redis unavailable; retry shortly'}, status_code=503)
    if request.method in {'POST', 'PUT', 'PATCH'}:
        async def bounded_body():
            chunks, size = [], 0
            async for chunk in request.stream():
                size += len(chunk)
                if size > 2 * 1024 * 1024:
                    raise ValueError('Request too large')
                chunks.append(chunk)
            # BaseHTTPMiddleware replays this bounded cache for the multipart/JSON parser.
            request._body = b''.join(chunks)
        try:
            await asyncio.wait_for(bounded_body(), timeout=30)
        except ValueError:
            return JSONResponse({'detail': 'Request body exceeds 2 MB'}, status_code=413)
        except asyncio.TimeoutError:
            return JSONResponse({'detail': 'Request body timed out'}, status_code=408)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    logger.info(json.dumps({'event': 'http', 'method': request.method, 'route': request.scope.get('route').path if request.scope.get('route') else 'unknown', 'status': response.status_code}))
    return response


@app.get('/api/health')
def health():
    return {'status': 'ok'}


app.include_router(router)
