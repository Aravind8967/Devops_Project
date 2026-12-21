from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def read_root():
    return {"status": "ok", "message": "Hello this is Aravind"}

@app.get("/health")
def health_check():
    return {"status": "healthy"}