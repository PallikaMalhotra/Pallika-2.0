# Projects

## RetailAI
RetailAI is a retail data engineering and reconciliation project built with Python, Pandas, SQL, SQLite, Power BI, REST APIs, Prefect, Amazon S3, Athena and GitHub Actions.
- I built ETL pipelines that process 541K+ transactions into 536,639 validated records, with data-quality checks, exception reporting and automated validation.
- I designed a SQLite star schema and automated 11 pytest tests with GitHub Actions. Partitioning Parquet files on S3 reduced the data Athena scans by 93.3%.
- I developed a Python reconciliation engine that compares 2,500 source and target records to find missing records, duplicates, field-level mismatches and inconsistencies.
- I implemented API-based data retrieval, automated exception handling, and Power BI dashboards to monitor reconciliation results and data-quality metrics.

## Pallika 2.0 (this digital twin)
Pallika 2.0 is a conversational AI digital twin of me — the thing you're talking to right now. It uses Retrieval-Augmented Generation (RAG): my knowledge base is split into chunks, embedded with SentenceTransformers, indexed in FAISS and combined with BM25 keyword search, then an LLM hosted on Groq (gpt-oss-120b) writes answers grounded in the retrieved chunks. It runs in a Gradio chat interface.

## PlantPulse
PlantPulse is a plant disease detection app built with Python, a CNN, deep learning and Flask. It has a live website.
- I trained a CNN image classification model on 70,000+ plant leaf images, achieving 97% accuracy.
- I evaluated the model with F1-score and a confusion matrix and tuned hyperparameters.
- I built Flask APIs for real-time plant disease prediction from uploaded images.
