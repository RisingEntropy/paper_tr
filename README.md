# Paper Translator

A desktop application for translating arXiv papers to different languages, built entirely with [Claude](https://claude.ai).

## Features

- **arXiv Search**: Search for papers directly by title or keywords
- **Automatic Download**: Downloads TeX source files from arXiv
- **GPT Translation**: Translates LaTeX content using OpenAI-compatible APIs
- **Smart LaTeX Handling**: Preserves mathematical formulas, citations, and LaTeX structure
- **Docker Compilation**: Compiles translated documents using XeLaTeX in Docker (TeX Live)
- **Auto Error Fixing**: Automatically detects and fixes common LaTeX compilation errors
- **Translation Cache**: Caches translations to avoid re-translating on compilation failures
- **Chinese Support**: Full UTF-8 and Chinese font support via ctex package

## Requirements

- Python 3.10+
- Docker Desktop (for LaTeX compilation)
- OpenAI-compatible API access (OpenAI, Claude, or other providers)

## Installation

1. Clone the repository:
```bash
git clone https://github.com/yourusername/paper-translator.git
cd paper-translator
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Make sure Docker Desktop is installed and running.

## Usage

1. Start the application:
```bash
python main.py
```

2. Configure your API settings (Menu → Settings):
   - API Base URL (e.g., `https://api.openai.com/v1`)
   - API Key
   - Model name (e.g., `gpt-4o`)

3. Search for a paper by title or keywords

4. Select a paper and click "Download Source"

5. Click "Translate" to translate the paper

6. Click "Compile PDF" to generate the translated PDF

## Project Structure

```
paper_tr/
├── main.py                 # Application entry point
├── requirements.txt        # Python dependencies
├── core/                   # Core functionality
│   ├── arxiv_fetcher.py    # arXiv search and download
│   ├── tex_parser.py       # LaTeX parsing and chunking
│   ├── translator.py       # GPT translation service
│   ├── compiler.py         # Docker-based XeLaTeX compilation
│   └── cache.py            # Translation caching
├── ui/                     # User interface
│   ├── main_window.py      # Main application window
│   ├── settings_dialog.py  # Settings configuration
│   └── styles.py           # Qt stylesheets
└── utils/                  # Utilities
    └── config.py           # Configuration management
```

## Configuration

Configuration is stored in `~/.paper_translator/config.json`:

- `base_url`: API endpoint URL
- `api_key`: Your API key
- `model`: Model name for translation
- `target_language`: Default target language
- `output_dir`: Directory for downloaded source files
- `translated_output_dir`: Directory for translated files
- `parallel_threads`: Number of parallel translation threads

## Built with Claude

This entire project was created through pair programming with [Claude](https://claude.ai), Anthropic's AI assistant. From initial design to implementation, debugging, and documentation - every line of code was written collaboratively with Claude.

## License

MIT License
