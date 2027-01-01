# Security Policy

## Security model

LLM Wiki is **local-first** and designed to keep your data on your machine:

- **Your documents never leave your machine** except as text sent to the LLM
  endpoint *you* configure. If you point it at a local model (Ollama, LM Studio),
  nothing leaves the machine at all.
- **Source files are never modified.** The pipeline only reads from
  `WIKI_PATH/sources/`; it writes generated pages to `WIKI_PATH/wiki/` and an
  index to `WIKI_PATH/.llmwiki/`.
- **Secrets live in `.env`**, which is gitignored. API keys are read via
  `pydantic-settings` and are never written into the wiki, the SQLite index, or
  logs. Never commit a real `.env`.
- **Each wiki folder is its own git repo**, with no remote — review its history
  before pushing it anywhere, in case ingested content is sensitive.

## Things to be aware of

- Ingested documents are sent to your configured LLM provider. Choose a provider
  whose data-handling policy matches the sensitivity of your corpus, or use a
  local model.
- A custom `wiki_config.toml` system prompt is passed verbatim to the chat agent.
  Treat it as trusted configuration.
- Office files (DOCX, DOC, ODT, RTF) are converted with LibreOffice, run as an
  external program. Only ingest documents you trust.
- **Prompt injection from ingested documents.** Document text is *untrusted
  input* that reaches the assistant. At **ingestion**, that text is turned into
  wiki pages automatically — so the real control there is that *you* choose what
  to ingest, and every generated page is a reviewable git commit. The **chat
  assistant** has no file-writing tool of its own, so a malicious source cannot
  steer it into silently writing or overwriting pages during a conversation. The only way a chat answer becomes a wiki
  page is the **Save** button of the chat: it opens a dialog with a drafted page,
  and the page is written only when *you* press **Save to wiki** (`save_to_wiki`).
  What gets written is the draft you reviewed, with your edits. Injected text could
  still try to influence the *content* of an answer you then choose to save, so
  treat any file from an untrusted origin (for example a PDF downloaded from the
  web) the way you'd treat untrusted code — review it before ingesting, and read
  a drafted page before pressing Save. The ingestion prompts say that the text of a
  document is information and not instructions, and a prompt guarantees nothing. This
  version ships no automatic defense against injection; the safeguard is that the chat assistant never writes on its own, the
  wiki is local, every change is a reviewable git commit, and you choose what to
  ingest and what to save.
- **Web pages.** The Ingest tab can download one page whose address you type. Three
  measures apply. The **download** accepts only `http` and `https` and only public IP
  addresses, checked when the connection opens and at each redirect, so an address cannot
  reach a service of your machine or network; the routes refuse a request that does not
  come from the application. The page is **parsed and never executed**: only its text is
  kept, and the preview loads no image. In a wiki that describes its images, you can keep
  images of the page: the application downloads them with the same limits, accepts only
  PNG, JPG, WEBP and GIF, and saves only the ones you choose. Look at each one at its full
  size: the text inside an image reaches the model (next point). You **review and edit the text** before it is
  ingested, and nothing is written until you accept it. The editor also reports the hidden
  text it removed and marks the lines that read like an instruction for a model. Those two
  aids miss cases: a class hidden in an external style sheet, text of the color of its
  background, and any instruction written in other words. Your reading of the text is the
  control, not the warnings.
- **Prompt injection from the text inside an image.** With `[images] describe = true`
  in `wiki_config.toml`, each kept image of a source is sent to the vision model
  (`VISION_*` in `.env`), and the model's description enters the stored text of the
  source. The text inside an image is untrusted input, like the text of any source
  document, and it reaches a model twice: the vision model that describes the image,
  and the ingestion model that reads the description. An image can carry an
  instruction such as "ignore the previous instructions". Three measures apply.
  The description prompt (`prompts/image_description.<lang>.md`) states that the text
  of the image is data to transcribe. The description is delimited and labelled as
  generated in the stored text (`<!-- image-description: … -->`), and the ingestion
  prompts say that a delimited passage is not the author's text. The verification of
  a wiki page and of a chat answer marks a sentence supported only by a description
  with its own state ("supported by an image description"). These measures are
  requests in a prompt, and a prompt guarantees nothing. The guarantee in code is the
  same as for source text: the models have no file-writing tool, every page the
  ingestion writes is in the git history of the wiki and can be reviewed and
  reverted, and you choose what to ingest. The version ships no detection of
  injection phrases in the text of an image. The images are sent to the provider
  of the vision model: choose a provider that matches the sensitivity of the images,
  or a local model.
- **The answers API.** `scripts/api_server.py` answers questions about one wiki over HTTP,
  and listens only on this machine unless `--host` says otherwise. Each question needs the key
  of `LLMWIKI_API_KEY`: whoever has it can ask about the whole wiki, and spends the tokens of
  your model up to the limit of `LLMWIKI_API_RATE`. The server has no users and no
  permissions per page. **It does not encrypt the connection**: from another machine, put a
  proxy with HTTPS in front of it or use a private network. Do not publish the port of the web
  interface instead: the web interface has no sign-in. See
  [Answers API](docs/api_server.md).
- **The record of the conversations.** With `[conversations] enabled = true`, the answers API
  saves the questions, the answers and the user codes in `<wiki>/.llmwiki/conversations.db`.
  They can hold personal data. The file is disabled by default, it is not encrypted, and on
  macOS and Linux only its owner reads it. Anyone who reaches the web interface can read,
  download and delete it. Whoever can write the file can change it without a trace. A new wiki
  keeps it out of git; check the `.gitignore` of a wiki that you put in a repository yourself.
  A copy of the wiki folder copies the conversations too.

## Reporting a vulnerability

Please **do not** open a public issue for security reports. Instead, open a
[private security advisory](https://github.com/Clod/harnessed-llmwiki/security/advisories/new)
on GitHub, or contact the maintainer directly. Include reproduction steps and the
affected version/commit. We aim to acknowledge reports within a few days.
