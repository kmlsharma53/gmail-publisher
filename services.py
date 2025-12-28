import os
import redis
from openai import OpenAI
from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Initialize Redis
redis_client = redis.Redis(host='localhost', port=6379, db=0)

# Initialize OpenAI
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']
CREDENTIALS_FILE = 'credentials.json'

def get_auth_flow(state=None):
    if not os.path.exists(CREDENTIALS_FILE):
        raise FileNotFoundError(f"Please place {CREDENTIALS_FILE} in the project root.")
    
    flow = Flow.from_client_secrets_file(
        CREDENTIALS_FILE,
        scopes=SCOPES,
        state=state
    )
    flow.redirect_uri = 'http://localhost:8000/callback'
    return flow

def get_credentials(session):
    if 'credentials' not in session:
        return None
    
    creds_data = session['credentials']
    creds = Credentials(
        token=creds_data.get('token'),
        refresh_token=creds_data.get('refresh_token'),
        token_uri=creds_data.get('token_uri'),
        client_id=creds_data.get('client_id'),
        client_secret=creds_data.get('client_secret'),
        scopes=creds_data.get('scopes')
    )
    
    # Check if token is expired and refresh if possible
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            # Update session with new token
            session['credentials']['token'] = creds.token
        except Exception as e:
            print(f"Error refreshing token: {e}")
            return None
            
    return creds

def get_gmail_service(credentials):
    from googleapiclient.discovery import build
    return build('gmail', 'v1', credentials=credentials)

def fetch_emails(service, start_date, end_date):
    # Convert dates to query format (YYYY/MM/DD)
    query = f"after:{start_date} before:{end_date}"
    
    results = service.users().messages().list(userId='me', q=query).execute()
    messages = results.get('messages', [])
    
    email_data = []
    for message in messages:
        msg = service.users().messages().get(userId='me', id=message['id']).execute()
        payload = msg['payload']
        headers = payload.get("headers")
        
        subject = next((h['value'] for h in headers if h['name'] == 'Subject'), "No Subject")
        sender = next((h['value'] for h in headers if h['name'] == 'From'), "Unknown")
        date = next((h['value'] for h in headers if h['name'] == 'Date'), "Unknown")
        snippet = msg.get('snippet', '')
        
        email_data.append({
            'id': message['id'],
            'subject': subject,
            'sender': sender,
            'date': date,
            'snippet': snippet
        })
    
    return email_data

    return email_data

async def analyze_single_email(email_data):
    # Check cache first
    cached_result = redis_client.get(f"email_analysis:{email_data['id']}")
    if cached_result:
        import json
        return json.loads(cached_result)
    
    # Analyze with OpenAI
    prompt = f"""
    Analyze the following email for financial data and summary.
    
    Subject: {email_data['subject']}
    Sender: {email_data['sender']}
    Body Snippet: {email_data.get('snippet', '')}
    Full Body (if available): {email_data.get('body', '')[:2000]}
    
    STRICT RULES:
    1. Extract "amount" ONLY if this is a personal bill, receipt, transaction, or dividend payment addressed to the user. 
    2. DO NOT extract amounts from news headlines, newsletters, or general information (e.g., "Company X raised $10M").
    3. If the email is a Newsletter, the amount should be null.
    4. Use a number (e.g. 45.99). If not found, use null.
    5. Extract "due_date" ONLY for personal bills. Use YYYY-MM-DD format. If not found, use null.
    6. "category" must be one of: [Work, Personal, Newsletter, Spam, Urgent, Other, Bill, Transaction, Dividend].
    7. "is_pending" is true if action is required.
    
    Provide a JSON response with:
    - "summary": A brief gist.
    - "category": The chosen category.
    - "is_pending": Boolean.
    - "suggested_responses": List of 3 short suggested replies.
    - "amount": Number or null.
    - "due_date": String or null.
    """
    
    try:
        # Using the sync client but in a thread pool or just await if the client supports it
        # For simplicity with the current client, we'll use the sync call but wrapped
        # Better: use the async client if available, but let's stick to the current setup and make it async-friendly
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are an email analysis assistant. Return only valid JSON."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.0, # Lower temperature for better extraction accuracy
            max_tokens=250
        )
        
        content = response.choices[0].message.content.strip()
        if content.startswith("```json"):
            content = content.replace("```json", "").replace("```", "").strip()
        
        import json
        analysis = json.loads(content)
        
        result = {
            **email_data,
            **analysis
        }
        
        # Cache result (expire in 24 hours)
        redis_client.setex(f"email_analysis:{email_data['id']}", 86400, json.dumps(result))
        return result
        
    except Exception as e:
        print(f"Error analyzing email {email_data['id']}: {e}")
        return {
            **email_data,
            "summary": "Analysis failed",
            "category": "Other",
            "is_pending": False,
            "suggested_responses": [],
            "amount": None,
            "due_date": None
        }

