# Website Audit backend — Render (free)

FastAPI backend: `app.py` audit job চালায়, `audit.py` আসল audit engine
(toolkit-এর copy — toolkit update হলে আবার copy করে push করতে হবে)।
Frontend আলাদা: `../vercel-frontend/` (Vercel dashboard)।

## API

- `GET /` — health: `{"ok": true, "busy": false}`
- `POST /audit` — body: `{site, competitor?, limit (0=unlimited),
  pagespeed, psi_key?, theme_ignore, history_snapshot?, ignore_rules?}`
  → `{job_id}`; একটা audit চললে 429 busy message
- `GET /audit/{job_id}` — status, log_tail, summary, health_score
- `GET /audit/{job_id}/report.html` — premium HTML report
- `GET /audit/{job_id}/report.zip` — HTML+Excel+PDF+CSV zip
- `GET /audit/{job_id}/history_snapshot.json` — পরের audit-এর জন্য

PageSpeed key শুধু ওই run-এর জন্য আসে, log-এও ওঠে না, save হয় না।

## Deploy (Render — git repo লাগবেই)

⚠️ **Render-এ সরাসরি ফাইল upload হয় না** — কোড GitHub (বা GitLab/
Bitbucket) repo থেকে টানে। তাই আগে এই ফোল্ডারটা একটা GitHub repo-তে
তুলতে হবে (public repo হলেও চলবে, কিন্তু **কখনো API key code-এ
লিখো না** — public repo-তে সবাই দেখতে পায়)।

১. GitHub-এ নতুন repo বানাও, যেমন `website-audit-backend`। এই
   ফোল্ডারের ফাইলগুলো repo-র **root**-এ push করো:
   `app.py`, `audit.py`, `requirements.txt`, `render.yaml`,
   `Dockerfile`, `README.md`, `.gitignore`।
২. render.com-এ account খোলো (GitHub দিয়ে sign up করলে সহজ) →
   **New → Web Service** → ওই repo connect করো।
   - অথবা **New → Blueprint** → repo বাছলেই `render.yaml` পড়ে
     service নিজে তৈরি হয়ে যাবে।
৩. Manual setup হলে setting এমন দাও:
   - Language/Runtime: **Python 3**
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
   - Instance Type: **Free**
   - (Docker runtime বাছলেও চলবে — Dockerfile `$PORT`-এ bind করে।)
৪. Deploy শেষ হলে URL পাবে, যেমন
   `https://website-audit.onrender.com` — browser-এ খুললে
   `{"ok":true,...}` দেখাবে।
৫. ওই URL-টা `../vercel-frontend/app.js`-এর `BACKEND_URL`-এ বসিয়ে
   Vercel-এ frontend deploy করো।

## Limits (free plan)

- ১৫ মিনিট request না এলে service **ঘুমিয়ে যায়**; পরের request-এ
  জাগতে ~১ মিনিট লাগতে পারে। Frontend সেটা message-এ জানায় আর
  ধৈর্য ধরে retry করে।
- Job/report ফাইল অস্থায়ী disk-এ (`/tmp`) — restart/sleep-এ মুছে যায়।
  Report zip আর history_snapshot download করে রাখো।
- একবারে **একটা audit**; দ্বিতীয়টা চাইলে busy message আসবে।
- Free instance-এর CPU/RAM কম — বড় site-এর unlimited audit-এ অনেক
  মিনিট লাগতে পারে। ছোট test-এ page limit দাও (0 = সব page)।
