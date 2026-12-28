# Design documents (Mermaid – renders on GitHub, VS Code, and mermaid.live)

## 1. Architecture
```mermaid
flowchart LR
  subgraph Browser["React (Vite) – :5173"]
    UI[Pages: Home · Discover · Requests · Messages · Sessions · AI Studio · Profile]
    SIO[socket.io-client]
  end
  subgraph Flask["Flask – :5001"]
    REST["REST blueprints<br/>routes.py · routes_extra.py"]
    WS["Flask-SocketIO<br/>sockets.py"]
    SVC["chat_service · moderation · ratelimit · notify"]
    MATCH["matching.py<br/>(own algorithm)"]
    AI["ai_service.py"]
  end
  DB[(MySQL / SQLite<br/>Flask-SQLAlchemy + Alembic)]
  LLM["Claude API<br/>(optional, server-side key)"]
  UI -- "REST + JWT" --> REST
  SIO -- "WebSocket + JWT handshake" --> WS
  REST --> SVC & MATCH & AI
  WS --> SVC
  SVC --> DB
  AI -- "grounded prompts, validated output" --> LLM
  AI -. "no key / error → rule-based fallback" .-> AI
  MATCH --> AI
```

## 2. Entity-relationship diagram
```mermaid
erDiagram
  USERS ||--o{ USER_SKILLS : teaches
  USERS ||--o{ USER_LEARN_SKILLS : wants
  SKILLS ||--o{ USER_SKILLS : ""
  SKILLS ||--o{ USER_LEARN_SKILLS : ""
  USERS ||--o{ MENTORSHIP_REQUESTS : "requests / mentors"
  MENTORSHIP_REQUESTS ||--o| CONVERSATIONS : "accepted → creates"
  CONVERSATIONS ||--o{ MESSAGES : contains
  CONVERSATIONS ||--o{ SESSIONS : schedules
  SESSIONS ||--o| REVIEWS : "rated by mentee"
  USERS ||--o{ NOTIFICATIONS : receives
  USERS ||--o{ BLOCKS : blocks
  USERS ||--o{ REPORTS : files
  CONVERSATIONS { int student1_id "always < student2_id" int student2_id }
  MESSAGES { text message_text bool is_read string kind "text|system" }
  SESSIONS { datetime scheduled_at string status "proposed|confirmed|declined|cancelled|completed" text notes "AI summary" }
```

## 3. Sequence – real-time message
```mermaid
sequenceDiagram
  participant A as Alice (browser)
  participant S as Flask-SocketIO
  participant D as Database
  participant B as Bob (browser)
  A->>S: connect(auth: JWT)
  S->>S: verify token → join room user_A
  A->>S: send_message {conversation_id, text}
  S->>S: participant? accepted request? blocked? rate-limit? moderation? sanitise
  S->>D: INSERT message (sender from token, never from client)
  S-->>B: new_message → room user_B
  S-->>A: ack {ok, message}
  B->>S: mark_read
  S-->>A: messages_read (✓✓)
```

## 4. Sequence – request → chat → session → review
```mermaid
sequenceDiagram
  actor A as Alice
  actor B as Bob
  participant API as Flask API
  A->>API: POST /requests (skill, message)
  API-->>B: notification + socket "request_received"
  B->>API: POST /requests/{id}/respond accept
  API->>API: get_or_create Conversation (unique pair)
  API-->>A: "conversation_created"
  A->>API: chat… "tomorrow at 5pm?"
  A->>API: POST /ai/session-suggestion (client time + offset)
  API-->>A: {title, scheduled_at}
  A->>API: POST /sessions
  B->>API: respond confirm → …complete
  A->>API: POST /sessions/{id}/review (1-5★)
  A->>API: POST /ai/session-summary → notes + action items
```

## 5. Matching algorithm (matching.py)
score = 0.34·skill + 0.18·text + 0.14·reciprocal + 0.14·rating + 0.06·experience + 0.08·availability + 0.06·university

| Signal | How it is computed |
|---|---|
| skill | best similarity between each wanted skill and the mentor's taught skills; similarity = max(0.8 × cosine of "who teaches it" sets – **learned from the data**, 0.35 × shared words) |
| text | TF-IDF cosine: (learn tags ×2 + free-text goals) vs (taught skills ×3 + bio) |
| reciprocal | same coverage score, but *their* wants vs *my* skills (true skill exchange) |
| rating | Bayesian average (prior 4.0, weight 3) → (r−1)/4 |
| experience | log(1+sessions taught)/log(16) |
| availability | Jaccard of time windows (weekday/weekend/morning/afternoon/evening) |
| university | 1 if same campus |

The LLM never changes the ranking; it only rewrites the explanation from the computed facts.

### Evaluation (`python backend/evaluate_matching.py`, 60 synthetic students, goals mostly free-text)
| System | P@5 | NDCG@5 |
|---|---|---|
| Random | 0.210 | 0.224 |
| Keyword overlap | 0.550 | 0.561 |
| **Our matcher** | **0.813** | **0.820** |

Limitations to state in your report: synthetic ground truth (a mentor is "relevant" if they teach a skill in the student's goal domain); real-user validation would need click/accept data.

## 6. Security checklist
JWT on every REST call and the WebSocket handshake · rooms are server-assigned (`user_<id>`) · every send/read/history/typing/AI call re-checks participant **and** accepted request · sender id from token only · input sanitised and length-limited, rendered as text by React · moderation + block + report · rate limits (login, messages, AI) · CORS allow-list · AI key server-side, chat text treated as untrusted in prompts, model output validated.
