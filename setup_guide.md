# How to Get `credentials.json` for Gmail API

Follow these steps to generate the required credentials from the Google Cloud Console.

## 1. Create a Project
1.  Go to the [Google Cloud Console](https://console.cloud.google.com/).
2.  Click the project dropdown in the top bar and select **"New Project"**.
3.  Name it "Gmail Analyser" and click **"Create"**.
4.  Select the newly created project.

## 2. Enable Gmail API
1.  In the left sidebar, go to **"APIs & Services"** > **"Library"**.
2.  Search for **"Gmail API"**.
3.  Click on it and click **"Enable"**.

## 3. Configure OAuth Consent Screen
1.  In the left sidebar, go to **"APIs & Services"** > **"OAuth consent screen"**.
2.  Select **"External"** (or "Internal" if you have a Google Workspace organization) and click **"Create"**.
3.  **App Information**:
    *   App name: "Gmail Analyser"
    *   User support email: Select your email.
    *   Developer contact information: Enter your email.
4.  Click **"Save and Continue"**.
5.  **Scopes**:
    *   Click **"Add or Remove Scopes"**.
    *   Search for `gmail.readonly` (or manually add `https://www.googleapis.com/auth/gmail.readonly`).
    *   Select it and click **"Update"**.
    *   Click **"Save and Continue"**.
6.  **Test Users** (Important for "External" apps):
    *   Click **"Add Users"**.
    *   Enter your own Gmail address (the one you want to analyze).
    *   Click **"Save and Continue"**.

## 4. Create Credentials
1.  In the left sidebar, go to **"APIs & Services"** > **"Credentials"**.
2.  Click **"Create Credentials"** (top bar) > **"OAuth client ID"**.
3.  **Application type**: Select **"Web application"**.
4.  **Name**: "Gmail Analyser Web".
5.  **Authorized redirect URIs**:
    *   Click **"Add URI"**.
    *   Enter: `http://localhost:8000/callback`
    *   *(Note: This must match exactly what is in our code)*.
6.  Click **"Create"**.

## 5. Download JSON
1.  A popup will appear with your Client ID and Secret.
2.  Click **"Download JSON"**.
3.  Rename the downloaded file to `credentials.json`.
4.  Move this file to your project folder: `/Users/kamalsharma/ai/projects/gmail_analyser/credentials.json`.
