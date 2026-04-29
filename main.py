from fastapi import FastAPI
from controllers import mawaqitController
from controllers import watchController

app = FastAPI()

app.include_router(mawaqitController.router)
app.include_router(watchController.router)

@app.get("/health")
def health():
    return {"ok": True}