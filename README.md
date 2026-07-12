# SAP Incident Router

Automatically routes SAP incident tickets to the correct **APPS-SAP-SUPPORT-*** assignment group.

## Live App
🔗 [Open the app](https://shubhaiu-das-sap-incident-router.streamlit.app)

## How it works
3-step blended analysis:
1. **SAP Context** — T-code detection (MIGO, VL31N, FB60, SM37…)
2. **Keyword Detection** — 100+ domain keyword signals
3. **Semantic Analysis** — TF-IDF + Logistic Regression + Sentence-Transformers

## Performance
- 84% Top-1 accuracy
- 90.6% Top-2 accuracy
- Trained on 13,967 labelled IBM SAP incidents

## Run locally
```bash
pip install -r requirements-streamlit.txt
streamlit run app_streamlit.py
```

## Deploy to Streamlit Cloud
1. Push this repo to GitHub
2. Go to [share.streamlit.io](https://share.streamlit.io)
3. Connect your GitHub repo
4. Set main file: `app_streamlit.py`
5. Click Deploy
