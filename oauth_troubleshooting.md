# OAuth Troubleshooting: "Access blocked: This app’s request is invalid"

This error almost always means the **Authorized redirect URI** in the Google Cloud Console does not match what the application is sending.

## 1. Check Redirect URI in Google Cloud Console
1.  Go to [Google Cloud Console > Credentials](https://console.cloud.google.com/apis/credentials).
2.  Click on the name of your OAuth 2.0 Client ID (e.g., "Gmail Analyser Web").
3.  Look at the **"Authorized redirect URIs"** section.
4.  **It must contain exactly**:
    ```
    http://localhost:8000/callback
    ```
    *   Check for `https` vs `http`.
    *   Check for trailing slashes (e.g., `.../callback/` is wrong).
    *   Check the port is `8000`.

## 2. Check Test Users (If App is in Testing Mode)
1.  Go to [OAuth consent screen](https://console.cloud.google.com/apis/credentials/consent).
2.  Under **"Test users"**, make sure your email address is listed.
3.  If not, click **"Add Users"** and add yourself.

## 3. Download Updated Credentials (If you changed anything)
If you made changes to the Redirect URI:
1.  Download the JSON again.
2.  Update `credentials.json` in the project folder.
3.  **Important**: Ensure the `redirect_uris` list in `credentials.json` also contains `http://localhost:8000/callback`.

## 4. Retry
1.  Let me know when you've verified these settings.
2.  I will restart the server.
3.  Try clicking "Connect Gmail" again.
