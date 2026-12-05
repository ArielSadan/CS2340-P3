Developer knowledge-base management: see DEVELOPER_SETUP.md for setup and tests.
Page: /developer/knowledge/ (staff login required). /chat/developer/ redirects there.

Joud on 11/10/26 at 3:05PM
My story (#2, asking questions in the chat) is in the repo. It's a new Django app at medsmanagement/chat/ and the page is at /chat/. TLDR:

Everyone
- Run `pip install -r requirements.txt` and then `python manage.py migrate`. so we are on the same page
- Set the GEMINI_API_KEY environment variable locally. Don't commit it. Without it, the chat page still loads but every answer shows an error message.
- db.sqlite3 is now in .gitignore because our vectors live in it. I think if you commit it we'll get merge conflicts so be careful. 
- The chat lives at /chat/, so the root URL / is free for the home page. The home app isn't in INSTALLED_APPS yet; whoever owns it needs to add it there.
- Run the tests with `python manage.py test chat`.
- keep in mind there is no data yet so right now everything is "off-topic" for the chatbot.

#4 Show sources
- The API already returns a `sources` list (the source name of each chunk used), and the chat shows a plain "Sources:" line under each answer.
- To change how sources look, edit addMessage() in chat/static/chat/chat.js.
- If you need more than the name (a link, a page number) you can add a field to the DocumentChunk model and include it in the response.

#5 / #6 / #7 Dataset, ingestion, cleaning
- Vectors are stored in SQLite in the model chat.models.DocumentChunk, with the fields source, text and embedding.
- Save chunks through `chat.services.retrieval.add_chunks([(source, text), ...])`. It embeds them with gemini-embedding-001 and stores them in the format retrieval expects. If you write rows yourself or use a different embedding model, every answer will fail. we can technically use a different model they just have to match, decision is up to you, you can update whatever if you already made your own chunk model
- `source` is what users see as the citation so make it readable like an article title not a file path.
- Clean and chunk the text before calling add_chunks.

#8 Dynamic prompts
- Your hook is build_prompt(question, chunks) in chat/services/rag.py. Replace it with your intent-based template selection. The base system instruction is SYSTEM_INSTRUCTION in the same file.
- Keep the rule "reply exactly NO_ANSWER if the context doesn't contain the answer" in every prompt. Off-topic detection depends on it.

#9 Accuracy testing
- chat/tests.py already has 11 tests with Gemini mocked: normal answers, off-topic, errors and retrieval so just add yours there
- To test end to end, call `rag.answer_question(question)` directly. It returns answer, status, sources and latency_ms.
- RAG_MIN_SIMILARITY = 0.55 in settings.py is a random number i guessed. Your known questions would be great for tuning it.

#10 Performance monitoring
- Every answer comes back with latency_ms and a status: "ok", "off_topic" or "error". Errors are also logged under the logger name chat.services.rag.
- The easiest place to record them is the chat_api view in chat/views.py, right after the answer_question() call.

#11 Clear / reload knowledge base
- Clearing is `DocumentChunk.objects.all().delete()`. Reloading means re-running ingestion through add_chunks.
- The chat picks up the change on the next question automatically, with no server restart needed (hopefully)

#12 Usage logs
- Every request to POST /chat/api/chat/ includes a session_id (random for each page load), and the response returns session_id, status and latency_ms.
- Log one row per question from the chat_api view in chat/views.py.
- #10 and #12 need the same data, so I'd suggest the two of you share one QueryLog model instead of building two.

#12 Usage logs (done)
- Page on the website: /chat/usage/ ("Usage logs" in the site nav for administrators, also linked from the chat page
  and the Developer tools nav). Uses the site layout and the site login (signed-out users go to /login/).
- Who can see it: staff users with the "Can view usage log" permission (superusers have it). Everyone else gets 403
  and doesn't see the nav link.
- Summary: queries today, last 7 days, 7-day success rate, 7-day average response time, all-time total, and a
  queries-per-day bar chart for the last 14 days (hover a bar for the count; "Show as table" for the numbers).
- Log table: search question text, From/To date filter, outcome and intent filters, click a column header to sort
  (click again to flip), 25 per page with Previous/Next. Filters and sort are kept while paging.
- Stored per question (shared QueryLog model with #10): timestamp, question text, detected intent, sources returned,
  response time, status (success = answered or off-topic; failure = error). No user, session_id, IP or answer is saved.
  Logs live in the database, so they survive restarts.
- The same data is also in Django admin (Chat > Usage logs), but the site page is the main one.
- Code: chat/usage_views.py (page), chat/services/usage.py (filters + summary), chat/templates/chat/usage.html,
  chat/static/chat/usage.css, chat/usage_admin.py (admin view). rag.answer_question() now detects intent before
  retrieval so every outcome has one (ChatResult.intent). The chat page tells users their questions are saved.
- Run `python manage.py migrate` (adds chat migration 0010). Tests: `python manage.py test chat.test_usage_logs`.
