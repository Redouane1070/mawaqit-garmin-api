from fastapi import FastAPI
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from config.watchRateLimit import limiter
from controllers import mawaqitController
from controllers import mosqueDirectoryController
from controllers import watchController
from controllers import watchTimetableController

app = FastAPI()
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.include_router(mawaqitController.router)
app.include_router(watchController.router)
app.include_router(mosqueDirectoryController.router)
app.include_router(watchTimetableController.router)

@app.get("/health")
def health():
    return {"ok": True}
