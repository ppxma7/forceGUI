# Documentation website settings (built with Sphinx).
# Preview locally, then open site/index.html:
#   uv run --no-project --with-requirements docs/requirements.txt sphinx-build -W docs site

project = "forceGUI"
author = "Michael Asghar"

extensions = ["myst_parser"]   # lets Sphinx read Markdown files
html_theme = "sphinx_rtd_theme"

# forceGUI_metrics_explained.md jumps from heading level 1 to level 5; that is fine
suppress_warnings = ["myst.header"]
