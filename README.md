# Smart Department Document Hub

Streamlit Application for OCR Extraction, Ensemble ML Classification & Document Graph Visualisation

---

## Overview

Smart Department Document Hub is a Streamlit-based document processing and visualisation application powered by PyMuPDF, Tesseract OCR, scikit-learn, and NetworkX. It reads PDFs and image scans, extracts structured reference fields and engineered features, classifies documents using a saved ensemble model (doc_ensemble_model.pkl), and builds connection graphs across shared entities and categories.

## Pipeline & Notebook Workflow

- OCR & Text Storage: Loads PDFs and image files (.png, .jpg, .jpeg, .tif, .tiff, .webp), renders PDF pages at 200 DPI via PyMuPDF, runs grayscale Tesseract OCR, and exports ocr_dataset.csv.
- Metadata & Feature Engineering: Extracts document references, dates, project/grant references, case IDs, student/faculty info, INR amounts, and ID codes (DOC, PRJ, GRT, REC, FAC, SYN), alongside keyword counts and indicators saved to structured_dataset.csv.
- Ensemble Classification: Combines TF-IDF text features with numeric metadata features and trains a soft-voting ensemble (LogisticRegression, RandomForestClassifier, and GradientBoostingClassifier) tuned with cross-validation and exported to doc_ensemble_model.pkl.
- New Document Inference & Graph Creation: Computes SHA-256 file hashes for duplicate detection, extracts text and metadata from new uploads, predicts categories and confidence scores with doc_ensemble_model.pkl, and connects documents sharing entity references in a NetworkX graph.

## Setup & Running with Streamlit

1. Install Python dependencies (streamlit, pandas, numpy, scipy, scikit-learn, joblib, pymupdf, pytesseract, pillow, networkx, matplotlib) and system Tesseract OCR.
2. Place doc_ensemble_model.pkl (and your dataset or upload files) in your working directory.
3. Launch your Streamlit app script using `streamlit run app.py`.

## Common Runtime Notes

If joblib.load("doc_ensemble_model.pkl") raises a NumPy BitGenerator or MT19937 error, run Streamlit inside the same Python environment and compatible numpy and scikit-learn versions that created the pickle file, or re-save the model bundle in your active environment.
