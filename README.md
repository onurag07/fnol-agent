# FNOL Agent: health insurance claim intimation on WhatsApp / chat

A conversational agent that records a hospital-admission claim intimation (FNOL = first notice of loss). It verifies the policyholder,
asks for missing details one step at a time, checks the intimation timeline and network hospital with fixed rules, and creates a
ticket for the claims team. Policies and hospitals in `data/` are **synthetic**.

## Design in one line
**The LLM understands, code decides, templates reply.**
```
WhatsApp / chat message
  -> guard      (length limit, prompt-injection check, strikes -> human callback)
  -> nlu        (LLM -> JSON {intent, slots, confirm}; it never writes user-facing text)
  -> apply      (validators, identity check, rules, human hand-off, ticket)      <- all decisions are plain code
  -> respond    (fixed reply templates: cannot promise coverage, cannot invent facts)
```
- **Identity**: policy number + last 4 digits of the registered mobile (or the WhatsApp sender number matches). Nothing about the policy is
  revealed before verification. 3 real mismatches lock the session and raise a callback ticket. (Production: OTP.)
- **Rules in code**: late intimation (planned: at least 2 days before admission; emergency: within 1 day after), network hospital match,
  priority, critical-keyword urgent-callback flag. Windows are config values.
- **Hand-off to a human**: user asks for a person or complains, verification fails, policy not active, suspicious input, chat too long.
- **Safety**: medical-emergency keywords show "call 112 / go to the nearest hospital first" (once). Coverage or amount questions get a fixed
  disclaimer. Audit log holds hashes, slot names and issue codes only, never message text or phone numbers.
- **WhatsApp webhook**: HMAC signature check (`X-Hub-Signature-256`), verify-token handshake, duplicate-delivery protection by message id.

## Run locally (no AWS needed)
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest                  # 23 tests: happy path, lock-out, injection, garbage/malicious LLM output, webhook signature...
python -m eval.run_eval           # scripted conversations: ticket reached? fields correct? turns?
API_KEY=dev uvicorn app.api:app --reload
curl -s localhost:8000/chat -H 'x-api-key: dev' -H 'content-type: application/json' -d '{"session_id":"demo-session-1","message":"hi"}'
```
Demo data: policy `RHP12345678`, registered mobile ends in `2233`, members Rakesh / Sunita / Aarav Kumar. `LLM_BACKEND=mock` is a regex
test double with the same JSON contract as the LLM. Real language coverage (Hinglish, free text) needs `LLM_BACKEND=bedrock`.

## Connect WhatsApp (Meta Cloud API)
1. Meta developer console: create an app, add the WhatsApp product, get a test number, the phone number id and an access token.
2. Put secrets in SSM: `/fnol/api_key`, `/fnol/wa_app_secret`, `/fnol/wa_verify_token`, `/fnol/wa_access_token` (SecureString).
3. Webhook callback URL = `https://<your-domain>/webhook/whatsapp`, verify token = your `WA_VERIFY_TOKEN`. Subscribe to `messages`.
4. Meta only calls HTTPS: put Caddy (`deploy/Caddyfile`) or an ALB + ACM certificate in front of the container.
5. Confirm the current Graph API version in Meta docs and set `WA_API_VERSION` if it differs from the default.

## Deploy on AWS (EC2 + Docker + ECR + Bedrock)
```bash
aws bedrock list-inference-profiles --region ap-south-1          # pick BEDROCK_MODEL_ID (complete Bedrock model access first)
AWS_REGION=ap-south-1 ./deploy/deploy.sh                          # build + push image to ECR
# EC2: Amazon Linux 2023, t3.small, instance role = deploy/iam-policy.json + AmazonEC2ContainerRegistryReadOnly
# Security group: 80/443 open, 22 from your IP only
export BEDROCK_MODEL_ID=<id> WA_PHONE_NUMBER_ID=<id>; bash deploy/ec2_bootstrap.sh
```
Scale-up path: DynamoDB or RDS for sessions and tickets, SQS between the webhook and the agent (Meta expects a fast 200), several workers,
OTP verification, multilingual replies.

## What is tested, what is not
Tested here: all agent logic, validators, rules, webhook parsing and signature, API (23 tests + a live uvicorn smoke test).
**Not run here (needs your accounts):** Amazon Bedrock calls, outbound WhatsApp send, Docker build, EC2 scripts. Expect small fixes on first run.
Run the agent against a real model with `LLM_BACKEND=bedrock python -m eval.run_eval` and write down your own numbers.
