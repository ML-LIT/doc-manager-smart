<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Smart Department Document Hub — Streamlit README</title>
</head>
<body>
  <header>
    <h1>Smart Department Document Hub</h1>
    <p>
      <strong>Streamlit Application for OCR Extraction, Ensemble ML Classification &amp; Document Graph Visualisation</strong>
    </p>
    <hr />
  </header>

  <main>
    <section id="overview">
      <h2>Overview</h2>
      <p>
        <b>Smart Department Document Hub</b> is a <a href="https://streamlit.io/">Streamlit</a>-based document processing and visualisation workflow powered by <a href="https://pymupdf.readthedocs.io/">PyMuPDF</a>, <a href="https://github.com/tesseract-ocr/tesseract">Tesseract OCR</a>, <a href="https://scikit-learn.org/">scikit-learn</a>, and <a href="https://networkx.org/">NetworkX</a>[cite: 1, 3]. It reads PDFs and image scans, extracts structured reference fields and engineered features, classifies documents using a saved ensemble model (<code>doc_ensemble_model.pkl</code>), and builds connection graphs across shared entities and categories[cite: 1, 3].</b>
      </p>
    </section>

    <section id="pipeline">
      <h2>Pipeline &amp; Notebook Workflow</h2>
      <ul>
        <li><b>OCR &amp; Text Storage:</b> Loads PDFs and image files (<code>.png</code>, <code>.jpg</code>, <code>.jpeg</code>, <code>.tif</code>, <code>.tiff</code>, <code>.webp</code>), renders PDF pages at 200 DPI via PyMuPDF, runs grayscale Tesseract OCR, and exports <code>ocr_dataset.csv</code>[cite: 1].</li>
        <li><b>Metadata &amp; Feature Engineering:</b> Extracts document references, dates, project/grant references, case IDs, student/faculty info, INR amounts, and ID codes (<code>DOC</code>, <code>PRJ</code>, <code>GRT</code>, <code>REC</code>, <code>FAC</code>, <code>SYN</code>), alongside keyword counts and indicators saved to <code>structured_dataset.csv</code>[cite: 1].</li>
        <li><b>Ensemble Classification:</b> Combines TF-IDF text features with numeric metadata features and trains a soft-voting ensemble (<code>LogisticRegression</code>, <code>RandomForestClassifier</code>, and <code>GradientBoostingClassifier</code>) tuned with cross-validation and exported to <code>doc_ensemble_model.pkl</code>[cite: 1, 3].</li>
        <li><b>New Document Inference &amp; Graph Creation:</b> Computes SHA-256 file hashes for duplicate detection, extracts text and metadata from new uploads, predicts categories and confidence scores with <code>doc_ensemble_model.pkl</code>, and connects documents sharing entity references in a NetworkX graph[cite: 1, 3].</li>
      </ul>
    </section>

    <section id="setup">
      <h2>Setup &amp; Running with Streamlit</h2>
      <ol>
        <li>Install Python dependencies (<code>streamlit</code>, <code>pandas</code>, <code>numpy</code>, <code>scipy</code>, <code>scikit-learn</code>, <code>joblib</code>, <code>pymupdf</code>, <code>pytesseract</code>, <code>pillow</code>, <code>networkx</code>, <code>matplotlib</code>) and system Tesseract OCR[cite: 1, 3].</li>
        <li>Place <code>doc_ensemble_model.pkl</code> (and your dataset/upload files) in your working directory[cite: 1, 3].</li>
        <li>Launch your Streamlit app script:
          <pre><code>streamlit run app.py</code></pre>
        </li>
      </ol>
    </section>

    <section id="troubleshooting">
      <h2>Common Runtime Notes</h2>
      <p>
        If <code>joblib.load("doc_ensemble_model.pkl")</code> raises a NumPy <code>BitGenerator</code> / <code>MT19937</code> error, ensure you run Streamlit inside the same Python environment and compatible <code>numpy</code> / <code>scikit-learn</code> versions that created the pickle file, or re-save the model bundle in your active environment[cite: 1, 3].
      </p>
    </section>
  </main>

  <footer>
    <hr />
    <p><small>Streamlit + OCR + Ensemble ML + Graph Visualisation</small></p>
  </footer>
</body>
</html>
