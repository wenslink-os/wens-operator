# Language support

English is the default language for the interface, command examples, messages and documentation. File contents and user-entered text remain Unicode. Clipboard and desktop input constraints depend on the selected adapter.

## Optional legacy Assamese extension

Existing typed Assamese command aliases and digits continue working. Their lexicon is isolated in `operator_core/locale_as.py`, and the default parser loads it only when a localized command requires it. Localized command syntax does not expand the action allowlist. Existing approved workflow plans remain compatible; loading a workflow still requires review and approval to run it.

For optional offline voice recognition, install the separately listed dependencies in your source environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-assamese.txt
.\.venv\Scripts\python.exe -m operator_core voice --speech-language as --model-dir "G:\Models\whisper-multilingual" --device 1 --seconds 5
```

Provide a trusted multilingual CTranslate2 Whisper model containing `model.bin`, `config.json` and `tokenizer.json`. The optional recognition path uses local CPU int8 inference. It downloads no model and produces an editable preview, never an automatic action. English remains the default voice selection, and the optional language can be selected in the source dashboard. Actual speech accuracy and frozen optional voice dependencies are not validated.

## Localization scope

This release is English-first, not a general translation system. Calculator verification currently expects an English desktop display with a decimal point. Windows-specific actions depend on installed apps and accessibility providers. Other operating system and regional configurations need independent testing.