def fetch_email_details(service, email_id):
    # Check cache first for full details
    cached_details = redis_client.get(f"email_details:{email_id}")
    if cached_details:
        import json
        return json.loads(cached_details)

    try:
        msg = service.users().messages().get(userId='me', id=email_id, format='full').execute()
        payload = msg['payload']
        headers = payload.get("headers")
        
        subject = next((h['value'] for h in headers if h['name'] == 'Subject'), "No Subject")
        sender = next((h['value'] for h in headers if h['name'] == 'From'), "Unknown")
        date = next((h['value'] for h in headers if h['name'] == 'Date'), "Unknown")
        
        # Extract body
        body = ""
        if 'parts' in payload:
            for part in payload['parts']:
                if part['mimeType'] == 'text/plain':
                    import base64
                    data = part['body'].get('data')
                    if data:
                        body += base64.urlsafe_b64decode(data).decode()
        elif 'body' in payload:
            import base64
            data = payload['body'].get('data')
            if data:
                body = base64.urlsafe_b64decode(data).decode()
        
        details = {
            'id': email_id,
            'subject': subject,
            'sender': sender,
            'date': date,
            'body': body or msg.get('snippet', '')
        }
        
        # Cache details (expire in 24 hours)
        import json
        redis_client.setex(f"email_details:{email_id}", 86400, json.dumps(details))
        
        return details
    except Exception as e:
        print(f"Error fetching email details for {email_id}: {e}")
        return None

def generate_suggested_responses(email_body):
    prompt = f"""
    Based on the following email content, generate 3 short, professional suggested responses.
    Return them as a JSON list of strings.
    
    Email Content:
    {email_body[:2000]}
    """
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a helpful email assistant. Return only valid JSON."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=150
        )
        
        content = response.choices[0].message.content.strip()
        if content.startswith("```json"):
            content = content.replace("```json", "").replace("```", "").strip()
            
        import json
        return json.loads(content)
    except Exception as e:
        print(f"Error generating suggestions: {e}")
        return ["Thank you, I will look into it.", "Received, thanks.", "Can we discuss this later?"]

def answer_email_query(email_body, query):
    prompt = f"""
    Context (Email Content):
    {email_body[:3000]}
    
    User Query: {query}
    
    Answer the user's query based ONLY on the email content provided above. Be concise.
    """
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a helpful assistant answering questions about an email."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.5,
            max_tokens=200
        )
        
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"Error answering query: {e}")
        return "Sorry, I couldn't process your query."

async def get_financial_insights(service, emails):
    import asyncio
    
    # 1. Keyword Filtering: Only analyze emails that look financial
    financial_keywords = ['bill', 'invoice', 'payment', 'receipt', 'amount', 'due', 'transaction', 'order', 'subscription', 'dividend', 'payout', 'credited', '$', 'rs', 'eur']
    
    filtered_emails = []
    for email in emails:
        content_to_check = (email['subject'] + " " + email['snippet']).lower()
        if any(kw in content_to_check for kw in financial_keywords):
            filtered_emails.append(email)
    
    if not filtered_emails:
        return {
            'bills': [],
            'daily_spending': {},
            'daily_dividends': {},
            'total_spent': 0.0,
            'total_dividends': 0.0
        }

    # 2. Parallel AI Analysis
    tasks = [analyze_single_email(email) for email in filtered_emails]
    analyses = await asyncio.gather(*tasks)
    
    bills = []
    daily_spending = {}
    daily_dividends = {}
    total_spent = 0.0
    total_dividends = 0.0
    
    for analysis in analyses:
        category = analysis.get('category', '').lower()
        amount = analysis.get('amount')
        
        # Validation: Ignore amounts for non-financial categories
        if category in ['newsletter', 'spam', 'other', 'work']:
            amount = None
            
        if amount:
            try:
                amount_val = float(amount)
                
                # Sanity check: Ignore suspiciously large amounts (> 1 crore / 10M) 
                # unless it's explicitly a bill/transaction/dividend
                if amount_val > 10000000 and category not in ['bill', 'transaction', 'dividend']:
                    continue
                    
                import dateutil.parser as dparser
                try:
                    dt = dparser.parse(analysis['date'])
                    date_str = dt.strftime('%Y-%m-%d')
                except:
                    date_str = "Unknown"
                
                if category == 'dividend':
                    if date_str not in daily_dividends:
                        daily_dividends[date_str] = {'total': 0.0, 'emails': []}
                    daily_dividends[date_str]['total'] += amount_val
                    daily_dividends[date_str]['emails'].append({
                        'id': analysis['id'],
                        'subject': analysis['subject'],
                        'summary': analysis.get('summary', ''),
                        'amount': amount_val
                    })
                    total_dividends += amount_val
                else:
                    if date_str not in daily_spending:
                        daily_spending[date_str] = {'total': 0.0, 'emails': []}
                    
                    daily_spending[date_str]['total'] += amount_val
                    daily_spending[date_str]['emails'].append({
                        'id': analysis['id'],
                        'subject': analysis['subject'],
                        'summary': analysis.get('summary', ''),
                        'amount': amount_val
                    })
                    total_spent += amount_val
                
                if category == 'bill':
                    bills.append({
                        'id': analysis['id'],
                        'subject': analysis['subject'],
                        'amount': amount_val,
                        'due_date': analysis.get('due_date'),
                        'sender': analysis['sender']
                    })
            except (ValueError, TypeError):
                continue
                
    return {
        'bills': bills,
        'daily_spending': daily_spending,
        'daily_dividends': daily_dividends,
        'total_spent': round(total_spent, 2),
        'total_dividends': round(total_dividends, 2)
    }
