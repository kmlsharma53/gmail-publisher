from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
import os
from dotenv import load_dotenv
from services import get_auth_flow, get_credentials

# Load environment variables
load_dotenv()

# Allow OAuth over HTTP for local testing
os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'

app = FastAPI()

# Add session middleware for OAuth state
app.add_middleware(
    SessionMiddleware, 
    secret_key=os.getenv("SECRET_KEY", "your-secret-key"),
    https_only=False,  # Allow HTTP for localhost
    same_site="lax"    # Relax cookie policy for redirects
)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="static")

from google.auth.exceptions import RefreshError

@app.exception_handler(RefreshError)
async def refresh_error_handler(request: Request, exc: RefreshError):
    print(f"RefreshError caught: {exc}")
    request.session.clear()
    if request.method == "POST":
        return JSONResponse(status_code=401, content={"detail": "Session expired, please re-authenticate"})
    return RedirectResponse(url="/auth")

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    creds = get_credentials(request.session)
    if not creds:
        return templates.TemplateResponse("index.html", {"request": request, "authenticated": False})
    return templates.TemplateResponse("index.html", {"request": request, "authenticated": True})

@app.get("/auth")
async def auth(request: Request):
    # Clear any existing session to prevent state conflicts
    request.session.clear()
    
    flow = get_auth_flow()
    authorization_url, state = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true',
        prompt='consent'
    )
    request.session['state'] = state
    print(f"DEBUG: Auth started. State set in session: {state}")
    return RedirectResponse(authorization_url)

@app.get("/callback")
async def callback(request: Request):
    state = request.session.get('state')
    url_state = request.query_params.get('state')
    print(f"DEBUG: Callback received. Session state: {state}, URL state: {url_state}")
    
    if not state:
        print("DEBUG: State missing from session!")
        raise HTTPException(status_code=400, detail="State not found in session")
    
    flow = get_auth_flow(state=state)
    try:
        flow.fetch_token(authorization_response=str(request.url))
    except Exception as e:
        print(f"OAuth Error: {e}")
        print(f"DEBUG: Mismatch details - Session: {state}, URL: {url_state}")
        return HTMLResponse(content=f"""
            <h1>Authentication Failed</h1>
            <p>Error: {e}</p>
            <p>Debug info: Session State: {state}, URL State: {url_state}</p>
            <p><strong>Try opening this in an Incognito/Private window.</strong></p>
            <p><a href="/auth">Click here to try again</a></p>
        """, status_code=400)
    
    credentials = flow.credentials
    request.session['credentials'] = {
        'token': credentials.token,
        'refresh_token': credentials.refresh_token,
        'token_uri': credentials.token_uri,
        'client_id': credentials.client_id,
        'client_secret': credentials.client_secret,
        'scopes': credentials.scopes
    }
    
    return RedirectResponse("/")

@app.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/")

@app.post("/fetch-list")
async def fetch_list(request: Request):
    creds = get_credentials(request.session)
    if not creds:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    data = await request.json()
    start_date = data.get('start_date')
    end_date = data.get('end_date')
    
    if not start_date or not end_date:
        raise HTTPException(status_code=400, detail="Start and end dates are required")
    
    from services import get_gmail_service, fetch_emails
    
    service = get_gmail_service(creds)
    emails = fetch_emails(service, start_date, end_date)
    return emails

@app.post("/financial-insights")
async def financial_insights(request: Request):
    creds = get_credentials(request.session)
    if not creds:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    data = await request.json()
    start_date = data.get('start_date')
    end_date = data.get('end_date')
    
    if not start_date or not end_date:
        raise HTTPException(status_code=400, detail="Start and end dates are required")
    
    from services import get_gmail_service, fetch_emails, get_financial_insights
    
    service = get_gmail_service(creds)
    emails = fetch_emails(service, start_date, end_date)
    insights = await get_financial_insights(service, emails)
    
    return insights

@app.post("/analyze-one/{email_id}")
async def analyze_one(email_id: str, request: Request):
    creds = get_credentials(request.session)
    if not creds:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    from services import get_gmail_service, fetch_email_details, analyze_single_email
    
    service = get_gmail_service(creds)
    # We need full details for better analysis
    details = fetch_email_details(service, email_id)
    if not details:
        raise HTTPException(status_code=404, detail="Email not found")
        
    result = await analyze_single_email(details)
    return result

@app.get("/email/{email_id}")
async def get_email_details(email_id: str, request: Request):
    creds = get_credentials(request.session)
    if not creds:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    from services import get_gmail_service, fetch_email_details
    service = get_gmail_service(creds)
    details = fetch_email_details(service, email_id)
    
    if not details:
        raise HTTPException(status_code=404, detail="Email not found")
    
    return details

@app.post("/email/{email_id}/query")
async def query_email(email_id: str, request: Request):
    creds = get_credentials(request.session)
    if not creds:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    data = await request.json()
    query = data.get('query')
    if not query:
        raise HTTPException(status_code=400, detail="Query is required")
    
    from services import get_gmail_service, fetch_email_details, answer_email_query, generate_suggested_responses
    
    service = get_gmail_service(creds)
    # We need the body to answer the question
    details = fetch_email_details(service, email_id)
    
    if not details:
        raise HTTPException(status_code=404, detail="Email not found")
        
    answer = answer_email_query(details['body'], query)
    
    # Also generate suggestions if not already present (could optimize this)
    suggestions = generate_suggested_responses(details['body'])
    
    return {"answer": answer, "suggestions": suggestions}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
