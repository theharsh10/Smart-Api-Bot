"""Run with: python -m api.run"""

import uvicorn

from config.settings import settings

if __name__ == "__main__":
    uvicorn.run("api.app:app", host=settings.api.host, port=settings.api.port, reload=False)
