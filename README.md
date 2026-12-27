
# Spend Check — 30-Day Rolling Purchase Tracker

A lightweight, serverless iPhone Home Screen widget and one-tap Apple Shortcut logger that tracks how many times you've made a discretionary purchase over **$50+**, **$100+**, **$500+**, and **$1,000+** in the last 30 days—without linking a bank account.

<img width="1206" height="605" alt="IMG_4519" src="https://github.com/user-attachments/assets/48fb19f0-6a7b-4034-a08c-773c4c95becf" />

## The Problem It Fixed

When you're about to buy something non-essential over $50, $100, $500, or $1,000, opening a full budgeting app or checking bank statements creates friction. Most bank-connected trackers are also slow, overbuilt, or require sharing financial credentials.

**Spend Check** solves that with a **two-second glance**:
- **See your counts instantly** on your iPhone Home Screen before making a purchase.
- **Log a purchase in two taps** using an Apple Shortcut (`Log Spend`).
- **Auto-expiring 30-day window**: purchases age out of the rolling count automatically, and DynamoDB TTL cleans up old items after 60 days.
- **Zero bank integrations**: completely manual, privacy-first, and self-hosted on AWS free-tier friendly services.

## Why a Scriptable Widget Instead of a Native Xcode App?

Originally, this project was scoped as a native SwiftUI iOS app with a WidgetKit extension. However, running a full local **Xcode** toolchain wasn't practical on an older **MacBook Air** due to hardware constraints.

Instead of fighting slow builds or setting up cloud macOS CI runners just to compile a personal utility, switching to **Scriptable + Apple Shortcuts** turned out to be a better fit:
- **Zero Xcode required**: write and edit a single JavaScript file directly on iPhone (or in any lightweight editor).
- **Native Home Screen widget**: supports both **Small (2×2 grid)** and **Medium (4-column bar)** layouts.
- **Fast one-tap logging**: Apple Shortcuts handles the `POST` request to AWS and triggers Scriptable to refresh the widget in the background.
- **No 7-day sideloading re-signs**: runs natively via the App Store version of Scriptable without a paid Apple Developer account.

## AWS Architecture

To keep the iPhone client fast and avoid storing AWS IAM credentials on a mobile device, everything routes through a minimal serverless stack in a single AWS region (e.g., `us-east-2` or `us-west-2`):

```text
┌─────────────────────┐      HTTPS + x-api-key      ┌──────────────────────────┐
│   Apple Shortcut    │ ──── POST /purchases ─────► │   Amazon API Gateway     │
│    ("Log Spend")    │                             │       (HTTP API)         │
└──────────┬──────────┘                             └────────────┬─────────────┘
           │ triggers refresh (Run in App: OFF)                  │
           ▼                                                     ▼
┌─────────────────────┐      HTTPS + x-api-key      ┌──────────────────────────┐
│  Scriptable Widget  │ ◄─── GET /purchases ─────── │      AWS Lambda          │
│   ("Spend Check")   │                             │  (Python 3.12+ handler)  │
└─────────────────────┘                             └────────────┬─────────────┘
                                                                 │ boto3
                                                                 ▼
                                                    ┌──────────────────────────┐
                                                    │     Amazon DynamoDB      │
                                                    │  Table: SpendTracker     │
                                                    │  PK: userId (String)     │
                                                    │  SK: timestamp (Number)  │
                                                    │  TTL: expiresAt (60d)    │
                                                    └──────────────────────────┘
```

### Component Breakdown
1. **Amazon DynamoDB (`SpendTracker`)**
   - On-demand capacity mode (scales to zero when idle).
   - Partition key: `userId` (`String`, `"me"` for single-user setup).
   - Sort key: `timestamp` (`Number`, Unix epoch seconds).
   - Optional **Time to Live (TTL)** on `expiresAt` to purge items older than 60 days.
2. **AWS Lambda (`SpendTrackerAPI`, Python 3.12+)**
   - Validates incoming requests using a shared `x-api-key` header stored in the `API_KEY` environment variable (timing-safe comparison via `hmac.compare_digest`).
   - Supports `GET /purchases` (rolling 30-day query & tier counts), `POST /purchases` (log tier + optional note), and `DELETE /purchases/{timestamp}` (remove an entry).
   - Uses a dedicated IAM execution role scoped to the `SpendTracker` table.
3. **Amazon API Gateway (HTTP API)**
   - Exposes `GET /purchases`, `POST /purchases`, and `DELETE /purchases/{timestamp}` with auto-deploy on `$default`.
4. **iOS Client (Scriptable + Apple Shortcuts)**
   - `scriptable/spend_check.js` renders the Home Screen widget.
   - An Apple Shortcut (`Log Spend`) presents a menu for `$50`, `$100`, `$500`, and `$1,000`, posts to `/purchases`, refreshes the Scriptable widget silently, and bounces back to the Home Screen.

## Repository Structure

```text
.
├── lambda/
│   └── lambda_function.py      # AWS Lambda API handler (Python 3.12+)
├── scriptable/
│   └── spend_check.js          # iOS Scriptable Home Screen widget
├── iam_policy.example.json     # Least-privilege IAM policy template
└── README.md                   # Project overview & setup guide
```

## Quick Setup Guide

### 1. DynamoDB
Create a table named `SpendTracker` with:
- Partition key: `userId` (String)
- Sort key: `timestamp` (Number)
- Capacity mode: **On-demand**
- *(Optional)* Enable **TTL** on attribute `expiresAt`.

### 2. AWS Lambda
1. Create a Python 3.12+ Lambda function named `SpendTrackerAPI`.
2. Paste `lambda/lambda_function.py` and click **Deploy**.
3. Under **Configuration → Environment variables**, add:
   - `TABLE_NAME` = `SpendTracker`
   - `API_KEY` = `<your-random-secret-key>` (generate one with `python3 -c "import secrets; print('st_' + secrets.token_hex(16))"`)
4. Attach `iam_policy.example.json` (with your region, account ID, and table name filled in) to the Lambda's execution role.

### 3. API Gateway (HTTP API)
1. Create an **HTTP API** pointing to `SpendTrackerAPI`.
2. Add routes:
   - `GET /purchases`
   - `POST /purchases`
   - `DELETE /purchases/{timestamp}`
3. Copy the **Invoke URL** (no trailing slash).

### 4. Scriptable Widget (iPhone)
1. Install **Scriptable** from the App Store and create a new script named `Spend Check`.
2. Copy `scriptable/spend_check.js` into the script and fill in your `BASE_URL` and `API_KEY`.
3. Add a **Scriptable** widget (Small or Medium) to your Home Screen, long-press → **Edit Widget**, and select `Spend Check`.

### 5. Apple Shortcut (`Log Spend`)
1. Create a new Shortcut with **Choose from menu** (`$50`, `$100`, `$500`, `$1,000`).
2. Under each tier, add **Get Contents of URL**:
   - URL: `<YOUR_INVOKE_URL>/purchases`
   - Method: `POST`
   - Header: `x-api-key` = `<YOUR_API_KEY>`
   - Body (JSON): `tier` (Number) = `50` / `100` / `500` / `1000`
3. After **End Menu**, add Scriptable's **Run Script** action pointing to `Spend Check` with **Run in App** toggled **OFF**.
4. Add **Go to Home Screen** (and an optional **Show Notification**) at the bottom.

## Security Notes
- **Never commit real API keys or live Invoke URLs** to a public repository. Keep placeholders in Git and store real secrets in Lambda environment variables and directly on your iPhone.
- To rotate a key, update `API_KEY` in Lambda's environment variables, then update the value in Scriptable and your Shortcut.
