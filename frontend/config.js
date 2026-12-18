// API base URL. "/api" works with backend/scripts/serve_local.py.
// After `sam deploy`, set this to the ApiUrl output, e.g.
// window.PAALA_API = "https://abc123.execute-api.ap-south-1.amazonaws.com";
window.PAALA_API = window.PAALA_API || "/api";

// true once deployed: the mic records audio and sends it to Amazon Transcribe.
// false locally: the mic uses the browser's own speech recognition (Chrome/Edge).
window.PAALA_AWS_TRANSCRIBE = window.PAALA_AWS_TRANSCRIBE || false;

// Officer sign-in (Amazon Cognito). deploy.ps1 fills this in; locally there is no sign-in.
// window.PAALA_COGNITO = { region: "ap-south-1", clientId: "..." };
