# Contributing to forceGUI

Thank you for helping to improve forceGUI. Bug reports, questions, documentation fixes and code are all welcome.

## Reporting a problem or asking a question

Open an issue at https://github.com/ppxma7/forceGUI/issues and include:

- which version you ran (Python or MATLAB) and your operating system;
- your **Analysis**, **Rig**, **Mode** and **Channel** settings;
- the steps you took, what you expected and what happened;
- the full error message from the terminal (Python) or Command Window (MATLAB);
- the variable names and sizes in your file (for example the output of `whos -file myfile.mat`).

**Never attach participant data** to an issue or pull request. Issues are public. If a problem needs a file to reproduce it, make one with made-up numbers.

## Suggesting a feature or a new metric

Open an issue describing what you need and why. For a new metric, please give its definition and a reference.

## Changing the code

1. Fork the repository and create a branch from `generic_loading`.
2. Make your change.
3. Run the tests.
4. Open a pull request that says what changed and why.

### Setting up

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then:

```
git clone https://github.com/<your-username>/forceGUI.git
cd forceGUI
uv run forcegui     # start the app
uv run pytest       # run the tests
```

There are two kinds of test:

- **Basic tests** check the calculations on made-up signals. They need no data and always run.
- **MATLAB comparison tests** run example recordings through the Python app and check that the results match those saved by the MATLAB app. Each one is skipped, with a message saying which file is missing, if its example files are not available.

Never commit recordings of participants, unless they are anonymised and sharing them is allowed.

The [walkthrough](https://github.com/ppxma7/forceGUI/blob/HEAD/forceGUI_walkthrough.md) explains where each part of the code lives.

### Style

forceGUI is research code that other scientists should be able to read and edit.

- Prefer clear code to clever or compact code: two simple lines are better than one dense one.
- Comment the reason for anything that is not obvious.
- Keep calculations out of the window code where possible.

### Keeping Python and MATLAB in step

The two versions are meant to give the same results and share file formats.

- If you change a calculation, calibration value, accepted variable name or exported column, change it in both versions. If you can only do one, say so in the pull request.
- Do not rename the app's stored variables: they are the variable names in `*_fullstate.mat` files, which Redo relies on.
- Add or update a test for any change to a result.

### Documentation

Update `forceGUI_walkthrough.md` and `forceGUI_metrics_explained.md` when behaviour or metrics change. The documentation website is built from these files. To build it locally (then open `site/index.html`):

```
uv run --no-project --with-requirements docs/requirements.txt sphinx-build -W docs site
```

## Licence

forceGUI is licensed under the GNU General Public License v3.0. By contributing, you agree that your contribution is released under the same licence. Only submit code that you wrote or that has a compatible licence, and say where it came from.
