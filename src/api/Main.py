from __future__ import annotations

from AppBuilder import AppBuilder

app = AppBuilder().fast_api

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.Main:app", host="0.0.0.0", port=8080, reload=False)
