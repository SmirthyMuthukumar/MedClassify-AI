# MedClassify AI

**Explainable and Version-Aware Hybrid AI Framework for CDSCO Medical Device Risk Classification and Regulatory Compliance**

MedClassify AI helps classify medical devices into CDSCO risk classes (A, B, C, D) under the Medical Devices Rules, 2017. It explains each decision by linking it to the specific rule, amendment or classification list it came from.

## Features
- Risk classification of medical devices (Class A–D) as per CDSCO
- Explainable output with references to the source rule or guidance
- Version-aware: tracks amendments to the Medical Devices Rules, 2017
- Standalone Google Colab prototype plus a FastAPI backend

## Repository structure
```
MedClassify_Phase1_Colab.ipynb   Phase 1 – standalone Google Colab prototype
medclassify_phase2_backend/      Phase 2 – FastAPI backend (classification engine + API)
medclassify_phase3_frontend/     Phase 3 – React + Vite web app
01_Rules_and_Amendments/         Medical Devices Rules, 2017 and G.S.R. amendments
02_Classification_Lists/         CDSCO risk classification lists
03_Guidance_Documents/           CDSCO guidance documents
05_Notes/                        Notifications (S.O.)
```

## Getting started

### Phase 1 – Colab prototype
Open `MedClassify_Phase1_Colab.ipynb` in Google Colab and run the cells from top to bottom.

### Phase 2 – Backend
```bash
cd medclassify_phase2_backend
pip install -r requirements.txt
uvicorn main:app --reload
```
The API runs at http://localhost:8000.

### Phase 3 – Frontend
```bash
cd medclassify_phase3_frontend
npm install
cp .env.example .env      # set VITE_API_BASE_URL and VITE_API_KEY
npm run dev
```

## Data sources
All regulatory documents are publicly available from the Central Drugs Standard Control Organisation (CDSCO), India: https://cdsco.gov.in

## Disclaimer
This is a research prototype. It is not official regulatory advice. Always confirm a device's classification with CDSCO.

## Author
Smirthy Muthukumar – [GitHub](https://github.com/SmirthyMuthukumar)
