# Deploying Atlas AQAR on Google Cloud Run (Free Tier Guide)

Google Cloud Run provides an **Always Free** monthly allowance (`2 million requests`, `360,000 GiB-seconds` RAM, `180,000 vCPU-seconds`) with automatic scale-to-zero and up to **1–2 GiB RAM** so `ChromaDB` and `LangGraph` run reliably without hitting `512 MB` memory limits.

---

## Option A: One-Command Deploy via Google Cloud Shell (No Local Setup Required)

1. Open **[Google Cloud Console](https://console.cloud.google.com/)** and select (or create) a project with Billing linked (stays `$0` within Always Free limits).
2. Click the **Activate Cloud Shell (`>_`)** icon in the top-right bar of the console.
3. Run:

```bash
git clone https://github.com/nhahub/NHA-5-072.git
cd NHA-5-072

gcloud run deploy atlas-aqar \
  --source . \
  --region europe-west1 \
  --platform managed \
  --allow-unauthenticated \
  --memory 1Gi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 2 \
  --port 8080 \
  --set-env-vars "ENVIRONMENT=production,LLM_PROVIDER=offline"
```

After ~3–5 minutes, Cloud Run prints your live HTTPS URL (e.g. `https://atlas-aqar-xxxxx-ew.a.run.app`).

---

## Option B: Continuous Auto-Deploy Directly from GitHub UI

1. Go to **Cloud Run -> Create Service**.
2. Choose **Continuously deploy new revisions from a source repository** -> **Set Up With Cloud Build**.
3. Authorize GitHub and select repository **`nhahub/NHA-5-072`**, branch **`^main$`**, and Build Type **Dockerfile** (`Dockerfile`).
4. Configure free-tier-friendly container specs:
   * **Authentication:** Allow public access (`--allow-unauthenticated`)
   * **Memory:** `1 GiB` | **CPU:** `1`
   * **Minimum instances:** `0` *(keeps monthly cost at $0 when idle)*
   * **Maximum instances:** `2`
   * **Container port:** `8080`
5. *(Optional)* Under **Variables & Secrets**, add `OPENAI_API_KEY` or `GEMINI_API_KEY` + set `LLM_PROVIDER=openai` / `gemini` if you want cloud LLM narration enabled alongside the deterministic financial & valuation engines.

---

## Live Endpoints Once Deployed
* `https://<your-cloud-run-url>/` — Interactive Figma-Designed Atlas AQAR Web App
* `https://<your-cloud-run-url>/api/v1/health` — Service Health Check
* `https://<your-cloud-run-url>/docs` — FastAPI Swagger Documentation
