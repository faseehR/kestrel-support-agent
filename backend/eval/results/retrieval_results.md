# Retrieval evaluation results

- Run at: 2026-11-02T10:29:15+00:00
- Embedder: `local-hash`  |  Chunks indexed: 37
- Questions: 38 answerable, 8 unanswerable

| Mode | Recall@1 | Recall@3 | Recall@5 | Precision@1 | Precision@3 | MRR |
|---|---|---|---|---|---|---|
| vector | 0.816 | 0.974 | 0.974 | 0.816 | 0.333 | 0.877 |
| bm25 | 0.816 | 0.974 | 1.0 | 0.816 | 0.333 | 0.884 |
| hybrid | 0.868 | 0.974 | 1.0 | 0.868 | 0.333 | 0.914 |

## Evidence gate (hybrid)
- Answerable questions that passed: **34/38**
- Unanswerable questions correctly blocked: **7/8**
- Wrongly blocked: ['When will my parcel arrive if I live in Gilgit?', "What happens if the courier can't reach me?", 'Can I exchange a jacket for a different size?', 'Can I pay with JazzCash?']
- Wrongly answered: ['What is your Instagram account?']

## Questions where the first result was not relevant (hybrid)
- "When will my parcel arrive if I live in Gilgit?" → top-1 `shipping-and-delivery#Failed delivery attempts`; first relevant at rank 4
- "Is delivery free for large orders?" → top-1 `cancellation-policy#When can I cancel an order?`; first relevant at rank 3
- "What is your cancellation policy?" → top-1 `cancellation-policy#Cancellations by the store`; first relevant at rank 3
- "Why would the store cancel my order?" → top-1 `cancellation-policy#When can I cancel an order?`; first relevant at rank 3
- "Can I pay with JazzCash?" → top-1 `returns-and-refunds#Return shipping costs`; first relevant at rank 2
