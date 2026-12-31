# Local trust boundaries

Core Chat runs on a loopback address in the documented setup. It uses opaque chat IDs to retrieve, continue, or delete conversations. Anyone with an ID and access to the running API can use it. Browser storage holds those IDs. Treat them as private and keep the development server on loopback. [Setup](../README.md) · [Chat API](../mycelium/api.py)

The Core Chat database stores completed messages and vitals as local SQLite data. It is excluded from Git. Core Chat screens common credential formats before passing input to Ollama. Detection is heuristic. The Core Chat transcript renderer uses text nodes for model and user content. [Architecture](ARCHITECTURE.md) · [Intake](../mycelium/chat_intake.py) · [Browser UI](../mycelium/static/index.html)

The [paper trail](ARCHITECTURE.md#the-paper-trail) keeps every command in each app's database until a factory reset. That includes
what was typed after a Spore command, such as a `/patch` request or a `/grep` pattern, with anything that looks like a credential
taken out. Clear chat and New session do not remove it. It never holds what was said in a check-in, only that one was opened,
closed, kept or forgotten. No app can change an entry.

Anyone who can open the database file can change one, and Mycelium then says so and names the first line that does not fit. This shows
tampering and does not prevent it. The newest checksum is kept in `log-seals/` beside the config file, so someone who can change both
places, and knows how, can still rewrite the log unseen. Moving a database, or the config folder, by hand also shows as a mismatch,
because the checksum belongs to that database at that place.

A model can suggest a command in Core Chat, and cannot run one. The page asks for a suggestion only from your own message, with quoted and pasted lines taken
out. The program checks it against a short list that leaves out `/forget all`, and only your click sends it, through the same checks as a typed command.
[Suggested commands](ARCHITECTURE.md#suggested-commands)

Mycelium has no login, so being on this computer is the whole key. Requests that change something are refused
when the browser says they came from another website's page. This does not stop other programs on the computer.
[Guard](../mycelium/same_origin.py) The same guard covers the one request that stops Mycelium, which works only when it was
started with `mycelium window`.

A factory reset overwrites the erased rows, but its backup in `mycelium-backups/` still holds them, unencrypted and
readable only by your user account, until you delete it in the Hub. Deleting a backup unlinks its files and does not
overwrite the disk. [Reset](ARCHITECTURE.md#clearing-and-factory-reset)

The fruiting bodies have their own entry points and turn handling. All four refuse a message with a detected
credential before their model sees it. Lichen and Muscaria allow a story's own passwords ("the password is oak").
Spore looks only for known key formats and card numbers, because code talk is full of commit hashes and lines like
`password = ask()`, so it misses a plain password. Core Chat's recovery checks cover the Core Chat path. [Verification](TESTING.md)

Lichen stores its active Adventure world and up to six recent exchanges in its local database. Its
turn path screens input and drafts for detected credentials before retaining dialogue or world state.
The checkpoint is local to Lichen. [Native Adventure](ARCHITECTURE.md#native-lichen-adventure)

A Lichen snapshot reaches a chat only when the user clicks for it, in Lichen or in Core Chat, or picks a saved
JSON file. Between the two pages it waits in the browser tab's session storage, and Core Chat removes it on
arrival. The versioned format accepts only selected
game fields and is screened for detected credentials when exporting and attaching. The format does not
authenticate edited files. Core Chat treats snapshot values as user-shared data, and storing an attachment
adds it to the chosen chat's local record. Deleting the chat removes the stored attachment.
[Snapshot contract](ARCHITECTURE.md#lichen-snapshot-handoff)

While Morrie is on, Muscaria's page sends what is being typed to Mycelium on this computer after a short pause, to look
for the words tied to saved facts. The draft goes to no model, and is not saved or logged.
