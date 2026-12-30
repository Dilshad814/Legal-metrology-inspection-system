# LegalMetro Checker — MERN

Label inspection and compliance workflow for packaged commodities under the Legal Metrology (Packaged Commodities) Rules, 2011. Automated flags are decision support and need officer review.

## Stack

- **Frontend:** React 18, Vite, Tailwind CSS, Recharts, React Router, Axios
- **API:** Node.js 22+, Express, MongoDB, Mongoose
- **Authentication:** JWT, role-based access, bcryptjs password hashing
- **Image processing and OCR:** Sharp and Tesseract.js (English + Hindi)
- **Reports:** PDFKit, ExcelJS, and docx

The existing React pages and `/api/...` contract are retained. Inspection images, extracted fields, violations, and audit history are stored together in MongoDB scan documents. Uploaded image files remain on disk under `backend/uploads`.

## Run locally

From the project folder, install the dependencies:

```bash
npm install
npm --prefix frontend install
npm --prefix backend install
```

Choose one way to start the app:

```bash
# Starts the project-managed MongoDB instance and both app services.
# The first run downloads the MongoDB binary.
npm run dev
```

If MongoDB is already running locally on port `27017`, use:

```bash
npm run dev:external-db
```

Open the local URL printed by Vite (normally `http://localhost:5173`). If that port is already in use, Vite prints the next available port. The API listens on `http://localhost:8000`; health check: `http://localhost:8000/api/health`.

Copy `backend/.env.example` to `backend/.env` to customize `MONGODB_URI`, `JWT_SECRET`, port, or CORS origins. The default database URI is `mongodb://127.0.0.1:27017/legalmetro`.

On the first image scan, Tesseract.js downloads English and Hindi language data. OCR needs an internet connection for this initial download.

## Docker Compose

```bash
docker compose up --build
```

- UI: `http://localhost:3000`
- API health: `http://localhost:8000/api/health`

## Demo accounts

For local hackathon evaluation, the API seeds these demo accounts and sample inspections the first time it connects to an empty MongoDB database. These are public demo credentials, not real or production accounts. Change or remove them before deploying a real service.

| Role | Username | Password |
| --- | --- | --- |
| Inspector | `inspector1` | `Inspector@123` |
| Officer | `officer1` | `Officer@123` |
| Admin | `admin1` | `Admin@123` |

## Migration notes

- The active backend uses Express/Mongoose. The former FastAPI/SQLAlchemy source is preserved under `backend/legacy-fastapi/` for reference and is not used by the app.
- Existing SQLite records are not automatically imported. MongoDB receives fresh demo data; copy or write an explicit importer if existing inspection history must be preserved.
- Tesseract.js OCR is an implementation change from EasyOCR/OpenCV. Scan outputs can differ and should be reviewed by an inspector.
- Font-size thresholds in `backend/rules.json` remain marked as placeholders and need verification against the current official rules before enforcement use.
