# WhatsApp voice alerts: one-time setup (about 20 minutes)

Paala sends frost alerts on WhatsApp by itself through Meta's **WhatsApp Cloud API**, called
from the AWS Lambda functions. Secrets are stored encrypted in **AWS Systems Manager
Parameter Store** (`/paala/whatsapp/*`), never in the repo.

## How delivery works

WhatsApp allows a business to send free-form messages, including voice notes, only within
**24 hours of the farmer's last message**. Outside that window it allows only pre-approved
**templates**, and templates cannot contain audio. So at 5 PM Paala does this for each
at-risk field with a WhatsApp number:

| Farmer messaged Paala in the last 24 h? | What they get |
|---|---|
| Yes | The Hindi alert as text **and as a Polly voice note** (OGG/Opus, plays like a voice message) |
| No | The approved Hindi template *"पाला चेतावनी … 'सुनें' दबाएं"* with a **सुनें** button. One tap and the voice note arrives immediately. |

Farmers can also message the Paala number at any time:
- **"नमस्ते"** (or hi): tonight's status as a voice note
- **a question in text**, such as *"कल रात पाला पड़ेगा?"*: a spoken answer about their own field
- **a voice message**: transcribed with Amazon Transcribe (when the account has it), then answered by voice

Numbers not registered in Paala get a short Hindi help message.

## 1. Create the Meta app (Meta's website)

1. Go to **developers.facebook.com**, sign in with Facebook, and choose **My Apps → Create app**.
2. Use case: **Connect with customers through WhatsApp**. Type: **Business**. Give it a name
   such as *Paala*, and create or pick a business portfolio when asked.
3. In the app, open **WhatsApp → API Setup**. Meta gives you a free **test phone number**.
4. Under **To**, click **Manage phone number list** and add your own WhatsApp number (and up
   to 4 more for the demo). Each number gets a code on WhatsApp to confirm.
5. Note these values from that page: **Phone number ID** and **WhatsApp Business Account ID**.
6. Make a **permanent token** (the temporary one on that page expires in 24 hours):
   **business.facebook.com → Settings → Users → System users → Add** (role Admin), then
   **Assign assets** (your app, full control, and your WhatsApp account), then
   **Generate new token** for your app with `whatsapp_business_messaging` and
   `whatsapp_business_management`. Copy the token.
7. **App settings → Basic → App secret → Show**, and copy it (used to verify that webhook
   calls really come from Meta).

## 2. Connect it to Paala (your PowerShell)

From the `paala` folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup-whatsapp.ps1
```

It asks for the four values (the token and secret are typed hidden), checks them with Meta,
stores them in Parameter Store, submits the Hindi template for review, redeploys Paala with
WhatsApp switched on, and prints a **Callback URL** and **Verify token**.

## 3. Turn on replies (Meta's website)

**WhatsApp → Configuration → Webhook → Edit**: paste the Callback URL and Verify token,
click **Verify and save**, then **Manage** and subscribe to **messages**.

## 4. Register the farmer's number and test

1. In the dashboard, open a field, **Change contacts**, and enter one of the numbers you
   added in step 1.4.
2. From that phone, send **नमस्ते** to the Paala test number: a Hindi voice note comes back.
3. Click **Send WhatsApp voice alert** in the dashboard: the alert arrives on that phone.
4. Check the template status any time:
   `python backend/scripts/wa_template.py --status` (with `WA_TOKEN` and `WA_WABA_ID` set).
   Until Meta approves it, alerts to farmers outside the 24-hour window can't be sent;
   the dashboard says so.

## Limits of the free test number

- It can message only the (up to 5) numbers you added in step 1.4. For real farmers, add a
  real business phone number in the Meta app and verify the business.
- Meta charges per template message once you leave the test setup (Indian utility rates are a
  fraction of a rupee); replies within 24 hours to farmer messages are free.
