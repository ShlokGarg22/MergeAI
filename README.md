# DataMind

Natural language SQL query tool with AI-powered data analysis and visualization.

## Features

### **Data Input**
- Upload CSV and Excel files instantly
- Connect to PostgreSQL databases with connection strings
- Automatically convert files into database tables
- Support multiple data sources at once

### **Query & Chat**
- Ask questions in normal English (no SQL needed)
- ChatGPT-style conversation interface
- Get answers with real data from your files/databases
- See the actual SQL code that was generated
- Chat history saved across sessions

### **Data Display**
- View data in clean, organized tables
- Sort and filter table columns
- Search through large datasets
- Preview tables with eye icon (inline, not popup)
- Side-by-side table comparison
- Show row counts and column statistics

### **Visualization**
- Automatic chart creation (bar, line, pie, scatter)
- Charts generated based on your question
- Switch between table view and chart view
- Charts work even if AI fails (fallback system)

### **Export & Download**
- Export data as CSV files
- Export data as Excel files
- Export data as JSON files
- Download filtered/sorted results

### **Interface**
- Dark mode and light mode
- Responsive design (works on mobile/desktop)
- Real-time loading indicators
- Error messages when something goes wrong
- Clean, modern design

### **Advanced**
- Multi-table queries (ask questions across multiple tables)
- User isolation (your data stays private)
- Session management (multiple conversations)
- Table deletion and management
- Connection testing before saving databases
- Streaming responses (see progress in real-time)

### **Security**
- User data separation (no data mixing between users)
- SQL injection protection
- Connection validation before saving
- Secure file upload handling

**Total: 25+ features for complete data analysis workflow! 🚀**

## Quick Start

### Backend Setup
```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

### Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

Visit `http://localhost:3000`

## Usage

1. **Upload Files** - Drag & drop CSV/Excel files
2. **Connect Database** - Add PostgreSQL connection string
3. **Ask Questions** - Natural language queries like:
   - "Show me all sales data"
   - "What's the average salary by department?"
   - "Create a chart of monthly revenue"

## Environment Variables

Create `backend/.env`:
```env
DATABASE_URL=your_postgres_url
GROQ_API_KEY=your_groq_key
AZURE_OPENAI_API_KEY=your_azure_key
AZURE_OPENAI_ENDPOINT=your_azure_endpoint
```

## Tech Stack

- **Backend**: FastAPI, SQLAlchemy, LangChain, LangGraph
- **Frontend**: Next.js 16, React 19, Tailwind CSS
- **AI**: Azure OpenAI (GPT-4), Groq (Llama-3)
- **Database**: PostgreSQL, SQLite

## Connection String Format

```
postgresql://username:password@hostname:5432/database_name
```

## License

MIT License