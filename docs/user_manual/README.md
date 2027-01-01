# User manual

This manual says what a user does on each tab of the web interface, step by
step. It is for the person who reads a wiki, asks it questions and adds
documents to it. It names no route, template or function of the code. The
[programmer manual](../manual/programmer_manual.md) describes the same screens
for the person who changes the code. The user manual is also available
[in Spanish](../manual_usuario/README.md).

The application shows these chapters too. **Help**, in the header, opens the
chapter about the current screen in a new tab of the browser.

The examples use the two nutrition example wikis: `nutrition`, in English, and
`nutricion`, in Spanish. Both ship with the application, already ingested.

| Chapter | What the user does |
|---|---|
| [1. Getting started](01_getting_started.md) | Install the application, choose a wiki, find the tabs, search the pages |
| [2. Asking questions](02_asking_questions.md) | Ask the wiki a question, read the citations and the marks, save an answer as a page |
| [3. Adding documents](03_adding_documents.md) | Upload a document, or scan the folder `sources/` |
| [4. Data tables](04_data_tables.md) | Keep figures in tables and ask for one |
| [5. Vocabulary and aliases](05_vocabulary.md) | Teach the wiki other names for the same thing |
| [6. Domain packages](06_domain_packages.md) | Enable the calculation tools of a domain |
| [7. Maintaining the wiki](07_maintaining.md) | Check, repair and rebuild the wiki |
| [8. Relations](08_relations.md) | See which pages cite which documents |
| [9. History](09_history.md) | Go back to an earlier point of the wiki |
| [10. Settings](10_settings.md) | Choose the models and tune the wiki |
| [11. Tracing](11_tracing.md) | Follow the path of a question through the system |

Every chapter has the same four parts: the problem the feature solves, the
steps, an example from a nutrition wiki, and what the feature does not do.

The screenshots come from `scripts/capture_user_manual.py`. The script runs the
application over copies of the example wikis and replaces every image, so a
change of the interface needs one run of the script.
